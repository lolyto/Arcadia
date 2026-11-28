"""Actualizar Arcadia desde GitHub (Ajustes → Actualizar Arcadia → Buscar en GitHub).

Repositorio: https://github.com/lolyto/Arcadia
  1. Si hay una versión publicada (Releases) con el archivo arcadia.tar.gz, se usa esa (se comprueba
     su sha256 cuando GitHub lo informa).
  2. Si no hay versiones publicadas, se mira el código de la rama principal: su arcadia/version.py
     dice la versión, y se descarga el código y se arma el paquete arcadia.tar.gz.
El paquete queda en ~/.cache/arcadia/actualizacion (lo mismo que hace el panel web al subirlo) y se
instala con el mismo camino: arcadia-botones (root) ejecuta arcadia-actualizar y la consola se reinicia.
"""
import hashlib
import json
import os
import re
import shutil
import tarfile
import tempfile
import time
import urllib.error
import urllib.request

from .sistemas import CACHE
from .version import VERSION

REPO = "lolyto/Arcadia"
PAGINA = "https://github.com/" + REPO
API = "https://api.github.com/repos/" + REPO
ACT_DIR = os.path.join(CACHE, "actualizacion")
AGENTE = {"User-Agent": "arcadia", "Accept": "application/vnd.github+json"}


class ErrorGitHub(Exception):
    pass


def _num(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or ""))


def es_mas_nueva(version):
    return _num(version) > _num(VERSION)


def _json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENTE), timeout=20) as r:
        return json.load(r)


def _texto(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "arcadia"}), timeout=20) as r:
        return r.read().decode("utf-8", "ignore")


def ultima():
    """Última versión en GitHub:
    {'version', 'url', 'sha256', 'tam', 'fecha', 'notas', 'origen': 'release'|'rama', 'rama'}."""
    try:
        rel = _json(API + "/releases/latest")
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            # límite de consultas de la API sin cuenta (60 por hora por dirección de internet)
            return _ultima_sin_api()
        if e.code != 404:
            raise ErrorGitHub("GitHub respondió con un error (%s)." % e.code)
        rel = None  # sin versiones publicadas
    except (OSError, ValueError) as e:
        raise ErrorGitHub("No se pudo conectar con GitHub: %s" % e)
    if rel:
        for a in rel.get("assets", []):
            if a.get("name", "").endswith(".tar.gz"):
                dig = a.get("digest") or ""
                return {"origen": "release", "version": rel.get("tag_name", "").lstrip("vV"),
                        "url": a["browser_download_url"], "tam": a.get("size", 0),
                        "sha256": dig[7:] if dig.startswith("sha256:") else None,
                        "fecha": (rel.get("published_at") or "")[:10], "notas": rel.get("body") or ""}
    # sin versión publicada con paquete: el código de la rama principal
    try:
        rama = _json(API).get("default_branch") or "main"
        version_py = _texto("https://raw.githubusercontent.com/%s/%s/arcadia/version.py" % (REPO, rama))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise ErrorGitHub("El repositorio %s todavía no tiene ninguna versión de Arcadia." % PAGINA)
        raise ErrorGitHub("GitHub respondió con un error (%s)." % e.code)
    except (OSError, ValueError) as e:
        raise ErrorGitHub("No se pudo conectar con GitHub: %s" % e)
    m = re.search(r'VERSION\s*=\s*"([^"]+)"', version_py)
    if not m:
        raise ErrorGitHub("No se encontró la versión en el repositorio (arcadia/version.py).")
    return {"origen": "rama", "rama": rama, "version": m.group(1), "sha256": None, "tam": 0, "fecha": "",
            "notas": "", "url": "https://codeload.github.com/%s/tar.gz/refs/heads/%s" % (REPO, rama)}


