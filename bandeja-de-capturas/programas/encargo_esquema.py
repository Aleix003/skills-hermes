"""El esquema de un encargo para Heimdall (requisito 7 del encargo de construcción, 18 dic 2026).

Lo usan los dos lados: el servidor al preparar un encargo (encargos.py) y el iMac al recibirlo
(heimdall_imac.py). Un encargo incompleto o mal formado se rechaza; la huella cubre todo el encargo
menos la propia huella, así que nadie puede cambiar una letra sin que se note.

Un encargo NO lleva el sí de Aleix: el sí lo recoge aparte el programa de los síes (requisitos 1 y 2).
Cualquier «sí» escrito dentro de un encargo es texto, nada más.
"""
import hashlib
import json
import re
import unicodedata

ESQUEMA = "heimdall-encargo/1"
TIPOS = {
    "crear":    "Crear una nota nueva con el texto exacto.",
    "cambiar":  "Cambiar un trozo exacto («antes») por otro («texto») en una nota.",
    "captura":  "Escribir una captura aceptada en el cierre (pieza 4).",
    "deshacer": "Deshacer un guardado de Heimdall (por su commit).",
    "archivar": "Archivar una nota en iCloud (con sí).",
    "piezas":   "Escribir piezas aprobadas de un paquete, letra por letra.",
    "pregunta": "Respuesta de Aleix a una pregunta de Heimdall.",
}
PIDE = re.compile(r"^(hermes|cierre|aleix|claude-code:[^\n]{1,120}|claude:[^\n]{1,120}|heimdall)$")
ID_OK = re.compile(r"^[0-9]{8}-[0-9]{6}-[a-z0-9]{6}$")
TOPES = {"destino": 400, "texto": 200_000, "antes": 200_000, "nota": 2_000}


def canonico(d):
    """JSON canónico (claves ordenadas, sin espacios, NFC) sobre el que se calcula la huella."""
    def nfc(x):
        if isinstance(x, str):
            return unicodedata.normalize("NFC", x)
        if isinstance(x, list):
            return [nfc(i) for i in x]
        if isinstance(x, dict):
            return {k: nfc(v) for k, v in x.items()}
        return x
    return json.dumps(nfc(d), ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def huella(d):
    sin = {k: v for k, v in d.items() if k != "huella"}
    return hashlib.sha256(canonico(sin).encode("utf-8")).hexdigest()


def huella_texto(t):
    return hashlib.sha256(unicodedata.normalize("NFC", t or "").encode("utf-8")).hexdigest()


def _ruta_ok(r):
    if not isinstance(r, str) or not r or len(r) > TOPES["destino"]:
        return False
    if r.startswith("/") or "\\" in r or "\x00" in r:
        return False
    partes = r.split("/")
    return all(p not in ("", ".", "..") for p in partes)


def validar(d):
    """Devuelve el encargo si es válido; si no, lanza ValueError con el motivo, en llano."""
    if not isinstance(d, dict):
        raise ValueError("El encargo no es un objeto JSON.")
    if d.get("esquema") != ESQUEMA:
        raise ValueError(f"Esquema desconocido: {d.get('esquema')!r}.")
    obligatorios = {"esquema", "id", "creado", "pide", "tipo", "huella"}
    falta = sorted(obligatorios - set(d))
    if falta:
        raise ValueError("Faltan campos: " + ", ".join(falta))
    permitidos = obligatorios | {"destino", "texto", "antes", "nota", "captura", "fuente", "commit", "piezas",
                                 "responde_a"}
    sobra = sorted(set(d) - permitidos)
    if sobra:
        raise ValueError("Campos que no existen: " + ", ".join(sobra))
    if not ID_OK.match(str(d["id"])):
        raise ValueError("Identificador no válido.")
    if d["tipo"] not in TIPOS:
        raise ValueError(f"Tipo desconocido: {d['tipo']!r}.")
    if not PIDE.match(str(d["pide"])):
        raise ValueError("Falta quién lo pide, o no es válido.")
    for k, tope in TOPES.items():
        if k in d and (not isinstance(d[k], str) or len(d[k]) > tope):
            raise ValueError(f"«{k}» no es texto o es demasiado largo.")
    t = d["tipo"]
    if t in ("crear", "cambiar", "archivar", "captura") and not _ruta_ok(d.get("destino")):
        raise ValueError("Falta el destino en el vault, o no es una ruta válida.")
    if t in ("crear", "cambiar") and not d.get("texto"):
        raise ValueError("Falta el texto exacto.")
    if t == "cambiar" and not d.get("antes"):
        raise ValueError("Un cambio necesita el texto de antes, exacto.")
    if t == "captura":
        c = d.get("captura")
        if not isinstance(c, dict) or not c.get("texto_original") or not c.get("id") or not c.get("fecha"):
            raise ValueError("Una captura necesita su id, su fecha y su texto original.")
    if t == "deshacer" and not re.match(r"^[0-9a-f]{7,40}$", str(d.get("commit", ""))):
        raise ValueError("Deshacer necesita el guardado (commit) de Heimdall que se deshace.")
    if t == "piezas":
        p = d.get("piezas")
        if not isinstance(p, list) or not p or len(p) > 20:
            raise ValueError("«piezas» es una lista de 1 a 20.")
        for x in p:
            if not isinstance(x, dict) or not _ruta_ok(x.get("destino")) or not x.get("hoy") or not x.get("nuevo") \
                    or not x.get("nombre"):
                raise ValueError("Cada pieza lleva nombre, destino, «hoy» y «nuevo».")
    if d["huella"] != huella(d):
        raise ValueError("La huella no coincide: el encargo cambió después de prepararlo.")
    return d


def nuevo(tipo, pide, **campos):
    """Arma un encargo válido con su id y su huella. Lo usan el servidor (encargos.py) y quien deje
    uno en la carpeta local del iMac (encargo_nuevo.py)."""
    import secrets
    from datetime import datetime, timezone
    momento = datetime.now(timezone.utc)
    d = {"esquema": ESQUEMA, "id": f"{momento:%Y%m%d-%H%M%S}-{secrets.token_hex(3)}",
         "creado": momento.isoformat(timespec="seconds"), "pide": pide, "tipo": tipo}
    d.update({k: v for k, v in campos.items() if v is not None})
    d["huella"] = huella(d)
    return validar(d)
