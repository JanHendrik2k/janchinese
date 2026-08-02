#!/usr/bin/python3
import os
import time
from pathlib import Path

from app_store import AppStore, DEFAULT_STORY_JOB_TTL_SECONDS, load_or_create_secret


DEFAULT_INTERVAL_SECONDS = 30 * 60
DEFAULT_TTL_SECONDS = 24 * 60 * 60


def main():
    backend_dir = Path(__file__).resolve().parents[1]
    data_dir = os.environ.get('CWG_DATA_DIR', str(backend_dir / 'data'))
    ttl_seconds = int(os.environ.get('CWG_WORKSHEET_TTL_SECONDS', DEFAULT_TTL_SECONDS))
    story_job_ttl_seconds = int(os.environ.get(
        'CWG_STORY_JOB_TTL_SECONDS',
        DEFAULT_STORY_JOB_TTL_SECONDS
    ))
    interval_seconds = int(os.environ.get('CWG_CLEANER_INTERVAL_SECONDS', DEFAULT_INTERVAL_SECONDS))
    loop = os.environ.get('CWG_CLEANER_LOOP') == '1'

    secret = os.environ.get('CWG_SESSION_SECRET') or load_or_create_secret(data_dir)
    store = AppStore(data_dir, secret)

    while True:
        store.cleanup_old_worksheets(ttl_seconds)
        store.cleanup_old_story_jobs(story_job_ttl_seconds)
        if not loop:
            break
        time.sleep(interval_seconds)


if __name__ == '__main__':
    main()
