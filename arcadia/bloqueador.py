"""Bloqueador de anuncios del navegador de Arcadia.

Usa las listas públicas EasyList (anuncios), EasyPrivacy (rastreadores) y EasyList Spanish, y
las convierte al formato de «content blockers» de WebKit (el mismo de Safari): reglas que
bloquean peticiones de red y reglas que ocultan elementos de la página con CSS. WebKit compila
las reglas una vez y las guarda; las listas se actualizan cada 7 días.

La conversión es Python puro (se puede probar sin WebKit); la compilación está en Compilador.
"""
import json
import os
import re
import threading
import time
import urllib.request

from .sistemas import DATOS

CARPETA = os.path.join(DATOS, "bloqueador")
LISTAS = [
    ("easylist", "https://easylist.to/easylist/easylist.txt"),
    ("easyprivacy", "https://easylist.to/easylist/easyprivacy.txt"),
    ("easylistspanish", "https://easylist-downloads.adblockplus.org/easylistspanish.txt"),
]
DIAS_ACTUALIZAR = 7
TROZO = 12000          # reglas de bloqueo por lista compilada (WebKit admite listas grandes, pero
                       # si un trozo falla al compilar se pierde menos)
SELECTORES_POR_REGLA = 400

# Siempre activas, aunque aún no se hayan descargado las listas: redes de publicidad emergente
# y de anuncios más comunes.
DOMINIOS_BASE = [
    "doubleclick.net", "googlesyndication.com", "googleadservices.com", "adservice.google.com",
    "googletagservices.com", "amazon-adsystem.com", "adnxs.com", "taboola.com", "outbrain.com",
    "popads.net", "popcash.net", "propellerads.com", "propellerclick.com", "adsterra.com",
    "adsterratech.com", "exoclick.com", "exosrv.com", "juicyads.com", "trafficjunky.net",
    "hilltopads.net", "clickadu.com", "admaven.com", "ad-maven.com", "onclickads.net",
    "onclkds.com", "monetag.com", "richpartners.co", "galaksion.com", "a-ads.com",
    "mgid.com", "revcontent.com", "zedo.com", "adcash.com", "bidvertiser.com", "yllix.com",
    "pushame.com", "pushnest.com", "realsrv.com", "highperformanceformat.com",
    "profitablegatecpm.com", "effectivegatecpm.com", "highcpmgate.com", "displayvertising.com",
]

TIPOS = {
    "script": "script", "image": "image", "stylesheet": "style-sheet", "font": "font",
    "media": "media", "object": "media", "xmlhttprequest": "raw", "websocket": "raw",
    "ping": "raw", "other": "raw", "subdocument": "document", "document": "document",
}
OPCIONES_IGNORABLES = {"match-case", "important", "all", "1p", "first-party", "3p", "third-party",
                       "~third-party", "~first-party", "~1p", "~3p"}
SELECTOR_RARO = re.compile(r":-abp-|:has-text|:xpath|:matches-|:upward|:remove|:style|\[-ext-|"
                           r":contains|:min-text-length|:watch-attr|:others|:if\(|:nth-ancestor")


def _patron(p):
    """Patrón de Adblock -> url-filter (regex reducida de WebKit). None si no se puede."""
    if not p or p in ("*", "|", "||") or len(p.strip("*|^")) < 3:
        return None
    try:
        p.encode("ascii")
    except UnicodeEncodeError:
        return None
    r = ""
    if p.startswith("||"):
        r = "^[htpsw]+://([a-z0-9-]+\\.)*"
        p = p[2:]
    elif p.startswith("|"):
        r = "^"
        p = p[1:]
    fin = p.endswith("|")
    if fin:
        p = p[:-1]
    p = p.rstrip("^") if not fin else p
    for ch in p:
        if ch == "*":
            r += ".*"
        elif ch == "^":
            r += "[/:?&=]"
        elif ch in ".+?()[]{}\\$|":
            r += "\\" + ch
        else:
            r += ch
    if fin:
        r += "$"
    while r.startswith(".*"):
        r = r[2:]
    return r or None


