"""Modo televisión: al conectar una tele o un monitor (HDMI / DisplayPort, también por USB-C) se
apaga la pantalla de la consola y la imagen sale solo por la tele, a 1080p (o 720p, según Ajustes →
«Modo televisión»). Al desconectarla vuelve la pantalla de la consola. El sonido también pasa a la
tele y vuelve a los altavoces.

Corre dentro de la sesión gráfica (lo arranca arcadia-sesion) como el usuario de Arcadia. Mira cada
segundo /sys/class/drm (no cuesta nada) y solo cuando algo cambia consulta xrandr. Deja el resultado
en ~/.cache/arcadia/pantalla.json para que la interfaz rehaga su ventana al nuevo tamaño.

Uso:  python3 -m arcadia.pantallas            (vigilar)
      python3 -m arcadia.pantallas --aplicar  (aplicar una vez y salir)
      python3 -m arcadia.pantallas --estado   (mostrar salidas y modos)
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time

HOME = os.path.expanduser("~")
DATOS_JSON = os.path.join(HOME, ".local", "share", "arcadia", "datos.json")
ESTADO = os.path.join(HOME, ".cache", "arcadia", "pantalla.json")

CALIDADES = ("1080", "720", "apagado")
NOMBRES = {"1080": "1080p", "720": "720p", "apagado": "Apagado"}
OBJETIVO = {"1080": (1920, 1080), "720": (1280, 720)}
INTERNAS = ("eDP", "LVDS", "DSI")


def calidad():
    """Ajuste elegido en la interfaz (datos.json → ajustes.modo_tv); por defecto 1080p."""
    try:
        with open(DATOS_JSON) as f:
            v = json.load(f).get("ajustes", {}).get("modo_tv", "1080")
    except (OSError, ValueError, AttributeError):
        v = "1080"
    return v if v in CALIDADES else "1080"


def tiene_pantalla_propia():
    """¿Es una consola portátil (pantalla interna)? En el NUC no hay modo televisión: la tele es todo."""
    return any(os.path.basename(c).split("-", 1)[1].startswith(INTERNAS)
               for c in glob.glob("/sys/class/drm/card*-*"))


def firma_conectores():
    """Estado de los conectores externos según el núcleo: cambia al enchufar o desenchufar."""
    f = []
    for c in sorted(glob.glob("/sys/class/drm/card*-*")):
        nombre = os.path.basename(c).split("-", 1)[1]
        if nombre.startswith(INTERNAS) or nombre.startswith("Writeback"):
            continue
        try:
            with open(os.path.join(c, "status")) as fh:
                f.append((nombre, fh.read().strip()))
        except OSError:
            pass
    return tuple(f)


def salidas():
    """Salidas de xrandr: {nombre: {conectada, activa, interna, modos: [(w, h, [frecuencias])], preferido}}."""
    r = subprocess.run(["xrandr", "--query"], capture_output=True, text=True, timeout=15)
    res, actual = {}, None
    for linea in r.stdout.splitlines():
        m = re.match(r"^(\S+) (connected|disconnected)( primary)?( (\d+)x(\d+)\+\d+\+\d+)?", linea)
        if m:
            actual = {"conectada": m.group(2) == "connected", "activa": bool(m.group(4)),
                      "interna": m.group(1).startswith(INTERNAS), "modos": [], "preferido": None}
            res[m.group(1)] = actual
            continue
        m = re.match(r"^\s+(\d+)x(\d+)i?\s+(.*)$", linea)
        if m and actual is not None:
            if linea.split()[0].endswith("i"):  # entrelazado (1080i): no sirve
                continue
            w, h = int(m.group(1)), int(m.group(2))
            frec = []
            for t in m.group(3).split():
                n = re.match(r"^(\d+\.\d+)", t)
                if n:
                    frec.append(n.group(1))
                    if "+" in t and actual["preferido"] is None:
                        actual["preferido"] = (w, h)
            actual["modos"].append((w, h, frec))
    return res


def _mejor_frecuencia(frec):
    """La más cercana a 60 Hz (las teles dan 60, 59.94, 50, 30, 24…)."""
    return min(frec, key=lambda f: abs(float(f) - 60.0)) if frec else None


def elegir_modo(salida, cal):
    """(w, h, frecuencia) para la tele: 1080p o 720p; si no la acepta, la otra; si no, la suya."""
    modos = salida["modos"]
    orden = [OBJETIVO[cal]] + [v for k, v in OBJETIVO.items() if k != cal]
    for w, h in orden:
        frec = [f for mw, mh, fs in modos if (mw, mh) == (w, h) for f in fs]
        if frec:
            return w, h, _mejor_frecuencia(frec)
    if salida["preferido"]:
        w, h = salida["preferido"]
        frec = [f for mw, mh, fs in modos if (mw, mh) == (w, h) for f in fs]
        return w, h, _mejor_frecuencia(frec)
    if modos:
        w, h, fs = modos[0]
        return w, h, _mejor_frecuencia(fs)
    return None


def aplicar(cal=None, hilo=True):
    """Pone la tele o la pantalla de la consola según lo conectado. Devuelve el estado aplicado."""
    cal = cal or calidad()
    s = salidas()
    interna = next((n for n, v in s.items() if v["interna"]), None)
    externa = next((n for n, v in s.items() if v["conectada"] and not v["interna"] and v["modos"]), None)
    modo = elegir_modo(s[externa], cal) if externa and cal != "apagado" else None
    if modo:
        w, h, frec = modo
        # --fb: sin él xrandr deja la pantalla virtual en 1920x1200 y la interfaz quedaría cortada
        cmd = ["xrandr", "--fb", "%dx%d" % (w, h), "--output", externa, "--mode", "%dx%d" % (w, h)]
        if frec:
            cmd += ["--rate", frec]
        cmd += ["--pos", "0x0", "--primary"]
        for n in s:
            if n != externa:
                cmd += ["--output", n, "--off"]
        estado = {"tv": True, "salida": externa, "w": w, "h": h, "hz": frec}
    elif interna:
        cmd = ["xrandr"]
        if s[interna]["preferido"]:
            cmd += ["--fb", "%dx%d" % s[interna]["preferido"]]
        cmd += ["--output", interna, "--auto", "--pos", "0x0", "--primary"]
        for n in s:
            if n != interna:
                cmd += ["--output", n, "--off"]
        estado = {"tv": False, "salida": interna}
    else:  # sin pantalla propia (el NUC): no se toca nada, la tele es su única pantalla
        return None
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    if r.returncode != 0:
        print("xrandr falló:", " ".join(cmd), r.stderr.strip(), file=sys.stderr, flush=True)
    geo = tamano_raiz()
    if geo:
        estado["w"], estado["h"] = geo
    estado["fecha"] = time.time()
    try:
        os.makedirs(os.path.dirname(ESTADO), exist_ok=True)
        tmp = ESTADO + ".tmp"
        with open(tmp, "w") as f:
            json.dump(estado, f)
        os.replace(tmp, ESTADO)
    except OSError:
        pass
    tactil(not estado["tv"])
    if hilo:
        threading.Thread(target=sonido_a, args=(estado["tv"],), daemon=True).start()
    else:
        sonido_a(estado["tv"])
    print(time.strftime("%H:%M:%S"), "pantalla:", estado, flush=True)
    return estado


def tactil(activo):
    """Con la pantalla de la consola apagada, tocarla no debe tocar la tele (como la Switch en el dock)."""
    if not shutil.which("xinput"):
        return
    try:
        r = subprocess.run(["xinput", "list", "--name-only"], capture_output=True, text=True, timeout=5)
        for nombre in r.stdout.splitlines():
            n = nombre.strip().lstrip("∼~ ").strip()  # los desactivados salen como «∼ nombre»
            # la pantalla táctil (NVTK… en la Legion Go S), no el touchpad del mando, que sigue sirviendo
            if ("touch" in n.lower() and "touchpad" not in n.lower()) or n.startswith("NVTK"):
                subprocess.run(["xinput", "enable" if activo else "disable", n], capture_output=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        pass


def estado():
    try:
        with open(ESTADO) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def modo_dock():
    """Como la Switch: en la tele, modo «dock» (1080p); en la pantalla de la consola, portátil.
    Sin pantalla propia (el NUC, siempre en la tele) también dock."""
    e = estado()
    return True if e is None else bool(e.get("tv"))


def tamano_raiz():
    r = subprocess.run(["xrandr", "--current"], capture_output=True, text=True, timeout=10)
    m = re.search(r"current (\d+) x (\d+)", r.stdout)
    return (int(m.group(1)), int(m.group(2))) if m else None


# ---- sonido ----
def _sumideros():
    """[(id, nombre)] de las salidas de sonido de PipeWire (wpctl status, sección Audio → Sinks)."""
    try:
        r = subprocess.run(["wpctl", "status"], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return []
    res, audio, dentro = [], False, False
    for linea in r.stdout.splitlines():
        if linea.strip() in ("Audio", "Video", "Settings"):
            audio = linea.strip() == "Audio"
            dentro = False
            continue
        if not audio:
            continue
        if "Sinks:" in linea:
            dentro = True
            continue
        if dentro:
            m = re.search(r"(\*)?\s+(\d+)\.\s+(.+?)\s+\[vol", linea)
            if m:
                res.append((m.group(2), m.group(3), bool(m.group(1))))
            elif re.search(r"[├└]─", linea):
                dentro = False
    return res


def _es_tele(nombre):
    n = nombre.lower()
    return "hdmi" in n or "displayport" in n or "radeon" in n


def sonido_a(tele, espera=15):
    """Pone como salida de sonido la tele (al conectarla puede tardar unos segundos en aparecer) o,
    al volver a la consola, los altavoces (solo si el sonido seguía yendo a la tele: unos auriculares
    Bluetooth elegidos se respetan)."""
    fin = time.monotonic() + (espera if tele else 3)
    while time.monotonic() < fin:
        s = _sumideros()
        if not tele and not any(d and _es_tele(n) for _, n, d in s):
            return True
        cand = [i for i, n, _ in s if _es_tele(n) == tele]
        if cand:
            subprocess.run(["wpctl", "set-default", cand[0]], capture_output=True, timeout=5)
            return True
        time.sleep(1)
    return False


def vigilar():
    if not tiene_pantalla_propia():
        return
    ultima = None
    while True:
        try:
            clave = (firma_conectores(), calidad())
            if clave != ultima:
                if ultima is not None:
                    time.sleep(1.5)  # que la tele termine de presentarse (EDID) antes de preguntar
                    clave = (firma_conectores(), calidad())
                ultima = clave
                aplicar(clave[1])
        except Exception as e:  # nunca dejar de vigilar
            print("error:", repr(e), file=sys.stderr, flush=True)
        time.sleep(1)


def main():
    if "--estado" in sys.argv:
        for n, v in salidas().items():
            print(n, "conectada" if v["conectada"] else "-", "activa" if v["activa"] else "",
                  "interna" if v["interna"] else "", v["preferido"],
                  ["%dx%d" % (w, h) for w, h, _ in v["modos"]][:8])
        print("calidad:", calidad(), "raíz:", tamano_raiz())
    elif "--aplicar" in sys.argv:
        aplicar(hilo=False)
    else:
        vigilar()


if __name__ == "__main__":
    main()
