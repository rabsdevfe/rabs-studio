#!/bin/bash
# Abre ReelPiano. La primera vez (o si cambió la lista de dependencias) instala lo necesario.
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH" GLOG_minloglevel=2
URL=http://localhost:8377
if curl -s -o /dev/null "$URL/api/proyectos"; then open "$URL"; exit 0; fi
if ! cmp -s requirements.txt .venv/instalado.txt; then ./instalar.sh || { read -n1 -p "No se pudo instalar. Tecla para cerrar."; exit 1; }; fi
( for i in $(seq 180); do sleep 1; curl -s -o /dev/null "$URL/api/proyectos" && { open "$URL"; echo "Lista en $URL. Para cerrarla, cerrá esta ventana."; break; }; done ) &
echo "Abriendo ReelPiano. La primera vez puede tardar un minuto; el navegador se abre solo."
exec .venv/bin/python -W ignore -m reelpiano.server