def _red(linea):
    """Regla de red -> (es_excepción, regla) o None."""
    excep = linea.startswith("@@")
    if excep:
        linea = linea[2:]
    opciones = ""
    if "$" in linea and not (linea.startswith("/") and linea.endswith("/")):
        linea, opciones = linea.rsplit("$", 1)
    if linea.startswith("/") and linea.endswith("/") and len(linea) > 2:
        return None  # expresiones regulares completas: WebKit no admite casi ninguna
    trig = {}
    tipos, si, no = [], [], []
    tercero = None
    for o in opciones.split(",") if opciones else []:
        o = o.strip()
        neg = o.startswith("~")
        n = o.lstrip("~")
        if n in TIPOS:
            if neg:
                return None
            tipos.append(TIPOS[n])
        elif n in ("third-party", "3p"):
            tercero = not neg
        elif n in ("first-party", "1p"):
            tercero = neg
        elif n.startswith("domain="):
            for d in n[7:].split("|"):
                d = d.strip().lower()
                if not d or "*" in d:
                    return None
                (no if d.startswith("~") else si).append("*" + d.lstrip("~"))
        elif o in OPCIONES_IGNORABLES:
            pass
        else:
            return None  # redirect, csp, removeparam…: no aplican aquí
    if si and no:
        return None
    filtro = _patron(linea)
    if filtro is None:
        return None
    trig["url-filter"] = filtro
    if tipos:
        trig["resource-type"] = sorted(set(tipos))
    if tercero is not None:
        trig["load-type"] = ["third-party" if tercero else "first-party"]
    if si:
        trig["if-domain"] = si
    if no:
        trig["unless-domain"] = no
    return excep, {"trigger": trig, "action": {"type": "ignore-previous-rules" if excep else "block"}}


def convertir(lineas):
    """Líneas de listas de Adblock -> (bloqueos, excepciones, ocultar_generico, ocultar_por_dominio)."""
    bloqueos, excepciones, generico, por_dominio = [], [], [], {}
    for l in lineas:
        l = l.strip()
        if not l or l[0] in "![":
            continue
        if any(m in l for m in ("#@#", "#?#", "#$#", "#%#", "$$", "#^#")):
            continue
        if "##" in l:
            dom, sel = l.split("##", 1)
            sel = sel.strip()
            if not sel or SELECTOR_RARO.search(sel):
                continue
            try:
                sel.encode("ascii")
            except UnicodeEncodeError:
                continue
            if dom:
                doms = [d.strip().lower() for d in dom.split(",")]
                doms = [d for d in doms if d and not d.startswith("~") and "*" not in d]
                for d in doms:
                    por_dominio.setdefault(d, []).append(sel)
            else:
                generico.append(sel)
            continue
        r = _red(l)
        if r:
            (excepciones if r[0] else bloqueos).append(r[1])
    return bloqueos, excepciones, generico, por_dominio


def reglas_base():
    reglas = [{"trigger": {"url-filter": "^[htpsw]+://([a-z0-9-]+\\.)*" + d.replace(".", "\\.") + "[/:]"},
               "action": {"type": "block"}} for d in DOMINIOS_BASE]
    # las ventanas emergentes las bloquea el propio navegador (señal «create»)
    return reglas


def trozos(bloqueos, excepciones, generico, por_dominio):
    """Listas de reglas listas para compilar: [(identificador, [reglas])]."""
    res = [("base", reglas_base())]
    ocultar = []
    for i in range(0, len(generico), SELECTORES_POR_REGLA):
        ocultar.append({"trigger": {"url-filter": ".*"},
                        "action": {"type": "css-display-none",
                                   "selector": ", ".join(generico[i:i + SELECTORES_POR_REGLA])}})
    for d, sels in sorted(por_dominio.items()):
        for i in range(0, len(sels), SELECTORES_POR_REGLA):
            ocultar.append({"trigger": {"url-filter": ".*", "if-domain": ["*" + d]},
                            "action": {"type": "css-display-none",
                                       "selector": ", ".join(sels[i:i + SELECTORES_POR_REGLA])}})
    for n, i in enumerate(range(0, len(bloqueos), TROZO)):
        res.append(("red%d" % n, bloqueos[i:i + TROZO] + excepciones))
    for n, i in enumerate(range(0, len(ocultar), 1000)):
        res.append(("css%d" % n, ocultar[i:i + 1000]))
    return res


# ---- descarga de listas ----
def _ruta(nombre):
    return os.path.join(CARPETA, nombre + ".txt")


def listas_al_dia():
    for nombre, _ in LISTAS:
        try:
            if time.time() - os.path.getmtime(_ruta(nombre)) > DIAS_ACTUALIZAR * 86400:
                return False
        except OSError:
            return False
    return True


