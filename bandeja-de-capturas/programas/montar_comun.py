#!/usr/bin/env python3
"""Pone el bloque común «Cómo hablarle a Aleix» dentro de las instrucciones de un agente, palabra por palabra.

Uso: montar_comun.py <instrucciones.md> [--comprobar]
El bloque va entre <!-- comun:inicio --> y <!-- comun:fin -->. Sin marcas, lo añade al final.
--comprobar no cambia nada: sale con 1 si el bloque del agente no es idéntico al original (para Heimdall).
"""
import hashlib
import sys
from pathlib import Path

ORIGINAL = Path(__file__).resolve().parent / "como-hablarle-a-aleix.md"
INI, FIN = "<!-- comun:inicio -->", "<!-- comun:fin -->"


def huella(t):
    return hashlib.sha256(t.strip().encode("utf-8")).hexdigest()[:16]


def main():
    destino = Path(sys.argv[1])
    comun = ORIGINAL.read_text(encoding="utf-8").strip()
    texto = destino.read_text(encoding="utf-8")
    if INI in texto and FIN in texto:
        antes, resto = texto.split(INI, 1)
        dentro, despues = resto.split(FIN, 1)
    else:
        antes, dentro, despues = texto.rstrip() + "\n\n", "", "\n"
    if "--comprobar" in sys.argv:
        igual = huella(dentro) == huella(comun)
        print(("igual" if igual else "DISTINTO") + f" · original {huella(comun)} · agente {huella(dentro)}")
        sys.exit(0 if igual else 1)
    destino.write_text(f"{antes}{INI}\n{comun}\n{FIN}{despues}", encoding="utf-8")
    print(f"montado · {huella(comun)} · {destino}")


if __name__ == "__main__":
    main()
