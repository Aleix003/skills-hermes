#!/bin/sh
# Voz de Hermes: Piper en español, pasada a 48 000 Hz mono para que suene en el iPhone (D-36).
# Original en el Mac: proyecto Hermes, 02_Material-interno/servidor/piper48.sh. En el servidor: /opt/data/voz/piper48.sh
set -e
# Usa la voz propia de /opt/data/voz (D-80); si aún no está, la de Hermes.
PY=/opt/data/voz/venv/bin/python
[ -x "$PY" ] || PY=/opt/hermes/.venv/bin/python
in="$1"; out="$2"; tmp="$out.piper.wav"
"$PY" -m piper -m /opt/data/cache/piper-voices/es_ES-davefx-medium.onnx -f "$tmp" < "$in"
case "$out" in
  *.ogg|*.opus) ffmpeg -y -loglevel error -i "$tmp" -ar 48000 -ac 1 -c:a libopus -b:a 48k -application voip "$out" ;;
  *) ffmpeg -y -loglevel error -i "$tmp" -ar 48000 -ac 1 "$out" ;;
esac
rm -f "$tmp"
