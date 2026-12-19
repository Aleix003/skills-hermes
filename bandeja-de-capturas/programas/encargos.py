#!/usr/bin/env python3
"""Encargos para Heimdall desde el servidor (requisitos 7, 9, 10 y 26). Sin IA.

El servidor no escribe en el vault ni guarda ninguna llave que lo haga: arma el encargo con su esquema y su huella
y lo deja en el camino de las órdenes (ordenar.sh heimdall → GitHub → el iMac). El sí de Aleix NUNCA va en un
encargo: lo recoge en el iMac el programa de los síes, con el bot Heimdall.

Uso (como hermes):
  encargos.py captura <id_captura> --destino "<carpeta del vault>" [--sin-enlaces]
        Una captura aceptada para el vault en el cierre. Su texto original queda en la lista de espera
        /opt/data/bandeja/para-el-vault.md hasta que Heimdall confirma «escrita y guardada».
  encargos.py crear --destino "<ruta.md>" --texto-de <archivo> [--nota "<frase>"]
  encargos.py cambiar --destino "<ruta.md>" --antes-de <archivo> --texto-de <archivo> [--nota "<frase>"]
  encargos.py deshacer --commit <guardado de Heimdall>
  encargos.py archivar --destino "<ruta.md>"
  encargos.py estado            Qué se mandó, qué contestó el iMac y qué espera.
  encargos.py resultado '<json>'  (lo llama puerta.py al recoger la respuesta del iMac)
Original en el proyecto Hermes: 02_Material-interno/heimdall/construccion/servidor/. No se edita en el servidor.
"""
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import encargo_esquema as E  # noqa: E402

D = Path("/opt/data")
CASA = D / "heimdall"
ENVIADOS = CASA / "encargos-enviados.jsonl"
RESULTADOS = CASA / "encargos-resultados.jsonl"
ESPERA = D / "bandeja" / "para-el-vault.md"
CAPTURAS = D / "capturas"
ORDENAR = D / "skills-aleix/bandeja-de-entregas/ordenar.sh"
# Carpetas del vault a las que puede ir una captura (la página del cierre enseña una de estas).
CARPETAS = {"mi pensamiento": "Wiki/Mi pensamiento 👤", "conceptos": "Wiki/Conceptos 🤖",
            "respuestas": "Wiki/Respuestas 🤖", "procedimientos": "Wiki/Procedimientos 🤝",
            "perfil": "Perfil 🤝", "decisiones": "Wiki/Procedimientos 🤝/Decisiones"}


def ahora():
    return datetime.now(timezone.utc)


def carpeta_vault(texto):
    t = (texto or "").casefold()
    for clave, ruta in CARPETAS.items():
        if clave in t:
            return ruta
    return None


def enviar(enc):
    CASA.mkdir(parents=True, exist_ok=True)
    tmp = CASA / f".encargo-{enc['id']}.json"
    tmp.write_text(json.dumps(enc, ensure_ascii=False), encoding="utf-8")
    r = subprocess.run(["sh", str(ORDENAR), "heimdall", str(tmp)], capture_output=True, text=True)
    tmp.unlink(missing_ok=True)
    with open(ENVIADOS, "a", encoding="utf-8") as f:
        f.write(json.dumps({"id": enc["id"], "tipo": enc["tipo"], "pide": enc["pide"], "destino": enc.get("destino"),
                            "captura": (enc.get("captura") or {}).get("id"), "enviado": ahora().isoformat(timespec="seconds"),
                            "subido": r.returncode == 0}, ensure_ascii=False) + "\n")
    print(r.stdout.strip() or r.stderr.strip())
    return r.returncode in (0, 2)   # 2: guardado aquí, se sube con la próxima orden


def captura(id_, destino_texto, sin_enlaces=False):
    archivos = list(CAPTURAS.glob(f"*/{id_}.json"))
    if not archivos:
        sys.exit(f"No existe la captura {id_}.")
    c = json.loads(archivos[0].read_text(encoding="utf-8"))
    destino = carpeta_vault(destino_texto) or (destino_texto if destino_texto.startswith(("Wiki/", "Perfil")) else None)
    if not destino:
        sys.exit("Dime la carpeta del vault: " + ", ".join(sorted(CARPETAS)) + ".")
    original = (c.get("texto_completo") or c.get("idea") or "").strip()
    if sin_enlaces:
        original = re.sub(r"\s*https?://\S+", "", original).strip()
    fecha = str(c.get("llegada", ""))[:10]
    enc = E.nuevo("captura", "cierre", destino=destino,
                  captura={"id": id_, "fecha": fecha, "texto_original": original,
                           "de_donde": c.get("de_quien") or c.get("origen") or "", "nombre": c.get("idea", "")[:120],
                           "enlace": c.get("enlace", "")})
    # La lista de espera: el texto original se queda aquí hasta que Heimdall confirme (requisito 26).
    ESPERA.parent.mkdir(parents=True, exist_ok=True)
    with open(ESPERA, "a", encoding="utf-8") as f:
        f.write(f"\n<!-- heimdall {enc['id']} captura {id_} -->\n## {fecha} → {destino}\n\n{original}\n"
                f"<!-- fin {enc['id']} -->\n")
    if enviar(enc):
        print(f"Encargo {enc['id']}: captura {id_} → {destino}. Queda en la lista de espera hasta que Heimdall la guarde.")


