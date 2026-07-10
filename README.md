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
* Customizable pinyin and translation
* Customizable title and grid style

## Dependencies
* [Make Me a Hanzi dataset](https://github.com/skishore/makemeahanzi)
* [CEDICT dataset](https://www.mdbg.net/chinese/dictionary?page=cedict)
* cairosvg
* reportlab
* flask
* [SourceHanSansTC-Normal.ttf](https://github.com/be5invis/source-han-sans-ttf/releases)
* [TagManager](https://maxfavilli.com/jquery-tag-manager)

## Words
* Use parentheses to group multiple characters together. This will add definition of such words into the sheet.

### Setup
Prerequisites:
* Python 3.10
* `pipenv`
* `7z` (for example `brew install p7zip` on macOS)
* Cairo (for example `brew install cairo` on macOS)

```
python3 -m pip install --user pipenv
pipenv install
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

Use **Upload Pleco List** in the web UI to import a Pleco tab-separated text export.
The importer reads the headword, numeric pinyin, and definition columns, then lets you edit the generated pinyin and definitions before creating the PDF.

## Running with Docker
The Docker build downloads the Make Me a Hanzi dataset, CEDICT, TagManager, and the Source Han Sans font, so the build needs internet access.

Build and run with Docker:

```
docker build -t chinese-worksheet-generator:local .
docker run --rm -p 8000:8000 -p 5002:5002 chinese-worksheet-generator:local
```

Or use Docker Compose:

```
docker compose up --build
```

Then open:

```
http://127.0.0.1:8000
```

Publish both ports because the browser frontend calls the backend API directly on port `5002`.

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
