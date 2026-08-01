#!/usr/bin/env sh
set -eu

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"
BACKEND_HOST="${CWG_BACKEND_HOST:-0.0.0.0}"
BACKEND_PORT="${CWG_BACKEND_PORT:-5002}"
BACKEND_URL="http://127.0.0.1:$BACKEND_PORT"
FRONTEND_HOST="${CWG_FRONTEND_HOST:-127.0.0.1}"
FRONTEND_PORT="${CWG_FRONTEND_PORT:-8000}"
BACKEND_SERVER="${CWG_BACKEND_SERVER:-dev}"
BACKEND_RUNNER=""
BACKEND_PID=""
HOMEBREW_LIBRARY_PATHS=""

for lib_dir in /opt/homebrew/lib /usr/local/lib; do
    if [ -d "$lib_dir" ]; then
        if [ -n "$HOMEBREW_LIBRARY_PATHS" ]; then
            HOMEBREW_LIBRARY_PATHS="$HOMEBREW_LIBRARY_PATHS:$lib_dir"
        else
            HOMEBREW_LIBRARY_PATHS="$lib_dir"
        fi
    fi
done

if [ -n "$HOMEBREW_LIBRARY_PATHS" ]; then
    export DYLD_FALLBACK_LIBRARY_PATH="$HOMEBREW_LIBRARY_PATHS${DYLD_FALLBACK_LIBRARY_PATH:+:$DYLD_FALLBACK_LIBRARY_PATH}"
fi

cleanup() {
    if [ -n "$BACKEND_PID" ] && kill -0 "$BACKEND_PID" 2>/dev/null; then
        kill "$BACKEND_PID" 2>/dev/null || true
        wait "$BACKEND_PID" 2>/dev/null || true
    fi
}

wait_for_backend() {
    if ! command -v curl >/dev/null 2>&1; then
        return 0
    fi

    attempts=0
    while [ "$attempts" -lt 30 ]; do
        if curl -fsS "$BACKEND_URL/health" >/dev/null 2>&1; then
            return 0
        fi
        if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
            return 1
        fi
        attempts=$((attempts + 1))
        sleep 1
    done

    return 1
}

port_is_free() {
    python3 - "$1" "$2" <<'PY'
import socket
import sys

host = sys.argv[1]
port = int(sys.argv[2])

sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
try:
    sock.bind((host, port))
except OSError:
    sys.exit(1)
finally:
    sock.close()
PY
}

require_free_port() {
    host="$1"
    port="$2"
    name="$3"

    if port_is_free "$host" "$port"; then
        return 0
    fi

    echo "$name port $port is already in use."
    echo "Stop the existing process before running this script again."
    if command -v lsof >/dev/null 2>&1; then
        lsof -nP -iTCP:"$port" -sTCP:LISTEN || true
    fi
    exit 1
}

if command -v pipenv >/dev/null 2>&1; then
    BACKEND_RUNNER="pipenv"
elif [ -x "$ROOT_DIR/.venv/bin/python" ]; then
    BACKEND_RUNNER="$ROOT_DIR/.venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
    BACKEND_RUNNER="python3"
else
    echo "Neither pipenv, .venv/bin/python, nor python3 is available."
    exit 1
fi

if [ ! -f "$ROOT_DIR/makemeahanzi/dictionary.txt" ] || [ ! -f "$ROOT_DIR/makemeahanzi/graphics.txt" ]; then
    echo "Make Me a Hanzi dataset is missing. Run 'sh setup.sh' first."
    exit 1
fi

if [ ! -f "$ROOT_DIR/cedict/data" ]; then
    echo "CEDICT dataset is missing. Run 'sh setup.sh' first."
    exit 1
fi

require_free_port "$BACKEND_HOST" "$BACKEND_PORT" "Backend"
require_free_port "$FRONTEND_HOST" "$FRONTEND_PORT" "Frontend"

trap cleanup EXIT INT TERM

echo "Starting backend at $BACKEND_URL"
(
    cd "$BACKEND_DIR"
    export PYTHONPATH=src
    export MAKEMEAHANZI="$ROOT_DIR/makemeahanzi"
    export CEDICT="$ROOT_DIR/cedict"
    export CWG_BACKEND_HOST="$BACKEND_HOST"
    export CWG_BACKEND_PORT="$BACKEND_PORT"
    if [ "$BACKEND_SERVER" = "gunicorn" ]; then
        if ! command -v gunicorn >/dev/null 2>&1; then
            echo "CWG_BACKEND_SERVER=gunicorn was requested but gunicorn is not installed."
            exit 1
        fi
        exec gunicorn \
            --bind "$BACKEND_HOST:$BACKEND_PORT" \
            --workers "${CWG_GUNICORN_WORKERS:-2}" \
            --threads "${CWG_GUNICORN_THREADS:-4}" \
            --timeout "${CWG_GUNICORN_TIMEOUT:-120}" \
            --access-logfile - \
            --error-logfile - \
            wsgi:app
    elif [ "$BACKEND_RUNNER" = "pipenv" ]; then
        pipenv run python src/server.py
    else
        "$BACKEND_RUNNER" src/server.py
    fi
) &
BACKEND_PID=$!

if ! wait_for_backend; then
    echo "Backend failed to start."
    exit 1
fi

echo "Starting frontend at http://$FRONTEND_HOST:$FRONTEND_PORT"
echo "Press Ctrl+C to stop both servers."

cd "$FRONTEND_DIR"
if command -v npm >/dev/null 2>&1 && [ -d node_modules ]; then
    npm run dev -- --host "$FRONTEND_HOST" --port "$FRONTEND_PORT"
elif [ -f dist/index.html ]; then
    python3 -m http.server "$FRONTEND_PORT" --bind "$FRONTEND_HOST" --directory dist
else
    echo "Frontend dependencies are missing."
    echo "Run 'cd frontend && npm install' for local development, or 'cd frontend && npm run build' to serve a static build."
    exit 1
fi
