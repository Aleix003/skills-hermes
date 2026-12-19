# Lanzador de la tarea «cierre-vigilar» (Heimdall, cierre del día, D-130). Sin IA: lo que imprime llega por Telegram.
import contextlib, io, runpy, sys
sys.argv = ["puerta.py", "cierre-vigilar"]
salida = io.StringIO()
codigo = 0
with contextlib.redirect_stdout(salida):
    try:
        runpy.run_path("/opt/data/puerta/puerta.py", run_name="__main__")
    except SystemExit as e:
        codigo = e.code or 0
for linea in salida.getvalue().splitlines():
    if linea.strip():
        print(f"⚠️ Heimdall · {linea.strip()}")
sys.exit(1 if codigo else 0)
