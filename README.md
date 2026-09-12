# JanChinese
Allows one to generate Chinese practice worksheets.

[![Build Status](https://travis-ci.org/lucivpav/cwg.svg?branch=master)](https://travis-ci.org/lucivpav/cwg)

![](http://i.imgur.com/HH9eKtC.png)

## Features
* Simplified and traditional Chinese
* Stroke order
* Radicals
* Words
* Pleco list imports
* Anki APKG flashcard export with tone-mark pinyin and free Mandarin text-to-speech
* Cloudflare Workers AI-powered reading stories from reviewed vocabulary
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

Reading story generation uses Cloudflare Workers AI from the backend with
[`@cf/qwen/qwen3-30b-a3b-fp8`](https://developers.cloudflare.com/workers-ai/models/qwen3-30b-a3b-fp8/).
Set your Cloudflare account ID and an API token with Workers AI access before starting the app:

```
export CLOUDFLARE_ACCOUNT_ID=your_account_id_here
export CLOUDFLARE_API_TOKEN=your_api_token_here
```

Reading story generation is protected by [Cloudflare Turnstile](https://developers.cloudflare.com/turnstile/).
Create a managed Turnstile widget for the frontend hostname and configure both keys:

```
export TURNSTILE_SITE_KEY=your_site_key_here
export TURNSTILE_SECRET_KEY=your_secret_key_here
```

The site key is returned to the browser by the backend; the secret key remains server-side.
Every story request must carry a fresh Turnstile token, which the backend validates before making
any Workers AI calls. Story generation fails closed with `503` when Turnstile is not configured or
cannot be reached. To additionally bind successful validations to production hostnames, provide a
comma-separated allowlist:

```
export TURNSTILE_EXPECTED_HOSTNAMES=worksheets.example.com,www.worksheets.example.com
```

For local development only, use Cloudflare's documented
[Turnstile test site key and test secret key](https://developers.cloudflare.com/turnstile/troubleshooting/testing/).
Do not deploy the always-pass test keys to production.

You can optionally override the story model:

```
export CLOUDFLARE_STORY_MODEL=@cf/qwen/qwen3-30b-a3b-fp8
```

Story requests use Qwen's non-thinking mode and allow up to 105 seconds for an individual response.
If you change `CLOUDFLARE_AI_TIMEOUT_SECONDS`, keep it below `CWG_GUNICORN_TIMEOUT`
(120 seconds by default).
Story generation automatically samples at most 100 worksheet Hanzi from the complete worksheet or
Pleco upload when the story panel is opened; this is a character limit, not a limit of 100 Pleco
headwords. Up to five stories can cover the full 100-Hanzi ceiling. The default story mix targets:

- Short: 8 characters / about 5 terms
- Medium: 14 characters / about 8 terms
- Long: 20 characters / about 11 terms

Whole vocabulary terms are never split between stories.
Qwen only drafts the English title, Chinese text, and optional translation. Script normalization,
pinyin, glossary lookup, and story highlighting are produced locally with OpenCC, pypinyin, and
CC-CEDICT; there is no second AI reviewer. A story that fails the local format and quality checks
gets at most one corrective Qwen retry based on its previous draft. If the corrected draft is
otherwise usable but still omits a small minority of required terms, it is returned with those terms
explicitly marked as omitted instead of failing the entire batch. A moderate sentence-count miss is
accepted immediately with a visible note instead of spending another inference on sentence count
alone. Exact repeated sentences are removed locally and marked with a quality note. Provider,
timeout, and quota errors are not retried.

Story generation runs as a background job. The initial API request returns a job ID, and the frontend
polls for progress so completed stories appear without waiting for the slowest story. Each story is
stored independently in SQLite and a failed story no longer discards successful stories from the
same action. When several stories are requested, the backend generates each story in a separate
concurrent Workers AI call and preserves the randomized vocabulary mix and requested story indexes.
A five-story action therefore normally uses five Workers AI inferences; a story with missing required
vocabulary can add one targeted retry. Configure background capacity with
`CWG_STORY_JOB_WORKERS` (default `2`) and result retention with
`CWG_STORY_JOB_TTL_SECONDS` (default one hour). Account for the possible retries when setting provider
budgets and application rate limits.

Keep the API token server-side and out of source control. The account ID is available in the Cloudflare dashboard under **Workers & Pages**.

Use **Upload Pleco List** in the web UI to import a Pleco tab-separated text export.
The importer reads the headword, numeric pinyin, and definition columns, then lets you edit the generated pinyin and definitions before creating the PDF.
Use **Create Anki flashcards** to download an `.apkg` deck with recognition and recall cards. With a Pleco upload, the deck uses the Pleco headword, tone-mark pinyin, definition, and extracted examples. Without a Pleco upload, the deck uses the reviewed character and grouped-word details shown in the editor. Grouped words get their contextual pronunciation from CC-CEDICT (for example, `长大` is `zhǎng dà`), and word pinyin can be edited before export.

Both card types use Anki's built-in `zh_CN` text-to-speech to pronounce the Hanzi after the answer is revealed. Traditional Hanzi remains visible on the card, while CC-CEDICT supplies an equivalent Simplified form to the hidden TTS field so Mainland voices pronounce it reliably. This does not require an API key or bundled audio files; playback uses a Mandarin voice available to Anki on the device. Install or enable a Chinese (China) system voice if Anki cannot play it. Current Anki desktop and mobile releases support these TTS template tags, while older Anki releases may only show the written pinyin.

## Production notes
The web app is designed to stay easy to use without accounts. The backend automatically issues an anonymous, signed, HTTP-only session cookie and stores worksheet files under server-side opaque IDs. Users never receive filesystem paths.

Runtime data defaults to `backend/data` and includes generated worksheet workspaces, a SQLite usage database, and a generated session secret. Set these environment variables for deployment:

```
export CWG_DATA_DIR=/var/lib/cwg
export CWG_SESSION_SECRET=long-random-secret
export CWG_SECURE_COOKIES=1
export CWG_CORS_ORIGINS=https://your-domain.example
export CWG_WORKSHEET_TTL_SECONDS=86400
export CWG_TRUST_PROXY_HEADERS=1
```

Enable `CWG_TRUST_PROXY_HEADERS` only when the backend is behind a trusted reverse proxy. It lets
Turnstile receive the original client IP from `CF-Connecting-IP` or `X-Forwarded-For` and also makes
the existing client rate limit use that address. You can change the Turnstile verification request
timeout with `TURNSTILE_TIMEOUT_SECONDS` (10 seconds by default).

Tracking is first-party and anonymous. It records event counts, status codes, hashed client fingerprints, and small metadata such as character/word counts. Worksheet text and Pleco upload contents are not stored in analytics metadata.

The Docker image runs the backend through Gunicorn. For direct production deployments, set `CWG_BACKEND_SERVER=gunicorn` and run `./run.sh` behind TLS/reverse proxy infrastructure.

### Docker Compose deployment for janchinese.com

The production Compose file publishes only Caddy on ports 80 and 443. The
application joins a private proxy network plus an egress-capable network for
Turnstile and Workers AI, but its own ports are not published to the host. Caddy
terminates TLS, redirects `www` to the apex domain, serves the frontend, and
forwards `/api/*` to the backend. Runtime data and Caddy certificates are kept in
named Docker volumes.

Clone the repository on the server so deployments can be updated with Git. The
server needs read access to the GitHub repository (for a private repository, use
a read-only deploy key):

```
git clone git@github.com:JanHendrik2k/ptpractice.git /home/dahlhues/apps/janchinese
cd /home/dahlhues/apps/janchinese
```

Create the protected production environment file before starting the stack:

```
cp .env.production.example .env.production
chmod 600 .env.production
# Replace every credential placeholder in .env.production.
docker compose -f docker-compose.production.yml up -d --build
```

For later deployments, keep `.env.production` in place and update with:

```
git pull --ff-only
docker compose -f docker-compose.production.yml up -d --build
```

Check the deployment with:

```
docker compose -f docker-compose.production.yml ps
docker compose -f docker-compose.production.yml logs --tail=100
curl -fsS https://janchinese.com/api/health
```

The generated worksheet count is an event count in the SQLite database stored in
the persistent `janchinese_app-data` volume. The explicit volume name lets the
same data survive container restarts, rebuilds, and moving the Compose file to a
fresh clone on the same server. The generated session secret and worksheet
workspaces are stored there too. Do not run `docker compose down --volumes` during
routine deployments because it deletes that persistent data.

## Running with Docker
The Docker build downloads the Make Me a Hanzi dataset, CEDICT, TagManager, and the Source Han Sans font, so the build needs internet access.

Build and run with Docker:

```
docker build -t chinese-worksheet-generator:local .
docker run --rm -p 8000:8000 -p 5002:5002 chinese-worksheet-generator:local
```

Or use Docker Compose:

```
export CLOUDFLARE_ACCOUNT_ID=your_account_id_here
export CLOUDFLARE_API_TOKEN=your_api_token_here
export TURNSTILE_SITE_KEY=your_site_key_here
export TURNSTILE_SECRET_KEY=your_secret_key_here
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
