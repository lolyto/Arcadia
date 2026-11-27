"""Trucos (Game Genie, Action Replay, GameShark…) de la base de datos de libretro.

La base (cheats.zip del servidor de libretro) se descarga una vez a ~/.local/share/arcadia/trucos,
con un archivo .cht por juego dentro de la carpeta de cada consola. Al iniciar un juego con trucos
activados se escribe ~/.cache/arcadia/trucos/<núcleo>/<juego>.cht con esos trucos encendidos y
RetroArch los carga y aplica solo (cheat_database_path + apply_cheats_after_load)."""
import difflib
import io
import os
import re
import shutil
import urllib.request
import zipfile

from .caratulas import CARPETAS, normalizar
from .sistemas import CACHE, DATOS

URL = "https://buildbot.libretro.com/assets/frontend/cheats.zip"
BASE = os.path.join(DATOS, "trucos")
LANZAMIENTO = os.path.join(CACHE, "trucos")


def hay_base():
    return os.path.isdir(BASE) and bool(os.listdir(BASE))


def disponible(sistema):
    return not sistema.programa and sistema.id in CARPETAS


def descargar():
    """Baja la base de trucos y guarda solo las consolas que tiene Arcadia. Devuelve cuántos juegos."""
    req = urllib.request.Request(URL, headers={"User-Agent": "Arcadia"})
    with urllib.request.urlopen(req, timeout=120) as r:
        datos = r.read()
    carpetas = {c for cs in CARPETAS.values() for c in cs}
    tmp = BASE + ".nuevo"
    shutil.rmtree(tmp, ignore_errors=True)
    n = 0
    with zipfile.ZipFile(io.BytesIO(datos)) as z:
        for info in z.infolist():
            partes = info.filename.replace("\\", "/").split("/")
            if info.is_dir() or not partes[-1].lower().endswith(".cht") or len(partes) < 2:
                continue
            consola = partes[-2]
            if consola not in carpetas or partes[-1].startswith("."):
                continue
            destino = os.path.join(tmp, consola, partes[-1])
            os.makedirs(os.path.dirname(destino), exist_ok=True)
            with z.open(info) as src, open(destino, "wb") as dst:
                shutil.copyfileobj(src, dst)
            n += 1
    if not n:
        shutil.rmtree(tmp, ignore_errors=True)
        raise ValueError("La descarga no trae trucos")
    shutil.rmtree(BASE, ignore_errors=True)
    os.replace(tmp, BASE)
    return n


def lista(sistema_id):
    """[(nombre visible, ruta relativa a BASE)] de todos los juegos con trucos de la consola."""
    res = []
    for carpeta in CARPETAS.get(sistema_id, []):
        try:
            for n in os.listdir(os.path.join(BASE, carpeta)):
                if n.lower().endswith(".cht"):
                    res.append((n[:-4], carpeta + "/" + n))
        except OSError:
            pass
    return sorted(res, key=lambda x: x[0].lower())


def buscar(juego):
    """Ruta relativa del .cht que corresponde al juego (por nombre), o None."""
    todos = lista(juego.sistema.id)
    if not todos:
        return None
    clave = normalizar(os.path.splitext(juego.archivo)[0])
    indice = {}
    for nombre, rel in todos:
        indice.setdefault(normalizar(nombre), rel)
    if clave in indice:
        return indice[clave]
    cerca = difflib.get_close_matches(clave, list(indice), n=1, cutoff=0.86)
    return indice[cerca[0]] if cerca else None


def leer(rel):
    """Trucos del archivo: [(descripción, código)]."""
    try:
        with open(os.path.join(BASE, rel), encoding="utf-8", errors="ignore") as f:
            texto = f.read()
    except OSError:
        return []
    valores = dict(re.findall(r'^\s*(\w+)\s*=\s*"?(.*?)"?\s*$', texto, re.M))
    res = []
    for i in range(int(valores.get("cheats", "0") or 0)):
        desc = valores.get("cheat%d_desc" % i, "").strip() or "Truco %d" % (i + 1)
        res.append((desc, valores.get("cheat%d_code" % i, "")))
    return res


def preparar(nucleo, stem, rel, activos):
    """Escribe el .cht de este lanzamiento con los trucos elegidos encendidos. Devuelve la carpeta
    para cheat_database_path (siempre: así un juego sin trucos no hereda los de otro)."""
    shutil.rmtree(LANZAMIENTO, ignore_errors=True)
    os.makedirs(LANZAMIENTO, exist_ok=True)
    trucos = leer(rel) if rel and activos and nucleo else []
    if trucos:
        os.makedirs(os.path.join(LANZAMIENTO, nucleo), exist_ok=True)
        with open(os.path.join(LANZAMIENTO, nucleo, stem + ".cht"), "w", encoding="utf-8") as f:
            f.write("cheats = %d\n\n" % len(trucos))
            for i, (desc, codigo) in enumerate(trucos):
                f.write('cheat%d_desc = "%s"\n' % (i, desc.replace('"', "'")))
                f.write('cheat%d_code = "%s"\n' % (i, codigo))
                f.write('cheat%d_enable = %s\n\n' % (i, "true" if i in activos else "false"))
    return LANZAMIENTO
