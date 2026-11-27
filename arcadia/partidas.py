"""Partidas guardadas (instantáneas de RetroArch) que administra Arcadia.

Al mantener Select, arcadia-botones pide a RetroArch que guarde (SAVE_STATE, siempre en la misma
ranura) y copia ese archivo aquí:
    ~/.local/share/arcadia/partidas/<núcleo>/<juego>.<milisegundos>.state
Se conservan las MAX más recientes de cada juego. Para continuar una, la interfaz la copia como
~/states/<núcleo>/<juego>.state.auto y abre RetroArch con savestate_auto_load (las ranuras
automáticas y --entryslot de RetroArch 1.20 no funcionaron bien).

Sin dependencias (lo usa también el servicio de botones, que corre como root).
"""
import os
import re
import shutil
import time

MAX = 3
_ESTADO = re.compile(r"^(.+)\.state\d*$")  # archivo de RetroArch: <juego>.state, <juego>.state1…


def carpeta(casa):
    return os.path.join(casa, ".local", "share", "arcadia", "partidas")


def estados(casa):
    return os.path.join(casa, "states")  # savestate_directory de retroarch-arcadia.cfg


def _crear(ruta, uid, gid):
    """os.makedirs que deja las carpetas nuevas a nombre del usuario (botones corre como root)."""
    faltan = []
    while ruta and not os.path.isdir(ruta):
        faltan.append(ruta)
        ruta = os.path.dirname(ruta)
    for d in reversed(faltan):
        os.mkdir(d)
        if uid is not None:
            os.chown(d, uid, gid)


def _patron(juego):
    return re.compile(r"^" + re.escape(juego) + r"\.(\d+)\.state$")


def lista(casa, nucleo, juego):
    """[(ruta, fecha)] de las partidas del juego, de la más reciente a la más antigua."""
    d = os.path.join(carpeta(casa), nucleo)
    pat = _patron(juego)
    res = []
    try:
        nombres = os.listdir(d)
    except OSError:
        return []
    for n in nombres:
        m = pat.match(n)
        if m:
            res.append((os.path.join(d, n), int(m.group(1)) / 1000.0))
    return sorted(res, key=lambda x: -x[1])


def guardar_copia(casa, origen, uid=None, gid=None):
    """Copia la instantánea recién escrita por RetroArch y borra las que sobran."""
    nucleo = os.path.basename(os.path.dirname(origen))
    m = _ESTADO.match(os.path.basename(origen))
    if not m:
        raise OSError("nombre de instantánea inesperado: %s" % origen)
    juego = m.group(1)
    d = os.path.join(carpeta(casa), nucleo)
    _crear(d, uid, gid)
    destino = os.path.join(d, "%s.%d.state" % (juego, int(time.time() * 1000)))
    tmp = os.path.join(d, ".copiando.state")
    shutil.copyfile(origen, tmp)
    if uid is not None:
        os.chown(tmp, uid, gid)
    os.replace(tmp, destino)
    for ruta, _ in lista(casa, nucleo, juego)[MAX:]:
        try:
            os.remove(ruta)
        except OSError:
            pass
    return destino


def reciente(casa, desde):
    """Instantánea de RetroArch escrita después de «desde» (time.time()), o None."""
    base = estados(casa)
    try:
        nucleos = os.listdir(base)
    except OSError:
        return None
    mejor, t_mejor = None, desde
    for nucleo in nucleos:
        d = os.path.join(base, nucleo)
        try:
            nombres = os.listdir(d)
        except OSError:
            continue
        for n in nombres:
            if not _ESTADO.match(n):
                continue
            try:
                t = os.path.getmtime(os.path.join(d, n))
            except OSError:
                continue
            if t >= t_mejor:
                mejor, t_mejor = os.path.join(d, n), t
    return mejor
