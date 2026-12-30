#!/bin/bash
# Prepara ReelPiano en esta Mac. Todo queda dentro de esta carpeta (.venv).
set -e
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
command -v brew >/dev/null || { echo "Falta Homebrew: https://brew.sh"; exit 1; }
for p in ffmpeg yt-dlp uv; do command -v $p >/dev/null || brew install $p; done
uv venv --allow-existing --python 3.11 .venv
uv pip install --python .venv/bin/python -r requirements.txt
cp requirements.txt .venv/instalado.txt
echo "Instalación lista."
