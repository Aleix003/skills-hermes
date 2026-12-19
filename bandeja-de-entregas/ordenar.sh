#!/bin/sh
# Órdenes para el Mac de Aleix (D-80 de Hermes), por el mismo camino que la bandeja de entregas:
# deja un JSON en /opt/data/bandeja/ordenes/<tipo>/ y lo sube al almacén privado Aleix003/hermes-bandeja.
# El Mac nunca lo copia al Inbox de iCloud (solo copia entregas/); lo lee quien cumple ese tipo de orden:
#   notas    → «Notas de Hermes» en el iMac: quita o mueve notas tras el «sí» de Aleix en el cierre.
#   heimdall → Heimdall en el Mac: encargos para el vault (camino listo; Heimdall aún no los lee).
#   archivos → «Archivos de Hermes» en el iMac: mueve y renombra lo del Inbox de iCloud tras el «vale todo» del cierre;
#              puede llevar documentos (los PDF que Jarvis bajó del correo) en ordenes/archivos/adjuntos/.
# Uso: sh ordenar.sh <notas|heimdall|archivos> /ruta/orden.json [adjunto.pdf …]   (adjuntos, solo con archivos)
# No lo lances a mano para notas: lo lanza «puerta.py ordenar-notas», que arma la orden desde el cierre.
# Original en el Mac (proyecto Hermes, puente/skills-solo-hermes/): no lo edites aquí, se pisa cada hora.
BANDEJA=/opt/data/bandeja
MAX=262144   # 256 KB

tipo="$1"; origen="$2"
case "$tipo" in notas|heimdall|archivos) ;; *) echo "ERROR: tipo de orden no válido («$tipo»): notas, heimdall o archivos."; exit 1 ;; esac
[ "$#" -ge 2 ] || { echo "ERROR: falta el archivo de la orden."; exit 1; }
shift 2
[ "$#" -eq 0 ] || [ "$tipo" = archivos ] || { echo "ERROR: solo las órdenes de archivos llevan adjuntos."; exit 1; }
for a in "$@"; do
  [ -f "$a" ] || { echo "ERROR: no existe el adjunto «$a»."; exit 1; }
  [ "$(wc -c < "$a")" -le 20971520 ] || { echo "ERROR: un adjunto pasa de 20 MB."; exit 1; }
done
[ -n "$origen" ] && [ -f "$origen" ] || { echo "ERROR: no existe el archivo «$origen»."; exit 1; }
case "$origen" in /*) ;; *) origen="$PWD/$origen" ;; esac
[ "$(wc -c < "$origen")" -le "$MAX" ] || { echo "ERROR: la orden pesa más de 256 KB."; exit 1; }
/opt/hermes/.venv/bin/python -c 'import json,sys; d=json.load(open(sys.argv[1])); assert isinstance(d, dict)' "$origen" 2>/dev/null ||
  { echo "ERROR: la orden no es un JSON válido."; exit 1; }

cd "$BANDEJA" 2>/dev/null || { echo "ERROR: no encuentro $BANDEJA."; exit 1; }
mkdir -p "ordenes/$tipo"
destino="ordenes/$tipo/$(date -u +%Y-%m-%d_%H%M%S)-$$.json"
cp "$origen" "$destino" || { echo "ERROR: no pude copiar la orden."; exit 1; }

for a in "$@"; do
  mkdir -p "ordenes/$tipo/adjuntos"
  cp "$a" "ordenes/$tipo/adjuntos/$(basename "$a")" && git add -- "ordenes/$tipo/adjuntos/$(basename "$a")" ||
    { echo "ERROR: no pude copiar el adjunto."; exit 1; }
done
git add -- "$destino" &&
  git -c user.name=Hermes -c user.email=hermes@localhost commit -q -m "Orden ($tipo): $(basename "$destino")" ||
  { echo "ERROR: no pude guardar la orden."; exit 1; }

if salida=$(git push -q origin HEAD:main 2>&1); then
  echo "OK: orden «$(basename "$destino")» enviada. El Mac la cumple en unos 10 minutos, si está encendido."
else
  echo "AVISO: orden guardada en el servidor pero no subida ($salida). Se subirá con la próxima entrega u orden."
  exit 2
fi
