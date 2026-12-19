#!/usr/bin/env python3
"""Rescata los datos del iMac (inventario del Inbox de iCloud y árbol de carpetas) que llegaron como capturas
antes de instalar puerta 2.0 (18 dic, 17:01): los pasa a sus fichas del cierre y marca esas capturas como
procesadas («dato-del-imac»), para que no salgan en el cierre como si fueran ideas. No borra nada.
Uso (como hermes): python rescatar_datos_imac.py CAPTURA.json [...]
Proyecto Hermes, cierre del día (hilo «Construir el cierre del día de Jarvis»)."""
import importlib.util
import json
import os
import shutil
import sys
from pathlib import Path

ruta = os.environ.get("RUTA_PUERTA", "/opt/data/puerta/puerta.py")
spec = importlib.util.spec_from_file_location("puerta", ruta)
P = importlib.util.module_from_spec(spec)
sys.modules["puerta"] = P
spec.loader.exec_module(P)

for a in sys.argv[1:]:
    p = Path(a)
    c = json.loads(p.read_text(encoding="utf-8"))
    if c.get("idea") not in P.MARCAS_CIERRE or c.get("estado") != "nueva":
        print("no toca:", p.name, c.get("idea", "")[:40], c.get("estado"))
        continue
    P._cierre().recibir(c["idea"], c.get("texto_completo"), c.get("llegada"))
    c["estado"], c["cierre"] = "procesada", "dato-del-imac"
    t = p.with_suffix(".tmp")
    t.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    shutil.copystat(p, t)
    t.replace(p)
    print("rescatada:", p.name, c["idea"])
