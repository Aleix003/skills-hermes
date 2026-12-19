#!/usr/bin/env python3
"""Solo lee. Junta las capturas nuevas con su ficha preparada y deja un JSON en la bandeja
(carpeta maqueta/, que el Mac no copia al Inbox) para montar la maqueta del cierre en una página.
Uso (como hermes): python3 maqueta_cierre.py"""
import glob, json, os, subprocess
from pathlib import Path

filas = []
for f in sorted(glob.glob("/opt/data/puerta/fichas/2*/*.json")):
    i = Path(f).stem
    cs = glob.glob(f"/opt/data/capturas/*/{i}.json")
    if not cs:
        continue
    c = json.load(open(cs[0], encoding="utf-8"))
    if c.get("estado") != "nueva":
        continue
    d = json.load(open(f, encoding="utf-8"))
    texto = c.get("texto_completo") or ""
    filas.append({"id": i, "origen": c.get("origen"), "creada": c.get("creada") or c.get("llegada"),
                  "idea": c.get("idea"), "texto": texto[:500], "enlace": c.get("enlace"),
                  **{k: d.get(k) for k in ("que_es", "de_quien", "adonde", "nombre", "siguiente_accion",
                                           "fecha", "nucleo", "por_que", "opciones", "pregunta_deducida")}})
os.makedirs("/opt/data/bandeja/maqueta", exist_ok=True)
Path("/opt/data/bandeja/maqueta/cierre.json").write_text(json.dumps(filas, ensure_ascii=False, indent=1), encoding="utf-8")
os.chdir("/opt/data/bandeja")
subprocess.run(["git", "add", "maqueta/cierre.json"], check=True)
subprocess.run(["git", "-c", "user.name=Hermes", "-c", "user.email=hermes@localhost", "commit", "-q", "-m", "Maqueta del cierre"])
r = subprocess.run(["git", "push", "-q", "origin", "HEAD:main"], capture_output=True, text=True)
print(f"{len(filas)} filas; subida {'OK' if r.returncode == 0 else 'FALLO: ' + r.stderr[-200:]}")
