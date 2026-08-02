#!/usr/bin/python3
import datetime
import getopt
import json
import logging
import os
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock

from flask import Flask, current_app, g, jsonify, request, send_file
from flask_cors import CORS
from flask_restful import Api, Resource
from werkzeug.exceptions import RequestEntityTooLarge

from app_security import AnonymousSessionManager, CaptchaRejected, CaptchaUnavailable, \
    SESSION_COOKIE_NAME, SESSION_MAX_AGE_SECONDS, RateLimitExceeded, \
    SlidingWindowRateLimiter, TurnstileVerifier
from app_store import AppStore, DEFAULT_STORY_JOB_TTL_SECONDS, load_or_create_secret
from exceptions import GenException
from generator import Generator, CHARACTERS_FILE, WORDS_FILE, SHEET_FILE
from anki_apkg import generate_anki_apkg, generate_anki_apkg_from_details
from story_pdf import generate_story_pdf
from story_ai import generate_reading_stories


PROGRAM_NAME = 'server.py'
INTERNAL_ERROR_MSG = 'Failed to generate sheet. Please enter different configuration or try again later.'
MAX_PLECO_UPLOAD_BYTES = 2 * 1024 * 1024
MAX_REQUEST_BYTES = 4 * 1024 * 1024
MAX_WORKSHEET_TITLE_LENGTH = 20
MAX_STORY_TITLE_LENGTH = 80
MAX_PINYIN_LENGTH = 80
MAX_DEFINITION_LENGTH = 500
MAX_WORD_DEFINITIONS = 12
MAX_STORY_VOCAB_TERMS = 100
MAX_CLIENT_EVENT_METADATA = 12
DEFAULT_WORKSHEET_TTL_SECONDS = 24 * 60 * 60
DEFAULT_STORY_JOB_WORKERS = 2
STORY_CAPTCHA_ACTION = 'generate_reading_stories'

RATE_LIMITS = {
    'generate_infos': ((30, 60), (180, 60)),
    'upload_pleco': ((10, 60), (60, 60)),
    'generate_sheet': ((20, 60), (120, 60)),
    'retrieve_sheet': ((80, 60), (300, 60)),
    'generate_anki': ((20, 60), (120, 60)),
    'generate_story_pdf': ((20, 60), (120, 60)),
    'generate_stories': ((5, 60 * 60), (40, 60 * 60)),
    'retrieve_story_job': ((300, 60), (1200, 60)),
    'client_event': ((120, 60), (600, 60)),
}

error_lock = Lock()
logger = logging.getLogger(__name__)


def create_app(test_config=None):
    config = _load_config(test_config or {})

    app = Flask(__name__)
    app.config.update(config)
    app.config['MAX_CONTENT_LENGTH'] = MAX_REQUEST_BYTES
    app.config['MAX_FORM_MEMORY_SIZE'] = MAX_REQUEST_BYTES
    app.config['MAX_FORM_PARTS'] = 200

    app.config['CWG_GENERATOR'] = Generator(config['MAKEMEAHANZI_PATH'])
    app.config['CWG_STORE'] = AppStore(config['CWG_DATA_DIR'], config['CWG_SESSION_SECRET'])
    app.config['CWG_SESSION_MANAGER'] = AnonymousSessionManager(config['CWG_SESSION_SECRET'])
    app.config['CWG_RATE_LIMITER'] = SlidingWindowRateLimiter()
    app.config['CWG_TURNSTILE_VERIFIER'] = config.get('CWG_TURNSTILE_VERIFIER') or \
        _create_turnstile_verifier(config)
    app.config['CWG_STORE'].cleanup_old_worksheets(config['CWG_WORKSHEET_TTL_SECONDS'])
    app.config['CWG_STORE'].cleanup_old_story_jobs(config['CWG_STORY_JOB_TTL_SECONDS'])
    app.config['CWG_STORY_JOB_EXECUTOR'] = config.get('CWG_STORY_JOB_EXECUTOR')
    if app.config['CWG_STORY_JOB_EXECUTOR'] == None and not config.get('TESTING'):
        app.config['CWG_STORY_JOB_EXECUTOR'] = ThreadPoolExecutor(
            max_workers=config['CWG_STORY_JOB_WORKERS'],
            thread_name_prefix='story-job'
        )

    _configure_cors(app, config['CWG_CORS_ORIGINS'])

    @app.before_request
    def identify_anonymous_session():
        session_id, should_set_cookie = app.config['CWG_SESSION_MANAGER'].get_session_id(
            request.cookies.get(SESSION_COOKIE_NAME)
        )
        g.session_id = session_id
        g.should_set_session_cookie = should_set_cookie

    @app.after_request
    def harden_response(response):
        if getattr(g, 'should_set_session_cookie', False):
            response.set_cookie(
                SESSION_COOKIE_NAME,
                app.config['CWG_SESSION_MANAGER'].cookie_value(g.session_id),
                max_age=SESSION_MAX_AGE_SECONDS,
                httponly=True,
                secure=app.config['CWG_SECURE_COOKIES'],
                samesite=app.config['CWG_COOKIE_SAMESITE']
            )

        response.headers.setdefault('X-Content-Type-Options', 'nosniff')
        response.headers.setdefault('X-Frame-Options', 'DENY')
        response.headers.setdefault('Referrer-Policy', 'same-origin')
        response.headers.setdefault(
            'Permissions-Policy',
            'camera=(), microphone=(), geolocation=(), payment=()'
        )
        return response

    @app.errorhandler(RequestEntityTooLarge)
    def request_too_large(error):
        return error_response('Request is too large', 413)

    api = Api(app)
    api.add_resource(GenerateInfos, '/generate_infos')
    api.add_resource(GeneratePlecoInfos, '/generate_pleco_infos')
    api.add_resource(GenerateAnkiApkg, '/generate_anki_apkg')
    api.add_resource(GenerateSheet, '/generate_sheet')
    api.add_resource(RetrieveSheet, '/retrieve_sheet')
    api.add_resource(GenerateStoryPdf, '/generate_story_pdf')
    api.add_resource(GenerateReadingStories, '/generate_reading_stories')
    api.add_resource(RetrieveReadingStoryJob, '/reading_story_jobs/<string:job_id>')
    api.add_resource(StoryCaptchaConfig, '/story_captcha_config')
    api.add_resource(RetrieveCount, '/retrieve_count')
    api.add_resource(UsageStats, '/usage_stats')
    api.add_resource(ClientEvent, '/client_event')
    api.add_resource(Health, '/health')
    return app


