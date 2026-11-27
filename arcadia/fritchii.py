"""Nintendo Switch 2 con Fritchii (fork de Lichii, familia yuzu/Eden), programa aparte de RetroArch.

Se instala y se actualiza desde Ajustes → Fritchii (o por SSH con «arcadia-fritchii»), sin root, en
~/.local/share/arcadia/fritchii/versiones/<versión>; «app» es un enlace a la versión en uso y se
conserva la anterior. Se descarga el AppImage de la última versión publicada en GitHub (Frizti/Fritchii),
se comprueba su sha256 y se extrae (así no hace falta FUSE y arranca más rápido).

Los AppImage de Fritchii se compilan con una glibc más nueva que la de Debian 13. En ese caso se
descarga la glibc de Debian sid (y fontconfig, que la usa) solo para Fritchii y se parchea su
ejecutable con patchelf para que la use: el sistema no se toca.

Las claves son las mismas de Switch (~/bios/switch, se enlazan a ~/.local/share/fritchii/keys).
"""
import hashlib
import json
import lzma
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request

from .sistemas import BIOS, DATOS, HOME

REPO = "Frizti/Fritchii"
API = "https://api.github.com/repos/%s/releases?per_page=15" % REPO
SUFIJO = "-Linux-x86_64.AppImage"
DEBIAN = "http://deb.debian.org/debian"
PAQUETES_GLIBC = ("libc6", "libfontconfig1")  # fontconfig: la pango del AppImage pide una más nueva

DIR = os.path.join(DATOS, "fritchii")
VERSIONES = os.path.join(DIR, "versiones")
APP = os.path.join(DIR, "app")
PROGRAMA = os.path.join(APP, "usr", "bin", "lichii")
DATOS_FX = os.path.join(HOME, ".local", "share", "fritchii")
CONFIG_FX = os.path.join(HOME, ".config", "fritchii", "qt-config.ini")
BIOS_SW = os.path.join(BIOS, "switch")
FIRMWARE_RYU = os.path.join(HOME, ".config", "Ryujinx", "bis", "system", "Contents", "registered")
AGENTE = {"User-Agent": "arcadia", "Accept": "application/vnd.github+json"}


class ErrorFritchii(Exception):
    pass


# ---------------------------------------------------------------- estado
def instalado():
    return os.path.isfile(PROGRAMA) and os.access(PROGRAMA, os.X_OK)


def version_instalada():
    """Etiqueta de la versión en uso (p. ej. «v6.5») o None."""
    try:
        with open(os.path.join(APP, "arcadia.json")) as f:
            return json.load(f).get("version")
    except (OSError, ValueError):
        return None


def _num(tag):
    return tuple(int(x) for x in re.findall(r"\d+", tag or ""))


def ultima():
    """Última versión publicada con AppImage para Linux:
    {'version', 'url', 'sha256', 'tam', 'fecha', 'notas'}."""
    try:
        with urllib.request.urlopen(urllib.request.Request(API, headers=AGENTE), timeout=20) as r:
            lista = json.load(r)
    except (OSError, ValueError) as e:
        raise ErrorFritchii("No se pudo consultar GitHub: %s" % e)
    for rel in lista:
        if rel.get("draft"):
            continue
        for a in rel.get("assets", []):
            if a.get("name", "").endswith(SUFIJO):
                m = re.search(r"Fritchii-(v[\d.]+)-", a["name"])
                dig = a.get("digest") or ""
                return {"version": m.group(1) if m else rel.get("tag_name", ""),
                        "url": a["browser_download_url"], "tam": a.get("size", 0),
                        "sha256": dig[7:] if dig.startswith("sha256:") else None,
                        "fecha": (rel.get("published_at") or "")[:10], "notas": rel.get("body") or ""}
    raise ErrorFritchii("No hay ninguna versión de Fritchii con AppImage para Linux.")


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


