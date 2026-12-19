#!/bin/sh
# Heimdall completo, parte del servidor (18 dic 2026). Como root dentro del contenedor:
#   sh /opt/data/skills-aleix/bandeja-de-capturas/programas/instalar_heimdall_servidor.sh <huella-de-la-dirección-del-iMac> > /opt/data/heimdall-instalacion.log 2>&1 &
# Copias de lo de antes: heimdall_servidor.py.antes-v5 y puerta.py.antes-1.9. Las listas (puertas, gastos, llaves) no se pisan si ya existen.
set -e
AQUI=/opt/data/skills-aleix/bandeja-de-capturas/programas
H=/opt/data/heimdall
COMO_HERMES="/command/s6-setuidgid hermes env HOME=/opt/data HERMES_HOME=/opt/data"
PY=/opt/hermes/.venv/bin/python
HUELLA="$1"
mkdir -p "$H"
for f in encargos.py encargo_esquema.py; do cp "$AQUI/$f" "$H/$f"; done
for f in puertas.json gastos.json llaves.json complementos.json; do [ -f "$H/$f" ] || cp "$AQUI/$f" "$H/$f"; done
chown -R hermes:hermes "$H"; chmod 750 "$H"

[ -f /opt/data/scripts/heimdall_servidor.py.antes-v5 ] || cp /opt/data/scripts/heimdall_servidor.py /opt/data/scripts/heimdall_servidor.py.antes-v5
cp "$AQUI/heimdall_servidor.py" /opt/data/scripts/heimdall_servidor.py
[ -f /opt/data/puerta/puerta.py.antes-1.9 ] || cp /opt/data/puerta/puerta.py /opt/data/puerta/puerta.py.antes-1.9
cp "$AQUI/puerta.py" /opt/data/puerta/puerta.py
chown hermes:hermes /opt/data/scripts/heimdall_servidor.py /opt/data/puerta/puerta.py
echo "--- huellas"; sha256sum /opt/data/scripts/heimdall_servidor.py /opt/data/puerta/puerta.py "$H"/*.py | cut -c1-16,65-

if [ -n "$HUELLA" ]; then
  echo "--- dirección de Heimdall del iMac en el buzón (solo su huella)"
  $COMO_HERMES $PY - "$HUELLA" <<'PY'
import sys, json, os
sys.argv = ["puerta.py"] + sys.argv[1:]
sys.path.insert(0, "/opt/data/puerta")
import puerta
d = puerta.leer_llaves()
d["heimdall-imac"] = {"huella": sys.argv[1], "creada": puerta.ahora().isoformat(timespec="seconds")}
tmp = puerta.LLAVES.with_suffix(".tmp"); tmp.write_text(json.dumps(d, indent=1) + "\n"); os.replace(tmp, puerta.LLAVES)
puerta.subir_llaves()
print("registrada; direcciones:", sorted(d))
PY
fi

echo "--- para descubrir (no cambia nada)"
ls -la /opt/data/logs 2>/dev/null | head -20 || true
$COMO_HERMES hermes mcp list 2>&1 | head -20 || true
$PY -c "import json;d=json.load(open('/opt/data/cron/jobs.json'));l=d.get('jobs',d) if isinstance(d,dict) else d;l=list(l.values()) if isinstance(l,dict) else l;[print(t.get('name'),sorted(t)) for t in l if isinstance(t,dict)][:1];print([ (t.get('name'),t.get('last_status')) for t in l if isinstance(t,dict)])"
ls /opt/data/ssh; ls /opt/data/bandeja | head; echo "lista de espera: $(grep -c . /opt/data/bandeja/para-el-vault.md 2>/dev/null || echo 0) líneas"
echo "--- prueba de Heimdall (sin mandar nada por Telegram)"
$COMO_HERMES $PY /opt/data/scripts/heimdall_servidor.py --resumen || true
echo FIN