class GenerateInfos(Resource):
    def get(self):
        limited = enforce_rate_limit('generate_infos')
        if limited != None:
            return limited
        return generate_infos_from_text(request.args.get('characters'))

    def post(self):
        limited = enforce_rate_limit('generate_infos')
        if limited != None:
            return limited
        request_args = json_body()
        if request_args == None:
            return error_response('Invalid parameters', 400)
        return generate_infos_from_text(request_args.get('characters'))


class GeneratePlecoInfos(Resource):
    def post(self):
        limited = enforce_rate_limit('upload_pleco')
        if limited != None:
            return limited

        uploaded_file = request.files.get('file')
        if uploaded_file == None:
            return error_response('No Pleco list uploaded', 400)

        worksheet = store().create_worksheet(current_session_id(), 'pleco', 0, 0)
        try:
            content = uploaded_file.read(MAX_PLECO_UPLOAD_BYTES + 1)
            if len(content) > MAX_PLECO_UPLOAD_BYTES:
                raise GenException('Pleco export is too large')
            try:
                pleco_export = content.decode('utf-8-sig')
            except UnicodeDecodeError:
                raise GenException('Pleco export must be a UTF-8 text file')

            warnings = generator().generate_infos_from_pleco_export(
                current_app.config['MAKEMEAHANZI_PATH'],
                worksheet.path,
                pleco_export
            )
            characters = get_characters(worksheet.path)
            words = get_words(worksheet.path, characters)
            store().update_worksheet_counts(worksheet.id, len(characters), len(words))
            track_event('pleco_imported', 200, {
                'characters': len(characters),
                'words': len(words),
                'warnings': len(warnings),
                'upload_bytes': len(content)
            })
        except GenException as error:
            store().delete_worksheet(worksheet.id)
            log_error(worksheet.id, 'generate_pleco_infos failed: ' + str(error))
            track_event('pleco_import_failed', 400)
            return error_response(str(error), 400)
        except Exception as error:
            store().delete_worksheet(worksheet.id)
            log_error(worksheet.id, 'generate_pleco_infos failed: ' + str(error))
            track_event('pleco_import_failed', 500)
            return error_response(INTERNAL_ERROR_MSG, 500)

        result = {'id': worksheet.id, 'characters': characters, 'words': words}
        if len(warnings) > 0:
            result['warnings'] = warnings
        return api_response(result, 201)


class GenerateAnkiApkg(Resource):
    def post(self):
        limited = enforce_rate_limit('generate_anki')
        if limited != None:
            return limited

        uploaded_file = request.files.get('file')
        try:
            if uploaded_file != None:
                content = uploaded_file.read(MAX_PLECO_UPLOAD_BYTES + 1)
                if len(content) > MAX_PLECO_UPLOAD_BYTES:
                    raise GenException('Pleco export is too large')
                try:
                    pleco_export = content.decode('utf-8-sig')
                except UnicodeDecodeError:
                    raise GenException('Pleco export must be a UTF-8 text file')
                apkg = generate_anki_apkg(
                    pleco_export,
                    cedict_path=current_app.config['CEDICT_PATH']
                )
                track_event('anki_generated', 200, {'source': 'pleco', 'upload_bytes': len(content)})
            elif request.is_json:
                request_args = request.get_json(silent=True)
                if not isinstance(request_args, dict):
                    raise GenException('Invalid Anki flashcard details')
                apkg = generate_anki_apkg_from_details(
                    request_args,
                    cedict_path=current_app.config['CEDICT_PATH']
                )
                track_event('anki_generated', 200, {
                    'source': 'details',
                    'characters': len(request_args.get('characters') or []),
                    'words': len(request_args.get('words') or [])
                })
            else:
                raise GenException('No Anki flashcard source provided')
        except GenException as error:
            track_event('anki_failed', 400)
            return error_response(str(error), 400)
        except Exception as error:
            log_error('', 'generate_anki_apkg failed: ' + str(error))
            track_event('anki_failed', 500)
            return error_response('Failed to generate Anki flashcards', 500)

        return send_file(
            apkg,
            mimetype='application/octet-stream',
            as_attachment=True,
            download_name='pleco-flashcards.apkg',
            max_age=-1
        )


