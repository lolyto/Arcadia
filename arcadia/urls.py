"""Direcciones web: lo comparten la interfaz de Arcadia y el navegador."""
import re
import urllib.parse

BUSCADOR = "https://www.google.com/search?q="

# equipos de la red de casa (IP, localhost, nombre.local o nombre:puerto): casi nunca tienen https
_LOCAL = re.compile(r"^(localhost|\d{1,3}(\.\d{1,3}){3}|[\w-]+\.local|\[[0-9a-f:]+\])(:\d+)?([/?#].*)?$", re.I)
_CON_PUERTO = re.compile(r"^[\w.-]+:\d{1,5}([/?#].*)?$")


def normalizar_url(texto):
    """«ejemplo.com» -> «https://ejemplo.com»; «192.168.1.5:8080» -> «http://192.168.1.5:8080»;
    si no parece una dirección, búsqueda en Google."""
    t = texto.strip()
    if not t:
        return ""
    if "://" in t or t.startswith(("about:", "file:", "data:")):
        return t
    if " " not in t and (_LOCAL.match(t) or (_CON_PUERTO.match(t) and "." not in t.split(":")[0])):
        return "http://" + t
    if " " not in t and "." in t:
        return "https://" + t
    return BUSCADOR + urllib.parse.quote_plus(t)


def url_corta(url, maximo=48):
    u = url.split("://", 1)[-1].rstrip("/")
    if u.startswith("www."):
        u = u[4:]
    return u if len(u) <= maximo else u[:maximo - 1] + "…"
