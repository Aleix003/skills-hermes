#!/usr/bin/env python3
"""Heimdall-guardián, parte del servidor. Mira y no usa IA. Lo único que cambia: si la voz falla, la reinstala
(solo en /opt/data/voz, con las versiones que funcionan, D-80) y te dice si quedó bien. La prueba de voz usa una carpeta temporal que se borra sola.

Lo lanza una tarea de Hermes en modo --no-agent (como copia-diaria, D-38):
lo que imprime llega por Telegram; si no imprime nada, no llega nada.
- Cada día: calla si todo está bien; si algo falla, lo dice en una línea por fallo.
- Los domingos: además, un resumen de una línea, para que su silencio no se confunda con que está roto.
Nunca lee el valor de una llave: solo nombres de archivo, permisos y fechas.

Desde el 18 dic (versión 5, Heimdall completo): vigila la lista única de puertas (/opt/data/heimdall/puertas.json),
el sello del iMac y los encargos sin hacer, el gasto (aviso 3 días antes de cada cobro), el inventario de llaves,
relanza una vez la copia diaria si falló, y manda su propio sello al iMac (sellos/servidor.json en la bandeja).

Uso: heimdall_servidor.py [--resumen]   (--resumen fuerza el resumen, para probar)
Original en el proyecto Hermes: 02_Material-interno/heimdall/. No se edita en el servidor.
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
from zoneinfo import ZoneInfo
from datetime import datetime, timedelta, timezone
from pathlib import Path

D = Path("/opt/data")
AHORA = datetime.now(timezone.utc)

# Cada cuánto debe haber corrido cada tarea (horas de margen incluidas).
TAREAS = {"vault-cada-hora": 3, "aviso-manana": 26, "aviso-reunion": 2, "copia-diaria": 26, "capturas-recoger": 2}
LLAVES = ["vault_deploy_key", "skills_deploy_key", "bandeja_deploy_key", "copia_deploy_key"]
DIAS_LLAVE_VIEJA = 180
DISCO_LLENO = 85  # por ciento
# Bandeja de capturas (D-68): más de esto en un día, desde una misma IA, es volumen raro.
CAPTURAS_RARO, RECHAZOS_RARO = 25, 10
NOTAS_RARO, NOTAS_SILENCIO_H, PREPARAR_RETRASO_H = 120, 48, 6   # el iPhone manda muchas más (D-73)

HEIMDALL = D / "heimdall"
PUERTAS, GASTOS, INVENTARIO = HEIMDALL / "puertas.json", HEIMDALL / "gastos.json", HEIMDALL / "llaves.json"
SELLO_IMAC = HEIMDALL / "sello-imac.json"
BANDEJA = D / "bandeja"
fallos, bien, avisos = [], [], []
LINEA_SALUD = []


def leer_json(p, defecto):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defecto


def horas_desde(iso):
    t = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return (AHORA - t).total_seconds() / 3600


def mirar(nombre, funcion):
    """Una comprobación que se rompe cuenta como fallo, no tumba las demás."""
    try:
        funcion()
    except Exception as e:  # noqa: BLE001
        fallos.append(f"{nombre}: no pude comprobarlo ({type(e).__name__}).")


def copia_del_servidor():
    carpeta = D / "copia"
    salida = subprocess.run(
        ["git", "-c", f"safe.directory={carpeta}", "-C", str(carpeta), "log", "-1", "--format=%cI"],
        capture_output=True, text=True, timeout=30, check=True).stdout.strip()
    ultima = datetime.fromisoformat(salida)
    horas = (AHORA - ultima).total_seconds() / 3600
    if horas > 50:  # la copia solo se guarda si algo cambió; dos días sin cambios es raro
        fallos.append(f"Copia del servidor: la última es del {ultima:%d/%m}, hace {horas / 24:.0f} días.")
    else:
        bien.append(f"copia del {ultima:%d/%m}")


def tareas_programadas():
    lista_puertas = leer_json(PUERTAS, {}).get("puertas", [])
    tareas = {p["señal"]["tarea"]: p["horas"] for p in lista_puertas if "tarea" in p.get("señal", {})} or TAREAS
    datos = json.loads((D / "cron/jobs.json").read_text())
    lista = datos.get("jobs", datos) if isinstance(datos, dict) else datos
    if isinstance(lista, dict):
        lista = list(lista.values())
    vistas = {t.get("name"): t for t in lista if isinstance(t, dict)}
    for nombre, margen in tareas.items():
        t = vistas.get(nombre)
        if t is None:
            fallos.append(f"Tarea «{nombre}»: ya no existe.")
            continue
        if not t.get("enabled", True):
            fallos.append(f"Tarea «{nombre}»: está desactivada.")
            continue
        if t.get("last_status") not in (None, "ok"):
            fallos.append(f"Tarea «{nombre}»: su última vez falló ({t.get('last_status')}).")
        vez = t.get("last_run_at")
        if vez and AHORA - datetime.fromisoformat(vez) > timedelta(hours=margen):
            fallos.append(f"Tarea «{nombre}»: no corre desde el {datetime.fromisoformat(vez):%d/%m %H:%M}.")
    if not any(f.startswith("Tarea") for f in fallos):
        bien.append(f"{len(tareas)} tareas al día")


def llaves():
    for nombre in LLAVES:
        archivo = D / "ssh" / nombre
        if not archivo.exists():
            fallos.append(f"Llave «{nombre}»: falta el archivo.")
            continue
        info = archivo.stat()
        if info.st_mode & 0o077:
            fallos.append(f"Llave «{nombre}»: la pueden leer otros usuarios del servidor.")
        dias = (AHORA.timestamp() - info.st_mtime) / 86400
        if dias > DIAS_LLAVE_VIEJA and AHORA.weekday() == 6:  # solo lo recuerda en el resumen del domingo
            fallos.append(f"Llave «{nombre}»: tiene {dias:.0f} días; toca renovarla.")
    if not any(f.startswith("Llave") for f in fallos):
        bien.append(f"{len(LLAVES)} llaves en su sitio")


def disco():
    uso = shutil.disk_usage(D)
    pct = uso.used * 100 // uso.total
    if pct >= DISCO_LLENO:
        fallos.append(f"Disco del servidor: al {pct} %.")
    else:
        bien.append(f"disco al {pct} %")


def respaldo():
    r = subprocess.run(["hermes", "fallback", "check"], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        fallos.append("Respaldo de Claude: no está listo; si ChatGPT se queda sin cupo, Hermes se para.")
    else:
        bien.append("respaldo listo")


VOZ = D / "voz"


def probar_voz():
    """None si habla y entiende; si no, qué falla, en palabras de Aleix."""
    if not glob.glob(str(D / "cache/piper-voices/*.onnx")):
        return "falta el archivo de la voz"
    # Prueba real (D-55 y D-80): habla una frase y la vuelve a oír con el mismo oído que usa Hermes.
    with tempfile.TemporaryDirectory() as tmp:
        texto, audio, oido = (os.path.join(tmp, n) for n in ("p.txt", "p.ogg", "p-oido.txt"))
        Path(texto).write_text("Prueba de voz de Heimdall.\n")
        habla = subprocess.run(["sh", str(VOZ / "piper48.sh"), texto, audio], capture_output=True, timeout=120)
        if habla.returncode != 0 or not os.path.exists(audio) or os.path.getsize(audio) < 1000:
            return "Hermes no consigue hablar"
        oye = subprocess.run(["sh", str(VOZ / "oir.sh"), audio, oido, "es"], capture_output=True, timeout=300)
        leido = Path(oido).read_text(encoding="utf-8").lower() if os.path.exists(oido) else ""
        if oye.returncode != 0 or not any(p in leido for p in ("prueb", "voz", "heimdall")):
            return "Hermes no consigue entender un audio; no entenderá tus notas de voz"
    return None


def voz():
    fallo = probar_voz()
    if not fallo:
        bien.append("voz probada")
        return
    if fallo == "falta el archivo de la voz":
        fallos.append("Voz: falta el archivo de la voz (/opt/data/cache/piper-voices); no lo puedo reponer solo.")
        return
    # Se repara sola (D-80): reinstala la voz propia de /opt/data/voz con las versiones que funcionan.
    try:
        r = subprocess.run(["sh", str(VOZ / "instalar_voz.sh")], capture_output=True, text=True, timeout=1200)
        reinstalada = r.returncode == 0
    except subprocess.TimeoutExpired:
        reinstalada = False
    despues = probar_voz() if reinstalada else fallo
    if despues:
        fallos.append(f"Voz: {fallo}. Intenté reinstalarla sola y no quedó bien ({despues}); hay que mirarla.")
    else:
        avisos.append(f"Voz: se había roto ({fallo}). La he reinstalado sola y ya funciona.")
        bien.append("voz reparada")


def capturas():
    """La puerta única de captura (D-68): el buzón responde, la recogida está al día, el volumen es normal."""
    base = D / "puerta"
    cfg = json.loads((base / "config.json").read_text())
    import urllib.request
    with urllib.request.urlopen(urllib.request.Request(cfg["buzon"].rstrip("/") + "/salud",
                                headers={"User-Agent": "heimdall"}), timeout=30) as r:
        if r.read().strip() != b"ok":
            fallos.append("Bandeja de capturas: el buzón no contesta bien; tus IAs no podrán guardar.")
            return
    estado = json.loads((base / ".estado_recogida.json").read_text())
    ultimo = estado.get("ultimo_ok")
    if not ultimo or AHORA - datetime.fromisoformat(ultimo) > timedelta(hours=2):
        fallos.append("Bandeja de capturas: no recoge del buzón desde "
                      + (f"el {datetime.fromisoformat(ultimo):%d/%m %H:%M}." if ultimo else "nunca."))
    ayer = (AHORA - timedelta(days=1)).strftime("%Y-%m-%d")
    cuenta = {}
    ultima_nota = None
    for archivo in (base / "registro").glob("*.jsonl"):
        for linea in archivo.read_text().splitlines():
            try:
                d = json.loads(linea)
            except ValueError:
                continue
            if d.get("origen") == "notas" and d.get("accion") == "guardada":
                ultima_nota = max(ultima_nota or "", str(d.get("cuando", "")))
            if str(d.get("cuando", "")).startswith(ayer):
                clave = (d.get("origen", "-"), d.get("accion"))
                cuenta[clave] = cuenta.get(clave, 0) + 1
    for (origen, accion), n in sorted(cuenta.items()):
        if accion == "guardada" and n > (NOTAS_RARO if origen == "notas" else CAPTURAS_RARO):
            fallos.append(f"Bandeja de capturas: volumen raro, {n} capturas ayer desde «{origen}».")
        if accion == "rechazada" and n > RECHAZOS_RARO:
            fallos.append(f"Bandeja de capturas: {n} intentos rechazados ayer desde «{origen}».")
    # El puente de notas (D-73 y D-80, ahora desde el iMac): si ya mandó alguna vez, avisar tras 48 h sin nada.
    if ultima_nota and AHORA - datetime.fromisoformat(ultima_nota) > timedelta(hours=NOTAS_SILENCIO_H):
        fallos.append(f"Bandeja de capturas: no llega nada de tus notas desde el "
                      f"{datetime.fromisoformat(ultima_nota).astimezone(ZoneInfo('Europe/Madrid')):%d/%m %H:%M}. "
                      "Mira que el iMac esté encendido (lo manda «Notas de Hermes»).")
    # La preparación (D-73): solo si ya está en marcha (existe la carpeta de fichas).
    fichas = base / "fichas"
    if fichas.exists():
        retrasadas = 0
        for archivo in (D / "capturas").glob("*/2*.json"):
            try:
                c = json.loads(archivo.read_text())
            except ValueError:
                continue
            if (c.get("estado") == "nueva" and not (fichas / archivo.parent.name / archivo.name).exists()
                    and AHORA - datetime.fromisoformat(c["llegada"]) > timedelta(hours=PREPARAR_RETRASO_H)):
                retrasadas += 1
        if retrasadas:
            fallos.append(f"Bandeja de capturas: {retrasadas} capturas llevan más de {PREPARAR_RETRASO_H} h sin preparar.")
    if not any(f.startswith("Bandeja de capturas") for f in fallos):
        guardadas = sum(n for (o, a), n in cuenta.items() if a == "guardada")
        bien.append(f"bandeja de capturas al día ({guardadas} ayer)")


def puertas():
    """La lista única de puertas (diseño, «Vigilante de las puertas»): cada una deja una señal con la hora cada vez
    que funciona; aviso cuando falta más de lo que toca a su ritmo. Las tareas las mira tareas_programadas()."""
    lista = leer_json(PUERTAS, None)
    if lista is None:
        fallos.append("Puertas: no encuentro la lista de puertas.")
        return
    imac = leer_json(SELLO_IMAC, {}).get("señales", {})
    calladas = 0
    for p in lista.get("puertas", []):
        s, horas, cuando = p.get("señal", {}), p.get("horas", 26), None
        if "tarea" in s:
            continue
        try:
            if "archivo" in s:
                rutas = glob.glob(s["archivo"])
                cuando = max((os.path.getmtime(r) for r in rutas), default=None)
                cuando = datetime.fromtimestamp(cuando, timezone.utc).isoformat() if cuando else None
            elif "imac" in s:
                cuando = imac.get(s["imac"])
            elif "mcp" in s:
                # Las sesiones de los conectores: una consulta de prueba a cada uno; la señal es que sale bien.
                malos = []
                for nombre in s["mcp"]:
                    r = subprocess.run(["hermes", "mcp", "test", nombre], capture_output=True, text=True, timeout=90)
                    if r.returncode != 0 or "connected" not in (r.stdout + r.stderr).lower():
                        malos.append(nombre)
                if malos:
                    fallos.append(f"Puerta «{p['nombre']}»: no conecta con {', '.join(malos)} (¿hay que volver a iniciar sesión?).")
                    calladas += 1
                    continue
                cuando = AHORA.isoformat()
            elif "sello_imac" in s:
                cuando = leer_json(SELLO_IMAC, {}).get("cuando")
        except Exception:  # noqa: BLE001
            cuando = None
        if not cuando:
            fallos.append(f"Puerta «{p['nombre']}»: no tiene señal todavía.")
            calladas += 1
        elif horas_desde(cuando) > horas:
            fallos.append(f"Puerta «{p['nombre']}»: sin señal desde hace {horas_desde(cuando):.0f} h (toca cada {horas} h).")
            calladas += 1
    if not calladas:
        bien.append(f"{len(lista.get('puertas', []))} puertas con señal")


def complementos():
    """Los complementos de Hermes de la lista: sus archivos, que estén activados y que el gateway diga que funcionan."""
    import hashlib
    import re
    datos = leer_json(HEIMDALL / "complementos.json", None)
    if not datos:
        return
    config = (D / "config.yaml").read_text(encoding="utf-8")
    registros = sorted(glob.glob(datos.get("registro_gateway", "")), key=os.path.getmtime)
    registro = Path(registros[-1]).read_text(encoding="utf-8", errors="ignore")[-400_000:] if registros else ""
    for c in datos.get("complementos", []):
        malo = None
        for ruta, huella in (c.get("archivos") or {}).items():
            if not os.path.exists(ruta):
                malo = f"falta {os.path.basename(ruta)}"
            elif huella and not hashlib.sha256(Path(ruta).read_bytes()).hexdigest().startswith(huella):
                malo = f"{os.path.basename(ruta)} ha cambiado"
        if not malo and not re.search(r"(?m)^\s*-\s*" + re.escape(c["nombre"]) + r"\s*$", config):
            malo = "no está activado en la configuración"
        if not malo and registro:
            ultimo_activo = registro.rfind(c["activo"])
            fallos_log = [m.start() for m in re.finditer(c["fallo"], registro)]
            if fallos_log and fallos_log[-1] > ultimo_activo:
                malo = "el gateway dice que no tiene efecto (¿una actualización de Hermes?)"
            elif ultimo_activo < 0:
                malo = "el gateway no dice que esté activo"
        if malo:
            fallos.append(f"Complemento «{c['nombre']}» ({c['para'].lower()}): {malo}. {c.get('si_falla', '')}")
    if not any(f.startswith("Complemento") for f in fallos):
        bien.append(f"{len(datos.get('complementos', []))} complementos bien")


def imac():
    """Los dos puestos se vigilan entre sí: el servidor avisa si el iMac deja de recoger encargos."""
    sello = leer_json(SELLO_IMAC, None)
    if not sello:
        fallos.append("Heimdall en el iMac: no ha mandado nunca su sello.")
    elif horas_desde(sello["cuando"]) > 36:
        fallos.append(f"Heimdall en el iMac: sin sello desde hace {horas_desde(sello['cuando']):.0f} h; "
                      "los encargos para el vault no se están haciendo (¿iMac apagado?).")
    else:
        bien.append("iMac con sello")
    sys.path.insert(0, str(HEIMDALL))
    try:
        import encargos
        for e, h in encargos.sin_respuesta(48):
            fallos.append(f"Encargo para el vault sin hacer desde hace {h:.0f} h: {e['tipo']} {e.get('destino') or ''}.")
    except ImportError:
        pass


def salud_vault():
    """La línea de salud del vault en el resumen del domingo (repaso semanal del iMac, encargo de los repasos):
    enlaces rotos, notas sueltas, repetidas y contradicciones abiertas, y si suben o bajan frente a la semana anterior.
    Va siempre los domingos, también cuando todo está en orden."""
    if AHORA.astimezone().weekday() != 6 and "--resumen" not in sys.argv:
        return
    s = (leer_json(SELLO_IMAC, {}) or {}).get("salud_vault")
    if not s or not s.get("cifras"):
        LINEA_SALUD.append("Heimdall · Salud del vault: aún no hay repaso semanal.")
        return
    if horas_desde(s["cuando"]) > 8 * 24:
        fallos.append(f"Repaso semanal del vault: el último es de hace {horas_desde(s['cuando']) / 24:.0f} días.")
    c, a = s["cifras"], s.get("anterior") or {}

    def cifra(clave, nombre):
        n = c.get(clave, 0)
        if clave not in a:
            return f"{n} {nombre}"
        d = n - a[clave]
        return f"{n} {nombre} ({'igual' if d == 0 else ('+' if d > 0 else '') + str(d)})"
    partes = [cifra("enlaces_rotos", "enlaces rotos"), cifra("sueltas", "notas sueltas"),
              cifra("repetidas", "notas repetidas")]
    partes.append(f"{s['contradicciones']} contradicciones abiertas" if s.get("contradicciones") is not None
                  else "contradicciones: aún sin repaso del mes")
    LINEA_SALUD.append("Heimdall · Salud del vault: " + ", ".join(partes) + ".")


def gasto():
    """Aviso 3 días antes de cada cobro, con su cifra y si se renueva solo. La fecha pasada avanza sola."""
    datos = leer_json(GASTOS, None)
    if datos is None:
        return
    hoy = AHORA.astimezone(ZoneInfo("Europe/Madrid")).date()
    cambiado, sin_fecha = False, []
    for g in datos.get("gastos", []):
        if not g.get("proximo"):
            sin_fecha.append(g["nombre"])
            continue
        prox = datetime.fromisoformat(g["proximo"]).date()
        while prox < hoy and g.get("cada") in ("mes", "año"):
            prox = (prox.replace(year=prox.year + 1) if g["cada"] == "año" else
                    prox.replace(year=prox.year + (prox.month // 12), month=prox.month % 12 + 1))
            g["proximo"], cambiado = prox.isoformat(), True
        dias = (prox - hoy).days
        if dias == 3:
            avisos.append(f"Gasto: el {prox:%d/%m} se cobra {g['nombre']}, {g.get('cifra', '¿cifra?')}"
                          f"{', se renueva solo' if g.get('renueva_solo') else ''}. Si no lo quieres, es el momento.")
    if cambiado:
        tmp = GASTOS.with_suffix(".tmp")
        tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, GASTOS)
    if sin_fecha and AHORA.weekday() == 6:
        fallos.append("Gasto: no sé cuándo se cobra " + ", ".join(sin_fecha) + "; dímelo para avisarte antes.")
    bien.append(f"{len(datos.get('gastos', []))} gastos vigilados")


def inventario():
    """Cada llave del servidor y cada dirección de captura tiene que estar en el inventario (y al revés)."""
    inv = leer_json(INVENTARIO, None)
    if inv is None:
        fallos.append("Llaves: no encuentro el inventario.")
        return
    nombres = {l["nombre"] for l in inv.get("llaves", [])}
    reales = {p.name for p in (D / "ssh").glob("*") if p.is_file() and not p.name.endswith(".pub")
              and p.name not in ("known_hosts", "config")}
    reales |= {f"captura:{n}" for n in leer_json(D / "puerta/llaves.json", {})}
    for n in sorted(reales - nombres):
        fallos.append(f"Llaves: «{n}» no está en el inventario.")
    for l in inv.get("llaves", []):
        if l.get("donde", "").startswith("servidor") and l["nombre"] not in reales:
            fallos.append(f"Llaves: el inventario dice que «{l['nombre']}» está en el servidor y no está.")
    if not any(f.startswith("Llaves") for f in fallos):
        bien.append(f"inventario de {len(nombres)} llaves al día")


def trato():
    """El bloque común «Cómo hablarle a Aleix» de Jarvis tiene que ser idéntico al original (regla del 18 dic)."""
    prog = D / "skills-aleix/bandeja-de-capturas/programas/montar_comun.py"
    if not prog.exists():
        return
    r = subprocess.run([sys.executable, str(prog), str(D / "SOUL.md"), "--comprobar"], capture_output=True, text=True,
                       timeout=30)
    if r.returncode != 0:
        fallos.append("Jarvis: su forma de hablarte no coincide con el bloque común; hay que volver a montarlo.")
    else:
        bien.append("Jarvis habla como el bloque común")


def relanzar_copia():
    """Si la copia diaria falló, la relanza una vez y dice cómo quedó."""
    datos = json.loads((D / "cron/jobs.json").read_text())
    lista = datos.get("jobs", datos) if isinstance(datos, dict) else datos
    lista = list(lista.values()) if isinstance(lista, dict) else lista
    t = next((x for x in lista if isinstance(x, dict) and x.get("name") == "copia-diaria"), None)
    if not t or t.get("last_status") in (None, "ok"):
        return
    guion = t.get("script") or t.get("command")
    if not guion:
        fallos.append("Copia diaria: falló y no sé relanzarla sola.")
        return
    r = subprocess.run(guion if isinstance(guion, list) else ["sh", "-c", guion], capture_output=True, text=True,
                       timeout=900)
    if r.returncode == 0:
        avisos.append("Copia diaria: había fallado; la he relanzado y ha ido bien.")
    else:
        fallos.append("Copia diaria: falló y al relanzarla volvió a fallar; hay que mirarla.")


def sellar():
    """El sello diario al iMac (segundo aviso): el resultado de esta ronda. Si el iMac pasa 36 h sin él, avisa."""
    carpeta = BANDEJA / "sellos"
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "servidor.json").write_text(json.dumps({"cuando": AHORA.isoformat(timespec="seconds"),
                                                      "fallos": fallos, "bien": bien}, ensure_ascii=False), encoding="utf-8")
    g = ["git", "-C", str(BANDEJA)]
    subprocess.run(g + ["add", "sellos/servidor.json"], capture_output=True, timeout=60)
    subprocess.run(g + ["-c", "user.name=Heimdall", "-c", "user.email=heimdall@localhost", "commit", "-q", "-m",
                        "Sello del servidor"], capture_output=True, timeout=60)
    r = subprocess.run(g + ["push", "-q", "origin", "HEAD:main"], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        fallos.append("Sello al iMac: no pude subirlo; mañana el iMac avisará si sigue así.")


mirar("Copia del servidor", copia_del_servidor)
mirar("Tareas programadas", tareas_programadas)
mirar("Llaves", llaves)
mirar("Disco", disco)
mirar("Respaldo", respaldo)
mirar("Voz", voz)
mirar("Bandeja de capturas", capturas)
mirar("Relanzar la copia", relanzar_copia)
mirar("Puertas", puertas)
mirar("Complementos", complementos)
mirar("Heimdall en el iMac", imac)
mirar("Salud del vault", salud_vault)
mirar("Gasto", gasto)
mirar("Inventario de llaves", inventario)
mirar("Trato con Aleix", trato)
mirar("Sello al iMac", sellar)

dicho = [f"⚠️ Heimdall · {f}" for f in fallos] + [f"🔧 Heimdall · {a}" for a in avisos]
if not fallos and ("--resumen" in sys.argv or AHORA.astimezone().weekday() == 6):
    dicho.append("Heimdall · Semana en orden: " + ", ".join(bien) + ".")
dicho += LINEA_SALUD
for linea in dicho:
    print(linea)
if dicho and "--resumen" not in sys.argv:
    # Copia para que Jarvis pueda leer lo que Heimdall le dijo a Aleix (D-133). Si falla, no cambia el aviso.
    try:
        sys.path.insert(0, "/opt/data/puerta")
        import puerta
        puerta.guardar_informe("servidor", "\n".join(dicho))
    except Exception:  # noqa: BLE001
        pass
sys.exit(1 if fallos else 0)