class GenerateSheet(Resource):
    def get(self):
        return error_response('Use POST to generate worksheets', 405)

    def post(self):
        limited = enforce_rate_limit('generate_sheet')
        if limited != None:
            return limited

        request_args = json_body()
        if request_args == None:
            return error_response('Invalid parameters', 400)

        worksheet = worksheet_for_request(request_args.get('id'))
        if worksheet == None:
            return error_response('Worksheet not found or expired', 404)

        guide = request_args.get('guide')
        title = request_args.get('title')
        stroke_order_color = request_args.get('stroke_order_color')
        if guide == None or stroke_order_color == None or title == None:
            return error_response('Invalid parameters', 400)

        try:
            guide = generator().get_guide(str(guide))
            title = clean_text(title, MAX_WORKSHEET_TITLE_LENGTH, 'Title')
            stroke_order_color = clean_text(stroke_order_color, 24, 'Stroke order color')
            character_count = update_characters_file(worksheet.path, request_args)
            word_count = update_words_file(worksheet.path, request_args)
            generator().generate_sheet(
                current_app.config['MAKEMEAHANZI_PATH'],
                worksheet.path,
                title,
                guide,
                stroke_order_color
            )
            store().update_worksheet_counts(worksheet.id, character_count, word_count)
            track_event('sheet_generated', 200, {
                'characters': character_count,
                'words': word_count
            })
        except GenException as error:
            log_error(worksheet.id, 'generate_sheet failed: ' + str(error))
            track_event('sheet_failed', 400)
            return error_response(str(error), 400)
        except Exception as error:
            log_error(worksheet.id, 'generate_sheet failed: ' + str(error))
            track_event('sheet_failed', 500)
            return error_response(INTERNAL_ERROR_MSG, 500)

        return api_response({})


class RetrieveSheet(Resource):
    def get(self):
        limited = enforce_rate_limit('retrieve_sheet')
        if limited != None:
            return limited

        worksheet = worksheet_for_request(request.args.get('id'))
        if worksheet == None:
            return error_response('Worksheet not found or expired', 404)

        file_path = Path(worksheet.path) / SHEET_FILE
        if not file_path.exists():
            return error_response('Worksheet has not been generated yet', 404)

        track_event('sheet_downloaded', 200)
        return send_file(str(file_path), mimetype='application/pdf', max_age=-1)


class GenerateStoryPdf(Resource):
    def post(self):
        limited = enforce_rate_limit('generate_story_pdf')
        if limited != None:
            return limited

        request_args = json_body()
        if request_args == None:
            return error_response('Invalid parameters', 400)

        try:
            title, stories = validate_story_pdf_request(request_args)
            pdf = generate_story_pdf(title, stories)
            track_event('story_pdf_generated', 200, {'stories': len(stories)})
        except GenException as error:
            track_event('story_pdf_failed', 400)
            return error_response(str(error), 400)
        except Exception as error:
            log_error('', 'generate_story_pdf failed: ' + str(error))
            track_event('story_pdf_failed', 500)
            return error_response('Failed to generate story PDF', 500)

        return send_file(
            pdf,
            mimetype='application/pdf',
            as_attachment=True,
            download_name='reading-stories.pdf',
            max_age=-1
        )


class GenerateReadingStories(Resource):
    def post(self):
        limited = enforce_rate_limit('generate_stories')
        if limited != None:
            return limited

        request_args = json_body()
        if request_args == None:
            return error_response('Invalid parameters', 400)

        captcha_error = verify_story_captcha(request_args.get('captchaToken'))
        if captcha_error != None:
            return captcha_error

        try:
            safe_args = validate_story_generation_request(request_args)
            story_count = _requested_story_count(safe_args)
            store().cleanup_old_story_jobs(current_app.config['CWG_STORY_JOB_TTL_SECONDS'])
            job_id = store().create_story_job(current_session_id(), story_count)
            _submit_story_job(
                current_app._get_current_object(),
                job_id,
                current_session_id(),
                safe_args
            )
            track_event('stories_queued', 202, {
                'stories': story_count,
                'characters': len(safe_args.get('characters') or []),
                'words': len(safe_args.get('words') or [])
            })
        except GenException as error:
            track_event('stories_failed', 400)
            return error_response(str(error), 400)
        except Exception as error:
            log_error('', 'generate_reading_stories failed: ' + str(error))
            track_event('stories_failed', 500)
            return error_response(INTERNAL_ERROR_MSG, 500)

        return api_response({
            'jobId': job_id,
            'status': 'queued',
            'storyCount': story_count
        }, 202)