def glibc_sistema():
    try:
        return _num(os.confstr("CS_GNU_LIBC_VERSION"))
    except (ValueError, OSError):
        return (0,)


def glibc_necesaria(raiz):
    """Versión de glibc más alta que piden el ejecutable y sus bibliotecas."""
    patron = re.compile(rb"GLIBC_2\.(\d+)")
    maxima = (2, 0)
    rutas = [os.path.join(raiz, "usr", "bin", "lichii")]
    lib = os.path.join(raiz, "usr", "lib")
    if os.path.isdir(lib):
        rutas += [os.path.join(lib, n) for n in os.listdir(lib) if ".so" in n]
    for r in rutas:
        if os.path.islink(r) or not os.path.isfile(r):
            continue
        with open(r, "rb") as f:
            for m in patron.finditer(f.read()):
                maxima = max(maxima, (2, int(m.group(1))))
    return maxima


def _paquetes_sid(nombres):
    """{paquete: (versión, ruta en el repositorio)} según el índice de Debian sid."""
    url = DEBIAN + "/dists/sid/main/binary-amd64/Packages.xz"
    res, actual, campos = {}, None, {}
    with urllib.request.urlopen(url, timeout=60) as r, lzma.open(r, "rt", encoding="utf-8",
                                                                  errors="replace") as f:
        for linea in f:
            if linea.startswith("Package: "):
                actual, campos = linea[9:].strip(), {}
            elif actual in nombres and linea.startswith(("Version: ", "Filename: ")):
                k, _, v = linea.partition(": ")
                campos[k] = v.strip()
                if len(campos) == 2:
                    res[actual] = (campos["Version"], campos["Filename"])
                    if len(res) == len(nombres):
                        break
    falta = set(nombres) - set(res)
    if falta:
        raise ErrorFritchii("Debian sid no tiene: " + ", ".join(sorted(falta)))
    return res


def _extraer_deb(ruta, destino):
    r = subprocess.run(["dpkg-deb", "-x", ruta, destino], capture_output=True, text=True)
    if r.returncode:
        raise ErrorFritchii("No se pudo extraer %s: %s" % (os.path.basename(ruta), r.stderr.strip()))


def _patchelf(tmp, progreso=None):
    """patchelf del sistema o, si no está, el de Debian (estable) descargado una vez."""
    p = shutil.which("patchelf")
    if p:
        return p
    propio = os.path.join(DIR, "herramientas", "usr", "bin", "patchelf")
    if os.access(propio, os.X_OK):
        return propio
    if progreso:
        progreso("Descargando patchelf…")
    with urllib.request.urlopen(DEBIAN + "/pool/main/p/patchelf/", timeout=30) as r:
        indice = r.read().decode("utf-8", "replace")
    debs = sorted(set(re.findall(r"patchelf_[^\"'<>/]+_amd64\.deb", indice)),
                  key=lambda n: _num(n.split("_")[1]), reverse=True)
    for n in debs:  # el más nuevo que funcione con la glibc del sistema
        d = os.path.join(tmp, n)
        _descargar(DEBIAN + "/pool/main/p/patchelf/" + n, d)
        dest = os.path.join(DIR, "herramientas.nuevo")
        shutil.rmtree(dest, ignore_errors=True)
        _extraer_deb(d, dest)
        exe = os.path.join(dest, "usr", "bin", "patchelf")
        if subprocess.run([exe, "--version"], capture_output=True).returncode == 0:
            shutil.rmtree(os.path.join(DIR, "herramientas"), ignore_errors=True)
            os.replace(dest, os.path.join(DIR, "herramientas"))
            return propio
        shutil.rmtree(dest, ignore_errors=True)
    raise ErrorFritchii("No se pudo conseguir patchelf.")


