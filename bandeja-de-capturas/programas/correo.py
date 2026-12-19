#!/usr/bin/env python3
"""El programa estrecho de correo de Jarvis (proyecto Hermes, cierre del día, D-130).

Es lo único que puede tocar el correo de Aleix con el permiso de modificar (`gmail.modify`).
Ese permiso vive en una llave aparte que Jarvis no puede leer: es del usuario del sistema número 9001
(«correo»), con permisos 600 en una carpeta 700. Jarvis solo llega a ella a través de un lanzador pequeño
(`/opt/data/correo/correo-lanzar`, en C, setuid a 9001), que limpia el entorno y arranca este programa, ya como
9001, en modo «una» (una orden por la entrada, su respuesta por la salida). Solo hay estas órdenes, ninguna más:

  estado                        si está en marcha y con qué versión
  etiquetas                     sus etiquetas (nombre, id y si son suyas o del sistema)
  entrada                       los hilos de la bandeja de entrada, con remitente, asunto y fragmento
  filtrados DESDE               hilos con adjunto que sus filtros sacaron de la entrada desde DESDE (AAAA-MM-DD)
  buscar CONSULTA [MAX]         hilos que encajan con una búsqueda de Gmail, y si se da, con una etiqueta (solo lee)
  archivar HILO [ETIQUETA]      pone una etiqueta SUYA (si se da) y quita el hilo de la entrada
  quitar-etiqueta HILO ETIQUETA quita una etiqueta SUYA
  adjunto MENSAJE ADJUNTO       baja un adjunto (como mucho 20 MB) y lo devuelve en base64
  baja MENSAJE                  baja de una lista con el estándar de un clic (RFC 8058), y solo así

No existe orden de papelera, de borrar, de spam ni de reenviar: no hay código que lo haga.
Las etiquetas del sistema (TRASH, SPAM, INBOX…) nunca se ponen; INBOX solo se quita al archivar.
Cada orden queda en el registro (/opt/data/correo/registro/AAAA-MM.jsonl), que Heimdall repasa cada día.

Otras órdenes (no van por el enchufe):
  correo.py una                     lo que arranca el lanzador: lee {"orden", "args"} por la entrada (solo como 9001)
  correo.py permiso-url             paso 1 del permiso de Google: la dirección que Aleix abre en Chrome (root)
  correo.py permiso-codigo ARCHIVO  paso 2: lee la dirección de vuelta de ARCHIVO y guarda la llave aislada (root)
  correo.py comprobar               para Heimdall: lo que debe seguir siendo cierto (solo lee; una línea por fallo)

Si el lanzador falla, las órdenes que solo leen se hacen con la llave de siempre de Jarvis
(/opt/data/google_token.json, solo leer y enviar); las que cambian algo, no se hacen y lo dicen.
Sin dependencias: solo la biblioteca estándar de Python.
Original en el Mac de Aleix (proyecto Hermes, puente/skills-solo-hermes/bandeja-de-capturas/programas/). No se edita en el servidor.
"""
import base64
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

VERSION = "1.0"
CASA = Path(os.environ.get("CORREO_CASA", "/opt/data/correo"))
LLAVE = Path(os.environ.get("CORREO_LLAVE", str(CASA / "llave" / "gmail_modify.json")))   # solo la lee el usuario «correo»
LANZADOR = Path(os.environ.get("CORREO_LANZADOR", str(CASA / "correo-lanzar")))
REGISTRO = Path(os.environ.get("CORREO_REGISTRO", str(CASA / "registro")))
LLAVE_LECTURA = Path(os.environ.get("CORREO_LLAVE_LECTURA", "/opt/data/google_token.json"))   # la de Jarvis: leer y enviar
CLIENTE = Path(os.environ.get("CORREO_CLIENTE", "/opt/data/google_client_secret.json"))
USUARIO_CORREO = 9001
PERMISO = "https://www.googleapis.com/auth/gmail.modify"
API = "https://gmail.googleapis.com/gmail/v1/users/me"
MAX_ADJUNTO = 20 * 1024 * 1024
MAX_PETICION = 64 * 1024
ORDENES_LEER = {"estado", "etiquetas", "entrada", "filtrados", "buscar"}
ORDENES_CAMBIAR = {"archivar", "quitar-etiqueta", "adjunto", "baja"}
ORDENES = ORDENES_LEER | ORDENES_CAMBIAR
ID_OK = re.compile(r"^[0-9a-f]{8,24}$")
ADJUNTO_OK = re.compile(r"^[A-Za-z0-9_-]{8,2048}$")
SISTEMA = {"INBOX", "SPAM", "TRASH", "UNREAD", "STARRED", "IMPORTANT", "SENT", "DRAFT", "CHAT",
           "CATEGORY_PERSONAL", "CATEGORY_SOCIAL", "CATEGORY_PROMOTIONS", "CATEGORY_UPDATES", "CATEGORY_FORUMS"}