class RetrieveReadingStoryJob(Resource):
    def get(self, job_id):
        limited = enforce_rate_limit('retrieve_story_job')
        if limited != None:
            return limited

        job = store().get_story_job(job_id, current_session_id())
        if job == None:
            return error_response('Story generation job was not found', 404)

        stories = []
        failures = []
        pending = []
        for result in job.results:
            story_index = int(result.get('story_index') or 0)
            if result.get('status') == 'completed' and isinstance(result.get('story'), dict):
                story = dict(result['story'])
                story['story_index'] = story_index
                stories.append(story)
            elif result.get('status') == 'failed':
                failures.append({
                    'story_index': story_index,
                    'error': str(result.get('error') or 'Story generation failed')
                })
            else:
                pending.append(story_index)

        return api_response({
            'jobId': job.id,
            'status': job.status,
            'storyCount': job.story_count,
            'completedCount': len(stories) + len(failures),
            'stories': stories,
            'failures': failures,
            'pendingStoryIndexes': pending,
            'error': job.error or None
        })


def _submit_story_job(app, job_id, session_id, safe_args):
    executor = app.config.get('CWG_STORY_JOB_EXECUTOR')
    if executor == None:
        _run_story_job(
            app.config['CWG_STORE'],
            app.config['CEDICT_PATH'],
            job_id,
            session_id,
            safe_args
        )
        return
    executor.submit(
        _run_story_job,
        app.config['CWG_STORE'],
        app.config['CEDICT_PATH'],
        job_id,
        session_id,
        safe_args
    )


def _run_story_job(app_store, cedict_path, job_id, session_id, safe_args):
    app_store.start_story_job(job_id)

    def record_result(story_index, story, error):
        app_store.record_story_job_result(
            job_id,
            story_index,
            story=story,
            error=error
        )

    try:
        result = generate_reading_stories(
            safe_args,
            cedict_path,
            allow_partial=True,
            on_story_result=record_result
        )
        stories = result.get('stories') or []
        failures = result.get('failures') or []
        failed_indexes = {
            int(failure.get('story_index') or 0)
            for failure in failures
            if isinstance(failure, dict)
        }
        successful_indexes = [
            index for index in range(1, _requested_story_count(safe_args) + 1)
            if index not in failed_indexes
        ]
        for story_index, story in zip(successful_indexes, stories):
            app_store.record_story_job_result(job_id, story_index, story=story)
        for failure in failures:
            if isinstance(failure, dict):
                app_store.record_story_job_result(
                    job_id,
                    int(failure.get('story_index') or 0),
                    error=str(failure.get('error') or 'Story generation failed')
                )
        job = app_store.get_story_job(job_id, session_id)
        if job != None:
            for pending_result in job.results:
                if pending_result.get('status') not in ['completed', 'failed']:
                    app_store.record_story_job_result(
                        job_id,
                        int(pending_result.get('story_index') or 0),
                        error='The AI returned no result for this story'
                    )
        app_store.track_event(
            'stories_generated' if len(failures) == 0 else 'stories_partially_generated',
            session_id,
            None,
            200 if len(failures) == 0 else 207,
            {
                'stories': len(stories),
                'failures': len(failures),
                'characters': len(safe_args.get('characters') or []),
                'words': len(safe_args.get('words') or [])
            }
        )
    except GenException as error:
        app_store.fail_story_job(job_id, str(error))
        app_store.track_event('stories_failed', session_id, None, 400)
    except Exception:
        logger.exception('Reading story job %s failed unexpectedly', job_id)
        app_store.fail_story_job(job_id, 'Reading story generation failed unexpectedly')
        app_store.track_event('stories_failed', session_id, None, 500)


def _requested_story_count(safe_args):
    story_lengths = safe_args.get('storyLengths') or []
    if len(story_lengths) > 0:
        return max(1, min(5, len(story_lengths)))
    try:
        return max(1, min(5, int(safe_args.get('count') or 2)))
    except Exception:
        return 2


class StoryCaptchaConfig(Resource):
    def get(self):
        if not story_captcha_is_configured():
            return error_response(
                'Reading story verification is not configured on the server.',
                503
            )
        return api_response({
            'provider': 'turnstile',
            'siteKey': current_app.config['TURNSTILE_SITE_KEY'],
            'action': STORY_CAPTCHA_ACTION
        })


class RetrieveCount(Resource):
    def get(self):
        return api_response({'count': str(store().count_events('sheet_generated'))})


class UsageStats(Resource):
    def get(self):
        summary = store().event_summary()
        return api_response({
            'worksheets': summary.get('sheet_generated', 0),
            'stories': summary.get('stories_generated', 0),
            'anki_exports': summary.get('anki_generated', 0),
            'pleco_imports': summary.get('pleco_imported', 0)
        })


