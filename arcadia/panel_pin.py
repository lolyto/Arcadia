"""PIN del panel web: para entrar desde otro equipo hay que escribir el PIN que muestra la consola
(Panel web en el inicio o en Ajustes). Tras acertarlo, ese navegador queda recordado (cookie).

~/.local/share/arcadia/panel.json: {"pin": "123456", "sesiones": [token, ...]}
Cambiar el PIN cierra todas las sesiones recordadas.
"""
import json
import os
import secrets

from .sistemas import CACHE, DATOS

RUTA = os.path.join(DATOS, "panel.json")
PEDIDO = os.path.join(CACHE, "panel-pin-pedido")  # el panel lo toca cuando alguien pide entrar
MAX_SESIONES = 30


def _leer():
    try:
        with open(RUTA, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _escribir(d):
    os.makedirs(DATOS, exist_ok=True)
    tmp = RUTA + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(d, f)
    os.replace(tmp, RUTA)


def _nuevo():
    return "%06d" % secrets.randbelow(10 ** 6)


def datos():
    d = _leer()
    p = d.get("pin")
    if not (isinstance(p, str) and len(p) == 6 and p.isdigit()):
        d = {"pin": _nuevo(), "sesiones": []}
        _escribir(d)
    return d


def pin():
    return datos()["pin"]


def cambiar_pin():
    """PIN nuevo; los navegadores que ya habían entrado tendrán que volver a escribirlo."""
    d = {"pin": _nuevo(), "sesiones": []}
    _escribir(d)
    return d["pin"]


def comprobar(intento):
    return secrets.compare_digest(str(intento or "").strip(), pin())


def crear_sesion():
    d = datos()
    t = secrets.token_urlsafe(24)
    d["sesiones"] = (list(d.get("sesiones", [])) + [t])[-MAX_SESIONES:]
    _escribir(d)
    return t


def sesion_valida(t):
    return bool(t) and any(secrets.compare_digest(t, s) for s in datos().get("sesiones", []))


def avisar_pedido():
    """Alguien abrió el panel sin PIN: la consola lo muestra en pantalla."""
    try:
        os.makedirs(CACHE, exist_ok=True)
        with open(PEDIDO, "w"):
            pass
    except OSError:
        pass