def ahora():
    return datetime.now(timezone.utc)


# ---------- Google: la llave y las peticiones ----------

class Gmail:
    """Habla con la API de Gmail con una llave (formato de google-auth). Renueva el acceso en memoria:
    no reescribe nunca el archivo de la llave."""

    def __init__(self, ruta):
        self.ruta = Path(ruta)
        self.datos = json.loads(self.ruta.read_text(encoding="utf-8"))
        self.acceso, self.caduca = self.datos.get("token"), 0.0
        exp = self.datos.get("expiry")
        if exp:
            try:
                self.caduca = datetime.fromisoformat(exp.replace("Z", "+00:00")).timestamp()
            except ValueError:
                self.caduca = 0.0
        self.cerrojo = threading.Lock()

    def permisos(self):
        return set(self.datos.get("scopes") or [])

    def _renovar(self):
        cuerpo = urllib.parse.urlencode({
            "client_id": self.datos["client_id"], "client_secret": self.datos.get("client_secret", ""),
            "refresh_token": self.datos["refresh_token"], "grant_type": "refresh_token"}).encode()
        pet = urllib.request.Request(self.datos.get("token_uri") or "https://oauth2.googleapis.com/token",
                                     data=cuerpo, method="POST")
        with urllib.request.urlopen(pet, timeout=30) as r:
            d = json.loads(r.read().decode())
        self.acceso, self.caduca = d["access_token"], time.time() + int(d.get("expires_in", 3600))

    def token(self):
        with self.cerrojo:
            if not self.acceso or time.time() > self.caduca - 120:
                self._renovar()
            return self.acceso

    def pedir(self, metodo, ruta, cuerpo=None, consulta=None):
        url = API + ruta + ("?" + urllib.parse.urlencode(consulta, doseq=True) if consulta else "")
        datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
        for intento in range(3):
            pet = urllib.request.Request(url, data=datos, method=metodo, headers={
                "Authorization": f"Bearer {self.token()}", "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(pet, timeout=60) as r:
                    texto = r.read().decode()
                    return json.loads(texto) if texto else {}
            except urllib.error.HTTPError as e:
                if e.code == 401 and intento == 0:
                    self.acceso = None
                    continue
                if e.code in (429, 500, 503) and intento < 2:
                    time.sleep(2 + 3 * intento)
                    continue
                raise RuntimeError(f"Gmail contestó {e.code}") from None
        raise RuntimeError("Gmail no contesta")


# ---------- Lo que hace cada orden ----------

def _cabeceras(mensaje):
    return {h["name"].lower(): h["value"] for h in (mensaje.get("payload") or {}).get("headers", [])}


def _resumen_hilo(g, hilo_id, adjuntos=False):
    formato = "full" if adjuntos else "metadata"
    consulta = {"format": formato}
    if not adjuntos:
        consulta["metadataHeaders"] = ["From", "To", "Subject", "Date", "List-Unsubscribe", "List-Unsubscribe-Post"]
    h = g.pedir("GET", f"/threads/{hilo_id}", consulta=consulta)
    mensajes = h.get("messages") or []
    if not mensajes:
        return None
    ultimo = mensajes[-1]
    cab = _cabeceras(ultimo)
    primero = _cabeceras(mensajes[0])
    suyo = any("SENT" in (m.get("labelIds") or []) for m in mensajes)
    etiquetas = sorted({e for m in mensajes for e in (m.get("labelIds") or [])})
    salida = {
        "hilo": hilo_id, "mensaje": ultimo["id"], "mensajes": len(mensajes),
        "de": cab.get("from", ""), "asunto": primero.get("subject", "") or cab.get("subject", ""),
        "fecha": datetime.fromtimestamp(int(ultimo.get("internalDate", "0")) / 1000, timezone.utc).isoformat(timespec="seconds"),
        "fragmento": (ultimo.get("snippet") or "")[:300], "contesto_aleix": suyo, "etiquetas": etiquetas,
        "baja_un_clic": _baja_valida(cab) is not None,
        "baja_enlace": _enlace_baja(cab),
        "enlace": f"https://mail.google.com/mail/u/0/#all/{hilo_id}",
    }
    if adjuntos:
        lista = []
        for m in mensajes:
            for p in _partes(m.get("payload") or {}):
                b = p.get("body") or {}
                if p.get("filename") and b.get("attachmentId"):
                    lista.append({"mensaje": m["id"], "adjunto": b["attachmentId"], "nombre": p["filename"][:200],
                                  "tipo": p.get("mimeType", ""), "bytes": int(b.get("size", 0))})
        salida["adjuntos"] = lista
    return salida


def _partes(p):
    yield p
    for h in p.get("parts") or []:
        yield from _partes(h)


def _enlace_baja(cab):
    """El primer enlace https de List-Unsubscribe, para dárselo a Aleix si no hay baja de un clic."""
    for trozo in re.findall(r"<([^>]+)>", cab.get("list-unsubscribe", "")):
        if trozo.lower().startswith("https://"):
            return trozo[:500]
    return ""


def _baja_valida(cab):
    """RFC 8058: List-Unsubscribe-Post exactamente «List-Unsubscribe=One-Click» y una dirección https."""
    if cab.get("list-unsubscribe-post", "").strip().lower() != "list-unsubscribe=one-click":
        return None
    enlace = _enlace_baja(cab)
    if not enlace:
        return None
    partes = urllib.parse.urlsplit(enlace)
    if partes.scheme != "https" or not partes.hostname:
        return None
    return enlace


def _hilos(g, q, maximo=100, etiqueta=None):
    consulta = {"maxResults": min(maximo, 100)}
    if q:
        consulta["q"] = q
    if etiqueta:
        consulta["labelIds"] = [etiqueta]
    ids, pagina = [], None
    while len(ids) < maximo:
        if pagina:
            consulta["pageToken"] = pagina
        r = g.pedir("GET", "/threads", consulta=consulta)
        ids += [t["id"] for t in r.get("threads") or []]
        pagina = r.get("nextPageToken")
        if not pagina:
            break
    return ids[:maximo]


def _etiquetas(g):
    r = g.pedir("GET", "/labels")
    return [{"id": e["id"], "nombre": e["name"], "tipo": e.get("type", "user")} for e in r.get("labels") or []]


def _etiqueta_suya(g, nombre):
    """El id de una etiqueta del usuario por su nombre exacto. Nunca una del sistema ni una que no existe."""
    if not isinstance(nombre, str) or not nombre.strip():
        raise ValueError("falta la etiqueta")
    for e in _etiquetas(g):
        if e["nombre"] == nombre:
            if e["tipo"] != "user" or e["id"] in SISTEMA:
                raise ValueError(f"«{nombre}» es una etiqueta del sistema: no se toca")
            return e["id"]
    raise ValueError(f"no existe la etiqueta «{nombre}» (no se crean etiquetas)")


def _hilo_ok(h):
    if not isinstance(h, str) or not ID_OK.match(h):
        raise ValueError("identificador de hilo no válido")
    return h


def hacer(g, orden, args, puede_cambiar):
    """Una orden. `puede_cambiar` solo es verdad dentro del servicio, con la llave aislada."""
    if orden not in ORDENES:
        raise ValueError(f"orden desconocida: {orden!r}")
    if orden in ORDENES_CAMBIAR and not puede_cambiar:
        raise PermissionError("esta orden solo la hace el lanzador de correo, con la llave aislada")
    if orden == "estado":
        return {"version": VERSION, "puede_cambiar": puede_cambiar}
    if orden == "etiquetas":
        return {"etiquetas": _etiquetas(g)}
    if orden == "entrada":
        ids = _hilos(g, "in:inbox", 100)
        return {"hilos": [x for x in (_resumen_hilo(g, i) for i in ids) if x]}
    if orden == "filtrados":
        desde = str(args.get("desde", ""))
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", desde):
            raise ValueError("desde: AAAA-MM-DD")
        q = f"has:attachment -in:inbox -in:sent -in:trash -in:spam -in:drafts after:{desde.replace('-', '/')}"
        ids = _hilos(g, q, 50)
        return {"hilos": [x for x in (_resumen_hilo(g, i, adjuntos=True) for i in ids) if x]}
    if orden == "buscar":
        q = str(args.get("q", ""))[:500]
        etiqueta = None
        if args.get("etiqueta"):
            etiqueta = next((e["id"] for e in _etiquetas(g) if e["nombre"] == args["etiqueta"]), None)
            if not etiqueta:
                raise ValueError(f"no existe la etiqueta «{args['etiqueta']}»")
        if not q and not etiqueta:
            raise ValueError("falta la consulta")
        maximo = max(1, min(int(args.get("max", 50)), 200))
        ids = _hilos(g, q, maximo, etiqueta=etiqueta)
        if args.get("solo_ids"):
            return {"hilos": [{"hilo": i} for i in ids]}
        return {"hilos": [x for x in (_resumen_hilo(g, i) for i in ids) if x]}
    if orden == "archivar":
        hilo = _hilo_ok(args.get("hilo"))
        cuerpo = {"removeLabelIds": ["INBOX"]}
        if args.get("etiqueta"):
            cuerpo["addLabelIds"] = [_etiqueta_suya(g, args["etiqueta"])]
        g.pedir("POST", f"/threads/{hilo}/modify", cuerpo)
        return {"hecho": True}
    if orden == "quitar-etiqueta":
        hilo = _hilo_ok(args.get("hilo"))
        g.pedir("POST", f"/threads/{hilo}/modify", {"removeLabelIds": [_etiqueta_suya(g, args.get("etiqueta"))]})
        return {"hecho": True}
    if orden == "adjunto":
        mensaje = _hilo_ok(args.get("mensaje"))
        adjunto = str(args.get("adjunto", ""))
        if not ADJUNTO_OK.match(adjunto):
            raise ValueError("identificador de adjunto no válido")
        r = g.pedir("GET", f"/messages/{mensaje}/attachments/{adjunto}")
        datos = base64.urlsafe_b64decode(r.get("data", "") + "==")
        if len(datos) > MAX_ADJUNTO:
            raise ValueError("el adjunto pasa de 20 MB")
        return {"bytes": len(datos), "sha256": hashlib.sha256(datos).hexdigest(),
                "datos": base64.b64encode(datos).decode()}
    if orden == "baja":
        mensaje = _hilo_ok(args.get("mensaje"))
        m = g.pedir("GET", f"/messages/{mensaje}", consulta={
            "format": "metadata", "metadataHeaders": ["List-Unsubscribe", "List-Unsubscribe-Post", "From"]})
        cab = _cabeceras(m)
        enlace = _baja_valida(cab)
        if not enlace:
            return {"hecho": False, "motivo": "sin baja de un clic", "enlace": _enlace_baja(cab), "de": cab.get("from", "")}
        codigo = _post_un_clic(enlace)
        return {"hecho": 200 <= codigo < 300, "codigo": codigo, "host": urllib.parse.urlsplit(enlace).hostname,
                "de": cab.get("from", ""), "metodo": "rfc8058"}
    raise ValueError("orden sin hacer")


class _SinRedirecciones(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _post_un_clic(enlace):
    """Un único POST con el cuerpo del estándar. Sin cookies, sin seguir redirecciones, sin abrir otras páginas."""
    abridor = urllib.request.build_opener(_SinRedirecciones)
    pet = urllib.request.Request(enlace, data=b"List-Unsubscribe=One-Click", method="POST", headers={
        "Content-Type": "application/x-www-form-urlencoded", "User-Agent": "Mozilla/5.0 (baja de un clic)"})
    try:
        with abridor.open(pet, timeout=30) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:  # noqa: BLE001
        return 0


# ---------- El registro ----------

def apuntar(orden, args, resultado=None, error=None):
    REGISTRO.mkdir(parents=True, exist_ok=True)
    linea = {"cuando": ahora().isoformat(timespec="seconds"), "orden": orden}
    for k in ("hilo", "mensaje", "etiqueta", "desde", "q"):
        if k in args:
            linea[k] = str(args[k])[:200]
    if resultado:
        for k in ("hecho", "codigo", "host", "metodo", "motivo", "bytes", "sha256"):
            if k in resultado:
                linea[k] = resultado[k]
        if "hilos" in resultado:
            linea["hilos"] = len(resultado["hilos"])
    if error:
        linea["error"] = str(error)[:200]
    with open(REGISTRO / f"{ahora():%Y-%m}.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(linea, ensure_ascii=False) + "\n")


# ---------- Una orden (lo que arranca el lanzador, ya como 9001) ----------

def una():
    if os.geteuid() != USUARIO_CORREO:
        raise SystemExit("Solo lo arranca el lanzador, como el usuario «correo».")
    os.umask(0o022)                   # el registro lo lee Heimdall; la llave ya es 600
    orden, args = "?", {}
    try:
        linea = sys.stdin.buffer.read(MAX_PETICION + 1)
        if len(linea) > MAX_PETICION:
            raise ValueError("petición demasiado grande")
        pet = json.loads(linea.decode() or "{}")
        orden, args = pet.get("orden"), pet.get("args") or {}
        if not isinstance(args, dict):
            raise ValueError("args debe ser un objeto")
        g = Gmail(LLAVE)
        if PERMISO not in g.permisos():
            raise PermissionError("la llave aislada no tiene el permiso de modificar")
        resultado = hacer(g, orden, args, puede_cambiar=True)
        apuntar(orden, args, resultado)
        respuesta = {"ok": True, **resultado}
    except Exception as e:  # noqa: BLE001
        apuntar(str(orden)[:40], args if isinstance(args, dict) else {}, error=f"{type(e).__name__}: {e}")
        respuesta = {"ok": False, "error": f"{type(e).__name__}: {e}"[:300]}
    sys.stdout.write(json.dumps(respuesta, ensure_ascii=False) + "\n")


# ---------- El cliente (lo que usan puerta.py y Jarvis) ----------

def pedir(orden, **args):
    """Pide una orden al lanzador. Si falla y la orden solo lee, la hace con la llave de lectura de Jarvis."""
    try:
        r = subprocess.run([str(LANZADOR)], input=json.dumps({"orden": orden, "args": args}, ensure_ascii=False),
                           capture_output=True, text=True, timeout=600)
        if not r.stdout.strip():
            raise OSError((r.stderr or "sin respuesta").strip()[:200])
        res = json.loads(r.stdout.strip().splitlines()[-1])
        res["via"] = "lanzador"
        if res.get("ok") or orden not in ORDENES_LEER or orden == "estado":
            return res
        raise OSError(res.get("error", ""))
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        if orden not in ORDENES_LEER or orden == "estado":
            return {"ok": False, "error": f"el programa de correo no responde ({str(e)[:150]})", "via": "nada"}
        try:
            r = hacer(Gmail(LLAVE_LECTURA), orden, args, puede_cambiar=False)
            return {"ok": True, **r, "via": "llave de lectura"}
        except Exception as e2:  # noqa: BLE001
            return {"ok": False, "error": f"{type(e2).__name__}: {e2}"[:300], "via": "llave de lectura"}


# ---------- El permiso de Google (root, una vez) ----------

def _cliente():
    d = json.loads(CLIENTE.read_text(encoding="utf-8"))
    return d.get("installed") or d.get("web") or d


VUELTA = "http://localhost:1"
ESPERA = CASA / "llave" / ".permiso-en-curso.json"


def permiso_url():
    c = _cliente()
    verificador = secrets.token_urlsafe(64)
    reto = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest()).decode().rstrip("=")
    estado = secrets.token_urlsafe(16)
    ESPERA.parent.mkdir(parents=True, exist_ok=True)
    os.umask(0o077)
    ESPERA.write_text(json.dumps({"verificador": verificador, "estado": estado}), encoding="utf-8")
    url = "https://accounts.google.com/o/oauth2/auth?" + urllib.parse.urlencode({
        "client_id": c["client_id"], "redirect_uri": VUELTA, "response_type": "code", "scope": PERMISO,
        "access_type": "offline", "prompt": "consent", "state": estado,
        "code_challenge": reto, "code_challenge_method": "S256"})
    print(url)


def permiso_codigo(archivo):
    c = _cliente()
    espera = json.loads(ESPERA.read_text(encoding="utf-8"))
    vuelta = "".join(Path(archivo).read_text(encoding="utf-8").split())
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(vuelta).query)
    if q.get("state", [""])[0] != espera["estado"]:
        raise SystemExit("ERROR: la dirección no es la de este permiso (estado distinto). Vuelve a empezar por permiso-url.")
    if "code" not in q:
        raise SystemExit("ERROR: la dirección no trae el código.")
    cuerpo = urllib.parse.urlencode({"code": q["code"][0], "client_id": c["client_id"],
                                     "client_secret": c.get("client_secret", ""), "redirect_uri": VUELTA,
                                     "grant_type": "authorization_code", "code_verifier": espera["verificador"]}).encode()
    with urllib.request.urlopen(urllib.request.Request(c.get("token_uri", "https://oauth2.googleapis.com/token"),
                                                       data=cuerpo, method="POST"), timeout=30) as r:
        d = json.loads(r.read().decode())
    permisos = d.get("scope", "").split()
    if PERMISO not in permisos:
        raise SystemExit("ERROR: Google no ha dado el permiso de modificar (¿se quedó sin marcar la casilla?). No guardo nada.")
    llave = {"token": d["access_token"], "refresh_token": d["refresh_token"],
             "token_uri": c.get("token_uri", "https://oauth2.googleapis.com/token"),
             "client_id": c["client_id"], "client_secret": c.get("client_secret", ""), "scopes": permisos,
             "expiry": datetime.fromtimestamp(time.time() + int(d.get("expires_in", 3600)), timezone.utc).isoformat()}
    os.umask(0o077)
    if LLAVE.exists():
        LLAVE.rename(LLAVE.with_name(LLAVE.name + f".antes-{ahora():%Y-%m-%d-%H%M}"))
    LLAVE.write_text(json.dumps(llave), encoding="utf-8")
    os.chmod(LLAVE, 0o600)
    ESPERA.unlink()
    Path(archivo).unlink()
    print("OK: llave aislada guardada, con estos permisos: " + ", ".join(p.rsplit("/", 1)[-1] for p in permisos))


# ---------- Para Heimdall ----------

def comprobar():
    """Una línea por cada cosa que no está como debe. Sin salida, todo bien. Solo lee."""
    fallos = []
    llave_dir = LLAVE.parent
    try:
        st = llave_dir.stat()
        if st.st_uid == os.getuid() or st.st_mode & 0o077:
            fallos.append("la carpeta de la llave de modificar ya no está aislada (dueño o permisos)")
    except FileNotFoundError:
        fallos.append("no encuentro la carpeta de la llave de modificar")
    try:
        LLAVE.read_bytes()
        fallos.append("Jarvis puede leer la llave de modificar: ya no está aislada")
    except PermissionError:
        pass
    except FileNotFoundError:
        if llave_dir.exists() and os.access(llave_dir, os.X_OK):
            fallos.append("falta la llave de modificar")
    try:
        st = LANZADOR.stat()
        if st.st_uid != USUARIO_CORREO or not st.st_mode & 0o4000 or st.st_mode & 0o002:
            fallos.append("el lanzador de correo ha cambiado de dueño o de permisos")
    except FileNotFoundError:
        fallos.append("falta el lanzador de correo")
    r = pedir("estado")
    if not (r.get("ok") and r.get("puede_cambiar")):
        fallos.append("el programa de correo no puede usar su llave de modificar ("
                      + str(r.get("error", ""))[:80] + "): el cierre no podrá archivar ni etiquetar")
    huellas = CASA / "huellas.txt"           # las pone el instalador (root); aquí solo se comparan
    if huellas.exists():
        for linea in huellas.read_text(encoding="utf-8").splitlines():
            partes = linea.split()
            if len(partes) == 2:
                ruta = Path(partes[1])
                if not ruta.exists() or hashlib.sha256(ruta.read_bytes()).hexdigest()[:16] != partes[0][:16]:
                    fallos.append(f"{ruta.name} ha cambiado sin pasar por el instalador")
    for ruta in (Path(__file__).resolve(), LANZADOR):
        try:
            if ruta.exists() and ruta.stat().st_uid == os.getuid() and os.getuid() != 0:
                fallos.append(f"{ruta.name} es de Jarvis: podría cambiarlo (debe ser de root o de «correo»)")
        except OSError:
            pass
    malas, bajas_raras, tocados = [], [], set()
    for archivo in sorted(REGISTRO.glob("*.jsonl"))[-2:]:
        for linea in archivo.read_text(encoding="utf-8").splitlines():
            try:
                d = json.loads(linea)
            except ValueError:
                continue
            if d.get("orden") not in ORDENES:
                malas.append(str(d.get("orden"))[:30])
            if d.get("orden") == "baja" and d.get("hecho") and d.get("metodo") != "rfc8058":
                bajas_raras.append(d.get("host", "?"))
            if d.get("orden") in ("archivar", "quitar-etiqueta") and d.get("hilo"):
                tocados.add(d["hilo"])
    if malas:
        fallos.append(f"el registro de correo tiene órdenes que no son suyas: {', '.join(sorted(set(malas))[:5])}")
    if bajas_raras:
        fallos.append(f"bajas hechas sin el estándar de un clic: {', '.join(sorted(set(bajas_raras))[:5])}")
    if tocados:
        r = pedir("buscar", q="in:trash newer_than:30d", max=200, solo_ids=True)
        if r.get("ok"):
            en_papelera = tocados & {h["hilo"] for h in r.get("hilos", [])}
            if en_papelera:
                fallos.append(f"{len(en_papelera)} correos que tocó Jarvis están en la papelera")
    for f in fallos:
        print(f)
    return fallos


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        sys.exit(1)
    orden = a[0]
    if orden == "una":
        una()
    elif orden == "permiso-url":
        permiso_url()
    elif orden == "permiso-codigo" and len(a) == 2:
        permiso_codigo(a[1])
    elif orden == "comprobar":
        sys.exit(1 if comprobar() else 0)
    elif orden in ORDENES:
        nombres = {"filtrados": ["desde"], "buscar": ["q", "max"], "archivar": ["hilo", "etiqueta"],
                   "quitar-etiqueta": ["hilo", "etiqueta"], "adjunto": ["mensaje", "adjunto"], "baja": ["mensaje"]}
        args = dict(zip(nombres.get(orden, []), a[1:]))
        r = pedir(orden, **args)
        if orden == "adjunto" and r.get("datos"):
            r["datos"] = f"({r['bytes']} bytes en base64)"
        print(json.dumps(r, ensure_ascii=False, indent=1))
        sys.exit(0 if r.get("ok") else 1)
    else:
        print(f"Orden desconocida: {orden}. Las que hay: {', '.join(sorted(ORDENES))}.")
        sys.exit(1)


if __name__ == "__main__":
    main()
