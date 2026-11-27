"""PlayStation 3 con RPCS3, programa aparte de RetroArch.

Se instala y se actualiza desde Ajustes → RPCS3 (o por SSH con «arcadia-rpcs3»), sin root, en
~/.local/share/arcadia/rpcs3/versiones/<versión>; «app» es un enlace a la versión en uso y se conserva
la anterior. Se descarga el AppImage de la última compilación publicada en GitHub
(RPCS3/rpcs3-binaries-linux), se comprueba su sha256 y se extrae (así no hace falta FUSE).

El firmware (PS3UPDAT.PUP, de la web de PlayStation) se sube en la sección BIOS del panel y se instala
solo, sin ventanas (rpcs3 --headless --installfw). La configuración de RPCS3 está en ~/.config/rpcs3.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request

from .sistemas import BIOS, DATOS, HOME

REPO = "RPCS3/rpcs3-binaries-linux"
API = "https://api.github.com/repos/%s/releases/latest" % REPO
SUFIJO = "_linux64.AppImage"

DIR = os.path.join(DATOS, "rpcs3")
VERSIONES = os.path.join(DIR, "versiones")
APP = os.path.join(DIR, "app")
PROGRAMA = os.path.join(APP, "AppRun")
CONFIG = os.path.join(HOME, ".config", "rpcs3")
PUP = os.path.join(BIOS, "ps3", "PS3UPDAT.PUP")
MANDOS_CFG = os.path.join(CONFIG, "input_configs", "global", "Default.yml")
MANDO_ESCRITO = os.path.join(DIR, "mando.json")
AGENTE = {"User-Agent": "arcadia", "Accept": "application/vnd.github+json"}


class ErrorRPCS3(Exception):
    pass


# ---------------------------------------------------------------- estado
def instalado():
    return os.path.isfile(PROGRAMA) and os.access(PROGRAMA, os.X_OK)


def version_instalada():
    """Versión en uso (p. ej. «v0.0.43-20663») o None."""
    try:
        with open(os.path.join(APP, "arcadia.json")) as f:
            return json.load(f).get("version")
    except (OSError, ValueError):
        return None


def firmware_instalado():
    return os.path.isfile(os.path.join(CONFIG, "dev_flash", "vsh", "module", "vsh.self"))


def _num(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or ""))


def ultima():
    """Última compilación para Linux: {'version', 'url', 'sha256', 'tam', 'fecha'}."""
    try:
        with urllib.request.urlopen(urllib.request.Request(API, headers=AGENTE), timeout=20) as r:
            rel = json.load(r)
    except (OSError, ValueError) as e:
        raise ErrorRPCS3("No se pudo consultar GitHub: %s" % e)
    for a in rel.get("assets", []):
        if a.get("name", "").endswith(SUFIJO):
            m = re.search(r"rpcs3-(v[\d.]+-\d+)", a["name"])
            dig = a.get("digest") or ""
            return {"version": m.group(1) if m else rel.get("tag_name", ""),
                    "url": a["browser_download_url"], "tam": a.get("size", 0),
                    "sha256": dig[7:] if dig.startswith("sha256:") else None,
                    "fecha": (rel.get("published_at") or "")[:10]}
    raise ErrorRPCS3("La última compilación de RPCS3 no trae AppImage para Linux.")


def hay_actualizacion(info):
    v = version_instalada()
    return not v or _num(info["version"]) > _num(v)


# ---------------------------------------------------------------- instalación
def _descargar(url, destino, progreso=None, texto="Descargando"):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "arcadia"}),
                                timeout=60) as r, open(destino, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        hecho = 0
        while True:
            b = r.read(1024 * 1024)
            if not b:
                break
            f.write(b)
            hecho += len(b)
            if progreso and total:
                progreso("%s… %d %%  (%d de %d MB)" % (texto, hecho * 100 // total, hecho >> 20, total >> 20))


def _sha256(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def _probar(raiz):
    """Arranca RPCS3 sin pantalla: si las bibliotecas no cargan, lo dice al momento."""
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    env.pop("DISPLAY", None)
    try:
        r = subprocess.run([os.path.join(raiz, "AppRun"), "--help"], env=env, capture_output=True,
                           text=True, timeout=30)
        salida = r.stdout + r.stderr
    except subprocess.TimeoutExpired:
        return
    except OSError as e:
        raise ErrorRPCS3("No se pudo ejecutar RPCS3: %s" % e)
    for malo in ("symbol lookup error", "not found (required by", "error while loading shared libraries"):
        if malo in salida:
            linea = next(l for l in salida.splitlines() if malo in l)
            raise ErrorRPCS3("RPCS3 no arranca en este sistema: " + linea.strip()[-200:])


def _borrar(p):
    """Carpeta, archivo o enlace (sin seguirlo)."""
    if os.path.islink(p) or os.path.isfile(p):
        os.remove(p)
    elif os.path.isdir(p):
        shutil.rmtree(p, ignore_errors=True)


def instalar(progreso=None, appimage=None):
    """Instala la última versión (o el AppImage indicado). Devuelve la versión instalada."""
    os.makedirs(VERSIONES, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="rpcs3-", dir=DIR)
    try:
        if appimage:
            m = re.search(r"(v\d+(?:\.\d+)*-\d+)", os.path.basename(appimage))
            version = m.group(1) if m else "local"
            origen = appimage
        else:
            if progreso:
                progreso("Buscando la última versión de RPCS3…")
            info = ultima()
            version = info["version"]
            origen = os.path.join(tmp, "rpcs3.AppImage")
            _descargar(info["url"], origen, progreso, "Descargando RPCS3 " + version)
            if info["sha256"]:
                if progreso:
                    progreso("Comprobando la descarga…")
                if _sha256(origen) != info["sha256"]:
                    raise ErrorRPCS3("La descarga está dañada (sha256 distinto). Prueba otra vez.")
        if progreso:
            progreso("Extrayendo RPCS3 %s…" % version)
        os.chmod(origen, 0o755)
        r = subprocess.run([os.path.abspath(origen), "--appimage-extract"], cwd=tmp,
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        # el AppImage de RPCS3 se extrae en «AppDir» y «squashfs-root» es solo un enlace a ella
        raiz = os.path.realpath(os.path.join(tmp, "squashfs-root"))
        if r.returncode or not os.path.isfile(os.path.join(raiz, "AppRun")):
            raise ErrorRPCS3("El AppImage no tiene el formato esperado. " + (r.stderr or "")[-200:])
        final = os.path.join(VERSIONES, version)
        if os.path.realpath(APP) == os.path.realpath(final):
            final += "-" + str(int(os.path.getmtime(raiz)))
        _borrar(final)
        os.replace(raiz, final)
        try:
            if progreso:
                progreso("Probando RPCS3 %s…" % version)
            _probar(final)
        except Exception:
            shutil.rmtree(final, ignore_errors=True)
            raise
        with open(os.path.join(final, "arcadia.json"), "w") as f:
            json.dump({"version": version}, f)
        anterior = os.path.realpath(APP) if os.path.islink(APP) else None
        enlace = APP + ".nuevo"
        if os.path.lexists(enlace):
            os.remove(enlace)
        os.symlink(final, enlace)
        os.replace(enlace, APP)
        for n in os.listdir(VERSIONES):  # conservar solo la versión en uso y la anterior
            p = os.path.join(VERSIONES, n)
            if p not in (final, anterior):
                _borrar(p)
        os.makedirs(os.path.join(HOME, "roms", "ps3", "media"), exist_ok=True)
        if os.path.isfile(PUP) and not firmware_instalado():
            instalar_firmware(progreso)
        return version
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def instalar_firmware(progreso=None):
    """Instala ~/bios/ps3/PS3UPDAT.PUP sin abrir ventanas. Devuelve True si quedó instalado."""
    if not instalado():
        raise ErrorRPCS3("Primero instala RPCS3 (Ajustes → RPCS3).")
    if not os.path.isfile(PUP):
        raise ErrorRPCS3("Falta el firmware de PS3 (PS3UPDAT.PUP). Súbelo en la sección BIOS del panel web.")
    if progreso:
        progreso("Instalando el firmware de PS3… (unos minutos)")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    try:
        r = subprocess.run([PROGRAMA, "--headless", "--installfw", PUP], env=env, capture_output=True,
                           text=True, timeout=1200)
    except subprocess.TimeoutExpired:
        raise ErrorRPCS3("La instalación del firmware tardó demasiado.")
    if not firmware_instalado():
        raise ErrorRPCS3("No se pudo instalar el firmware de PS3. " + (r.stdout + r.stderr).strip()[-200:])
    return True


# ---------------------------------------------------------------- mando
_SDL3 = r'''
import ctypes, glob, json, sys
libs = sorted(glob.glob(sys.argv[1] + "/usr/lib/libSDL3.so*")) + ["libSDL3.so.0"]
for l in libs:
    try:
        sdl = ctypes.CDLL(l)
        break
    except OSError:
        sdl = None
if sdl is None:
    print("[]"); sys.exit()
sdl.SDL_GetGamepads.restype = ctypes.POINTER(ctypes.c_uint32)
sdl.SDL_GetGamepadNameForID.restype = ctypes.c_char_p
sdl.SDL_GetGamepadVendorForID.restype = ctypes.c_uint16
sdl.SDL_GetGamepadProductForID.restype = ctypes.c_uint16
if not sdl.SDL_Init(0x2000):
    print("[]"); sys.exit()
n = ctypes.c_int(0)
ids = sdl.SDL_GetGamepads(ctypes.byref(n))
res = []
for i in range(n.value):
    j = ids[i]
    nombre = (sdl.SDL_GetGamepadNameForID(j) or b"").decode("utf-8", "replace")
    res.append([nombre, sdl.SDL_GetGamepadVendorForID(j), sdl.SDL_GetGamepadProductForID(j)])
print(json.dumps(res))
'''


def mandos_sdl():
    """Mandos como los ve RPCS3 (SDL3): [(nombre de dispositivo de RPCS3, vid, pid)].
    RPCS3 numera los mandos de igual nombre: «Legion Go S 1», «Legion Go S 2»…"""
    try:
        r = subprocess.run(["python3", "-I", "-c", _SDL3, os.path.realpath(APP)], capture_output=True,
                           text=True, timeout=15, env=dict(os.environ, SDL_VIDEO_DRIVER="dummy"))
        lista = json.loads(r.stdout.strip().splitlines()[-1])
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return []
    res, cuenta = [], {}
    for nombre, vid, pid in lista:
        cuenta[nombre] = cuenta.get(nombre, 0) + 1
        res.append(("%s %d" % (nombre, cuenta[nombre]), vid, pid))
    return res


def _yml_mandos(dispositivos):
    lineas = []
    for i, d in enumerate(dispositivos[:4], 1):
        lineas += ["Player %d Input:" % i, "  Handler: SDL", '  Device: "%s"' % d.replace('"', "")]
    return "\n".join(lineas) + "\n"


def preparar(preferido=None):
    """Mandos para RPCS3 (que por defecto usa el teclado): jugador 1 el mando con el que se eligió el
    juego (preferido: (vid, pid)), luego los demás. No se toca si el usuario lo configuró a mano."""
    mandos = mandos_sdl()
    if not mandos:
        return
    mandos.sort(key=lambda m: (m[1], m[2]) != preferido)
    texto = _yml_mandos([m[0] for m in mandos])
    try:
        with open(MANDOS_CFG, encoding="utf-8") as f:
            actual = f.read()
    except OSError:
        actual = None
    try:
        with open(MANDO_ESCRITO) as f:
            escrito = json.load(f).get("texto")
    except (OSError, ValueError):
        escrito = None
    if actual is not None and actual != escrito and "Handler: Keyboard" not in actual:
        return  # configurado a mano en RPCS3: se respeta
    if actual == texto:
        return
    os.makedirs(os.path.dirname(MANDOS_CFG), exist_ok=True)
    with open(MANDOS_CFG + ".tmp", "w", encoding="utf-8") as f:
        f.write(texto)
    os.replace(MANDOS_CFG + ".tmp", MANDOS_CFG)
    os.makedirs(DIR, exist_ok=True)
    with open(MANDO_ESCRITO, "w") as f:
        json.dump({"texto": texto}, f)


def comando(ruta):
    """RPCS3 sin su ventana principal, con el juego en pantalla completa."""
    return [PROGRAMA, "--no-gui", "--fullscreen", ruta]


def main():
    import sys
    args = sys.argv[1:]
    if args and args[0] in ("-h", "--help"):
        print("uso: arcadia-rpcs3 [rpcs3-vX_linux64.AppImage]\n"
              "Sin argumentos instala o actualiza a la última versión publicada en GitHub.\n"
              "arcadia-rpcs3 firmware   instala ~/bios/ps3/PS3UPDAT.PUP")
        return
    try:
        if args and args[0] == "firmware":
            instalar_firmware(print)
            print("Firmware de PS3 instalado")
            return
        v = instalar(lambda t: print(t.replace("\n", " ")), args[0] if args else None)
    except ErrorRPCS3 as e:
        print("Error:", e)
        sys.exit(1)
    print("RPCS3 %s instalado en %s" % (v, os.path.realpath(APP)))


if __name__ == "__main__":
    main()