def descargar_listas():
    """Descarga las listas que falten o estén viejas. Devuelve True si alguna cambió."""
    os.makedirs(CARPETA, exist_ok=True)
    cambio = False
    for nombre, url in LISTAS:
        ruta = _ruta(nombre)
        try:
            if time.time() - os.path.getmtime(ruta) < DIAS_ACTUALIZAR * 86400:
                continue
        except OSError:
            pass
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"})
            with urllib.request.urlopen(req, timeout=60) as r:
                datos = r.read()
            if b"[Adblock" not in datos[:200] and b"! Title" not in datos[:2000]:
                continue
            with open(ruta + ".tmp", "wb") as f:
                f.write(datos)
            os.replace(ruta + ".tmp", ruta)
            cambio = True
        except OSError:
            continue
    return cambio


def leer_listas():
    lineas = []
    for nombre, _ in LISTAS:
        try:
            with open(_ruta(nombre), encoding="utf-8", errors="ignore") as f:
                lineas.extend(f.read().splitlines())
        except OSError:
            pass
    return lineas


def preparar(al_terminar):
    """En un hilo: descarga (si hace falta) y convierte. Llama a al_terminar(trozos, cambio)."""
    def trabajo():
        cambio = descargar_listas()
        t = trozos(*convertir(leer_listas()))
        al_terminar(t, cambio)
    threading.Thread(target=trabajo, daemon=True).start()


class Compilador:
    """Compila las listas con WebKit (UserContentFilterStore) y las añade al UserContentManager.
    Las listas ya compiladas se cargan al instante; las nuevas se compilan en segundo plano."""

    def __init__(self, WebKit2, GLib, ucm, log=print):
        self.W, self.GLib, self.ucm, self.log = WebKit2, GLib, ucm, log
        self.dir_store = os.path.join(CARPETA, "compiladas")
        os.makedirs(self.dir_store, exist_ok=True)
        self.store = WebKit2.UserContentFilterStore.new(self.dir_store)
        self.filtros = {}
        self.activo = True
        self.meta_ruta = os.path.join(CARPETA, "compiladas.json")

    def _meta(self):
        try:
            with open(self.meta_ruta) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _guardar_meta(self, ids):
        with open(self.meta_ruta, "w") as f:
            json.dump({"ids": sorted(ids), "fecha": time.time()}, f)

    def cargar_guardadas(self):
        ids = self._meta().get("ids", [])
        for i in ids:
            self.store.load(i, None, self._cargada, i)
        return bool(ids)

    def _cargada(self, store, res, ident):
        try:
            f = store.load_finish(res)
        except Exception:
            return
        self._poner(ident, f)

    def _poner(self, ident, f):
        viejo = self.filtros.get(ident)
        if viejo is not None and self.activo:
            self.ucm.remove_filter(viejo)
        self.filtros[ident] = f
        if self.activo:
            self.ucm.add_filter(f)

    def compilar(self, lista_trozos):
        """lista_trozos: [(id, reglas)]. Se compilan uno tras otro (en el hilo de la interfaz)."""
        pendientes = list(lista_trozos)
        hechos = set()

        def siguiente():
            if not pendientes:
                viejos = set(self.filtros) - hechos
                for i in viejos:
                    f = self.filtros.pop(i)
                    if self.activo:
                        self.ucm.remove_filter(f)
                    self.store.remove(i, None, None, None)
                self._guardar_meta(hechos)
                self.log("bloqueador: %d listas activas" % len(hechos))
                return False
            ident, reglas = pendientes.pop(0)
            datos = self.GLib.Bytes.new(json.dumps(reglas, separators=(",", ":")).encode())
            self.store.save(ident, datos, None, terminado, (ident, reglas))
            return False

        def terminado(store, res, dato):
            ident, reglas = dato
            try:
                f = store.save_finish(res)
                self._poner(ident, f)
                hechos.add(ident)
            except Exception as e:
                # una regla que WebKit no acepta invalida el trozo entero: partirlo en dos
                if len(reglas) > 200:
                    mitad = len(reglas) // 2
                    pendientes.insert(0, (ident + "b", reglas[mitad:]))
                    pendientes.insert(0, (ident + "a", reglas[:mitad]))
                else:
                    self.log("bloqueador: se descarta %s (%d reglas): %s" % (ident, len(reglas), e))
            self.GLib.idle_add(siguiente)

        self.GLib.idle_add(siguiente)

    def activar(self, si):
        if si == self.activo:
            return
        self.activo = si
        self.ucm.remove_all_filters()
        if si:
            for f in self.filtros.values():
                self.ucm.add_filter(f)
