#!/bin/bash
# Uso: ./analizar.sh video.mp4   ->  proyectos/<nombre>/reel.mid y proyecto.json
[ -f "$1" ] || { echo "Uso: ./analizar.sh video.mp4"; exit 1; }
V="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
cd "$(dirname "$0")"
N="$(basename "${V%.*}")"
GLOG_minloglevel=2 .venv/bin/python -W ignore -m reelpiano.engine "$V" "proyectos/$N" 2> >(grep -vE '^(W0|I0|INFO|WARNING)' >&2)
open "proyectos/$N" 2>/dev/null || true
