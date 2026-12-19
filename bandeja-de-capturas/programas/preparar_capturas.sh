#!/bin/sh
# Tarea «capturas-preparar» (D-73): enseña las capturas sin ficha; si no hay, no despierta a la IA.
exec /opt/hermes/.venv/bin/python /opt/data/puerta/puerta.py por-preparar --max 15
