# Running JanChinese

Start in the repository root. Worksheet generation, Pleco imports and Anki exports work locally without API keys. Only [generating new stories](#reading-stories) needs Cloudflare.

## Native setup

Use Python 3.10, Pipenv, Node.js 20 (20.19+) or 22.12+, npm, Make, Cairo, `7z`, `curl`, `gunzip` and `unzip`. On macOS, `brew install cairo p7zip` supplies Cairo and `7z`.

```sh
pipenv install --dev --deploy
npm ci --prefix frontend
./setup.sh
make run
```

[`setup.sh`](../setup.sh) downloads [Make Me a Hanzi](https://github.com/skishore/makemeahanzi), [CC-CEDICT](https://www.mdbg.net/chinese/dictionary?page=cedict) and [Source Han Sans TC](https://github.com/be5invis/source-han-sans-ttf/releases). Run it once per clone. Running it again replaces the downloaded datasets and font.

Open [the editor](http://127.0.0.1:8000). Vite serves the React frontend on port `8000` and Flask serves the API on `5002`. Press Ctrl+C to stop both.

To run the servers separately, use `make run-backend` and `make run-frontend` in two terminals. The frontend uses the current hostname for the API unless you [override it with the `api` query parameter](http://127.0.0.1:8000/?api=http://127.0.0.1:5002).

## Docker

Run `docker compose up --build` with the [local Compose file](../docker-compose.yml). The first build needs internet access for packages, dictionaries and the font. To use Docker directly and bind both ports to localhost, run the following from a clean clone.

```sh
docker build -t chinese-worksheet-generator:local .
docker run --rm -p 127.0.0.1:8000:8000 -p 127.0.0.1:5002:5002 chinese-worksheet-generator:local
```

Open [the editor](http://127.0.0.1:8000). When using plain Docker with story generation enabled, add `--env-file .env` before the image name.

## Tests and frontend build

After native setup, run the same checks as [CI](../.github/workflows/ci.yml).

```sh
make test
make frontend-build
```

The first command runs pytest with and without coverage. The second type-checks the frontend and builds `frontend/dist`.

## Command line worksheets

After native setup, run the CLI in an empty directory. **The renderer deletes SVG and PNG files in its working directory during cleanup.** The commands below create a temporary directory, link the font and write `sheet.pdf` there.

```sh
export MAKEMEAHANZI="$PWD/makemeahanzi" CEDICT="$PWD/cedict"
cli="$PWD/backend/src/cli.py"
python_bin="$(pipenv --py)"
workdir="$(mktemp -d)"
ln -s "$PWD/SourceHanSansTC-Normal.ttf" "$workdir/"
cd "$workdir" && "$python_bin" "$cli" --characters='(你好)' --title='Vocabulary' --guide=star --stroke-order-color=red
pwd
```

If the CLI cannot find Homebrew's Cairo library on macOS, run `export DYLD_FALLBACK_LIBRARY_PATH="$(brew --prefix)/lib:$DYLD_FALLBACK_LIBRARY_PATH"` and retry.

To edit entries before rendering, stay in the temporary directory. Generate the editable files first.

```sh
"$python_bin" "$cli" --characters='(你好)我(喜歡)學(中文)' --info
```

Edit `character_infos.json` and `word_infos.json`, keeping one JSON object per line. Render the updated `sheet.pdf` and return to the repository root.

```sh
"$python_bin" "$cli" --title='Vocabulary' --guide=cross_star --stroke-order-color=blue --sheet
cd -
```

Choose `none`, `star`, `cross`, `cross_star` or `character` for the guide. Supply a stroke color of `black`, `red`, `blue` or `green` when rendering. Titles can be up to 20 characters long.

## Vocabulary and exports

Manual input accepts up to 100 Hanzi. Wrap a word of 2–10 characters in parentheses to include its meaning alongside the individual characters. For example, `(中文)` adds the word 中文 while keeping separate practice rows for 中 and 文.

**Upload Pleco list** reads a UTF-8 text export with tab-separated headword, numbered pinyin and optional definition columns. The worksheet importer accepts up to 2 MiB and 6,000 Hanzi. Check import warnings and edit pinyin and definitions before exporting.

**Create Anki flashcards** downloads recognition and recall cards in an `.apkg` deck. For typed vocabulary the deck uses the reviewed entries. For an import it uses the original Pleco file, including extracted examples. The cards use the device's `zh_CN` voice after the answer is revealed. Enable a Chinese (China) system voice for playback.

## Render the sample stories

With the app running, send the [two prepared stories](samples/night-market-reading.json) to the PDF endpoint. This uses the local renderer and makes no Cloudflare requests.

```sh
curl -fsS http://127.0.0.1:5002/generate_story_pdf \
  -H 'Content-Type: application/json' \
  --data-binary @docs/samples/night-market-reading.json \
  -o night-market-reading.pdf
```

Open `night-market-reading.pdf` to see the result. Set `bold` to `true` on a segment to highlight it, or remove a story's `translation` field to practice without English. The [published sample](samples/night-market-reading.pdf) links back to GitHub in the footer. Local exports retain the original site address.

## Reading stories

Use [`.env.example`](../.env.example) as a template for a local, untracked `.env` file. Pipenv and Docker Compose load it on startup. Alternatively, export the variables in your shell before starting the app.

| Variable | Value |
| --- | --- |
| `CLOUDFLARE_ACCOUNT_ID` | Cloudflare account ID |
| `CLOUDFLARE_API_TOKEN` | Server-side API token with Workers AI access |
| `TURNSTILE_SITE_KEY` | Public key for a [Turnstile widget](https://developers.cloudflare.com/turnstile/) on the frontend hostname |
| `TURNSTILE_SECRET_KEY` | Matching server-side secret |

Use [Turnstile test keys](https://developers.cloudflare.com/turnstile/troubleshooting/testing/) only for local development. Each batch requires a fresh verification token. The server returns HTTP 503 if verification is unavailable or unconfigured. For deployment, set `TURNSTILE_EXPECTED_HOSTNAMES` to a comma-separated list of allowed hostnames. The verification timeout defaults to 10 seconds (`TURNSTILE_TIMEOUT_SECONDS`).

Opening the story panel samples up to 100 Hanzi across the full worksheet or import. Select up to five stories per batch. The app keeps words together when distributing them across stories.

| Length | Target sentences | Vocabulary budget per story |
| --- | --- | --- |
| Short | 2–4 | 8 Hanzi, about 5 terms |
| Medium | 4–7 | 14 Hanzi, about 8 terms |
| Long | 8–12 | 20 Hanzi, about 11 terms |

The backend sends selected terms and meanings to Workers AI. The default model (`CLOUDFLARE_STORY_MODEL=@cf/qwen/qwen3-30b-a3b-fp8`) drafts an English title, Chinese text and optional translation. The backend uses OpenCC, pypinyin and CC-CEDICT locally to normalize the script, add study aids and highlight vocabulary.

Each story uses one concurrent model request and at most one correction if local checks fail. A five-story batch can therefore use up to ten requests. The app flags omissions, repeated sentences it removed and length deviations. Provider, timeout and quota errors end that story's attempt. The AI timeout (`CLOUDFLARE_AI_TIMEOUT_SECONDS`) defaults to 105 seconds. Keep it below `CWG_GUNICORN_TIMEOUT` (120 seconds by default).

The browser polls a background job and shows each story as it finishes. SQLite stores successful results even if another story fails. `CWG_STORY_JOB_WORKERS` defaults to two concurrent jobs per server process. `CWG_STORY_JOB_TTL_SECONDS` defaults to 3,600 seconds.

## Self-hosting

The former hosted site is offline. The [production Compose file](../docker-compose.production.yml) and [Caddyfile](../deploy/Caddyfile) document its deployment. Only Caddy exposes ports 80 and 443. It redirects `www` to the apex domain, terminates TLS and routes `/api/*` to Gunicorn and other requests to the frontend. The app has outbound access for Turnstile and Workers AI.

To adapt the deployment, replace the old domain in both files, including `CWG_CORS_ORIGINS`. In a fresh server checkout, prepare the environment file once.

```sh
cp .env.production.example .env.production
chmod 600 .env.production
```

Set your own `TURNSTILE_EXPECTED_HOSTNAMES` and replace credential placeholders in `.env.production`. Leave the four credential values empty if stories are disabled. Start the stack and check it using your hostname.

```sh
docker compose -f docker-compose.production.yml up -d --build
docker compose -f docker-compose.production.yml ps
docker compose -f docker-compose.production.yml logs --tail=100
curl -fsS https://your-domain.example/api/health
```

For updates, keep `.env.production`, pull changes with `git pull --ff-only` and repeat the build and checks. The `janchinese_app-data` volume stores worksheet files, the session secret and SQLite data, including the generated worksheet count. Avoid `down --volumes` during updates because it deletes persistent data.

For a deployment without Docker, install Gunicorn on the runtime path and run `CWG_BACKEND_SERVER=gunicorn ./run.sh` behind a TLS reverse proxy. Set `CWG_SECURE_COOKIES=1` and `CWG_CORS_ORIGINS` to the exact frontend origin. Enable `CWG_TRUST_PROXY_HEADERS=1` only behind a trusted proxy that sets client IP headers for rate limiting and Turnstile.

The server associates workspaces with a signed, HTTP-only anonymous session cookie. Persist `CWG_DATA_DIR` (default `backend/data`) across restarts. You can supply a stable random `CWG_SESSION_SECRET` to override the generated secret. Worksheet cleanup defaults to 24 hours of inactivity (`CWG_WORKSHEET_TTL_SECONDS=86400`).

Usage events record counts, status codes, hashed client identifiers and limited metadata. Worksheet text and Pleco contents stay out of analytics metadata.