class ClientEvent(Resource):
    def post(self):
        limited = enforce_rate_limit('client_event')
        if limited != None:
            return limited

        request_args = json_body()
        if request_args == None:
            return error_response('Invalid parameters', 400)

        event_type = clean_client_event_type(request_args.get('event'))
        metadata = request_args.get('metadata') if isinstance(request_args.get('metadata'), dict) else {}
        metadata = dict(list(metadata.items())[:MAX_CLIENT_EVENT_METADATA])
        track_event('client_' + event_type, 200, metadata)
        return api_response({})


class Health(Resource):
    def get(self):
        return api_response({'status': 'ok'})


def generate_infos_from_text(characters):
    if characters == None or len(str(characters)) == 0:
        return error_response('No characters provided', 400)

    worksheet = store().create_worksheet(current_session_id(), 'text', 0, 0)
    try:
        generator().generate_infos(
            current_app.config['MAKEMEAHANZI_PATH'],
            current_app.config['CEDICT_PATH'],
            worksheet.path,
            str(characters)
        )
        character_infos = get_characters(worksheet.path)
        words = get_words(worksheet.path, character_infos)
        store().update_worksheet_counts(worksheet.id, len(character_infos), len(words))
        track_event('infos_generated', 200, {
            'characters': len(character_infos),
            'words': len(words)
        })
    except GenException as error:
        store().delete_worksheet(worksheet.id)
        log_error(worksheet.id, 'generate_infos failed: ' + str(error))
        track_event('infos_failed', 400)
        return error_response(str(error), 400)
    except Exception as error:
        store().delete_worksheet(worksheet.id)
        log_error(worksheet.id, 'generate_infos failed: ' + str(error))
        track_event('infos_failed', 500)
        return error_response(INTERNAL_ERROR_MSG, 500)

    return api_response({
        'id': worksheet.id,
        'characters': character_infos,
        'words': words
    }, 201)


def update_characters_file(working_directory, request_args):
    pinyins = []
    definitions = []
    i = 0
    while ('pinyin' + str(i)) in request_args:
        pinyins.append(clean_text(request_args.get('pinyin' + str(i)), MAX_PINYIN_LENGTH, 'Pinyin'))
        definitions.append(clean_text(request_args.get('definition' + str(i)), MAX_DEFINITION_LENGTH, 'Definition'))
        i += 1

    file_path = os.path.join(working_directory, CHARACTERS_FILE)
    with open(file_path, 'r', encoding='utf8') as f_orig:
        lines = f_orig.readlines()

    if len(pinyins) != len(lines):
        raise GenException('Invalid character details')

    new_file_path = os.path.join(working_directory, 'new_' + CHARACTERS_FILE)
    with open(new_file_path, 'w', encoding='utf8') as f_new:
        for index, line in enumerate(lines):
            info = json.loads(line)
            info['pinyin'] = [pinyins[index]]
            info['definition'] = definitions[index]
            f_new.write(json.dumps(info, ensure_ascii=False) + '\n')
    shutil.copy(new_file_path, file_path)
    return len(lines)


def update_words_file(working_directory, request_args):
    file_path = os.path.join(working_directory, WORDS_FILE)
    with open(file_path, 'r', encoding='utf8') as f_orig:
        lines = f_orig.readlines()

    word_definitions = []
    word_pinyins = []
    for i in range(len(lines)):
        pinyin_key = 'word' + str(i) + 'pinyin'
        if pinyin_key in request_args:
            word_pinyins.append(clean_text(
                request_args.get(pinyin_key),
                MAX_PINYIN_LENGTH,
                'Word pinyin'
            ))
        else:
            word_pinyins.append(None)

        j = 0
        definitions = []
        while ('word' + str(i) + 'definition' + str(j)) in request_args:
            if len(definitions) >= MAX_WORD_DEFINITIONS:
                raise GenException('Too many definitions for one word')
            definitions.append(clean_text(
                request_args.get('word' + str(i) + 'definition' + str(j)),
                MAX_DEFINITION_LENGTH,
                'Word definition'
            ))
            j += 1
        word_definitions.append(definitions)

    new_file_path = os.path.join(working_directory, 'new_' + WORDS_FILE)
    with open(new_file_path, 'w', encoding='utf8') as f_new:
        for index, line in enumerate(lines):
            word = json.loads(line)
            if word_pinyins[index] != None:
                word['pinyin'] = word_pinyins[index]
            word['definition'] = word_definitions[index]
            f_new.write(json.dumps(word, ensure_ascii=False) + '\n')
    shutil.copy(new_file_path, file_path)
    return len(lines)


def get_characters(working_directory):
    characters = []
    with open(os.path.join(working_directory, CHARACTERS_FILE), encoding='utf8') as character_file:
        for line in character_file:
            info = json.loads(line)
            pinyin = info.get('pinyin') or ['']
            characters.append({
                'character': info['character'],
                'definition': info['definition'],
                'pinyin': pinyin[0] if len(pinyin) > 0 else ''
            })
    return characters


