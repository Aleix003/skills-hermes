#!/bin/sh
# Instalador de los programas del servidor (D-80 de Hermes). Lo lanza Claude como root, por partes:
#   sh instalar.sh copiar   comprueba huellas, guarda copias de lo de antes y pone los programas en su sitio;
#                           deja instalándose la voz propia en segundo plano (registro: /opt/data/voz/instalar.log)
#   sh instalar.sh oido     cuando la voz propia está lista: la prueba y pasa Hermes a entender con ella
#   sh instalar.sh volver   deshace «oido»: Hermes vuelve a entender con su faster-whisper de siempre
# Original en el Mac (proyecto Hermes, puente/skills-solo-hermes/bandeja-de-capturas/programas/): no lo edites aquí.
set -e
AQUI="$(cd "$(dirname "$0")" && pwd)"
P="$AQUI"
DIA=$(date +%Y-%m-%d)
HPY=/opt/hermes/.venv/bin/python

poner() {  # $1 origen, $2 destino, $3 permisos
  [ -f "$2" ] && [ ! -f "$2.antes-$DIA" ] && cp -p "$2" "$2.antes-$DIA"
  cp "$1" "$2.nuevo" && chown hermes:hermes "$2.nuevo" && chmod "$3" "$2.nuevo" && mv "$2.nuevo" "$2"
}

case "$1" in
copiar)
  cd "$P" && sha256sum -c --quiet huellas.txt || { echo "ERROR: alguna huella no coincide; no instalo nada."; exit 1; }
  mkdir -p /opt/data/voz && chown hermes:hermes /opt/data/voz
  poner "$P/puerta.py" /opt/data/puerta/puerta.py 750
  poner "$P/heimdall_servidor.py" /opt/data/scripts/heimdall_servidor.py 750
  poner "$P/piper48.sh" /opt/data/voz/piper48.sh 750
  poner "$P/instalar_voz.sh" /opt/data/voz/instalar_voz.sh 750
  poner "$P/oir.sh" /opt/data/voz/oir.sh 750
  poner "$P/oir.py" /opt/data/voz/oir.py 640
  nohup /command/s6-setuidgid hermes sh /opt/data/voz/instalar_voz.sh > /opt/data/voz/instalar.log 2>&1 &
  echo "OK: programas en su sitio. La voz propia se está instalando (mira /opt/data/voz/instalar.log)."
  ;;
oido)
  grep -q '^OK: voz instalada' /opt/data/voz/instalar.log || { echo "ESPERA: la voz propia aún no está lista."; tail -3 /opt/data/voz/instalar.log; exit 1; }
  T=$(/command/s6-setuidgid hermes mktemp -d)
  echo "Prueba del oído." > "$T/p.txt" && chown -R hermes:hermes "$T"
  /command/s6-setuidgid hermes sh /opt/data/voz/piper48.sh "$T/p.txt" "$T/p.ogg"
  /command/s6-setuidgid hermes sh /opt/data/voz/oir.sh "$T/p.ogg" "$T/o.txt" es
  echo "Oído: $(cat "$T/o.txt")"; grep -qiE 'prueb|o[ií]do' "$T/o.txt" || { echo "ERROR: el oído nuevo no entiende; no cambio nada."; rm -rf "$T"; exit 1; }
  rm -rf "$T"
  "$HPY" "$P/poner_oido.py" poner
  /command/s6-svc -r /run/hermes-service/gateway-default && echo "OK: Hermes entiende con la voz propia; gateway reiniciado."
  ;;
volver)
  "$HPY" "$P/poner_oido.py" volver
  /command/s6-svc -r /run/hermes-service/gateway-default && echo "OK: vuelta al oído de siempre; gateway reiniciado."
  ;;
*)
  echo "Uso: sh instalar.sh copiar|oido|volver"; exit 1 ;;
esac
