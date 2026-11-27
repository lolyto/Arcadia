"""Respaldo de partidas: un zip con todo lo guardado por los juegos, para descargarlo desde el panel
web y restaurarlo en esta consola o en otra.

Incluye las partidas de RetroArch (memoria del cartucho y estados guardados), las copias de
«Mantener Select», las de Switch (Ryubing) y Switch 2 (Fritchii) con sus perfiles de usuario, y los
datos de Arcadia (favoritos, historial, perfiles y ajustes). No incluye juegos, BIOS ni capturas.

Al restaurar se guarda antes un respaldo automático de lo que había (~/respaldos), y solo se
escriben archivos dentro de las carpetas de esta lista.
"""
import os
import re
import shutil
import tempfile
import time
import zipfile

from .sistemas import HOME

# (carpeta o archivo relativo a la carpeta personal, descripción)
CONTENIDO = [
    ("saves", "RetroArch: memoria de los cartuchos"),
    ("states", "RetroArch: estados guardados"),
    (".config/retroarch/saves", "RetroArch: memoria de los cartuchos (ubicación antigua)"),
    (".config/retroarch/states", "RetroArch: estados guardados (ubicación antigua)"),
    (".local/share/arcadia/partidas", "Copias de «Mantener Select»"),
    (".local/share/arcadia/datos.json", "Arcadia: favoritos, historial, perfiles y ajustes"),
    (".config/Ryujinx/bis/user/save", "Switch (Ryubing): partidas"),
    (".config/Ryujinx/bis/user/saveMeta", "Switch (Ryubing): datos de las partidas"),
    (".config/Ryujinx/bis/system/save", "Switch (Ryubing): perfiles de usuario"),
    (".config/Ryujinx/system/Profiles.json", "Switch (Ryubing): perfiles de usuario"),
    (".local/share/fritchii/nand/user/save", "Switch 2 (Fritchii): partidas"),
    (".local/share/fritchii/nand/system/save", "Switch 2 (Fritchii): perfiles de usuario"),
]
CARPETA = os.path.join(HOME, "respaldos")  # respaldos automáticos antes de restaurar
GUARDAR_AUTO = 5
MARCA = "arcadia-respaldo.txt"
EMULADORES = ("retroarch", "Ryujinx", "lichii")


class ErrorRespaldo(Exception):
    pass


def _archivos():
    """[(ruta absoluta, nombre dentro del zip)] de todo lo que se respalda."""
    res = []
    for rel, _desc in CONTENIDO:
        p = os.path.join(HOME, rel)
        if os.path.isfile(p):
            res.append((p, rel))
        elif os.path.isdir(p):
            for raiz, _dirs, archivos in os.walk(p):
                for a in archivos:
                    ap = os.path.join(raiz, a)
                    if os.path.isfile(ap) and not os.path.islink(ap):
                        res.append((ap, os.path.relpath(ap, HOME).replace(os.sep, "/")))
    return res


def resumen():
    """{'archivos', 'bytes', 'automaticos': [nombres]} para el panel."""
    archivos = _archivos()
    tam = 0
    for p, _ in archivos:
        try:
            tam += os.path.getsize(p)
        except OSError:
            pass
    return {"archivos": len(archivos), "bytes": tam, "automaticos": automaticos()}


def nombre_zip():
    import socket
    equipo = re.sub(r"[^A-Za-z0-9_-]", "", socket.gethostname() or "arcadia") or "arcadia"
    return "partidas-%s-%s.zip" % (equipo, time.strftime("%Y-%m-%d_%H%M"))


def crear(destino):
    """Escribe el zip en «destino». Devuelve cuántos archivos guardó."""
    from .version import VERSION
    archivos = _archivos()
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.writestr(MARCA, "Respaldo de partidas de Arcadia %s\nCreado: %s\nArchivos: %d\n" % (
            VERSION, time.strftime("%Y-%m-%d %H:%M"), len(archivos)))
        for p, nombre in archivos:
            try:
                z.write(p, nombre)
            except OSError:
                pass  # un archivo que se borró mientras tanto
    return len(archivos)


def emulador_abierto():
    """Nombre del emulador en marcha (restaurar con un juego abierto mezclaría partidas), o None."""
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open("/proc/%s/comm" % pid) as f:
                comm = f.read().strip()
        except OSError:
            continue
        for e in EMULADORES:
            if comm.lower().startswith(e.lower()[:15]):
                return e
    return None


def _permitido(nombre):
    """True si «nombre» (ruta dentro del zip) cae dentro de algo de CONTENIDO."""
    n = nombre.replace("\\", "/")
    if n.startswith("/") or any(p in ("..", "") for p in n.split("/")):
        return False
    return any(n == rel or n.startswith(rel + "/") for rel, _ in CONTENIDO)


def automaticos():
    try:
        return sorted((n for n in os.listdir(CARPETA) if n.endswith(".zip")), reverse=True)
    except OSError:
        return []


def restaurar(zip_ruta):
    """Copia las partidas del zip encima de las actuales (las que no están en el zip se dejan).
    Antes guarda un respaldo automático. Devuelve (restaurados, nombre del respaldo automático)."""
    abierto = emulador_abierto()
    if abierto:
        raise ErrorRespaldo("Cierra el juego que está abierto (%s) antes de restaurar." % abierto)
    try:
        z = zipfile.ZipFile(zip_ruta)
    except (OSError, zipfile.BadZipFile):
        raise ErrorRespaldo("El archivo no es un zip válido.")
    with z:
        if MARCA not in z.namelist():
            raise ErrorRespaldo("Este zip no es un respaldo de partidas de Arcadia.")
        validos = [i for i in z.infolist() if not i.is_dir() and _permitido(i.filename)]
        if not validos:
            raise ErrorRespaldo("El respaldo no tiene partidas.")
        os.makedirs(CARPETA, exist_ok=True)
        previo = os.path.join(CARPETA, "antes-de-restaurar-%s.zip" % time.strftime("%Y-%m-%d_%H%M%S"))
        crear(previo)
        for viejo in automaticos()[GUARDAR_AUTO:]:
            try:
                os.remove(os.path.join(CARPETA, viejo))
            except OSError:
                pass
        n = 0
        for info in validos:
            destino = os.path.join(HOME, *info.filename.replace("\\", "/").split("/"))
            if os.path.islink(destino):
                os.remove(destino)
            os.makedirs(os.path.dirname(destino), exist_ok=True)
            tmp = destino + ".restaurando"
            with z.open(info) as src, open(tmp, "wb") as dst:
                shutil.copyfileobj(src, dst, 1024 * 1024)
            os.replace(tmp, destino)
            n += 1
    return n, os.path.basename(previo)


def ruta_automatico(nombre):
    n = os.path.basename(nombre or "")
    p = os.path.join(CARPETA, n)
    return p if n.endswith(".zip") and os.path.isfile(p) else None


def zip_temporal():
    """Crea el respaldo en un archivo temporal (lo borra quien lo usa). Devuelve la ruta."""
    os.makedirs(os.path.join(HOME, ".cache", "arcadia"), exist_ok=True)
    fd, ruta = tempfile.mkstemp(prefix="respaldo-", suffix=".zip", dir=os.path.join(HOME, ".cache", "arcadia"))
    os.close(fd)
    try:
        crear(ruta)
    except Exception:
        os.remove(ruta)
        raise
    return ruta
