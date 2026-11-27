"""Arcadia Navegador: navegador web propio de Arcadia (GTK 3 + motor WebKit).

Interfaz grande pensada para el mando y la pantalla táctil: pestañas, barra de dirección,
favoritos (los mismos que en Arcadia), página de inicio y bloqueador de anuncios integrado
(ver bloqueador.py). Las ventanas emergentes de publicidad se bloquean; los enlaces que piden
ventana nueva se abren en una pestaña en segundo plano. Las descargas van a ~/Downloads.

Lo abre bin/arcadia-navegador, que además convierte el mando en puntero y teclado. Atajos:
Ctrl+L dirección · Ctrl+T pestaña nueva · Ctrl+W cerrar pestaña · Ctrl+Tab / Ctrl+Mayús+Tab
pestañas · Alt+← / Alt+→ atrás / adelante · Ctrl+- / Ctrl+= / Ctrl+0 zoom · F5 recargar ·
Ctrl+D favorito · Ctrl+Q salir.

Uso: python3 -m arcadia.navegador [dirección]
"""
import json
import os
import sys
import time
import urllib.parse

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gdk, GLib, Gtk, Pango, WebKit2  # noqa: E402

from . import bloqueador  # noqa: E402
from .sistemas import DATOS, HOME  # noqa: E402
from .urls import normalizar_url, url_corta  # noqa: E402

DATOS_JSON = os.path.join(DATOS, "datos.json")
DESCARGAS = os.path.join(HOME, "Downloads")
PERFIL = os.path.join(DATOS, "navegador")
DESCARGAS_JSON = os.path.join(PERFIL, "descargas.json")
# existe mientras hay descargas en curso: arcadia-navegador no cierra el navegador a la fuerza
OCUPADO = os.path.join(HOME, ".cache", "arcadia", "navegador-descargando")
ZOOM = 1.4


def tam(n):
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return ("%d %s" if u in ("B", "KB") else "%.1f %s") % (n, u)
        n /= 1024.0


