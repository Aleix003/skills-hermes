#!/bin/sh
# Voz propia de Hermes (D-80): Piper (habla) y faster-whisper (entiende) en /opt/data/voz/venv,
# con su propio Python en /opt/data/voz/python. Todo vive en /opt/data, que las actualizaciones
# de Hermes no tocan: así un «Update» ya no deja a Hermes sin voz (pasó el 12 y el 15 dic, D-44 y D-55).
# Versiones fijas, las que funcionan: faster-whisper 1.2.1, piper-tts 1.8.0 y av por debajo de 19 (D-55).
# Se puede lanzar cuantas veces haga falta: si la voz está bien, no cambia nada.
# La lanza el instalador del servidor y, si la prueba de voz falla, Heimdall (como hermes).
# Original en el proyecto Hermes: 02_Material-interno/servidor/voz/. No se edita en el servidor.
set -e
V=/opt/data/voz
export UV_PYTHON_INSTALL_DIR="$V/python" UV_CACHE_DIR="$V/.uv-cache"
UV=$(command -v uv || echo /usr/local/bin/uv)
[ -x "$UV" ] || { echo "ERROR: no encuentro uv para instalar la voz."; exit 1; }

if ! "$V/venv/bin/python" -c 'import sys' 2>/dev/null; then
  rm -rf "$V/venv"
  "$UV" venv --quiet --python 3.12 --python-preference only-managed "$V/venv"
fi
"$UV" pip install --quiet --python "$V/venv/bin/python" "faster-whisper==1.2.1" "piper-tts==1.8.0" "av>=11,<19"
"$V/venv/bin/python" -c 'import faster_whisper, piper, av; assert int(av.__version__.split(".")[0]) < 19'
echo "OK: voz instalada en $V/venv"
