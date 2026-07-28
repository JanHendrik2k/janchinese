.PHONY: init setup test run run-backend run-frontend frontend-install frontend-build docker-build docker-run

DOCKER_IMAGE ?= chinese-worksheet-generator:local

BACKEND_PYTHON := $(shell if command -v pipenv >/dev/null 2>&1; then echo "pipenv run python"; elif [ -x ./.venv/bin/python ]; then echo "../.venv/bin/python"; else echo "python3"; fi)
HOMEBREW_LIBRARY_PATHS := $(shell for dir in /opt/homebrew/lib /usr/local/lib; do [ -d "$$dir" ] && printf "%s:" "$$dir"; done)
CAIRO_ENV := DYLD_FALLBACK_LIBRARY_PATH="$(HOMEBREW_LIBRARY_PATHS)$(DYLD_FALLBACK_LIBRARY_PATH)"

init: setup
	pip install pipenv
	pip install codecov
	pipenv install
	pipenv install --dev
	cd frontend && npm install

setup:
	./setup.sh

test:
	(export PYTHONPATH=$$PYTHONPATH:src; cd backend; $(CAIRO_ENV) $(BACKEND_PYTHON) -m pytest test)
	(export PYTHONPATH=$$PYTHONPATH:src; cd backend; $(CAIRO_ENV) $(BACKEND_PYTHON) -m pytest test --cov ./src)

run:
	./run.sh

run-backend:
	cd backend && PYTHONPATH=src MAKEMEAHANZI=$(CURDIR)/makemeahanzi CEDICT=$(CURDIR)/cedict $(CAIRO_ENV) $(BACKEND_PYTHON) src/server.py

run-frontend:
	cd frontend && npm run dev -- --host 127.0.0.1 --port 8000

frontend-install:
	cd frontend && npm install

frontend-build:
	cd frontend && npm run build

docker-build:
	docker build -t $(DOCKER_IMAGE) .

docker-run:
	docker run --rm -p 8000:8000 -p 5002:5002 $(DOCKER_IMAGE)