def duracion(s):
    s = int(s)
    return "%d s" % s if s < 60 else "%d min %02d s" % (s // 60, s % 60) if s < 3600 else \
        "%d h %02d min" % (s // 3600, s % 3600 // 60)


def texto_descarga(d):
    if d["estado"] == "bajando":
        partes = [tam(d["recibido"]) + (" de " + tam(d["total"]) if d["total"] else "")]
        if d["total"]:
            partes.insert(0, "%d %%" % (100 * d["recibido"] // d["total"]))
        if d.get("vel", 0) > 0:
            partes.append(tam(d["vel"]) + "/s")
            if d["total"]:
                partes.append("faltan " + duracion((d["total"] - d["recibido"]) / d["vel"]))
        return "Descargando · " + " · ".join(partes)
    if d["estado"] == "listo":
        return "✓ Terminada %s · %s" % (time.strftime("%d/%m %H:%M", time.localtime(d["fin"])), tam(d["total"]))
    return "✗ " + (d.get("error") or "Error")

CSS = b"""
window, .fondo { background-color: #202024; color: #f0f0f2; }
.barra { padding: 8px 10px; background-color: #202024; }
.barra button { min-height: 50px; min-width: 58px; font-size: 22px; border-radius: 14px;
    background-image: none; background-color: #3a3a40; color: #f0f0f2; border: none;
    box-shadow: none; text-shadow: none; padding: 0 14px; }
.barra button:hover { background-color: #4c4c54; }
.barra button.activo { background-color: #00a8e1; color: #ffffff; }
.barra button.apagado { background-color: #7a3030; color: #ffffff; }
.barra entry { min-height: 50px; font-size: 21px; border-radius: 14px; background-color: #121214;
    color: #ffffff; border: 2px solid #3a3a40; padding: 0 16px; box-shadow: none; }
.barra entry:focus { border-color: #00c4f0; }
notebook header { background-color: #202024; border: none; }
notebook tab { padding: 6px 16px; font-size: 17px; color: #a0a0a8; background-color: #2a2a2f;
    border: none; border-radius: 10px 10px 0 0; margin: 0 2px; }
notebook tab:checked { color: #ffffff; background-color: #3a3a40; }
.aviso { font-size: 19px; padding: 10px 18px; background-color: #2f6f3f; color: #ffffff; }
.favs button { min-height: 54px; font-size: 20px; padding: 0 20px; background-image: none;
    background-color: #3a3a40; color: #f0f0f2; border: none; border-radius: 12px; box-shadow: none; }
.favs button:hover { background-color: #4c4c54; }
popover { background-color: #2a2a2f; }
.barra button.listo { background-color: #2f6f3f; color: #ffffff; }
messagedialog, messagedialog .dialog-vbox { background-color: #2a2a2f; color: #f0f0f2; }
messagedialog label { font-size: 22px; color: #f0f0f2; }
messagedialog label.title { font-size: 26px; font-weight: bold; }
messagedialog .dialog-action-area { padding: 10px; }
messagedialog button { min-height: 64px; min-width: 300px; font-size: 22px; background-image: none;
    background-color: #3a3a40; color: #f0f0f2; border: none; border-radius: 14px; box-shadow: none;
    text-shadow: none; margin: 6px; }
messagedialog button:hover { background-color: #00a8e1; color: #ffffff; }
.descargas { min-width: 640px; }
.descargas .nombre { font-size: 20px; font-weight: bold; color: #ffffff; }
.descargas .detalle { font-size: 17px; color: #a0a0a8; }
.descargas .detalle-error { font-size: 17px; color: #ff7a70; }
.descargas progressbar progress, .descargas progressbar trough { min-height: 10px; border-radius: 5px; }
.descargas button { min-height: 46px; font-size: 18px; padding: 0 18px; background-image: none;
    background-color: #3a3a40; color: #f0f0f2; border: none; border-radius: 12px; box-shadow: none; }
.descargas button:hover { background-color: #4c4c54; }
progressbar progress { background-color: #00c4f0; min-height: 4px; }
progressbar trough { min-height: 4px; background-color: #202024; }
"""


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


# ---- ajustes compartidos con Arcadia (datos.json) ----
def leer_ajustes():
    try:
        with open(DATOS_JSON, encoding="utf-8") as f:
            return json.load(f).get("ajustes", {})
    except (OSError, ValueError):
        return {}


def guardar_ajuste(clave, valor):
    """Cambia una sola clave de los ajustes de Arcadia sin tocar lo demás."""
    try:
        with open(DATOS_JSON, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    d.setdefault("ajustes", {})[clave] = valor
    os.makedirs(DATOS, exist_ok=True)
    tmp = DATOS_JSON + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, DATOS_JSON)


def boton(texto, al_pulsar, consejo=None):
    b = Gtk.Button(label=texto)
    b.set_can_focus(False)  # el foco se queda en la página o en la barra de dirección
    b.connect("clicked", lambda *_: al_pulsar())
    if consejo:
        b.set_tooltip_text(consejo)
    return b


class Navegador(Gtk.Window):
    def __init__(self, url):
        super().__init__(title="Arcadia Navegador")
        self.connect("destroy", lambda *_: Gtk.main_quit())
        self.connect("key-press-event", self.tecla)
        prov = Gtk.CssProvider()
        prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), prov,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        aj = leer_ajustes()
        self.inicio = aj.get("navegador_inicio", "")

        # motor: datos y cookies propios (se mantienen las sesiones iniciadas)
        os.makedirs(PERFIL, exist_ok=True)
        dm = WebKit2.WebsiteDataManager(base_data_directory=os.path.join(PERFIL, "datos"),
                                        base_cache_directory=os.path.join(PERFIL, "cache"))
        self.ctx = WebKit2.WebContext.new_with_website_data_manager(dm)
        self.ctx.get_cookie_manager().set_persistent_storage(
            os.path.join(PERFIL, "cookies.sqlite"), WebKit2.CookiePersistentStorage.SQLITE)
        self.ctx.connect("download-started", self.descarga)
        self.ucm = WebKit2.UserContentManager()
        self.wk = WebKit2.Settings()
        self.wk.set_enable_smooth_scrolling(True)
        self.wk.set_javascript_can_open_windows_automatically(False)
        self.wk.set_enable_developer_extras(False)
        # video y audio (YouTube y similares usan Media Source); los códecs los pone GStreamer
        for ajuste, valor in (("enable_media", True), ("enable_mediasource", True), ("enable_webaudio", True),
                              ("enable_webgl", True), ("enable_media_capabilities", True),
                              ("enable_encrypted_media", True)):
            fn = getattr(self.wk, "set_" + ajuste, None)
            if fn:
                fn(valor)
        self.wk.set_hardware_acceleration_policy(WebKit2.HardwareAccelerationPolicy.ALWAYS)

        # bloqueador de anuncios
        self.bloq = bloqueador.Compilador(WebKit2, GLib, self.ucm, log)
        self.bloq.activo = aj.get("navegador_bloqueador", True)
        hay = self.bloq.cargar_guardadas()
        if not (hay and bloqueador.listas_al_dia()):
            bloqueador.preparar(self.listas_preparadas)

        # interfaz
        caja = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        caja.get_style_context().add_class("fondo")
        self.add(caja)
        barra = Gtk.Box(spacing=8)
        barra.get_style_context().add_class("barra")
        caja.pack_start(barra, False, False, 0)
        barra.pack_start(boton("◀", lambda: self.vista().go_back(), "Atrás (B)"), False, False, 0)
        barra.pack_start(boton("▶", lambda: self.vista().go_forward(), "Adelante"), False, False, 0)
        barra.pack_start(boton("⟳", self.recargar, "Recargar"), False, False, 0)
        barra.pack_start(boton("⌂", self.ir_inicio, "Página de inicio"), False, False, 0)
        self.entrada = Gtk.Entry()
        self.entrada.set_placeholder_text("Busca en Google o escribe una dirección")
        self.entrada.connect("activate", self.ir_entrada)
        barra.pack_start(self.entrada, True, True, 0)
        self.b_fav = boton("☆", self.alternar_favorito, "Agregar a favoritos")
        barra.pack_start(self.b_fav, False, False, 0)
        self.b_favs = boton("Favoritos", self.mostrar_favoritos)
        barra.pack_start(self.b_favs, False, False, 0)
        self.descargas = self.cargar_descargas()
        self.t_desc = self.pop_desc = self.firma_desc = None
        self.sin_ver = False
        self.b_desc = boton("⬇", self.mostrar_descargas, "Descargas")
        barra.pack_start(self.b_desc, False, False, 0)
        self.b_bloq = boton("", self.alternar_bloqueador)
        barra.pack_start(self.b_bloq, False, False, 0)
        barra.pack_start(boton("✕", self.salir, "Volver a Arcadia (o mantén − y + en el mando)"), False, False, 0)
        self.progreso = Gtk.ProgressBar()
        caja.pack_start(self.progreso, False, False, 0)
        self.pestanas = Gtk.Notebook()
        self.pestanas.set_scrollable(True)
        self.pestanas.connect("switch-page", self.cambio_pestana)
        caja.pack_start(self.pestanas, True, True, 0)
        self.aviso_l = Gtk.Label(xalign=0)
        self.aviso_l.get_style_context().add_class("aviso")
        self.aviso_r = Gtk.Revealer()
        self.aviso_r.add(self.aviso_l)
        caja.pack_start(self.aviso_r, False, False, 0)
        self.t_aviso = None
        self.pintar_bloqueador()

        self.fullscreen()
        self.show_all()
        self.nueva_pestana(url or self.inicio or None)
        if not (url or self.inicio):
            self.enfocar_direccion()

    # ---- pestañas ----
    def vista(self):
        return self.pestanas.get_nth_page(self.pestanas.get_current_page())

    def nueva_pestana(self, url=None, vista=None, fondo=False):
        v = vista or WebKit2.WebView(web_context=self.ctx, user_content_manager=self.ucm, settings=self.wk)
        v.set_zoom_level(ZOOM)
        etiqueta = Gtk.Label(label="Nueva pestaña")
        etiqueta.set_ellipsize(Pango.EllipsizeMode.END)
        etiqueta.set_width_chars(16)
        etiqueta.set_max_width_chars(16)
        v.connect("notify::title", lambda w, _p: etiqueta.set_text(w.get_title() or url_corta(w.get_uri() or "", 20)))
        v.connect("notify::uri", self.cambio_uri)
        v.connect("notify::estimated-load-progress", self.cambio_progreso)
        v.connect("create", self.crear)
        v.connect("decide-policy", self.decidir)
        v.connect("load-changed", self.carga)
        n = self.pestanas.append_page(v, etiqueta)
        self.pestanas.set_tab_reorderable(v, False)
        v.show()
        if not fondo:
            self.pestanas.set_current_page(n)
        if url:
            v.load_uri(url)
        if not fondo:
            v.grab_focus()
        return v

    def cerrar_pestana(self):
        if self.pestanas.get_n_pages() <= 1:
            self.vista().load_uri("about:blank")
            self.enfocar_direccion()
            return
        v = self.vista()
        self.pestanas.remove_page(self.pestanas.get_current_page())
        v.destroy()

    def mover_pestana(self, d):
        n = self.pestanas.get_n_pages()
        self.pestanas.set_current_page((self.pestanas.get_current_page() + d) % n)

    def cambio_pestana(self, nb, vista, n):
        GLib.idle_add(self.actualizar_barra)

    def actualizar_barra(self):
        v = self.vista()
        if v is None:
            return False
        if not self.entrada.has_focus():
            uri = v.get_uri() or ""
            self.entrada.set_text("" if uri == "about:blank" else uri)
        self.pintar_favorito()
        self.progreso.set_fraction(0 if not v.is_loading() else v.get_estimated_load_progress())
        return False

    # ---- señales del motor ----
    def cambio_uri(self, v, _p):
        if v is self.vista():
            self.actualizar_barra()

    def cambio_progreso(self, v, _p):
        if v is self.vista():
            p = v.get_estimated_load_progress()
            self.progreso.set_fraction(0 if p >= 1 else p)

    def carga(self, v, evento):
        if evento == WebKit2.LoadEvent.FINISHED and v is self.vista():
            self.progreso.set_fraction(0)

    def crear(self, v, accion):
        """La página quiere abrir una ventana nueva."""
        tipo = accion.get_navigation_type()
        if self.bloq.activo and tipo != WebKit2.NavigationType.LINK_CLICKED:
            self.aviso("Ventana emergente bloqueada")
            return None
        if not self.bloq.activo and not accion.is_user_gesture():
            self.aviso("Ventana emergente bloqueada")
            return None
        nueva = WebKit2.WebView(related_view=v)
        self.nueva_pestana(vista=nueva, fondo=True)
        self.aviso("Se abrió en una pestaña nueva (R para verla)")
        return nueva

    def decidir(self, v, decision, tipo):
        if tipo == WebKit2.PolicyDecisionType.RESPONSE and not decision.is_mime_type_supported():
            decision.download()
            return True
        return False

    # ---- descargas ----
    def cargar_descargas(self):
        try:
            with open(DESCARGAS_JSON, encoding="utf-8") as f:
                lista = json.load(f)
        except (OSError, ValueError):
            lista = []
        for d in lista:
            if d.get("estado") == "bajando":  # el navegador se cerró a mitad
                d["estado"] = "error"
                d["error"] = "Se interrumpió al cerrar el navegador"
        return lista

    def guardar_descargas(self):
        datos = [{k: v for k, v in d.items() if k not in ("dl", "t_vel", "b_vel", "_w")} for d in self.descargas[-30:]]
        try:
            with open(DESCARGAS_JSON + ".tmp", "w", encoding="utf-8") as f:
                json.dump(datos, f, ensure_ascii=False)
            os.replace(DESCARGAS_JSON + ".tmp", DESCARGAS_JSON)
        except OSError:
            pass

    def activas(self):
        return [d for d in self.descargas if d["estado"] == "bajando"]

    def descarga(self, ctx, dl):
        d = {"nombre": "descarga", "ruta": "", "estado": "bajando", "recibido": 0, "total": 0, "error": "",
             "inicio": time.time(), "fin": 0, "vel": 0, "dl": dl, "t_vel": time.monotonic(), "b_vel": 0}
        self.descargas.append(d)

        def destino(_dl, nombre):
            os.makedirs(DESCARGAS, exist_ok=True)
            # WebKit cambia la extensión según el tipo (p. ej. «.iso» -> «.iso9660»): preferir el nombre
            # que da el servidor o, si no da ninguno, el del final de la dirección
            resp = _dl.get_response()
            sugerido = resp.get_suggested_filename() if resp else None
            de_url = os.path.basename(urllib.parse.unquote(urllib.parse.urlparse(
                (resp.get_uri() if resp else "") or _dl.get_request().get_uri()).path))
            nombre = sugerido or (de_url if "." in de_url.strip(".") else nombre)
            base, ext = os.path.splitext(os.path.basename(nombre) or "descarga")
            ruta, n = os.path.join(DESCARGAS, base + ext), 1
            while os.path.exists(ruta):
                ruta = os.path.join(DESCARGAS, "%s (%d)%s" % (base, n, ext))
                n += 1
            _dl.set_destination(GLib.filename_to_uri(ruta, None))
            d["ruta"], d["nombre"] = ruta, os.path.basename(ruta)
            self.aviso("Descargando %s… (botón ⬇ para ver el progreso)" % d["nombre"], 6)
            self.cambio_descargas()
            return True

        def fallo(_dl, err):
            cancelada = "download" in (err.domain or "").lower() and \
                err.code == int(WebKit2.DownloadError.CANCELLED_BY_USER)
            d["estado"], d["error"], d["fin"] = "error", "Cancelada" if cancelada else err.message, time.time()
            if not cancelada:
                self.aviso("No se pudo descargar %s: %s" % (d["nombre"], err.message), 10)
            self.cambio_descargas()

        def fin(_dl):
            if d["estado"] != "bajando":
                return  # «finished» también llega después de «failed»
            d["estado"], d["fin"] = "listo", time.time()
            d["recibido"] = max(d["recibido"], _dl.get_received_data_length())
            d["total"] = d["total"] or d["recibido"]
            self.sin_ver = True
            self.aviso("✓ Descarga terminada: %s (%s) en la carpeta Downloads" % (d["nombre"], tam(d["total"])), 12)
            self.cambio_descargas()

        dl.connect("decide-destination", destino)
        dl.connect("failed", fallo)
        dl.connect("finished", fin)
        self.cambio_descargas()

    def cambio_descargas(self):
        """Algo empezó o terminó: guardar la lista, marcar si hay descargas en curso y refrescar."""
        self.guardar_descargas()
        if self.activas():
            open(OCUPADO, "w").close()
            if not self.t_desc:
                self.t_desc = GLib.timeout_add(500, self.tic_descargas)
        else:
            try:
                os.remove(OCUPADO)
            except OSError:
                pass
        self.tic_descargas()

    def tic_descargas(self):
        ahora = time.monotonic()
        for d in self.activas():
            dl = d["dl"]
            d["recibido"] = dl.get_received_data_length()
            resp = dl.get_response()
            if resp and resp.get_content_length():
                d["total"] = resp.get_content_length()
            if ahora - d["t_vel"] >= 1.5:
                d["vel"] = (d["recibido"] - d["b_vel"]) / (ahora - d["t_vel"])
                d["t_vel"], d["b_vel"] = ahora, d["recibido"]
        act = self.activas()
        ctx = self.b_desc.get_style_context()
        if act:
            total = sum(d["total"] for d in act)
            if total and all(d["total"] for d in act):
                self.b_desc.set_label("⬇ %d%%" % (100 * sum(d["recibido"] for d in act) // total))
            else:
                self.b_desc.set_label("⬇ %s" % tam(sum(d["recibido"] for d in act)))
            ctx.add_class("activo")
            ctx.remove_class("listo")
        else:
            self.b_desc.set_label("⬇ ✓" if self.sin_ver else "⬇")
            ctx.remove_class("activo")
            (ctx.add_class if self.sin_ver else ctx.remove_class)("listo")
        if self.pop_desc is not None and self.pop_desc.get_visible():
            if self.firma_desc == self.firma_descargas():
                for d in self.descargas[-12:]:  # misma lista: solo los números (no rehacer los botones)
                    w = d.get("_w")
                    if w:
                        w[1].set_text(texto_descarga(d))
                        if w[0] is not None:
                            if d["total"]:
                                w[0].set_fraction(d["recibido"] / d["total"])
                            else:
                                w[0].pulse()
            else:
                self.llenar_descargas()
        if not act:
            self.t_desc = None
            return False
        return True

    def mostrar_descargas(self):
        self.sin_ver = False
        self.pop_desc = Gtk.Popover(relative_to=self.b_desc)
        self.caja_desc = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.caja_desc.get_style_context().add_class("descargas")
        self.caja_desc.set_border_width(14)
        self.pop_desc.add(self.caja_desc)
        self.llenar_descargas()
        self.pop_desc.popup()
        self.tic_descargas()

    def firma_descargas(self):
        return tuple((id(d), d["estado"]) for d in self.descargas[-12:])

    def llenar_descargas(self):
        self.firma_desc = self.firma_descargas()
        caja = self.caja_desc
        for h in caja.get_children():
            caja.remove(h)
            h.destroy()
        lista = list(reversed(self.descargas[-12:]))
        if not lista:
            caja.pack_start(Gtk.Label(label="Aún no hay descargas"), False, False, 6)
        for d in lista:
            fila = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            nombre = Gtk.Label(label=d["nombre"], xalign=0)
            nombre.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
            nombre.set_max_width_chars(48)
            nombre.get_style_context().add_class("nombre")
            fila.pack_start(nombre, False, False, 0)
            detalle = Gtk.Label(label=texto_descarga(d), xalign=0)
            detalle.get_style_context().add_class("detalle-error" if d["estado"] == "error" else "detalle")
            d["_w"] = (None, detalle)
            if d["estado"] == "bajando":
                fila_b = Gtk.Box(spacing=10)
                barra = Gtk.ProgressBar()
                barra.set_fraction(d["recibido"] / d["total"] if d["total"] else 0)
                if not d["total"]:
                    barra.pulse()
                d["_w"] = (barra, detalle)
                fila_b.pack_start(barra, True, True, 0)
                fila_b.pack_start(boton("Cancelar", lambda dl=d["dl"]: dl.cancel()), False, False, 0)
                fila.pack_start(fila_b, False, False, 0)
            fila.pack_start(detalle, False, False, 0)
            caja.pack_start(fila, False, False, 0)
            caja.pack_start(Gtk.Separator(), False, False, 0)
        pie = Gtk.Label(label="Se guardan en la carpeta Downloads (también se ven en el panel web → Archivos)",
                        xalign=0)
        pie.get_style_context().add_class("detalle")
        caja.pack_start(pie, False, False, 0)
        if any(d["estado"] != "bajando" for d in self.descargas):
            caja.pack_start(boton("Limpiar la lista", self.limpiar_descargas), False, False, 0)
        caja.show_all()

    def limpiar_descargas(self):
        self.descargas = self.activas()
        self.guardar_descargas()
        self.llenar_descargas()

    # ---- barra ----
    def enfocar_direccion(self):
        self.entrada.grab_focus()
        self.entrada.select_region(0, -1)

    def ir_entrada(self, *_):
        url = normalizar_url(self.entrada.get_text())
        if url:
            self.vista().load_uri(url)
            self.vista().grab_focus()

    def recargar(self):
        self.vista().reload()

    def ir_inicio(self):
        self.vista().load_uri(self.inicio or "about:blank")
        if not self.inicio:
            self.enfocar_direccion()

    def favoritos(self):
        return list(leer_ajustes().get("navegador_favoritos", []))

    def pintar_favorito(self):
        uri = (self.vista().get_uri() if self.vista() else "") or ""
        self.b_fav.set_label("★" if uri in self.favoritos() else "☆")

    def alternar_favorito(self):
        uri = self.vista().get_uri() or ""
        if not uri or uri == "about:blank":
            return
        favs = self.favoritos()
        if uri in favs:
            favs.remove(uri)
            self.aviso("Quitado de favoritos")
        else:
            favs.append(uri)
            self.aviso("★ Agregado a favoritos")
        guardar_ajuste("navegador_favoritos", favs)
        self.pintar_favorito()

    def mostrar_favoritos(self):
        pop = Gtk.Popover(relative_to=self.b_favs)
        caja = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        caja.get_style_context().add_class("favs")
        caja.set_border_width(12)
        favs = self.favoritos()
        if not favs:
            caja.pack_start(Gtk.Label(label="Aún no hay favoritos: pulsa ☆ en una página"), False, False, 6)

        def abrir(u):
            pop.popdown()
            self.vista().load_uri(u)
            self.vista().grab_focus()
        for u in favs:
            b = boton(url_corta(u, 60), lambda u=u: abrir(u))
            b.get_child().set_xalign(0)
            caja.pack_start(b, False, False, 0)
        pop.add(caja)
        caja.show_all()
        pop.popup()

    def pintar_bloqueador(self):
        ctx = self.b_bloq.get_style_context()
        if self.bloq.activo:
            self.b_bloq.set_label("Anuncios: bloqueados")
            ctx.add_class("activo")
            ctx.remove_class("apagado")
        else:
            self.b_bloq.set_label("Anuncios: permitidos")
            ctx.add_class("apagado")
            ctx.remove_class("activo")

    def alternar_bloqueador(self):
        self.bloq.activar(not self.bloq.activo)
        guardar_ajuste("navegador_bloqueador", self.bloq.activo)
        self.pintar_bloqueador()
        self.aviso("Bloqueador de anuncios " + ("activado" if self.bloq.activo else "desactivado"))
        self.recargar()

    def listas_preparadas(self, trozos, cambio):
        """Desde el hilo del bloqueador: compilar las listas (en el hilo de la interfaz)."""
        if cambio or not self.bloq.filtros or len(self.bloq.filtros) < len(trozos):
            GLib.idle_add(lambda: self.bloq.compilar(trozos) and False)

    def aviso(self, texto, segundos=4):
        self.aviso_l.set_text(texto)
        self.aviso_r.set_reveal_child(True)
        if self.t_aviso:
            GLib.source_remove(self.t_aviso)

        def ocultar():
            self.aviso_r.set_reveal_child(False)
            self.t_aviso = None
            return False
        self.t_aviso = GLib.timeout_add_seconds(segundos, ocultar)

    def salir(self):
        act = self.activas()
        if not act:
            Gtk.main_quit()
            return
        if getattr(self, "preguntando", False):
            return
        self.preguntando = True
        dlg = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.QUESTION,
                                text="Hay %d descarga%s en curso" % (len(act), "" if len(act) == 1 else "s"))
        dlg.format_secondary_text("Si sales del navegador se cancelan: %s" % ", ".join(d["nombre"] for d in act))
        dlg.add_button("Seguir descargando", Gtk.ResponseType.CANCEL)
        dlg.add_button("Cancelarlas y salir", Gtk.ResponseType.OK)
        dlg.set_default_response(Gtk.ResponseType.CANCEL)
        r = dlg.run()
        dlg.destroy()
        self.preguntando = False
        if r == Gtk.ResponseType.OK:
            for d in act:
                d["dl"].cancel()
            Gtk.main_quit()
        else:
            self.mostrar_descargas()

    # ---- teclado ----
    def tecla(self, w, ev):
        ctrl = bool(ev.state & Gdk.ModifierType.CONTROL_MASK)
        alt = bool(ev.state & Gdk.ModifierType.MOD1_MASK)
        k = (Gdk.keyval_name(ev.keyval) or "").lower()
        v = self.vista()
        if ctrl and k == "l":
            self.enfocar_direccion()
        elif ctrl and k == "t":
            self.nueva_pestana()
            self.enfocar_direccion()
        elif ctrl and k == "w":
            self.cerrar_pestana()
        elif ctrl and k == "iso_left_tab":
            self.mover_pestana(-1)
        elif ctrl and k == "tab":
            self.mover_pestana(-1 if ev.state & Gdk.ModifierType.SHIFT_MASK else 1)
        elif ctrl and k == "q":
            self.salir()
        elif ctrl and k in ("minus", "kp_subtract"):
            v.set_zoom_level(max(0.5, v.get_zoom_level() - 0.15))
        elif ctrl and k in ("equal", "plus", "kp_add"):
            v.set_zoom_level(min(4.0, v.get_zoom_level() + 0.15))
        elif ctrl and k == "0":
            v.set_zoom_level(ZOOM)
        elif ctrl and k == "d":
            self.alternar_favorito()
        elif (ctrl and k == "r") or k == "f5":
            self.recargar()
        elif alt and k == "left":
            v.go_back()
        elif alt and k == "right":
            v.go_forward()
        elif k == "escape" and self.entrada.has_focus():
            v.grab_focus()
            self.actualizar_barra()
        else:
            return False
        return True


def main():
    url = normalizar_url(sys.argv[1]) if len(sys.argv) > 1 else ""
    nav = Navegador(url)
    try:
        Gtk.main()
    finally:
        for d in nav.activas():  # cerrado con descargas a medias: que la lista lo diga
            d["estado"], d["error"] = "error", "Se interrumpió al cerrar el navegador"
        nav.guardar_descargas()
        try:
            os.remove(OCUPADO)
        except OSError:
            pass


if __name__ == "__main__":
    main()