def _glibc_propia(raiz, necesaria, tmp, progreso=None):
    """Descarga la glibc de Debian sid en <raiz>/arcadia-glibc y parchea lichii para usarla."""
    if progreso:
        progreso("Fritchii necesita glibc %d.%d (Debian 13 trae %s).\nDescargando la de Debian sid…"
                 % (necesaria + (".".join(map(str, glibc_sistema())),)))
    paquetes = _paquetes_sid(PAQUETES_GLIBC)
    ver_sid = _num(paquetes["libc6"][0].split("-")[0])[:2]
    if ver_sid < necesaria:
        raise ErrorFritchii("Esta versión de Fritchii pide glibc %d.%d y Debian sid todavía tiene la %d.%d. "
                            "Espera unos días o sigue con la versión instalada." % (necesaria + ver_sid))
    destino = os.path.join(raiz, "arcadia-glibc")
    for nombre, (_v, ruta) in paquetes.items():
        d = os.path.join(tmp, os.path.basename(ruta))
        _descargar(DEBIAN + "/" + ruta, d)
        _extraer_deb(d, destino)
    libdir = os.path.join(destino, "usr", "lib", "x86_64-linux-gnu")
    cargador = os.path.join(libdir, "ld-linux-x86-64.so.2")
    if not os.path.exists(cargador):
        raise ErrorFritchii("El paquete libc6 de Debian sid no tiene el formato esperado.")
    exe = os.path.join(raiz, "usr", "bin", "lichii")
    r = subprocess.run([_patchelf(tmp, progreso), "--set-interpreter", cargador, "--force-rpath",
                        "--set-rpath", libdir + ":$ORIGIN/../lib", "--add-needed", "libfontconfig.so.1", exe],
                       capture_output=True, text=True)
    if r.returncode:
        raise ErrorFritchii("patchelf falló: " + r.stderr.strip())


def _probar(raiz):
    """Arranca lichii sin pantalla: si llega a pedir la plataforma de Qt, las bibliotecas cargan bien."""
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    env.pop("DISPLAY", None)
    try:
        r = subprocess.run([os.path.join(raiz, "usr", "bin", "lichii"), "--version"], env=env,
                           capture_output=True, text=True, timeout=30)
        salida = r.stdout + r.stderr
    except subprocess.TimeoutExpired:
        return
    except OSError as e:
        raise ErrorFritchii("No se pudo ejecutar Fritchii: %s" % e)
    for malo in ("symbol lookup error", "not found (required by", "error while loading shared libraries"):
        if malo in salida:
            linea = next(l for l in salida.splitlines() if malo in l)
            raise ErrorFritchii("Fritchii no arranca en este sistema: " + linea.strip()[-200:])


