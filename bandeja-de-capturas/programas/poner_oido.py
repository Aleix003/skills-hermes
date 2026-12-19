"""Cambia en /opt/data/config.yaml con qué entiende Hermes los audios (D-80). Toca solo el bloque «stt:».
  poner_oido.py poner    stt.provider «oido»: el programa /opt/data/voz/oir.sh (voz propia, fuera de las actualizaciones)
  poner_oido.py volver   stt.provider «local»: el faster-whisper de dentro de Hermes, como antes
Guarda copia antes: config.yaml.antes-oido-<fecha>. Original en el proyecto Hermes (puente/skills-solo-hermes/bandeja-de-capturas/programas/).
"""
import os
import re
import shutil
import sys
from datetime import date

F = "/opt/data/config.yaml"
BLOQUE = ['  providers:', '    oido:', '      type: command',
          '      command: "sh /opt/data/voz/oir.sh {input_path} {output_path} {language}"',
          '      language: es', '      timeout: 300']

lineas = open(F, encoding="utf-8").read().split("\n")
i = lineas.index("stt:")
j = next((k for k in range(i + 1, len(lineas)) if lineas[k] and not lineas[k][0].isspace() and not lineas[k].startswith("#")),
         len(lineas))
prov = [k for k in range(i + 1, j) if re.match(r"^  provider: ", lineas[k])]
if len(prov) != 1:
    sys.exit(f"ERROR: en «stt:» hay {len(prov)} líneas «provider:»; no toco nada.")
tiene = [k for k in range(i + 1, j) if lineas[k].startswith("  providers:")]
modo = sys.argv[1] if len(sys.argv) > 1 else ""
copia = f"{F}.antes-oido-{date.today()}"
if not os.path.exists(copia):
    shutil.copy2(F, copia)
if modo == "poner":
    if tiene and lineas[tiene[0]:tiene[0] + len(BLOQUE)] != BLOQUE:
        sys.exit("ERROR: «stt:» ya tiene otros «providers:»; no toco nada.")
    lineas[prov[0]] = '  provider: "oido"'
    if not tiene:
        lineas[prov[0] + 1:prov[0] + 1] = BLOQUE
elif modo == "volver":
    lineas[prov[0]] = '  provider: "local"'
else:
    sys.exit("Uso: poner_oido.py poner|volver")
temporal = F + ".nuevo"
with open(temporal, "w", encoding="utf-8") as f:
    f.write("\n".join(lineas))
shutil.copystat(F, temporal)
os.chown(temporal, os.stat(F).st_uid, os.stat(F).st_gid)
os.replace(temporal, F)
print(f"OK: stt.provider = {'oido' if modo == 'poner' else 'local'} (copia en {copia}).")
