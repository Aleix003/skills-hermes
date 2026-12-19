#!/bin/sh
# Oído de Hermes (D-80): lo llama Hermes para pasar una nota de voz a texto («stt.providers.oido»).
# Usa la voz propia de /opt/data/voz; si aún no está, la de Hermes.
# Uso: oir.sh ENTRADA SALIDA [IDIOMA]
# Original en el proyecto Hermes: 02_Material-interno/servidor/voz/. En el servidor: /opt/data/voz/oir.sh
PY=/opt/data/voz/venv/bin/python
[ -x "$PY" ] || PY=/opt/hermes/.venv/bin/python
exec "$PY" -I /opt/data/voz/oir.py "$@"