def get_words(working_directory, characters):
    words = []
    with open(os.path.join(working_directory, WORDS_FILE), encoding='utf8') as word_file:
        for line in word_file:
            word = json.loads(line)
            chars = []
            for i in range(word['character_begin_index'], word['character_end_index'] + 1):
                chars.append(characters[i]['character'])
            words.append({
                'characters': ''.join(chars),
                'pinyin': word.get('pinyin', ''),
                'definition': word['definition'],
                'character_begin_index': word['character_begin_index'],
                'character_end_index': word['character_end_index']
            })
    return words


def validate_story_generation_request(request_args):
    characters = request_args.get('characters') or []
    words = request_args.get('words') or []
    if not isinstance(characters, list) or not isinstance(words, list):
        raise GenException('Invalid story vocabulary')
    if len(characters) > 6000 or len(words) > 6000:
        raise GenException('Story vocabulary is too large')

    safe_characters = []
    for info in characters:
        if not isinstance(info, dict):
            continue
        safe_characters.append({
            'character': clean_text(info.get('character'), 8, 'Character'),
            'pinyin': clean_text(info.get('pinyin'), MAX_PINYIN_LENGTH, 'Pinyin'),
            'definition': clean_text(info.get('definition'), MAX_DEFINITION_LENGTH, 'Definition')
        })

    safe_words = []
    for word in words:
        if not isinstance(word, dict):
            continue
        definitions = word.get('definition') or []
        if not isinstance(definitions, list):
            definitions = [definitions]
        safe_word = {
            'characters': clean_text(word.get('characters'), 40, 'Word'),
            'pinyin': clean_text(word.get('pinyin') or '', MAX_PINYIN_LENGTH, 'Word pinyin'),
            'definition': [
                clean_text(definition, MAX_DEFINITION_LENGTH, 'Word definition')
                for definition in definitions[:MAX_WORD_DEFINITIONS]
            ]
        }
        begin_index = word.get('character_begin_index')
        end_index = word.get('character_end_index')
        if (
            isinstance(begin_index, int) and not isinstance(begin_index, bool) and
            isinstance(end_index, int) and not isinstance(end_index, bool) and
            0 <= begin_index <= end_index < len(characters)
        ):
            safe_word['character_begin_index'] = begin_index
            safe_word['character_end_index'] = end_index
        safe_words.append(safe_word)

    story_lengths = request_args.get('storyLengths') or []
    if not isinstance(story_lengths, list):
        story_lengths = []
    vocabulary_terms = request_args.get('vocabularyTerms')
    if isinstance(vocabulary_terms, list):
        vocabulary_terms = [
            clean_text(term, 40, 'Vocabulary term')
            for term in vocabulary_terms[:MAX_STORY_VOCAB_TERMS]
        ]
    else:
        vocabulary_terms = None

    return {
        'characters': safe_characters,
        'words': safe_words,
        'vocabularyTerms': vocabulary_terms,
        'storyLengths': [value for value in story_lengths[:5] if value in ['short', 'medium', 'long']],
        'length': request_args.get('length'),
        'count': request_args.get('count'),
        'level': request_args.get('level'),
        'includePinyin': bool(request_args.get('includePinyin')),
        'includeGlossary': bool(request_args.get('includeGlossary')),
        'includeTranslation': bool(request_args.get('includeTranslation'))
    }


def validate_story_pdf_request(request_args):
    title = clean_text(request_args.get('title') or 'Reading Stories', MAX_STORY_TITLE_LENGTH, 'Title')
    stories = request_args.get('stories')
    if not isinstance(stories, list) or len(stories) == 0:
        raise GenException('No stories provided')
    if len(stories) > 5:
        raise GenException('Too many stories')

    safe_stories = []
    for story in stories:
        if not isinstance(story, dict):
            continue
        segments = story.get('segments') or []
        if not isinstance(segments, list):
            segments = []
        safe_segments = []
        total_segment_text = 0
        for segment in segments[:250]:
            if not isinstance(segment, dict):
                continue
            text = clean_text(segment.get('text'), 1000, 'Story text')
            total_segment_text += len(text)
            if total_segment_text > 12000:
                raise GenException('Story text is too long')
            safe_segments.append({
                'text': text,
                'bold': bool(segment.get('bold')),
                'vocab': clean_text(segment.get('vocab') or '', 40, 'Vocabulary')
            })

        glossary = story.get('glossary') or []
        if not isinstance(glossary, list):
            glossary = []
        safe_glossary = []
        for item in glossary[:80]:
            if not isinstance(item, dict):
                continue
            safe_glossary.append({
                'term': clean_text(item.get('term'), 40, 'Glossary term'),
                'pinyin': clean_text(item.get('pinyin') or '', MAX_PINYIN_LENGTH, 'Glossary pinyin'),
                'definition': clean_text(item.get('definition') or '', MAX_DEFINITION_LENGTH, 'Glossary definition')
            })

        safe_stories.append({
            'title': clean_text(story.get('title') or 'Untitled', MAX_STORY_TITLE_LENGTH, 'Story title'),
            'segments': safe_segments,
            'used_vocab': [
                clean_text(term, 40, 'Vocabulary')
                for term in (story.get('used_vocab') or [])[:120]
            ] if isinstance(story.get('used_vocab') or [], list) else [],
            'missing_vocab': [
                clean_text(term, 40, 'Missing vocabulary')
                for term in (story.get('missing_vocab') or [])[:20]
            ] if isinstance(story.get('missing_vocab') or [], list) else [],
            'quality_warnings': [
                clean_text(warning, 500, 'Story quality warning')
                for warning in (story.get('quality_warnings') or [])[:5]
            ] if isinstance(story.get('quality_warnings') or [], list) else [],
            'pinyin': clean_text(story.get('pinyin') or '', 6000, 'Pinyin'),
            'translation': clean_text(story.get('translation') or '', 6000, 'Translation'),
            'glossary': safe_glossary
        })

    if len(safe_stories) == 0:
        raise GenException('No valid stories provided')
    return title, safe_stories