def instalar(progreso=None, appimage=None):
    """Instala la última versión (o el AppImage indicado). Devuelve la versión instalada."""
    os.makedirs(VERSIONES, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="fritchii-", dir=DIR)
    try:
        if appimage:
            m = re.search(r"(v\d+(?:\.\d+)*)", os.path.basename(appimage))
            version = m.group(1) if m else "local"
            origen = appimage
        else:
            if progreso:
                progreso("Buscando la última versión de Fritchii…")
            info = ultima()
            version = info["version"]
            origen = os.path.join(tmp, "Fritchii.AppImage")
            _descargar(info["url"], origen, progreso, "Descargando Fritchii " + version)
            if info["sha256"]:
                if progreso:
                    progreso("Comprobando la descarga…")
                if _sha256(origen) != info["sha256"]:
                    raise ErrorFritchii("La descarga está dañada (sha256 distinto). Prueba otra vez.")
        if progreso:
            progreso("Extrayendo Fritchii %s…" % version)
        os.chmod(origen, 0o755)
        r = subprocess.run([os.path.abspath(origen), "--appimage-extract"], cwd=tmp,
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        raiz = os.path.join(tmp, "squashfs-root")
        if r.returncode or not os.path.isfile(os.path.join(raiz, "usr", "bin", "lichii")):
            raise ErrorFritchii("El AppImage no tiene el formato esperado. " + (r.stderr or "")[-200:])
        # carpeta definitiva antes de parchear: patchelf guarda rutas absolutas
        final = os.path.join(VERSIONES, version)
        if os.path.realpath(APP) == os.path.realpath(final):
            final += "-" + str(int(os.path.getmtime(raiz)))
        shutil.rmtree(final, ignore_errors=True)
        os.replace(raiz, final)
        try:
            necesaria = glibc_necesaria(final)
            if necesaria > glibc_sistema()[:2]:
                _glibc_propia(final, necesaria, tmp, progreso)
            if progreso:
                progreso("Probando Fritchii %s…" % version)
            _probar(final)
        except Exception:
            shutil.rmtree(final, ignore_errors=True)
            raise
        with open(os.path.join(final, "arcadia.json"), "w") as f:
            json.dump({"version": version, "glibc": "%d.%d" % necesaria}, f)
        anterior = os.path.realpath(APP) if os.path.islink(APP) else None
        enlace = APP + ".nuevo"
        if os.path.lexists(enlace):
            os.remove(enlace)
        os.symlink(final, enlace)
        os.replace(enlace, APP)
        # conservar solo la versión en uso y la anterior
        for n in os.listdir(VERSIONES):
            p = os.path.join(VERSIONES, n)
            if p not in (final, anterior):
                shutil.rmtree(p, ignore_errors=True)
        os.makedirs(os.path.join(HOME, "roms", "switch2", "media"), exist_ok=True)
        preparar()
        return version
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- antes de cada juego
def _enlazar(origen, enlace):
    if os.path.exists(origen) and not os.path.islink(enlace):
        if os.path.exists(enlace):
            os.replace(enlace, enlace + ".antes")
        os.makedirs(os.path.dirname(enlace), exist_ok=True)
        os.symlink(origen, enlace)


def hay_claves():
    return os.path.isfile(os.path.join(BIOS_SW, "prod.keys"))


def _ajustes_ini(energia=None):
    """Ajustes de Fritchii que Arcadia fija: sin buscar actualizaciones al abrirse (las hace Arcadia,
    y su actualizador reemplaza el AppImage, que aquí no existe) ni asistente de primer inicio."""
    from . import pantallas
    treinta = "false" if energia == "maximo" else "true"
    return {"UI": {"check_for_updates": "false", "firstStart": "false"},
            # como la Switch: en la tele, modo dock; en la pantalla de la consola, portátil (en
            # portátil se dibuja a 1080p en vez de 1440p: mucho más liviano para la Legion Go S)
            "System": {"use_docked_mode": "1" if pantallas.modo_dock() else "0",
                       # consola en español latinoamericano (región América), como en Ryubing:
                       # los juegos que lo traen se ven en español
                       "language_index": "14", "region_index": "1"},
            # liviano para la Legion Go S: media resolución (0,5×): 540p en portátil (el juego dibuja
            # a 1080p) y 720p en dock (1440p);
            # en los juegos en que Fritchii lo permite (Ocarina of Time, Mario Kart World): 60 fps en
            # Máximo rendimiento, 30 fps en Equilibrado y Ahorro (sin modo: 30)
            "Renderer": {"resolution_setup": "1", "oot_30fps": treinta, "oot_fps_asked": "true",
                         "mkw_30fps": treinta}}


FRIZTI_INI = os.path.join(os.path.dirname(CONFIG_FX), "frizti.ini")


def _sincronizar_frizti(cambios):
    """Fritchii guarda en frizti.ini sus ajustes «afinados» y, al abrirse, si qt-config.ini no coincide,
    los restaura (p. ej. volvía a poner el modo dock). Se anotan ahí los mismos valores que fija Arcadia."""
    try:
        with open(FRIZTI_INI, encoding="utf-8") as f:
            lineas = f.read().splitlines()
    except OSError:
        return
    valores = {k: v for claves in cambios.values() for k, v in claves.items()}
    cambio = False
    for i, l in enumerate(lineas):
        clave = l.split("=", 1)[0]
        if clave.startswith("global.") and clave[7:] in valores:
            nueva = "%s=%s" % (clave, valores[clave[7:]])
            if nueva != l:
                lineas[i], cambio = nueva, True
    if cambio:
        with open(FRIZTI_INI + ".tmp", "w", encoding="utf-8") as f:
            f.write("\n".join(lineas) + "\n")
        os.replace(FRIZTI_INI + ".tmp", FRIZTI_INI)


def _escribir_ini(ruta, cambios):
    """Cambia claves de un .ini de Qt sin tocar el resto (Qt guarda «clave\\default» además de «clave»)."""
    try:
        with open(ruta, encoding="utf-8") as f:
            lineas = f.read().splitlines()
    except OSError:
        lineas = []
    for seccion, claves in cambios.items():
        cab = "[%s]" % seccion
        if cab not in lineas:
            lineas += ["", cab]
        i = lineas.index(cab) + 1
        fin = i
        while fin < len(lineas) and not lineas[fin].startswith("["):
            fin += 1
        bloque = lineas[i:fin]
        for k, v in claves.items():
            for clave, valor in ((k + "\\default", "false"), (k, v)):
                nueva = "%s=%s" % (clave, valor)
                for j, l in enumerate(bloque):
                    if l.split("=", 1)[0].strip() == clave:
                        bloque[j] = nueva
                        break
                else:
                    bloque.insert(0, nueva)
        lineas[i:fin] = bloque
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta + ".tmp", "w", encoding="utf-8") as f:
        f.write("\n".join(lineas).lstrip("\n") + "\n")
    os.replace(ruta + ".tmp", ruta)


