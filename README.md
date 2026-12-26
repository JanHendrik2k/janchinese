# ![JanChinese — Chinese handwriting practice and stories from your word list](docs/media/janchinese.png)

<p align="center">
  <a href="docs/samples/night-market-handwriting.pdf"><strong>Handwriting PDF</strong></a> &nbsp;·&nbsp;
  <a href="docs/samples/night-market-reading.pdf"><strong>Reading PDF</strong></a> &nbsp;·&nbsp;
  <a href="#run-locally"><strong>Run locally</strong></a>
</p>

JanChinese turns Simplified or Traditional Chinese vocabulary into printable handwriting sheets and short stories. The hosted site is offline, but you can follow the night market lesson here or run the app locally.

## Practice the characters

Paste the line below or upload the [sample Pleco list](docs/samples/night-market.txt). Parentheses keep **夜市** (*yè shì*, night market) together as a word while giving **夜** and **市** their own rows for handwriting practice.

```text
(夜市)(小吃)茶(牛肉麵)(豆花)
```

Choose a grid and stroke color, then select **Generate info**. Review the pinyin and definitions before clicking **Create worksheet**. In this lesson, we narrow the definition of **市** to *market*.

[![Choosing a grid, editing the meaning of 市 and exporting a worksheet with stroke order and practice boxes](docs/media/handwriting.gif)](docs/samples/night-market-handwriting.pdf)

[Open the two-page worksheet](docs/samples/night-market-handwriting.pdf) to see all ten characters, including the 20 strokes of **麵** in **牛肉麵** (beef noodle soup).

## Read the same words in context

> 我陪阿姨去逛**夜市**。她說剛吃完飯，只想喝杯熱**茶**。等我買好**茶**回來，她手上已經有三種**小吃**了！

Select **Create reading story** to choose up to five short, medium or long stories. Stick to your list or allow extra beginner words. Choose whether to include pinyin, an English glossary and a translation.

[![Choosing two short stories, enabling an English translation and reading both PDF excerpts with highlighted words](docs/media/reading.gif)](docs/samples/night-market-reading.pdf)

[Read *Just a Cup of Tea* and *Two Spoons*](docs/samples/night-market-reading.pdf). This demo uses prepared text. JanChinese highlighted the five terms, added pinyin and glossaries, and rendered the PDF locally.

## Run locally

With Docker Compose installed, run these commands from a terminal.

```sh
git clone https://github.com/JanHendrik2k/janchinese.git
cd janchinese
docker compose up --build
```

Open [JanChinese on localhost](http://127.0.0.1:8000). The first build downloads the dictionaries, stroke data and font. Worksheets and Pleco imports need no API keys. You can [render the sample stories locally](docs/setup.md#render-the-sample-stories) or [configure Cloudflare Workers AI and Turnstile](docs/setup.md#reading-stories) to generate new ones.

[Native setup](docs/setup.md#native-setup) · [Command line](docs/setup.md#command-line-worksheets) · [Tests and build](docs/setup.md#tests-and-frontend-build) · [Self-hosting](docs/setup.md#self-hosting)

## How it works

- The [React and TypeScript editor](frontend/src/App.tsx) previews the grid and lets you review individual characters alongside grouped words.
- The [Flask backend](backend/src/server.py) looks up words in [CC-CEDICT](https://www.mdbg.net/chinese/dictionary?page=cedict) and uses [Make Me a Hanzi](https://github.com/skishore/makemeahanzi) stroke data to draw the [writing sheets](backend/src/worksheet_pdf.py) with CairoSVG and ReportLab.
- The [story generator](backend/src/story_ai.py) splits vocabulary across stories, checks each draft for missing words and uses OpenCC and pypinyin to prepare the [reading PDF](backend/src/story_pdf.py).

JanChinese builds on [Chinese Worksheet Generator](https://github.com/lucivpav/cwg) and is licensed under [GPLv3](LICENSE.txt).
