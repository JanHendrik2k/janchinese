import datetime
import hashlib
import hmac
import json
import os
import secrets
import shutil
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from threading import Lock


WORKSHEET_ID_LENGTH = 24
DEFAULT_WORKSHEET_TTL_SECONDS = 24 * 60 * 60


@dataclass
class WorksheetRecord:
    id: str
    session_id: str
    path: str


class AppStore:
    def __init__(self, data_dir, secret):
        self.data_dir = Path(data_dir).resolve()
        self.workspace_dir = self.data_dir / 'worksheets'
        self.db_path = self.data_dir / 'cwg.sqlite3'
        self.secret = secret.encode('utf-8')
        self.lock = Lock()

        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.workspace_dir.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def create_worksheet(self, session_id, source, character_count, word_count):
        worksheet_id = secrets.token_urlsafe(WORKSHEET_ID_LENGTH)
        path = self.workspace_dir / worksheet_id
        path.mkdir(mode=0o700)
        now = _now()

        with self._connect() as connection:
            connection.execute(
                '''
                INSERT INTO worksheets (
                    id, session_id, path, source, character_count, word_count,
                    created_at, updated_at, last_accessed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''',
                (
                    worksheet_id,
                    session_id,
                    str(path),
                    source,
                    int(character_count),
                    int(word_count),
                    now,
                    now,
                    now
                )
            )

        return WorksheetRecord(worksheet_id, session_id, str(path))

    def get_worksheet(self, worksheet_id, session_id):
        if not _valid_worksheet_id(worksheet_id):
            return None

        with self._connect() as connection:
            row = connection.execute(
                '''
                SELECT id, session_id, path
                FROM worksheets
                WHERE id = ? AND session_id = ?
                ''',
                (worksheet_id, session_id)
            ).fetchone()

        if row == None:
            return None

        path = Path(row['path']).resolve()
        if not _is_inside(path, self.workspace_dir):
            return None
        if not path.exists() or not path.is_dir():
            return None

        self.touch_worksheet(worksheet_id)
        return WorksheetRecord(row['id'], row['session_id'], str(path))

    def touch_worksheet(self, worksheet_id):
        with self._connect() as connection:
            connection.execute(
                'UPDATE worksheets SET last_accessed_at = ?, updated_at = ? WHERE id = ?',
                (_now(), _now(), worksheet_id)
            )

    def delete_worksheet(self, worksheet_id):
        if not _valid_worksheet_id(worksheet_id):
            return

        with self._connect() as connection:
            row = connection.execute(
                'SELECT path FROM worksheets WHERE id = ?',
                (worksheet_id,)
            ).fetchone()
            if row != None:
                path = Path(row['path']).resolve()
                if _is_inside(path, self.workspace_dir):
                    shutil.rmtree(path, ignore_errors=True)
            connection.execute('DELETE FROM worksheets WHERE id = ?', (worksheet_id,))

    def update_worksheet_counts(self, worksheet_id, character_count, word_count):
        with self._connect() as connection:
            connection.execute(
                '''
                UPDATE worksheets
                SET character_count = ?, word_count = ?, updated_at = ?
                WHERE id = ?
                ''',
                (int(character_count), int(word_count), _now(), worksheet_id)
            )

    def track_event(self, event_type, session_id, request, status_code=200, metadata=None):
        metadata = metadata or {}
        safe_metadata = _safe_metadata(metadata)
        ip_hash = self.fingerprint(_client_ip(request))
        user_agent_hash = self.fingerprint(request.headers.get('User-Agent', ''))
        route = request.path if request != None else ''

        with self._connect() as connection:
            connection.execute(
                '''
                INSERT INTO events (
                    created_at, session_id, event_type, route, status_code,
                    metadata_json, ip_hash, user_agent_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ''',
                (
                    _now(),
                    session_id,
                    event_type,
                    route,
                    int(status_code),
                    json.dumps(safe_metadata, sort_keys=True),
                    ip_hash,
                    user_agent_hash
                )
            )

    def count_events(self, event_type):
        with self._connect() as connection:
            row = connection.execute(
                'SELECT COUNT(*) AS count FROM events WHERE event_type = ?',
                (event_type,)
            ).fetchone()
        return int(row['count'])

    def event_summary(self):
        with self._connect() as connection:
            rows = connection.execute(
                '''
                SELECT event_type, COUNT(*) AS count
                FROM events
                GROUP BY event_type
                ORDER BY event_type
                '''
            ).fetchall()
        return {row['event_type']: int(row['count']) for row in rows}

    def cleanup_old_worksheets(self, max_age_seconds=DEFAULT_WORKSHEET_TTL_SECONDS):
        cutoff = datetime.datetime.utcnow() - datetime.timedelta(seconds=max_age_seconds)
        cutoff_text = cutoff.replace(microsecond=0).isoformat() + 'Z'

        with self._connect() as connection:
            rows = connection.execute(
                'SELECT id, path FROM worksheets WHERE last_accessed_at < ?',
                (cutoff_text,)
            ).fetchall()

            for row in rows:
                path = Path(row['path']).resolve()
                if _is_inside(path, self.workspace_dir):
                    shutil.rmtree(path, ignore_errors=True)
                connection.execute('DELETE FROM worksheets WHERE id = ?', (row['id'],))

    def fingerprint(self, value):
        if value == None:
            value = ''
        return hmac.new(
            self.secret,
            str(value).encode('utf-8'),
            hashlib.sha256
        ).hexdigest()

    def _initialize(self):
        with self._connect() as connection:
            connection.executescript(
                '''
                CREATE TABLE IF NOT EXISTS worksheets (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    path TEXT NOT NULL,
                    source TEXT NOT NULL,
                    character_count INTEGER NOT NULL,
                    word_count INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    last_accessed_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_worksheets_session_id
                    ON worksheets(session_id);

                CREATE INDEX IF NOT EXISTS idx_worksheets_last_accessed_at
                    ON worksheets(last_accessed_at);

                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    route TEXT NOT NULL,
                    status_code INTEGER NOT NULL,
                    metadata_json TEXT NOT NULL,
                    ip_hash TEXT NOT NULL,
                    user_agent_hash TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_events_type_created_at
                    ON events(event_type, created_at);

                CREATE INDEX IF NOT EXISTS idx_events_session_created_at
                    ON events(session_id, created_at);
                '''
            )

    def _connect(self):
        connection = sqlite3.connect(str(self.db_path), timeout=10)
        connection.row_factory = sqlite3.Row
        return connection


