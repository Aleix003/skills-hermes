#!/usr/bin/env python3
"""Suma a la lista de puertas de Heimdall las del cierre del día (D-120, D-130), sin tocar las demás.
Uso: poner_puertas_cierre.py /opt/data/heimdall/puertas.json   (si ya están, no cambia nada)"""
import json, shutil, sys
from pathlib import Path
NUEVAS = [
    {"nombre": "Inventario del Inbox de iCloud (cierre del día)", "señal": {"imac": "archivos-inventario"}, "horas": 3},
    {"nombre": "Mover archivos del Inbox de iCloud tras el cierre", "señal": {"imac": "archivos-mover"}, "horas": 50},
    {"nombre": "Vigilancia del cierre del día (correo, bajas, archivos)", "señal": {"tarea": "cierre-vigilar"}, "horas": 26},
]
ruta = Path(sys.argv[1])
datos = json.loads(ruta.read_text(encoding="utf-8"))
hay = {p["nombre"] for p in datos["puertas"]}
faltan = [p for p in NUEVAS if p["nombre"] not in hay]
if not faltan:
    print("Las puertas del cierre ya estaban.")
    sys.exit(0)
copia = ruta.with_name(ruta.name + ".antes-cierre-dia")
if not copia.exists():
    shutil.copy2(ruta, copia)
datos["puertas"] += faltan
tmp = ruta.with_name(ruta.name + ".nuevo")
tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
shutil.copystat(ruta, tmp)
tmp.replace(ruta)
print(f"OK: {len(faltan)} puertas nuevas en la lista de Heimdall.")
