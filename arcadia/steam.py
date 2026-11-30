"""Juegos instalados en Steam: se leen de las bibliotecas de Steam (appmanifest_*.acf) para
mostrarlos en Arcadia junto a los de las consolas, y se abren directamente con Steam."""
import glob
import os
import re
import urllib.error
import urllib.request

from .sistemas import HOME, STEAM, IMAGENES

# carpetas donde puede estar instalado el cliente de Steam (Debian usa debian-installation)
RAICES = [
    os.path.join(HOME, ".steam", "steam"),
    os.path.join(HOME, ".steam", "debian-installation"),
    os.path.join(HOME, ".local", "share", "Steam"),
    os.path.join(HOME, ".var", "app", "com.valvesoftware.Steam", ".local", "share", "Steam"),
]
# herramientas que Steam instala como «juegos» pero no lo son
_HERRAMIENTAS = re.compile(r"^(Proton\b|Steam Linux Runtime|Steamworks Common|Steam Runtime|"
                           r"SteamVR|Steamworks SDK)", re.I)
_NO_JUEGOS = {"228980", "1070560", "1391110", "1628350", "1493710", "1826330", "2180100", "250820"}
CDN = ["https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/%s/%s",
       "https://cdn.cloudflare.steamstatic.com/steam/apps/%s/%s"]
CABECERAS = {"User-Agent": "Arcadia-retro-frontend"}


def _leer(ruta):
    try:
        with open(ruta, encoding="utf-8", errors="ignore") as f:
            return f.read()
    except OSError:
        return ""


def _valor(texto, clave):
    m = re.search(r'"%s"\s+"((?:[^"\\]|\\.)*)"' % clave, texto, re.I)
    return m.group(1).replace('\\\\', '\\').replace('\\"', '"') if m else None


def raices():
    """Instalaciones de Steam existentes, sin repetir (varias rutas suelen ser enlaces)."""
    vistas, res = set(), []
    for r in RAICES:
        if os.path.isdir(os.path.join(r, "steamapps")):
            real = os.path.realpath(r)
            if real not in vistas:
                vistas.add(real)
                res.append(real)
    return res


STEAM_INPUT = ("SteamController_XBoxSupport", "SteamController_GenericGamepadSupport")


def activar_steam_input():
    """Steam Input para mandos Xbox y genéricos (el de la Legion Go S lo es), como en el modo juego.
    En modo escritorio Steam los deja sin Steam Input y les aplica una configuración vacía: juegos que
    solo leen XInput (Skyrim) no reciben el mando. Se guarda en localconfig.vdf de cada cuenta (Steam lo
    lee al arrancar y lo conserva); llamar con Steam cerrado, porque al salir reescribe el archivo."""
    cambiados = 0
    for raiz in raices():
        for lc in glob.glob(os.path.join(raiz, "userdata", "*", "config", "localconfig.vdf")):
            t = _leer(lc)
            if not t or "UserLocalConfigStore" not in t:
                continue
            nuevo = t
            for k in STEAM_INPUT:
                if re.search(r'"%s"\s*"[^"]*"' % k, nuevo):
                    nuevo = re.sub(r'("%s"\s*)"[^"]*"' % k, r'\1"1"', nuevo)
                else:
                    nuevo = re.sub(r'("UserLocalConfigStore"\s*\{\n)', r'\1\t"%s"\t\t"1"\n' % k, nuevo, count=1)
            if nuevo != t:
                try:
                    tmp = lc + ".arcadia"
                    with open(tmp, "w", encoding="utf-8") as f:
                        f.write(nuevo)
                    os.replace(tmp, lc)
                    cambiados += 1
                except OSError:
                    pass
    return cambiados


def carpetas_steamapps():
    """Carpetas steamapps de todas las bibliotecas (la principal y las de otros discos)."""
    vistas, res = set(), []
    for raiz in raices():
        cands = [raiz]
        vdf = _leer(os.path.join(raiz, "steamapps", "libraryfolders.vdf"))
        cands += [p.replace("\\\\", "\\") for p in re.findall(r'"path"\s+"([^"]+)"', vdf)]
        for c in cands:
            d = os.path.realpath(os.path.join(c, "steamapps"))
            if d not in vistas and os.path.isdir(d):
                vistas.add(d)
                res.append(d)
    return res


