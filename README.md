# Chinese Worksheet Generator
Allows one to generate Chinese practice worksheets.

[![Build Status](https://travis-ci.org/lucivpav/cwg.svg?branch=master)](https://travis-ci.org/lucivpav/cwg)

![](http://i.imgur.com/HH9eKtC.png)

## Features
* Simplified and traditional Chinese
* Stroke order
* Radicals
* Words
* Pleco list imports
* Anki APKG flashcard export from Pleco uploads or reviewed vocabulary details
* Gemini-powered reading stories from reviewed vocabulary
* Customizable pinyin and translation
* Customizable title and grid style
* No sign-in required; anonymous session cookies keep in-progress worksheets private

## Dependencies
* [Make Me a Hanzi dataset](https://github.com/skishore/makemeahanzi)
* [CEDICT dataset](https://www.mdbg.net/chinese/dictionary?page=cedict)
* cairosvg
* reportlab
* flask
* [SourceHanSansTC-Normal.ttf](https://github.com/be5invis/source-han-sans-ttf/releases)
* Node.js and npm

## Words
* Use parentheses to group multiple characters together. This will add definition of such words into the sheet.

### Setup
Prerequisites:
* Python 3.10
* Node.js 20.19+ or 22.12+
* `pipenv`
* `7z` (for example `brew install p7zip` on macOS)
* Cairo (for example `brew install cairo` on macOS)

```
python3 -m pip install --user pipenv
pipenv install
cd frontend && npm install && cd ..
sh setup.sh
```
See also: [Windows 10 64-bit notes](https://github.com/lucivpav/cwg/wiki/Windows-10-64-bit-installation-notes)

## Running the web UI
Run both the backend API and the static frontend with one command:

```
make run
```

Then open:

```
http://127.0.0.1:8000
```

You can still run each side separately:

```
make run-backend
make run-frontend
```

The frontend auto-detects the current hostname and talks to the backend on port `5002`.
To point it at a different backend, open the page with an `api` query parameter:

```
http://127.0.0.1:8000/?api=http://127.0.0.1:5002
```

The web UI is a React + TypeScript + Vite app. For frontend-only development:

```
make run-frontend
```

To create a production frontend build:

```
make frontend-build
```

Reading story generation uses the Gemini API from the backend. Set an API key before starting the app:

```
export GEMINI_API_KEY=your_api_key_here
```

You can optionally override the story model:

```
export GEMINI_STORY_MODEL=gemini-3.1-flash-lite
```

Use **Upload Pleco List** in the web UI to import a Pleco tab-separated text export.
The importer reads the headword, numeric pinyin, and definition columns, then lets you edit the generated pinyin and definitions before creating the PDF.
Use **Create Anki flashcards** to download an `.apkg` deck with recognition and recall cards. With a Pleco upload, the deck uses the Pleco headword, tone-mark pinyin, definition, and extracted examples. Without a Pleco upload, the deck uses the reviewed character and grouped-word details shown in the editor.

## Production notes
The web app is designed to stay easy to use without accounts. The backend automatically issues an anonymous, signed, HTTP-only session cookie and stores worksheet files under server-side opaque IDs. Users never receive filesystem paths.

Runtime data defaults to `backend/data` and includes generated worksheet workspaces, a SQLite usage database, and a generated session secret. Set these environment variables for deployment:

```
export CWG_DATA_DIR=/var/lib/cwg
export CWG_SESSION_SECRET=long-random-secret
export CWG_SECURE_COOKIES=1
export CWG_CORS_ORIGINS=https://your-domain.example
export CWG_WORKSHEET_TTL_SECONDS=86400
```

Tracking is first-party and anonymous. It records event counts, status codes, hashed client fingerprints, and small metadata such as character/word counts. Worksheet text and Pleco upload contents are not stored in analytics metadata.

The Docker image runs the backend through Gunicorn. For direct production deployments, set `CWG_BACKEND_SERVER=gunicorn` and run `./run.sh` behind TLS/reverse proxy infrastructure.

## Running with Docker
The Docker build downloads the Make Me a Hanzi dataset, CEDICT, TagManager, and the Source Han Sans font, so the build needs internet access.

Build and run with Docker:

```
docker build -t chinese-worksheet-generator:local .
docker run --rm -p 8000:8000 -p 5002:5002 chinese-worksheet-generator:local
```

Or use Docker Compose:

```
export GEMINI_API_KEY=your_api_key_here
docker compose up --build
```

Then open:

```
http://127.0.0.1:8000
```

Publish both ports because the browser frontend calls the backend API directly on port `5002`. For a public deployment, prefer a reverse proxy that serves the frontend and API from the same site and configure `CWG_CORS_ORIGINS` to that exact origin.

## Command line worksheet generation
### Generate worksheet
```
cli.py --characters='你好' --title='Vocabulary' --guide='star' --stroke-order-color='red'
```
### Customize pinyin, translation and words
```
cli.py --characters='(你好)' --info # Generate character_infos.json

# You may edit the 'character_infos.json' and 'word_infos.json' to customize pinyin, translation and words

cli.py --title='Vocabulary' --guide='star' --sheet # Generate worksheet
```

## Running tests
```
cd backend
pipenv run pytest test
```

## License
This project is released under the GPLv3 license, for more details, take a look at the LICENSE.txt file in the source code.
