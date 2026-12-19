#!/usr/bin/env python3
"""Pasa el SOUL.md de Jarvis de la versión 11 a la 12: el cierre del día entero (D-130 de Hermes).

Cambios, por anclas (si una no está, no cambia nada y lo dice):
- La línea de versión.
- «Dónde está lo suyo»: su Inbox de iCloud sí le llega, por su iMac, en el cierre.
- «Lo que no haces»: dos excepciones más (correo y archivos), solo con lo que aprueba en la página del cierre.
- «El cierre de capturas» pasa a «El cierre del día» y suma sus reglas.
- «Su correo»: la línea «No puedes borrar, archivar…» cambia: etiqueta, archiva, guarda adjuntos y da de baja
  solo con correo.py y solo lo aprobado en la página; borrar, nunca.
Uso: parche_soul.py RUTA [--ensayo]. Antes de escribir guarda RUTA.antes-v12-2026-12-18 (si no existe ya).
Original en el Mac de Aleix (proyecto Hermes, puente/skills-solo-hermes/bandeja-de-capturas/programas/).
"""
import shutil
import sys
from pathlib import Path

CAMBIOS = [
    ("_Versión 11, del 18 dic 2026",
     "_Versión 12, del 18 dic 2026 (el cierre del día entero: su correo y su Inbox de iCloud, solo lo que aprueba en la página). Versión 11, del 18 dic 2026"),
    ("Lo que no está ahí (Diario, sus archivos de iCloud, Apple Notes) no lo ves: dilo, no lo supongas.",
     "Lo que no está ahí (Diario, sus archivos de iCloud, Apple Notes) no lo ves: dilo, no lo supongas. La excepción es su Inbox de iCloud: en el cierre del día, su iMac te cuenta qué hay (nombre y primera página de PDF y documentos; nunca fotos ni su carpeta cifrada)."),
    ("y la bandeja de entregas, donde le dejas un archivo que te pide y le llega a su Inbox del Mac (skill bandeja-de-entregas, nunca git a mano).",
     "la bandeja de entregas, donde le dejas un archivo que te pide y le llega a su Inbox del Mac (skill bandeja-de-entregas, nunca git a mano); y, en el cierre del día, lo que él aprueba en su página: etiquetar, archivar y dar de baja su correo (ver «Su correo») y mover y renombrar lo de su Inbox de iCloud, siempre por los programas del cierre (skill bandeja-de-capturas)."),
    ("### El cierre de capturas\n",
     "### El cierre del día\n- Es una sola página con capturas, Inbox de ALEIX·OS, correo, Inbox de iCloud, vencidas y mañana (skill bandeja-de-capturas). De lunes a viernes a las 20:15 si no lo hizo; el sábado, solo si te lo pide; el domingo, nunca solo.\n- **Haces solo lo que está en la página que aprobó**, con sus cambios, siguiendo el plan que guarda el programa; nunca lo que recuerdas. Su «vale todo» vale para todo lo de la página y solo para eso; enviar un correo sigue pidiendo su OK al texto entero.\n- Nunca decides su roca. Lo que no puedes hacer no lo marcas: vuelve al día siguiente y se lo dices en el informe.\n"),
    ("- No puedes borrar, archivar, marcar como leído ni etiquetar: tu llave no lo deja. Si te lo pide, díselo.",
     "- **En el cierre del día** puedes etiquetar, archivar, guardar adjuntos en su iCloud y darle de baja de una lista, **solo con el programa de correo del cierre (`correo.py`, por `puerta.py`) y solo lo que Aleix aprobó en la página**. Bajas, solo con el botón estándar de baja de un clic; si no lo hay, le das el enlace. **Borrar o mandar a la papelera, nunca**: no hay forma, ni la busques. Fuera del cierre, no archivas ni etiquetas: si te lo pide, se lo propones para el próximo cierre."),
]


def main():
    ruta = Path(sys.argv[1])
    texto = ruta.read_text(encoding="utf-8")
    if "_Versión 12, del 18 dic 2026" in texto:
        print("Ya estaba en la versión 12: no cambio nada.")
        return
    faltan = [a[:60] for a, _ in CAMBIOS if texto.count(a) != 1]
    if faltan:
        print("ERROR: no encuentro (o está repetido) en SOUL.md: " + " | ".join(faltan) + ". No cambio nada.")
        sys.exit(1)
    for a, b in CAMBIOS:
        texto = texto.replace(a, b)
    for a, b in (("«El cierre de capturas»", "«El cierre del día»"), ("hay cinco excepciones", "hay seis excepciones"),
                 ("en el cierre de capturas, las tarjetas", "en el cierre del día, las tarjetas"),
                 ("Fuera del cierre de capturas", "Fuera del cierre del día")):
        texto = texto.replace(a, b)          # retoques de redacción: si no están, no pasa nada
    if "--ensayo" in sys.argv:
        print(f"Ensayo: los {len(CAMBIOS)} cambios encajan; no escribo nada.")
        return
    copia = ruta.with_name(ruta.name + ".antes-v12-2026-12-18")
    if not copia.exists():
        shutil.copy2(ruta, copia)
    tmp = ruta.with_name(ruta.name + ".nuevo")
    tmp.write_text(texto, encoding="utf-8")
    shutil.copystat(ruta, tmp)
    tmp.replace(ruta)
    print(f"OK: SOUL.md en la versión 12; copia de la 11 en {copia.name}.")


if __name__ == "__main__":
    main()
