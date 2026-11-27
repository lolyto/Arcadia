"""Nombres completos de los juegos de arcade (sf2.zip → «Street Fighter II: The World Warrior (World 910522)»).

Las ROMs de arcade usan el nombre corto del set; los títulos y las carátulas de libretro-thumbnails usan
el nombre completo. Se sacan de los .dat de libretro-database (MAME y FBNeo) y se guardan en
~/.local/share/arcadia/arcade-nombres.json, que se renueva cada 90 días al buscar carátulas.
"""
import json
import os
import re
import time
import urllib.request

from .sistemas import DATOS

RUTA = os.path.join(DATOS, "arcade-nombres.json")
DATS = {
    "mame": "https://raw.githubusercontent.com/libretro/libretro-database/master/metadat/mame/MAME.dat",
    "fbneo": "https://raw.githubusercontent.com/libretro/libretro-database/master/metadat/fbneo-split/"
             "FBNeo%20-%20Arcade%20Games.dat",
}
# qué lista se mira primero en cada consola
ORDEN = {"mame": ("mame", "fbneo"), "arcade": ("fbneo", "mame")}
DIAS = 90

_JUEGO = re.compile(r'^game \(\s*\n\s*name "([^"\n]+)"(.*?)^\)', re.M | re.S)
_ROM = re.compile(r'rom \( name "?([^"\s]+?)\.(?:zip|7z)\b')

_cache = {"mtime": None, "nombres": {}}


def _leer_dat(texto):
    res = {}
    for m in _JUEGO.finditer(texto):
        r = _ROM.search(m.group(2))
        if r:
            res.setdefault(r.group(1).lower(), m.group(1).strip())
    return res


def actualizar(forzar=False):
    """Descarga los .dat si faltan o tienen más de 90 días. Devuelve True si se renovaron."""
    try:
        if not forzar and time.time() - os.stat(RUTA).st_mtime < DIAS * 86400:
            return False
    except OSError:
        pass
    nombres = {}
    for clave, url in DATS.items():
        req = urllib.request.Request(url, headers={"User-Agent": "Arcadia-retro-frontend"})
        with urllib.request.urlopen(req, timeout=120) as r:
            nombres[clave] = _leer_dat(r.read().decode("utf-8", "ignore"))
    if not all(nombres.values()):
        return False
    os.makedirs(DATOS, exist_ok=True)
    tmp = RUTA + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(nombres, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, RUTA)
    return True


def _nombres():
    try:
        mt = os.stat(RUTA).st_mtime_ns
    except OSError:
        return {}
    if _cache["mtime"] != mt:
        try:
            with open(RUTA, encoding="utf-8") as f:
                _cache["nombres"] = json.load(f)
        except (OSError, ValueError):
            _cache["nombres"] = {}
        _cache["mtime"] = mt
    return _cache["nombres"]


def titulo(sistema_id, archivo):
    """Nombre completo del juego, o None si no está en las listas (o aún no se descargaron)."""
    corto = os.path.splitext(archivo)[0].lower()
    n = _nombres()
    for clave in ORDEN.get(sistema_id, ()):
        t = n.get(clave, {}).get(corto)
        if t:
            return t
    return None