class JuegoSteam:
    """Misma interfaz que biblioteca.Juego."""
    __slots__ = ("sistema", "ruta", "archivo", "stem", "titulo", "tags", "clave", "portada", "agregado", "appid")

    def __init__(self, appid, nombre, manifiesto, agregado):
        self.sistema = STEAM
        self.appid = appid
        self.archivo = self.stem = appid
        self.ruta = manifiesto
        self.titulo = nombre
        self.tags = ""
        self.clave = "steam/" + appid
        self.agregado = agregado
        self.portada = portada_local(appid)


def portada_local(appid):
    """Carátula descargada por Arcadia o, si no, la que Steam guarda en su caché."""
    for ext in IMAGENES:
        p = os.path.join(STEAM.carpeta, appid + ext)
        if os.path.isfile(p):
            return p
    for raiz in raices():
        cache = os.path.join(raiz, "appcache", "librarycache")
        for patron in ("%s_library_600x900.jpg", "%s/library_600x900.jpg", "%s/*/library_600x900.jpg"):
            hay = glob.glob(os.path.join(cache, patron % appid))
            if hay:
                return hay[0]
    return None


def juegos():
    """Lista de JuegoSteam instalados por completo, ordenada por nombre."""
    res = {}
    for d in carpetas_steamapps():
        for man in glob.glob(os.path.join(d, "appmanifest_*.acf")):
            texto = _leer(man)
            appid = _valor(texto, "appid")
            nombre = _valor(texto, "name")
            try:
                flags = int(_valor(texto, "StateFlags") or 0)
            except ValueError:
                flags = 0
            if not appid or not nombre or appid in res or appid in _NO_JUEGOS:
                continue
            if not flags & 4 or _HERRAMIENTAS.match(nombre):  # 4 = instalado por completo
                continue
            try:
                agregado = os.path.getmtime(man)
            except OSError:
                agregado = 0
            res[appid] = JuegoSteam(appid, nombre, man, agregado)
    return sorted(res.values(), key=lambda j: j.titulo.lower())


def firma():
    f = []
    for d in carpetas_steamapps() + [STEAM.carpeta]:
        try:
            f.append(os.stat(d).st_mtime_ns)
        except OSError:
            f.append(0)
    return tuple(f)


def descargar_portada(juego):
    """Descarga la carátula vertical (o, si no tiene, la cabecera) desde Steam. True si se bajó."""
    os.makedirs(STEAM.carpeta, exist_ok=True)
    for imagen in ("library_600x900.jpg", "header.jpg"):
        for base in CDN:
            try:
                req = urllib.request.Request(base % (juego.appid, imagen), headers=CABECERAS)
                with urllib.request.urlopen(req, timeout=30) as r:
                    datos = r.read()
            except urllib.error.HTTPError:  # no existe esa imagen: probar la siguiente
                continue
            if not datos.startswith(b"\xff\xd8"):
                continue
            destino = os.path.join(STEAM.carpeta, juego.appid + ".jpg")
            tmp = os.path.join(STEAM.carpeta, ".descargando.jpg")
            with open(tmp, "wb") as f:
                f.write(datos)
            os.replace(tmp, destino)
            juego.portada = destino
            return True
    return False


# ---- saber si el juego sigue abierto ----
def juego_abierto(appid):
    """Steam lanza cada juego bajo «reaper SteamLaunch AppId=<id> -- …». No cuenta el paso previo de
    instalación (reaper … AppId=<id> Install=1 … iscriptevaluator), que dura unos segundos y termina
    antes de que se abra el juego."""
    marca = ("AppId=%s" % appid).encode()
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open("/proc/%s/cmdline" % pid, "rb") as f:
                args = f.read().split(b"\0")
        except OSError:
            continue
        if b"SteamLaunch" in args and marca in args and b"Install=1" not in args:
            return True
    return False