class _SinRedireccion(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _ultima_sin_api():
    """La última release por la página normal de GitHub (no cuenta para el límite de la API):
    /releases/latest redirige a /releases/tag/v<versión>. Sin sha256 ni notas."""
    abridor = urllib.request.build_opener(_SinRedireccion)
    try:
        abridor.open(urllib.request.Request(PAGINA + "/releases/latest", headers={"User-Agent": "arcadia"}),
                     timeout=20)
        destino = ""
    except urllib.error.HTTPError as e:
        destino = e.headers.get("Location", "") if e.code in (301, 302, 303, 307, 308) else ""
    except OSError as e:
        raise ErrorGitHub("No se pudo conectar con GitHub: %s" % e)
    m = re.search(r"/releases/tag/(v?([\d.]+))$", destino)
    if not m:
        raise ErrorGitHub("GitHub no responde ahora (límite de consultas). Prueba en un rato.")
    return {"origen": "release", "version": m.group(2), "sha256": None, "tam": 0, "fecha": "", "notas": "",
            "url": "%s/releases/download/%s/arcadia.tar.gz" % (PAGINA, m.group(1))}


def version_paquete(ruta):
    """Versión de un arcadia.tar.gz (lee arcadia/arcadia/version.py sin extraerlo), o None."""
    try:
        with tarfile.open(ruta, "r:gz") as t:
            if "arcadia/install.sh" not in set(t.getnames()):
                return None
            f = t.extractfile("arcadia/arcadia/version.py")
            m = re.search(r'VERSION\s*=\s*"([^"]+)"', f.read(4096).decode("utf-8", "ignore")) if f else None
            return m.group(1) if m else None
    except (OSError, KeyError, tarfile.TarError, EOFError):
        return None


def _descargar(url, destino, progreso):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "arcadia"}),
                                timeout=60) as r, open(destino, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        hecho = 0
        while True:
            b = r.read(256 * 1024)
            if not b:
                break
            f.write(b)
            hecho += len(b)
            if progreso:
                progreso("Descargando Arcadia… %d %%" % (hecho * 100 // total) if total
                         else "Descargando Arcadia… %d KB" % (hecho >> 10))


def _sha256(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def _armar_paquete(codigo, destino, tmp):
    """Código de la rama (tar.gz de GitHub, «Arcadia-main/…») -> paquete arcadia.tar.gz («arcadia/…»)."""
    sal = os.path.join(tmp, "codigo")
    with tarfile.open(codigo, "r:gz") as t:
        t.extractall(sal, filter="data")  # «data»: sin rutas fuera de la carpeta ni dispositivos
    raiz = None
    for base, dirs, archivos in os.walk(sal):
        if "install.sh" in archivos and os.path.isfile(os.path.join(base, "arcadia", "version.py")):
            raiz = base
            break
        if base.count(os.sep) - sal.count(os.sep) >= 2:
            dirs[:] = []
    if not raiz:
        raise ErrorGitHub("El código del repositorio no tiene la forma de Arcadia (falta install.sh).")
    with tarfile.open(destino, "w:gz") as t:
        t.add(raiz, arcname="arcadia", filter=lambda ti: None if "/.git" in "/" + ti.name else ti)


def descargar(info, progreso=None):
    """Descarga la versión indicada y la deja lista para instalar. Devuelve la versión."""
    os.makedirs(ACT_DIR, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="github-", dir=ACT_DIR)
    try:
        bajado = os.path.join(tmp, "bajado.tar.gz")
        try:
            _descargar(info["url"], bajado, progreso)
        except (OSError, ValueError) as e:
            raise ErrorGitHub("No se pudo descargar: %s" % e)
        if info.get("sha256"):
            if progreso:
                progreso("Comprobando la descarga…")
            if _sha256(bajado) != info["sha256"]:
                raise ErrorGitHub("La descarga está dañada (sha256 distinto). Prueba otra vez.")
        paquete = bajado
        if info.get("origen") == "rama":
            if progreso:
                progreso("Preparando el paquete…")
            paquete = os.path.join(tmp, "arcadia.tar.gz")
            _armar_paquete(bajado, paquete, tmp)
        version = version_paquete(paquete)
        if not version:
            raise ErrorGitHub("Lo descargado no es un paquete de Arcadia.")
        os.replace(paquete, os.path.join(ACT_DIR, "arcadia.tar.gz"))
        with open(os.path.join(ACT_DIR, "pendiente.json"), "w") as f:
            json.dump({"version": version, "fecha": int(time.time()), "origen": "github"}, f)
        return version
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