def guid_fx(guid_sdl):
    """GUID SDL -> el que usa Fritchii (familia yuzu): los bytes 2-3 (CRC del nombre) en cero."""
    g = (guid_sdl or "").lower()
    return g[:4] + "0000" + g[8:] if len(g) == 32 else None


def _param(guid, ref):
    """Referencia de un mapeo de SDL GameController («b0», «h0.4», «a2») -> parámetro de Fritchii."""
    base = "engine:sdl,port:0,guid:%s," % guid
    if ref.startswith("b"):
        return base + "button:%d" % int(ref[1:])
    if ref.startswith("h"):
        hat, mascara = ref[1:].split(".")
        dirs = {"1": "up", "2": "right", "4": "down", "8": "left"}
        return base + "hat:%d,direction:%s" % (int(hat), dirs[mascara])
    if ref.lstrip("+-").startswith("a"):  # eje usado como botón (gatillos)
        return base + "axis:%d,threshold:0.500000,invert:+" % int(ref.lstrip("+-")[1:].rstrip("~"))
    raise ValueError(ref)


# botón de la Switch <- botón de GameController (estilo Xbox), con A a la derecha como en Nintendo
BOTONES_FX = {"a": "b", "b": "a", "x": "y", "y": "x", "l": "leftshoulder", "r": "rightshoulder",
              "zl": "lefttrigger", "zr": "righttrigger", "plus": "start", "minus": "back",
              "lstick": "leftstick", "rstick": "rightstick", "home": "guide",
              "dup": "dpup", "ddown": "dpdown", "dleft": "dpleft", "dright": "dpright"}
MANDO_ESCRITO = os.path.join(DIR, "mando.json")


