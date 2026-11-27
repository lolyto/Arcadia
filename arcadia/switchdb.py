"""Catálogo local de carátulas de Switch / Switch 2 en SQLite.

Los datos salen de titledb (github.com/blawar/titledb): nombre, editor, fecha e icono oficial
de la eShop de cada juego. Las imágenes se reducen a TAM px en JPEG y se guardan dentro de la
base (~/.local/share/arcadia/switch_caratulas.db), así la consola las tiene sin conexión.

Uso:  python3 -m arcadia.switchdb            descarga todo lo que falte (se puede cortar y retomar)
      python3 -m arcadia.switchdb --estado   resumen
"""
import io
import json
import os
import re
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from .sistemas import DATOS

DB = os.path.join(DATOS, "switch_caratulas.db")
TITLEDB = "https://raw.githubusercontent.com/blawar/titledb/master/US.en.json"
CABECERAS = {"User-Agent": "Arcadia-retro-frontend"}
TAM = 400
HILOS = 8
DIAS_CATALOGO = 30
SISTEMAS_SW = ("switch", "switch2")
_ID = re.compile(r"[\[\(]([0-9A-Fa-f]{16})[\]\)]")
_bloqueo_img = threading.Lock()


def conectar():
    os.makedirs(DATOS, exist_ok=True)
    db = sqlite3.connect(DB, timeout=60, check_same_thread=False)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS juegos(
            id TEXT PRIMARY KEY, nombre TEXT, editor TEXT, fecha TEXT, url TEXT,
            imagen BLOB, estado TEXT, intento REAL);
        CREATE TABLE IF NOT EXISTS nombres(normal TEXT, id TEXT, PRIMARY KEY(normal, id));
        CREATE TABLE IF NOT EXISTS meta(clave TEXT PRIMARY KEY, valor TEXT);
    """)
    return db


def _bajar(url, timeout=60):
    req = urllib.request.Request(url, headers=CABECERAS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def normalizar(nombre):
    from .caratulas import normalizar as norm
    nombre = re.sub("[™®©]", "", nombre)
    return norm(nombre + ".x")  # la extensión falsa evita que "Mr. Driller" se corte en el punto


def actualizar_catalogo(db, forzar=False):
    """Descarga la lista de juegos de titledb (unos 90 MB) si no está o tiene más de 30 días."""
    fila = db.execute("SELECT valor FROM meta WHERE clave='catalogo'").fetchone()
    if fila and not forzar and time.time() - float(fila[0]) < DIAS_CATALOGO * 86400:
        return 0
    datos = json.loads(_bajar(TITLEDB, 600))
    filas, nombres = {}, set()
    for e in datos.values():
        tid = (e.get("id") or "").upper()
        if len(tid) != 16 or not e.get("name"):
            continue
        nombres.add((normalizar(e["name"]), tid))
        if not e.get("iconUrl"):
            continue
        # algunas ediciones (p. ej. «Nintendo Switch 2 Edition») repiten el id: quedarse con la original
        if tid not in filas or len(e["name"]) < len(filas[tid][0]):
            filas[tid] = (e["name"], e.get("publisher") or "", str(e.get("releaseDate") or ""), e["iconUrl"])
    del datos
    with db:
        for tid, (nombre, editor, fecha, url) in filas.items():
            viejo = db.execute("SELECT url FROM juegos WHERE id=?", (tid,)).fetchone()
            if viejo is None:
                db.execute("INSERT INTO juegos VALUES (?,?,?,?,?,NULL,NULL,NULL)", (tid, nombre, editor, fecha, url))
            elif viejo[0] != url:  # Nintendo cambió el icono: volver a bajarlo
                db.execute("UPDATE juegos SET nombre=?, editor=?, fecha=?, url=?, imagen=NULL, estado=NULL "
                           "WHERE id=?", (nombre, editor, fecha, url, tid))
            else:
                db.execute("UPDATE juegos SET nombre=?, editor=?, fecha=? WHERE id=?", (nombre, editor, fecha, tid))
        db.executemany("INSERT OR IGNORE INTO nombres VALUES (?,?)", [n for n in nombres if n[0]])
        db.execute("INSERT OR REPLACE INTO meta VALUES ('catalogo', ?)", (str(time.time()),))
    return len(filas)


def _reducir(datos):
    import pygame
    with _bloqueo_img:
        img = pygame.image.load(io.BytesIO(datos), "x.jpg")
        w, h = img.get_size()
        if max(w, h) > TAM:
            e = TAM / max(w, h)
            img = pygame.transform.smoothscale(img, (max(1, round(w * e)), max(1, round(h * e))))
        out = io.BytesIO()
        pygame.image.save(img, out, "x.jpg")
        return out.getvalue()


def _icono(url):
    """JPEG reducido, o None si Nintendo ya no tiene la imagen."""
    try:
        return _reducir(_bajar(url))
    except urllib.error.HTTPError as e:
        if e.code in (403, 404, 410):
            return None
        raise


def descargar_todo(progreso=None, hilos=HILOS):
    """Baja todas las carátulas que falten. Devuelve (bajadas, sin_imagen, errores)."""
    db = conectar()
    try:
        actualizar_catalogo(db)
        pendientes = db.execute("SELECT id, url FROM juegos WHERE imagen IS NULL AND "
                                "(estado IS NULL OR estado='error') ORDER BY id").fetchall()
        total = len(pendientes)
        bajadas = sin = errores = hechos = 0
        guardar = threading.Lock()

        def una(fila):
            tid, url = fila
            try:
                return tid, _icono(url), None
            except Exception as e:  # red caída, imagen corrupta...: se reintenta la próxima vez
                return tid, None, e

        with ThreadPoolExecutor(hilos) as ex:
            for tid, img, err in ex.map(una, pendientes):
                hechos += 1
                with guardar, db:
                    if img:
                        bajadas += 1
                        db.execute("UPDATE juegos SET imagen=?, estado='ok', intento=? WHERE id=?",
                                   (img, time.time(), tid))
                    elif err is None:
                        sin += 1
                        db.execute("UPDATE juegos SET estado='no', intento=? WHERE id=?", (time.time(), tid))
                    else:
                        errores += 1
                        db.execute("UPDATE juegos SET estado='error', intento=? WHERE id=?", (time.time(), tid))
                if progreso:
                    progreso(hechos, total, tid)
        return bajadas, sin, errores
    finally:
        db.close()


def ids_de(archivo):
    """Ids posibles del juego base a partir del nombre ("... [01007EF00011E000] ...")."""
    res = []
    for m in _ID.findall(archivo):
        n = int(m, 16)
        for c in (n, n & ~0xFFF, (n - 0x1000) & ~0xFFF):  # juego, actualización, DLC
            t = "%016X" % c
            if t not in res:
                res.append(t)
    return res


def imagen_de(db, juego):
    """JPEG de la carátula para un juego de Switch: por id del archivo y, si no, por nombre."""
    ids = ids_de(juego.archivo)
    normal = normalizar(juego.archivo)
    if normal:
        ids += [r[0] for r in db.execute("SELECT id FROM nombres WHERE normal=? ORDER BY id", (normal,))]
    for tid in ids:
        fila = db.execute("SELECT imagen, url, estado FROM juegos WHERE id=?", (tid,)).fetchone()
        if not fila:
            continue
        if fila[0]:
            return fila[0]
        if fila[2] != "no":  # aún no se bajó: traer solo esta
            img = _icono(fila[1])
            with db:
                db.execute("UPDATE juegos SET imagen=?, estado=?, intento=? WHERE id=?",
                           (img, "ok" if img else "no", time.time(), tid))
            if img:
                return img
    return None


def buscar(juego):
    """Guarda la carátula en roms/<consola>/media. True si la encontró."""
    db = conectar()
    try:
        actualizar_catalogo(db)
        img = imagen_de(db, juego)
    finally:
        db.close()
    if not img:
        return False
    os.makedirs(juego.sistema.carpeta_media, exist_ok=True)
    destino = os.path.join(juego.sistema.carpeta_media, os.path.splitext(juego.archivo)[0] + ".jpg")
    tmp = os.path.join(juego.sistema.carpeta_media, ".descargando.jpg")
    with open(tmp, "wb") as f:
        f.write(img)
    os.replace(tmp, destino)
    return True


def estado():
    db = conectar()
    try:
        t = dict(db.execute("SELECT COALESCE(estado,'pendiente'), COUNT(*) FROM juegos GROUP BY 1").fetchall())
        mb = (db.execute("SELECT COALESCE(SUM(LENGTH(imagen)),0) FROM juegos").fetchone()[0]) / 1e6
    finally:
        db.close()
    return t, mb


def main():
    if "--estado" in sys.argv:
        t, mb = estado()
        print("Carátulas: %s  (%.0f MB en %s)" % (t, mb, DB))
        return
    ultimo = [0.0]

    def progreso(i, n, tid):
        if time.time() - ultimo[0] > 5 or i == n:
            ultimo[0] = time.time()
            print("%d/%d  %s" % (i, n, tid), flush=True)

    print("Catálogo: %s" % TITLEDB, flush=True)
    b, s, e = descargar_todo(progreso)
    t, mb = estado()
    print("Listo: %d nuevas, %d sin imagen en la eShop, %d errores (se reintentan la próxima vez)." % (b, s, e))
    print("Total en la base: %s  (%.0f MB)" % (t, mb))


if __name__ == "__main__":
    main()
