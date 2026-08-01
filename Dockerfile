# syntax=docker/dockerfile:1

FROM python:3.10-slim AS assets

WORKDIR /assets

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        gzip \
        p7zip-full \
        unzip \
    && rm -rf /var/lib/apt/lists/*

COPY setup.sh ./

RUN mkdir backend frontend \
    && ./setup.sh

FROM node:22-slim AS frontend-build

WORKDIR /frontend

COPY frontend/package*.json ./

RUN npm ci

COPY frontend ./

RUN npm run build

FROM python:3.10-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    CWG_BACKEND_SERVER=gunicorn \
    CWG_FRONTEND_HOST=0.0.0.0 \
    CWG_FRONTEND_PORT=8000

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        libcairo2 \
    && rm -rf /var/lib/apt/lists/*

COPY Pipfile Pipfile.lock ./

RUN pip install --no-cache-dir pipenv \
    && pipenv install --system --deploy \
    && pip install --no-cache-dir gunicorn==23.0.0 \
    && pip uninstall -y pipenv

RUN addgroup --system cwg \
    && adduser --system --ingroup cwg --home /app --no-create-home cwg

COPY --chown=cwg:cwg backend ./backend
COPY --chown=cwg:cwg --from=frontend-build /frontend/dist ./frontend/dist
COPY --chown=cwg:cwg LICENSE.txt README.md run.sh ./
COPY --chown=cwg:cwg --from=assets /assets/makemeahanzi ./makemeahanzi
COPY --chown=cwg:cwg --from=assets /assets/cedict ./cedict
COPY --chown=cwg:cwg --from=assets /assets/SourceHanSansTC-Normal.ttf ./SourceHanSansTC-Normal.ttf

RUN mkdir -p backend/data \
    && ln -sf /app/SourceHanSansTC-Normal.ttf backend/SourceHanSansTC-Normal.ttf \
    && chown -h cwg:cwg backend/SourceHanSansTC-Normal.ttf \
    && chown -R cwg:cwg backend/data

USER cwg

EXPOSE 5002 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD curl -fsS http://127.0.0.1:5002/health >/dev/null || exit 1

CMD ["./run.sh"]
