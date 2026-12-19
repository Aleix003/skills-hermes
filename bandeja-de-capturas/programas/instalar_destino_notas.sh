#!/bin/sh
# Primero qué es la nota, después de quién (18 dic 2026, D-106). Solo cambia puerta.py; las skills llegan con el vault.
# Se lanza como root dentro del contenedor: sh /opt/data/skills-aleix/bandeja-de-capturas/programas/instalar_destino_notas.sh
set -e
AQUI=/opt/data/skills-aleix/bandeja-de-capturas/programas
COMO_HERMES="/command/s6-setuidgid hermes env HOME=/opt/data HERMES_HOME=/opt/data"
PY=/opt/hermes/.venv/bin/python
[ -f /opt/data/puerta/puerta.py.antes-1.8 ] || cp /opt/data/puerta/puerta.py /opt/data/puerta/puerta.py.antes-1.8
cp "$AQUI/puerta.py" /opt/data/puerta/puerta.py
chown hermes:hermes /opt/data/puerta/puerta.py
echo "--- huella"; sha256sum /opt/data/puerta/puerta.py | cut -c1-16
echo "--- skills"; grep -c "es_suyo" /opt/data/skills-aleix/preparar-capturas/SKILL.md; grep -c "etiqueta «idea»" /opt/data/skills-aleix/bandeja-de-capturas/SKILL.md
echo "--- página"; $COMO_HERMES $PY /opt/data/puerta/puerta.py pagina-cierre | tail -1
echo FIN
