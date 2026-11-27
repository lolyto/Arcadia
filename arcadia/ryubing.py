"""Actualización de Ryubing (emulador de Switch) desde la consola, sin root.

La versión que instala «arcadia-switch» vive en /opt/ryujinx. Las actualizaciones hechas desde
Ajustes → Ryubing van a ~/.local/share/arcadia/ryubing/versiones/<versión>; «app» es un enlace a la
que está en uso y se conserva la anterior. Si existe, se usa esa en vez de la de /opt.

Dos canales, ambos publicados en git.ryujinx.app:
  - estable: versiones probadas (pocas al año),
  - canary: compilaciones casi diarias, con lo último pero menos probadas.
La configuración, las partidas, las claves y el firmware se comparten (~/.config/Ryujinx).
"""
import json
import os
import re
import shutil
import tarfile
import tempfile
import urllib.request

from .sistemas import DATOS, HOME

CANALES = {
    "estable": "https://git.ryujinx.app/api/v1/repos/projects/Ryubing/releases?limit=10",
    "canary": "https://git.ryujinx.app/api/v1/repos/Ryubing/Canary/releases?limit=10",
}
NOMBRES = {"estable": "estable", "canary": "canary (de prueba)"}
DIR = os.path.join(DATOS, "ryubing")
VERSIONES = os.path.join(DIR, "versiones")
APP = os.path.join(DIR, "app")
PROGRAMA_PROPIO = os.path.join(APP, "Ryujinx")
PROGRAMA_OPT = "/opt/ryujinx/Ryujinx"
AGENTE = {"User-Agent": "arcadia"}


class ErrorRyubing(Exception):
    pass


def programa():
    """Ejecutable en uso: la versión actualizada desde Arcadia o, si no hay, la de /opt."""
    for p in (PROGRAMA_PROPIO, PROGRAMA_OPT):
        if os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    return PROGRAMA_OPT