def clean_text(value, max_length, label):
    if value == None:
        raise GenException(label + ' is required')
    value = str(value).strip()
    if len(value) > max_length:
        raise GenException(label + ' is too long')
    return value


def clean_client_event_type(value):
    value = clean_text(value, 64, 'Event')
    for character in value:
        if not (character.isalnum() or character in '_-'):
            raise GenException('Invalid event')
    return value


def worksheet_for_request(worksheet_id):
    return store().get_worksheet(worksheet_id, current_session_id())


def enforce_rate_limit(scope):
    limiter = current_app.config['CWG_RATE_LIMITER']
    session_key = current_session_id()
    client_key = store().fingerprint(_client_identifier())
    (session_limit, session_window), (client_limit, client_window) = RATE_LIMITS[scope]

    try:
        limiter.check('session:' + session_key + ':' + scope, session_limit, session_window)
        limiter.check('client:' + client_key + ':' + scope, client_limit, client_window)
    except RateLimitExceeded as error:
        response = error_response('Too many requests. Please try again later.', 429)
        response.headers['Retry-After'] = str(error.retry_after)
        track_event('rate_limited', 429, {'scope': scope})
        return response
    return None


def verify_story_captcha(token):
    if not story_captcha_is_configured():
        track_event('story_captcha_unconfigured', 503)
        return error_response(
            'Reading story verification is not configured on the server.',
            503
        )

    try:
        current_app.config['CWG_TURNSTILE_VERIFIER'].verify(token, _client_ip())
    except CaptchaRejected as error:
        track_event('story_captcha_rejected', 403, {'reason': error.reason})
        return error_response(
            'Human verification failed or expired. Please complete it again.',
            403
        )
    except CaptchaUnavailable as error:
        log_error('', 'Turnstile verification unavailable: ' + str(error))
        track_event('story_captcha_unavailable', 503)
        return error_response(
            'Human verification is temporarily unavailable. Please try again.',
            503
        )

    track_event('story_captcha_verified', 200)
    return None


def story_captcha_is_configured():
    return bool(
        current_app.config.get('TURNSTILE_SITE_KEY') and
        current_app.config.get('TURNSTILE_SECRET_KEY') and
        current_app.config.get('CWG_TURNSTILE_VERIFIER')
    )


def track_event(event_type, status_code=200, metadata=None):
    try:
        store().track_event(event_type, current_session_id(), request, status_code, metadata)
    except Exception:
        pass


def log_error(worksheet_id, message):
    error_lock.acquire()
    try:
        with open(current_app.config['CWG_ERROR_LOG_FILE'], 'a', encoding='utf8') as error_file:
            error_file.write(str(datetime.datetime.utcnow()))
            error_file.write(os.linesep)
            if worksheet_id != '':
                error_file.write('worksheet_id=' + worksheet_id)
                error_file.write(os.linesep)
            error_file.write(message[:1200])
            error_file.write(os.linesep + os.linesep)
    finally:
        error_lock.release()


def json_body():
    if not request.is_json:
        return None
    request_args = request.get_json(silent=True)
    if not isinstance(request_args, dict):
        return None
    return request_args


def api_response(payload=None, status=200):
    if payload == None:
        payload = {}
    response = jsonify(payload)
    response.status_code = status
    return response


def error_response(message, status):
    return api_response({'error': message}, status)


def generator():
    return current_app.config['CWG_GENERATOR']


def store():
    return current_app.config['CWG_STORE']


def current_session_id():
    return getattr(g, 'session_id', 'unknown')


def usage():
    print('usage: ' + PROGRAM_NAME + '\n')


def main(argv):
    getopt.getopt(argv, '', [])
    app = create_app()
    app.run(host=os.environ.get('CWG_BACKEND_HOST', '0.0.0.0'), port=int(os.environ.get('CWG_BACKEND_PORT', '5002')), threaded=True)


