"""Búsqueda automática de carátulas en el repositorio público libretro-thumbnails.

Guarda en SQLite (~/.local/share/arcadia/caratulas.db):
  - indice: los nombres de imágenes disponibles por consola (se renueva cada 30 días),
  - portadas: el resultado de cada juego (encontrada, no encontrada, error) para no repetir búsquedas.
Las imágenes se guardan en roms/<consola>/media/<nombre del juego>.png, donde la interfaz las usa.
"""
import html
import json
import os
import re
import sqlite3
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

from .biblioteca import escanear, limpiar_titulo
from .sistemas import DATOS

BASE = "https://thumbnails.libretro.com"
TIPOS = ("Named_Boxarts", "Named_Titles")
DB = os.path.join(DATOS, "caratulas.db")
CABECERAS = {"User-Agent": "Arcadia-retro-frontend"}
DIAS_INDICE = 30
DIAS_REINTENTO = 7

CARPETAS = {
    "nes": ["Nintendo - Nintendo Entertainment System"],
    "snes": ["Nintendo - Super Nintendo Entertainment System"],
    "n64": ["Nintendo - Nintendo 64"],
    "gb": ["Nintendo - Game Boy"],
    "gbc": ["Nintendo - Game Boy Color"],
    "gba": ["Nintendo - Game Boy Advance"],
    "nds": ["Nintendo - Nintendo DS"],
    "mastersystem": ["Sega - Master System - Mark III"],
    "megadrive": ["Sega - Mega Drive - Genesis"],
    "gamegear": ["Sega - Game Gear"],
    "segacd": ["Sega - Mega-CD - Sega CD"],
    "sega32x": ["Sega - 32X"],
    "dreamcast": ["Sega - Dreamcast"],
    "psx": ["Sony - PlayStation"],
    "psp": ["Sony - PlayStation Portable"],
    "ps2": ["Sony - PlayStation 2"],
    "ps3": ["Sony - PlayStation 3"],
    "3ds": ["Nintendo - Nintendo 3DS"],
    "pcengine": ["NEC - PC Engine - TurboGrafx 16", "NEC - PC Engine CD - TurboGrafx-CD"],
    "atari2600": ["Atari - 2600"],
    "atari7800": ["Atari - 7800"],
    "lynx": ["Atari - Lynx"],
    "ngp": ["SNK - Neo Geo Pocket", "SNK - Neo Geo Pocket Color"],
    "wonderswan": ["Bandai - WonderSwan", "Bandai - WonderSwan Color"],
    "msx": ["Microsoft - MSX", "Microsoft - MSX2"],
    "msx2": ["Microsoft - MSX2", "Microsoft - MSX"],
}
# preferencia de región cuando hay varias versiones del mismo juego
REGIONES = ["usa", "world", "europe", "spain", "latin america", "japan"]
_ARTICULOS = r"(the|a|an|el|la|los|las|le|les|die|der|das|il)"


def normalizar(nombre, con_extension=True):
    t = limpiar_titulo(nombre, con_extension)[0].lower()
    m = re.match(r"^(.*?), " + _ARTICULOS + r"\b(.*)$", t)  # "Legend of Zelda, The - ..." -> "the legend of zelda - ..."
    if m:
        t = m.group(2) + " " + m.group(1) + m.group(3)
    t = t.replace("&", "and")
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "", t)


def nombre_libretro(stem):
    """libretro reemplaza estos caracteres por '_' en los nombres de archivo."""
    return re.sub(r'[&*/:`<>?\\|"]', "_", stem)