def version_instalada():
    """{'version', 'canal'} de la versión en uso, o None si no se sabe."""
    try:
        with open(os.path.join(APP, "arcadia.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        pass
    try:
        with open("/opt/ryujinx/VERSION_ARCADIA") as f:
            return {"version": f.read().strip(), "canal": "estable"}
    except OSError:
        pass
    # instalaciones antiguas sin archivo de versión: la del último registro de Ryujinx
    logs = os.path.join(HOME, ".config", "Ryujinx", "Logs")
    try:
        nombres = sorted(os.listdir(logs), key=lambda n: os.path.getmtime(os.path.join(logs, n)))
    except OSError:
        nombres = []
    for n in reversed(nombres):
        m = re.match(r"Ryujinx_(?:canary_)?([\d.]+)_", n, re.I)
        if m:
            return {"version": m.group(1), "canal": "canary" if "canary" in n.lower() else "estable"}
    return None


def texto_version():
    v = version_instalada()
    if not v:
        return "Instalado" if os.path.isfile(programa()) else "No instalado"
    return v["version"] + (" canary" if v.get("canal") == "canary" else "")


def _num(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or ""))


def ultima(canal):
    """Última versión de un canal: {'canal', 'version', 'url', 'tam', 'fecha'}."""
    try:
        with urllib.request.urlopen(urllib.request.Request(CANALES[canal], headers=AGENTE), timeout=20) as r:
            lista = json.load(r)
    except (OSError, ValueError) as e:
        raise ErrorRyubing("No se pudo consultar git.ryujinx.app: %s" % e)
    for rel in lista:
        if rel.get("draft"):
            continue
        for a in rel.get("assets", []):
            if re.search(r"-linux_x64\.tar\.gz$", a.get("name", "")):
                return {"canal": canal, "version": rel.get("tag_name", ""), "url": a["browser_download_url"],
                        "tam": a.get("size", 0), "fecha": (rel.get("published_at") or "")[:10]}
    raise ErrorRyubing("No hay versiones de Ryubing para Linux en el canal %s." % canal)


def novedades():
    """Versiones más nuevas que la instalada, por canal: [info, ...] (puede estar vacía)."""
    actual = version_instalada()
    res = []
    for canal in ("estable", "canary"):
        try:
            info = ultima(canal)
        except ErrorRyubing:
            continue
        if not actual or _num(info["version"]) > _num(actual["version"]):
            res.append(info)
    if not res and actual is None:
        raise ErrorRyubing("No se pudo consultar ninguna versión de Ryubing.")
    return res


def _descargar(url, destino, progreso):
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENTE), timeout=60) as r, \
            open(destino, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        hecho = 0
        while True:
            b = r.read(1024 * 1024)
            if not b:
                break
            f.write(b)
            hecho += len(b)
            if progreso and total:
                progreso("Descargando Ryubing… %d %%  (%d de %d MB)" % (hecho * 100 // total, hecho >> 20,
                                                                       total >> 20))


def instalar(info, progreso=None):
    """Descarga e instala la versión indicada (de ultima/novedades). Devuelve el texto de la versión."""
    os.makedirs(VERSIONES, exist_ok=True)
    nombre = "%s-%s" % (info["canal"], info["version"])
    destino = os.path.join(VERSIONES, nombre)
    with tempfile.TemporaryDirectory(dir=DIR) as tmp:
        tgz = os.path.join(tmp, "r.tar.gz")
        _descargar(info["url"], tgz, progreso)
        if progreso:
            progreso("Descomprimiendo Ryubing %s…" % info["version"])
        sal = os.path.join(tmp, "x")
        with tarfile.open(tgz) as t:
            t.extractall(sal, filter="data")  # «data»: sin rutas fuera de la carpeta ni dispositivos
        exe = None
        for raiz, _dirs, archivos in os.walk(sal):
            if "Ryujinx" in archivos and raiz.count(os.sep) - sal.count(os.sep) <= 2:
                exe = os.path.join(raiz, "Ryujinx")
                break
        if not exe:
            raise ErrorRyubing("El paquete descargado no tiene el formato esperado.")
        os.chmod(exe, 0o755)
        with open(os.path.join(os.path.dirname(exe), "arcadia.json"), "w") as f:
            json.dump({"version": info["version"], "canal": info["canal"]}, f)
        shutil.rmtree(destino, ignore_errors=True)
        shutil.move(os.path.dirname(exe), destino)
    # cambiar el enlace de forma atómica y conservar solo la anterior
    anterior = os.path.realpath(APP) if os.path.islink(APP) else None
    tmp_link = APP + ".nuevo"
    if os.path.lexists(tmp_link):
        os.remove(tmp_link)
    os.symlink(destino, tmp_link)
    os.replace(tmp_link, APP)
    for n in os.listdir(VERSIONES):
        p = os.path.join(VERSIONES, n)
        if p not in (destino, anterior):
            shutil.rmtree(p, ignore_errors=True)
    return info["version"] + (" canary" if info["canal"] == "canary" else "")


def volver_a_anterior():
    """Usa la otra versión guardada (o la de /opt si no hay otra). Devuelve el texto de la versión."""
    actual = os.path.realpath(APP) if os.path.islink(APP) else None
    otras = [os.path.join(VERSIONES, n) for n in os.listdir(VERSIONES)] if os.path.isdir(VERSIONES) else []
    otras = [p for p in otras if p != actual and os.path.isfile(os.path.join(p, "Ryujinx"))]
    if os.path.lexists(APP):
        os.remove(APP)
    if otras:
        os.symlink(otras[0], APP)
    return texto_version()


def hay_anterior():
    actual = os.path.realpath(APP) if os.path.islink(APP) else None
    if actual is None:
        return False
    otras = [n for n in os.listdir(VERSIONES) if os.path.join(VERSIONES, n) != actual] \
        if os.path.isdir(VERSIONES) else []
    return bool(otras) or os.path.isfile(PROGRAMA_OPT)