def _load_config(overrides):
    backend_dir = Path(__file__).resolve().parents[1]
    root_dir = backend_dir.parent
    data_dir = Path(overrides.get(
        'CWG_DATA_DIR',
        os.environ.get('CWG_DATA_DIR', str(backend_dir / 'data'))
    )).resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    secret = overrides.get('CWG_SESSION_SECRET') or os.environ.get('CWG_SESSION_SECRET') or load_or_create_secret(data_dir)

    config = {
        'MAKEMEAHANZI_PATH': overrides.get('MAKEMEAHANZI_PATH', os.environ.get('MAKEMEAHANZI', str(root_dir / 'makemeahanzi'))),
        'CEDICT_PATH': overrides.get('CEDICT_PATH', os.environ.get('CEDICT', str(root_dir / 'cedict'))),
        'CWG_DATA_DIR': str(data_dir),
        'CWG_ERROR_LOG_FILE': overrides.get('CWG_ERROR_LOG_FILE', os.environ.get('CWG_ERROR_LOG_FILE', str(data_dir / 'errors.log'))),
        'CWG_SESSION_SECRET': secret,
        'CWG_SECURE_COOKIES': overrides.get('CWG_SECURE_COOKIES', os.environ.get('CWG_SECURE_COOKIES') == '1'),
        'CWG_COOKIE_SAMESITE': overrides.get('CWG_COOKIE_SAMESITE', os.environ.get('CWG_COOKIE_SAMESITE', 'Lax')),
        'CWG_CORS_ORIGINS': overrides.get('CWG_CORS_ORIGINS', _configured_cors_origins()),
        'CWG_WORKSHEET_TTL_SECONDS': int(overrides.get('CWG_WORKSHEET_TTL_SECONDS', os.environ.get('CWG_WORKSHEET_TTL_SECONDS', DEFAULT_WORKSHEET_TTL_SECONDS))),
        'CWG_STORY_JOB_TTL_SECONDS': int(overrides.get('CWG_STORY_JOB_TTL_SECONDS', os.environ.get('CWG_STORY_JOB_TTL_SECONDS', DEFAULT_STORY_JOB_TTL_SECONDS))),
        'CWG_STORY_JOB_WORKERS': max(1, int(overrides.get('CWG_STORY_JOB_WORKERS', os.environ.get('CWG_STORY_JOB_WORKERS', DEFAULT_STORY_JOB_WORKERS)))),
        'CWG_TRUST_PROXY_HEADERS': overrides.get('CWG_TRUST_PROXY_HEADERS', os.environ.get('CWG_TRUST_PROXY_HEADERS') == '1'),
        'TURNSTILE_SITE_KEY': overrides.get('TURNSTILE_SITE_KEY', os.environ.get('TURNSTILE_SITE_KEY', '')).strip(),
        'TURNSTILE_SECRET_KEY': overrides.get('TURNSTILE_SECRET_KEY', os.environ.get('TURNSTILE_SECRET_KEY', '')).strip(),
        'TURNSTILE_EXPECTED_HOSTNAMES': overrides.get('TURNSTILE_EXPECTED_HOSTNAMES', _configured_turnstile_hostnames()),
        'TURNSTILE_TIMEOUT_SECONDS': float(overrides.get('TURNSTILE_TIMEOUT_SECONDS', os.environ.get('TURNSTILE_TIMEOUT_SECONDS', '10'))),
    }
    config.update(overrides)
    return config


def _configured_cors_origins():
    configured = os.environ.get('CWG_CORS_ORIGINS')
    if configured != None:
        return [origin.strip() for origin in configured.split(',') if origin.strip() != '']
    return [
        'http://127.0.0.1:8000',
        'http://localhost:8000'
    ]


def _configure_cors(app, origins):
    if len(origins) == 0:
        return
    CORS(
        app,
        origins=origins,
        supports_credentials=True,
        allow_headers=['Content-Type'],
        methods=['GET', 'POST', 'OPTIONS']
    )


def _configured_turnstile_hostnames():
    configured = os.environ.get('TURNSTILE_EXPECTED_HOSTNAMES', '')
    return [hostname.strip() for hostname in configured.split(',') if hostname.strip() != '']


def _create_turnstile_verifier(config):
    secret_key = config.get('TURNSTILE_SECRET_KEY')
    if not secret_key:
        return None

    expected_hostnames = config.get('TURNSTILE_EXPECTED_HOSTNAMES') or []
    if isinstance(expected_hostnames, str):
        expected_hostnames = [
            hostname.strip()
            for hostname in expected_hostnames.split(',')
            if hostname.strip() != ''
        ]
    return TurnstileVerifier(
        secret_key,
        STORY_CAPTCHA_ACTION,
        expected_hostnames,
        config['TURNSTILE_TIMEOUT_SECONDS']
    )


def _client_ip():
    remote_addr = request.remote_addr or ''
    if current_app.config.get('CWG_TRUST_PROXY_HEADERS'):
        connecting_ip = request.headers.get('CF-Connecting-IP')
        if connecting_ip:
            return connecting_ip.strip()
        forwarded_for = request.headers.get('X-Forwarded-For')
        if forwarded_for:
            return forwarded_for.split(',', 1)[0].strip()
    return remote_addr


def _client_identifier():
    user_agent = request.headers.get('User-Agent', '')
    return _client_ip() + '|' + user_agent


if __name__ == '__main__':
    main(sys.argv[1:])