def quitar_de_espera(id_encargo):
    if not ESPERA.exists():
        return False
    texto = ESPERA.read_text(encoding="utf-8")
    patron = re.compile(r"\n?<!-- heimdall " + re.escape(id_encargo) + r" .*?<!-- fin " + re.escape(id_encargo) + r" -->\n",
                        re.S)
    nuevo, n = patron.subn("", texto)
    if n:
        tmp = ESPERA.with_suffix(".tmp")
        tmp.write_text(nuevo, encoding="utf-8")
        os.replace(tmp, ESPERA)
    return bool(n)


def volver_al_cierre(id_captura, motivo):
    """Heimdall la devuelve como duda: la captura vuelve al siguiente cierre con su texto y el porqué."""
    for a in CAPTURAS.glob(f"*/{id_captura}.json"):
        c = json.loads(a.read_text(encoding="utf-8"))
        c.update({"estado": "nueva", "vuelve_de_heimdall": motivo[:300]})
        c.pop("procesada", None)
        tmp = a.with_suffix(".tmp")
        tmp.write_text(json.dumps(c, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        os.replace(tmp, a)
        ficha = D / "puerta/fichas" / a.parent.name / a.name
        if ficha.exists():
            ficha.rename(ficha.with_suffix(".json.devuelta"))   # que se prepare otra vez, con el porqué
        return True
    return False


def resultado(datos, callado=False):
    """Lo que contestó el iMac. Se apunta; si es una captura: hecha → sale de la lista; duda → vuelve al cierre."""
    CASA.mkdir(parents=True, exist_ok=True)
    with open(RESULTADOS, "a", encoding="utf-8") as f:
        f.write(json.dumps(datos, ensure_ascii=False) + "\n")
    id_ = datos.get("id", "")
    if datos.get("estado") == "hecho":
        if quitar_de_espera(id_) and not callado:
            print(f"Heimdall · captura escrita y guardada en el vault; sale de la lista de espera.")
    elif datos.get("estado") in ("duda", "devuelto", "rechazado") and datos.get("captura"):
        volver_al_cierre(datos["captura"], str(datos.get("motivo", "")))
        quitar_de_espera(id_)
        if not callado:
            print(f"Heimdall · una captura vuelve al próximo cierre: {str(datos.get('motivo', ''))[:200]}")


def estado():
    enviados = [json.loads(l) for l in ENVIADOS.read_text(encoding="utf-8").splitlines()] if ENVIADOS.exists() else []
    res = {}
    if RESULTADOS.exists():
        for l in RESULTADOS.read_text(encoding="utf-8").splitlines():
            d = json.loads(l)
            res[d.get("id")] = d
    for e in enviados[-30:]:
        r = res.get(e["id"])
        print(f"{e['enviado'][:16]} · {e['tipo']} · {e.get('destino') or ''} · "
              f"{(r or {}).get('estado', 'sin respuesta del iMac')}")


def sin_respuesta(horas=48):
    """Para heimdall_servidor.py: encargos enviados hace más de `horas` sin respuesta del iMac."""
    enviados = [json.loads(l) for l in ENVIADOS.read_text(encoding="utf-8").splitlines()] if ENVIADOS.exists() else []
    hechos = set()
    if RESULTADOS.exists():
        for l in RESULTADOS.read_text(encoding="utf-8").splitlines():
            d = json.loads(l)
            if d.get("estado") not in (None, "espera"):
                hechos.add(d.get("id"))
    viejos = []
    for e in enviados:
        h = (ahora() - datetime.fromisoformat(e["enviado"])).total_seconds() / 3600
        if e["id"] not in hechos and h > horas:
            viejos.append((e, h))
    return viejos


def _leer(ruta):
    return Path(ruta).read_text(encoding="utf-8")


if __name__ == "__main__":
    a = sys.argv[1:]

    def opcion(nombre):
        return a[a.index(nombre) + 1] if nombre in a and a.index(nombre) + 1 < len(a) else None

    try:
        if a[:1] == ["captura"] and len(a) >= 2:
            captura(a[1], opcion("--destino") or "", "--sin-enlaces" in a)
        elif a[:1] == ["crear"]:
            enviar(E.nuevo("crear", "hermes", destino=opcion("--destino"), texto=_leer(opcion("--texto-de")),
                           nota=opcion("--nota")))
        elif a[:1] == ["cambiar"]:
            enviar(E.nuevo("cambiar", "hermes", destino=opcion("--destino"), antes=_leer(opcion("--antes-de")),
                           texto=_leer(opcion("--texto-de")), nota=opcion("--nota")))
        elif a[:1] == ["deshacer"]:
            enviar(E.nuevo("deshacer", "hermes", commit=opcion("--commit")))
        elif a[:1] == ["archivar"]:
            enviar(E.nuevo("archivar", "hermes", destino=opcion("--destino")))
        elif a[:1] == ["estado"]:
            estado()
        elif a[:1] == ["resultado"] and len(a) == 2:
            resultado(json.loads(a[1]))
        else:
            print(__doc__)
    except ValueError as e:
        sys.exit(f"Encargo no válido: {e}")