def config_mando(guid_sdl, mapeo):
    """Claves de [Controls] de qt-config.ini para el jugador 1 como Pro Controller, o {} si no se puede."""
    guid = guid_fx(guid_sdl)
    if not guid or not mapeo:
        return {}
    c = {"player_0_type": "0", "player_0_connected": "true"}
    try:
        for fx, gc in BOTONES_FX.items():
            if gc in mapeo:
                c["player_0_button_" + fx] = '"%s"' % _param(guid, mapeo[gc])
        for lado, x, y in (("l", "leftx", "lefty"), ("r", "rightx", "righty")):
            if x in mapeo and y in mapeo:
                c["player_0_%sstick" % lado] = (
                    '"engine:sdl,port:0,guid:%s,axis_x:%d,axis_y:%d,offset_x:0.000000,offset_y:0.000000,'
                    'invert_x:+,invert_y:+,deadzone:0.100000,range:1.000000"'
                    % (guid, int(mapeo[x].lstrip("+-a~")), int(mapeo[y].lstrip("+-a~"))))
    except (ValueError, KeyError):
        return {}
    return c if "player_0_button_a" in c else {}


def _leer_ini(ruta, seccion, clave):
    try:
        with open(ruta, encoding="utf-8") as f:
            dentro = False
            for l in f:
                l = l.rstrip("\n")
                if l.startswith("["):
                    dentro = l == "[%s]" % seccion
                elif dentro and l.split("=", 1)[0] == clave:
                    return l.split("=", 1)[1]
    except OSError:
        pass
    return None


def _mandos(mando):
    """Mando del jugador 1 a escribir, salvo que el usuario lo haya configurado a mano en Fritchii."""
    if not mando:
        return {}
    c = config_mando(*mando)
    if not c:
        return {}
    actual = _leer_ini(CONFIG_FX, "Controls", "player_0_button_a")
    try:
        with open(MANDO_ESCRITO) as f:
            escrito = json.load(f).get("player_0_button_a")
    except (OSError, ValueError):
        escrito = None
    if actual and "engine:keyboard" not in actual and actual != escrito:
        return {}  # configurado a mano en Fritchii: se respeta
    return c


def preparar(mando=None, energia=None):
    """Claves y firmware compartidos con Switch, ajustes de Fritchii y el mando del jugador 1
    (mando: (GUID SDL, mapeo de GameController) del mando con el que se eligió el juego)."""
    for n in ("prod.keys", "title.keys"):
        _enlazar(os.path.join(BIOS_SW, n), os.path.join(DATOS_FX, "keys", n))
    # firmware: el instalado para Ryubing (mismo formato de carpetas <id>.nca/00), si Fritchii no tiene
    fw = os.path.join(DATOS_FX, "nand", "system", "Contents", "registered")
    if os.path.isdir(FIRMWARE_RYU) and not os.path.islink(fw) and not (os.path.isdir(fw) and os.listdir(fw)):
        if os.path.isdir(fw):
            os.rmdir(fw)
        _enlazar(FIRMWARE_RYU, fw)
    cambios = _ajustes_ini(energia)
    controles = _mandos(mando)
    if controles:
        cambios["Controls"] = controles
    _escribir_ini(CONFIG_FX, cambios)
    _sincronizar_frizti(cambios)
    if controles:
        with open(MANDO_ESCRITO, "w") as f:
            json.dump({"player_0_button_a": controles["player_0_button_a"]}, f)


def comando(ruta=None):
    """Con juego: pantalla completa. Sin juego: la ventana de Fritchii (configurar mandos, etc.)."""
    return [PROGRAMA, "-f", "-g", ruta] if ruta else [PROGRAMA]


def main():
    import sys
    args = sys.argv[1:]
    if args and args[0] in ("-h", "--help"):
        print("uso: arcadia-fritchii [Fritchii-vX-Linux-x86_64.AppImage]\n"
              "Sin argumentos instala o actualiza a la última versión publicada en GitHub.")
        return
    try:
        v = instalar(lambda t: print(t.replace("\n", " ")), args[0] if args else None)
    except ErrorFritchii as e:
        print("Error:", e)
        sys.exit(1)
    print("Fritchii %s instalado en %s" % (v, os.path.realpath(APP)))


if __name__ == "__main__":
    main()
