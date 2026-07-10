#!/usr/bin/env sh
set -eu

if ! command -v curl >/dev/null 2>&1; then
    echo "curl is required but was not found"
    exit 1
fi

if ! command -v 7z >/dev/null 2>&1; then
    echo "7z is required to extract SourceHanSansTC-Normal.ttf"
    echo "Install p7zip (for example: brew install p7zip)"
    exit 1
fi

echo "Cleaning up previous setup..."
rm -rf makemeahanzi cedict frontend/tagmanager SourceHanSansTC-Normal.ttf backend/SourceHanSansTC-Normal.ttf

echo "makemeahanzi..."
curl https://github.com/skishore/makemeahanzi/archive/refs/heads/master.zip -L -o makemeahanzi.zip -sS
unzip -q makemeahanzi.zip
mv makemeahanzi-master makemeahanzi
rm makemeahanzi.zip

echo "cedict..."
mkdir cedict
curl https://www.mdbg.net/chinese/export/cedict/cedict_1_0_ts_utf-8_mdbg.txt.gz -sS | gunzip > cedict/data

echo "tagmanager..."
mkdir frontend/tagmanager
curl https://raw.githubusercontent.com/max-favilli/tagmanager/v3.0.2/tagmanager.js -o frontend/tagmanager/tagmanager.js -sS
curl https://raw.githubusercontent.com/max-favilli/tagmanager/v3.0.2/tagmanager.css -o frontend/tagmanager/tagmanager.css -sS

echo "SourceHanSansTtf..."
curl https://github.com/be5invis/source-han-sans-ttf/releases/download/v2.001.1/source-han-sans-ttf-2.001.1.7z -L -o SourceHanSansTtf.7z -sS
7z e SourceHanSansTtf.7z SourceHanSansTC-Normal.ttf -bso0 -bsp0
rm SourceHanSansTtf.7z
ln -sf "$(pwd)/SourceHanSansTC-Normal.ttf" backend/SourceHanSansTC-Normal.ttf # for tests

echo ""
echo "Done"
echo ""
echo "Please use these environment variables:"
echo "MAKEMEAHANZI=$(pwd)/makemeahanzi"
echo "CEDICT=$(pwd)/cedict"