def load_or_create_secret(data_dir):
    path = Path(data_dir).resolve() / 'session_secret'
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        value = path.read_text(encoding='utf-8').strip()
        if value != '':
            return value

    value = secrets.token_hex(32)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    fd = os.open(str(path), flags, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as secret_file:
        secret_file.write(value + '\n')
    return value


def _valid_worksheet_id(value):
    if value == None or len(value) < 24 or len(value) > 96:
        return False
    for character in value:
        if not (character.isalnum() or character in '-_'):
            return False
    return True


def _is_inside(path, parent):
    try:
        path.relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _now():
    return datetime.datetime.utcnow().replace(microsecond=0).isoformat() + 'Z'


def _safe_metadata(metadata):
    safe = {}
    for key, value in metadata.items():
        if not isinstance(key, str):
            continue
        if not _safe_key(key):
            continue
        if isinstance(value, bool):
            safe[key] = value
        elif isinstance(value, int):
            safe[key] = value
        elif isinstance(value, str):
            safe[key] = value[:120]
    return safe


def _safe_key(value):
    if len(value) == 0 or len(value) > 64:
        return False
    for character in value:
        if not (character.isalnum() or character in '_-'):
            return False
    return True


def _client_ip(request):
    if request == None:
        return ''
    if os.environ.get('CWG_TRUST_PROXY_HEADERS') == '1':
        forwarded_for = request.headers.get('X-Forwarded-For')
        if forwarded_for:
            return forwarded_for.split(',', 1)[0].strip()
    return request.remote_addr or ''