def conectar():
    os.makedirs(DATOS, exist_ok=True)
    db = sqlite3.connect(DB, timeout=60)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS indice(carpeta TEXT, tipo TEXT, nombre TEXT, normal TEXT);
        CREATE INDEX IF NOT EXISTS indice_normal ON indice(carpeta, tipo, normal);
        CREATE TABLE IF NOT EXISTS indice_fecha(carpeta TEXT, tipo TEXT, fecha REAL, PRIMARY KEY(carpeta, tipo));
        CREATE TABLE IF NOT EXISTS portadas(
            clave TEXT PRIMARY KEY, sistema TEXT, archivo TEXT, remoto TEXT, tipo TEXT, estado TEXT, fecha REAL);
    """)
    return db


def _descargar(url, timeout=40):
    req = urllib.request.Request(url, headers=CABECERAS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _url(carpeta, tipo, nombre=""):
    return "%s/%s/%s/%s" % (BASE, urllib.parse.quote(carpeta), tipo, urllib.parse.quote(nombre))


GITHUB_RAW = "https://raw.githubusercontent.com/libretro-thumbnails/%s/master/%s/%s"
GITHUB_ARBOL = "https://api.github.com/repos/libretro-thumbnails/%s/git/trees/master?recursive=1"
_arboles = {}


def _repo(carpeta):
    return carpeta.replace(" ", "_")


def _indice_github(carpeta, tipo):
    """Respaldo: lista de imágenes desde el repositorio de GitHub de libretro-thumbnails."""
    if carpeta not in _arboles:
        _arboles[carpeta] = json.loads(_descargar(GITHUB_ARBOL % _repo(carpeta), 120)).get("tree", [])
    pref = tipo + "/"
    return {e["path"][len(pref):] for e in _arboles[carpeta]
            if e.get("path", "").startswith(pref) and e["path"].endswith(".png") and "/" not in e["path"][len(pref):]}


def asegurar_indice(db, carpeta, tipo):
    fila = db.execute("SELECT fecha FROM indice_fecha WHERE carpeta=? AND tipo=?", (carpeta, tipo)).fetchone()
    if fila and time.time() - fila[0] < DIAS_INDICE * 86400:
        return
    try:
        pagina = _descargar(_url(carpeta, tipo), 90).decode("utf-8", "ignore")
        nombres = {html.unescape(urllib.parse.unquote(h)) for h in re.findall(r'href="([^"?/]+\.png)"', pagina)}
    except OSError:
        nombres = set()
    if not nombres:
        if fila:
            return  # el servidor falla: seguir con el índice que ya teníamos
        nombres = _indice_github(carpeta, tipo)
    with db:
        db.execute("DELETE FROM indice WHERE carpeta=? AND tipo=?", (carpeta, tipo))
        db.executemany("INSERT INTO indice VALUES (?,?,?,?)",
                       [(carpeta, tipo, n, normalizar(n)) for n in nombres])
        db.execute("INSERT OR REPLACE INTO indice_fecha VALUES (?,?,?)", (carpeta, tipo, time.time()))


def bajar_imagen(carpeta, tipo, nombre, solo_github=False):
    """PNG de la carátula: primero thumbnails.libretro.com y, si falla, GitHub. None si no está."""
    urls = [GITHUB_RAW % (_repo(carpeta), tipo, urllib.parse.quote(nombre))]
    if not solo_github:
        urls.insert(0, _url(carpeta, tipo, nombre))
    for url in urls:
        try:
            d = _descargar(url)
        except urllib.error.HTTPError:
            continue
        if d.startswith(b"\x89PNG"):
            return d
        # en GitHub, algunas imágenes son enlaces a otra: el contenido es la ruta de destino
        txt = d.decode("utf-8", "ignore").strip()
        if len(d) < 400 and txt.endswith(".png"):
            destino = os.path.normpath(os.path.join(tipo, txt)).replace(os.sep, "/")
            try:
                d = _descargar(GITHUB_RAW.rsplit("/%s/%s", 1)[0] % _repo(carpeta) + "/" + urllib.parse.quote(destino))
            except urllib.error.HTTPError:
                continue
            if d.startswith(b"\x89PNG"):
                return d
    return None

def _puntaje(remoto, tags_rom):
    tags = remoto.lower()
    p = 0
    for i, reg in enumerate(REGIONES):
        if reg in tags:
            p = max(p, 10 - i)
    for tag in re.findall(r"\(([^)]*)\)", tags_rom.lower()):
        if "(" + tag + ")" in tags:
            p += 20
    return p


def candidatos(db, juego, carpetas):
    """Imágenes posibles, de la mejor a la peor: [(carpeta, tipo, nombre)]."""
    stem = juego.stem
    exacto = nombre_libretro(stem) + ".png"
    normal = normalizar(stem, con_extension=False)
    if not normal:
        return []
    res = []
    for tipo in TIPOS:
        for carpeta in carpetas:
            try:
                asegurar_indice(db, carpeta, tipo)
            except (OSError, ValueError):
                continue  # ese catálogo no está disponible ahora
            if db.execute("SELECT 1 FROM indice WHERE carpeta=? AND tipo=? AND nombre=?",
                          (carpeta, tipo, exacto)).fetchone():
                res.append((carpeta, tipo, exacto))
            nombres = [r[0] for r in db.execute(
                "SELECT nombre FROM indice WHERE carpeta=? AND tipo=? AND normal=?", (carpeta, tipo, normal))]
            nombres.sort(key=lambda n: _puntaje(n, juego.tags), reverse=True)
            res += [(carpeta, tipo, n) for n in nombres if n != exacto]
    return res


def elegir(db, juego, carpetas):
    c = candidatos(db, juego, carpetas)
    return c[0] if c else None

def carpetas_de(juego):
    c = list(CARPETAS.get(juego.sistema.id, []))
    ext = os.path.splitext(juego.archivo)[1].lower()
    if ext in (".ngc", ".wsc", ".cue", ".chd") and len(c) > 1:
        c.reverse()  # versión Color / CD primero
    return c


def buscar(db, juego, forzar=False):
    """Devuelve True si se descargó una carátula."""
    if juego.sistema.id == "steam":
        return _buscar_steam(db, juego, forzar)
    if juego.sistema.id in ("switch", "switch2"):
        return _buscar_switch(db, juego, forzar)
    if juego.sistema.id in ARCADE:
        return _buscar_arcade(db, juego, forzar)
    carpetas = carpetas_de(juego)
    if not carpetas or juego.portada:
        return False
    fila = db.execute("SELECT estado, fecha FROM portadas WHERE clave=?", (juego.clave,)).fetchone()
    if fila and fila[0] == "no" and not forzar and time.time() - fila[1] < DIAS_REINTENTO * 86400:
        return False
    datos = nombre = tipo = None
    # el índice del servidor a veces anuncia imágenes que no existen (404): probar las siguientes
    for carpeta, tipo, nombre in candidatos(db, juego, carpetas)[:8]:
        datos = bajar_imagen(carpeta, tipo, nombre)
        if datos:
            break
    return _guardar(db, juego, datos, nombre, tipo)


def _guardar(db, juego, datos, nombre, tipo):
    if datos is None:
        with db:
            db.execute("INSERT OR REPLACE INTO portadas VALUES (?,?,?,?,?,?,?)",
                       (juego.clave, juego.sistema.id, juego.archivo, None, None, "no", time.time()))
        return False
    os.makedirs(juego.sistema.carpeta_media, exist_ok=True)
    destino = os.path.join(juego.sistema.carpeta_media, juego.stem + ".png")
    tmp = os.path.join(juego.sistema.carpeta_media, ".descargando.png")
    with open(tmp, "wb") as f:
        f.write(datos)
    os.replace(tmp, destino)
    with db:
        db.execute("INSERT OR REPLACE INTO portadas VALUES (?,?,?,?,?,?,?)",
                   (juego.clave, juego.sistema.id, juego.archivo, nombre, tipo, "ok", time.time()))
    return True


# Arcade: las ROMs usan el nombre corto del set (sf2.zip); se busca por el nombre completo del .dat.
# El repositorio «MAME» es demasiado grande para listarlo: se pide el nombre exacto. El de FBNeo
# se indexa y permite buscar aunque el nombre no coincida del todo.
ARCADE = {"mame": ["MAME", "FBNeo - Arcade Games"], "arcade": ["FBNeo - Arcade Games", "MAME"]}
TIPOS_ARCADE = ("Named_Boxarts", "Named_Titles", "Named_Snaps")


def _buscar_arcade(db, juego, forzar):
    from . import arcade_nombres
    if juego.portada:
        return False
    fila = db.execute("SELECT estado, fecha FROM portadas WHERE clave=?", (juego.clave,)).fetchone()
    if fila and fila[0] == "no" and not forzar and time.time() - fila[1] < DIAS_REINTENTO * 86400:
        return False
    completo = arcade_nombres.titulo(juego.sistema.id, juego.archivo)
    if completo is None and not os.path.isfile(arcade_nombres.RUTA):  # la lista aún no estaba descargada
        arcade_nombres.actualizar()
        completo = arcade_nombres.titulo(juego.sistema.id, juego.archivo)
    datos = nombre = tipo = None
    if completo:
        exacto = nombre_libretro(completo) + ".png"
        for tipo in TIPOS_ARCADE:
            for repo in ARCADE[juego.sistema.id]:
                datos = bajar_imagen(repo, tipo, exacto, solo_github=True)
                if datos:
                    nombre = exacto
                    break
            if datos:
                break
        if datos is None:
            # FBNeo nombra distinto algunos juegos («Street Fighter II - The World Warrior (910522 World)»)
            normal = normalizar(completo + ".zip")
            tags = limpiar_titulo(completo + ".zip")[1]
            repo = "FBNeo - Arcade Games"
            for tipo in TIPOS_ARCADE[:2]:
                try:
                    asegurar_indice(db, repo, tipo)
                except (OSError, ValueError):
                    continue
                nombres = [r[0] for r in db.execute(
                    "SELECT nombre FROM indice WHERE carpeta=? AND tipo=? AND normal=?", (repo, tipo, normal))]
                nombres.sort(key=lambda n: _puntaje(n, tags), reverse=True)
                for nombre in nombres[:4]:
                    datos = bajar_imagen(repo, tipo, nombre, solo_github=True)
                    if datos:
                        break
                if datos:
                    break
    return _guardar(db, juego, datos, nombre, tipo)


def _buscar_steam(db, juego, forzar):
    from . import steam
    if juego.portada:
        return False
    fila = db.execute("SELECT estado, fecha FROM portadas WHERE clave=?", (juego.clave,)).fetchone()
    if fila and fila[0] == "no" and not forzar and time.time() - fila[1] < DIAS_REINTENTO * 86400:
        return False
    ok = steam.descargar_portada(juego)
    with db:
        db.execute("INSERT OR REPLACE INTO portadas VALUES (?,?,?,?,?,?,?)",
                   (juego.clave, "steam", juego.archivo, None, None, "ok" if ok else "no", time.time()))
    return ok


def _buscar_switch(db, juego, forzar):
    """Switch / Switch 2: catálogo local de titledb (switchdb), por id del juego o por nombre."""
    from . import switchdb
    if juego.portada:
        return False
    fila = db.execute("SELECT estado, fecha FROM portadas WHERE clave=?", (juego.clave,)).fetchone()
    if fila and fila[0] == "no" and not forzar and time.time() - fila[1] < DIAS_REINTENTO * 86400:
        return False
    ok = switchdb.buscar(juego)
    with db:
        db.execute("INSERT OR REPLACE INTO portadas VALUES (?,?,?,?,?,?,?)",
                   (juego.clave, juego.sistema.id, juego.archivo, None, None, "ok" if ok else "no", time.time()))
    return ok


def pendientes():
    return [j for js in escanear().values() for j in js
            if not j.portada and (j.sistema.id in CARPETAS or j.sistema.id in ARCADE
                                  or j.sistema.id in ("steam", "switch", "switch2"))]


def buscar_todas(progreso=None, forzar=False):
    """Busca carátulas para todos los juegos sin imagen. Devuelve (descargadas, revisados, sin_encontrar)."""
    lista = pendientes()
    if any(j.sistema.id in ARCADE for j in lista):
        from . import arcade_nombres
        try:
            if arcade_nombres.actualizar():
                lista = pendientes()  # con los nombres completos ya cargados
        except (OSError, ValueError):
            pass  # sin conexión: se usan los nombres que ya había
    db = conectar()
    bajadas = sin = fallos = 0
    try:
        for i, j in enumerate(lista):
            if progreso:
                progreso(i + 1, len(lista), j.titulo)
            try:
                if buscar(db, j, forzar):
                    bajadas += 1
                elif not j.portada:
                    sin += 1
                fallos = 0
            except (urllib.error.URLError, OSError, TimeoutError) as e:
                fallos += 1
                if fallos >= 3:
                    raise OSError("No hay conexión con el servidor de carátulas (%s)" % e)
    finally:
        db.close()
    return bajadas, len(lista), sin


def resumen():
    try:
        db = conectar()
        try:
            filas = dict(db.execute("SELECT estado, COUNT(*) FROM portadas GROUP BY estado").fetchall())
        finally:
            db.close()
    except sqlite3.Error:
        filas = {}
    return {"encontradas": filas.get("ok", 0), "no_encontradas": filas.get("no", 0)}
