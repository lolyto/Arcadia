"""Arcadia: interfaz principal (pygame) al estilo de una consola moderna."""
import json
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
from array import array

# La resolución de la pantalla la decide Arcadia (modo televisión, arcadia.pantallas), no SDL: con
# XRandR activo, SDL «restauraba» 1920x1200 al rehacer la ventana después de pasar a la tele.
os.environ.setdefault("SDL_VIDEO_X11_XRANDR", "0")
os.environ.setdefault("SDL_VIDEO_X11_XVIDMODE", "0")
import pygame  # noqa: E402

from . import dibujo as D
from . import (actualizar_github, energia, estado_sistema, fritchii, hookshot, lanzador, luces, modo_juego, panel_pin, pantallas, red, rpcs3, ryubing,
               sistema_info, trucos, video)
from .biblioteca import Datos, escanear, firma_roms, formato_tiempo, MAX_PERFILES
from .entrada import Entrada, ARRIBA, ABAJO, IZQ, DER, A, B, X, Y, L, R, MAS, MENOS, HOME, MENU_RAPIDO, ZL, ZR
from .menu_rapido import MenuRapido
from .urls import normalizar_url, url_corta
from .sistemas import POR_ID, SISTEMAS, TODOS, PUERTO_WEB, CACHE
from .version import VERSION

SALIR_TERMINAL = 42
MODO_JUEGO_STEAM = 43  # arcadia-sesion cierra la sesión gráfica y el .bash_profile abre Steam en gamescope
# juegos de Steam que por defecto se abren con la interfaz de Steam en vez de directo (ninguno, a pedido:
# todos directo; cada uno se puede cambiar en sus opciones)
STEAM_CON_INTERFAZ = set()
BASE_W, BASE_H = 1920, 1080

TEMAS = {
    "oscuro": dict(fondo=(40, 40, 44), panel=(58, 58, 63), texto=(240, 240, 242),
                   texto2=(160, 160, 168), linea=(82, 82, 88), icono=(64, 64, 70),
                   acento=(0, 196, 240), acento2=(130, 236, 255)),
    "claro": dict(fondo=(235, 235, 235), panel=(255, 255, 255), texto=(45, 45, 48),
                  texto2=(115, 115, 120), linea=(206, 206, 208), icono=(255, 255, 255),
                  acento=(0, 168, 225), acento2=(70, 212, 255)),
}

ICONOS = [
    ("Biblioteca", "biblioteca", (0, 140, 255)),
    ("Favoritos", "favoritos", (255, 185, 0)),
    ("Steam", "steam", (90, 150, 230)),
    ("Navegador", "navegador", (255, 130, 40)),
    ("Capturas", "capturas", (190, 90, 230)),
    ("Panel web", "web", (40, 190, 95)),
    ("Ajustes", "ajustes", None),
    ("Apagar", "apagar", None),
]


# Reposo automático: minutos sin uso (0 = nunca). Lo aplica el servicio arcadia-botones.
OPCIONES_REPOSO = [0, 5, 10, 15, 30, 60]
REPOSO_AUTO_DEF = 15

# Letras de la barra inferior que se pueden tocar -> acción del mando
BOTONES_TACTILES = {"A": A, "B": B, "X": X, "Y": Y, "+": MAS, "−": MENOS, "L": L, "R": R, "ZL": ZL, "ZR": ZR}


def normalizar(s):
    """Minúsculas y sin tildes, para buscar («Pokémon» = «pokemon»)."""
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def letra_de(juego):
    """Grupo alfabético del juego: su primera letra (o «#» si empieza por número o símbolo)."""
    t = normalizar(juego.titulo.lstrip())
    return t[0].upper() if t and t[0].isalpha() else "#"


def suavizar(actual, objetivo, dt, vel=14.0):
    return actual + (objetivo - actual) * (1 - math.exp(-dt * vel))


# --------------------------------------------------------------------------- sonidos
class Sonidos:
    PARTES = {
        "mover": ([(1500, 0.018)], 0.09),
        "tope": ([(620, 0.025)], 0.07),
        "aceptar": ([(990, 0.045), (1480, 0.07)], 0.15),
        "volver": ([(880, 0.045), (620, 0.07)], 0.13),
        "favorito": ([(1320, 0.04), (1760, 0.09)], 0.13),
        "iniciar": ([(523, 0.06), (784, 0.06), (1047, 0.2)], 0.17),
        "error": ([(330, 0.08), (250, 0.14)], 0.16),
    }

    def __init__(self, app):
        self.app = app
        self.s = {}
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(44100, -16, 2, 512)
            frec, tam, canales = pygame.mixer.get_init()
            if tam != -16:
                return
            for nombre, (partes, vol) in self.PARTES.items():
                self.s[nombre] = self._tono(partes, vol, frec, canales)
        except (pygame.error, TypeError):
            self.s = {}

    @staticmethod
    def _tono(partes, vol, frec, canales):
        datos = array("h")
        ataque = frec * 0.003
        for f, dur in partes:
            n = int(frec * dur)
            for i in range(n):
                env = math.exp(-4.0 * i / n) * min(1.0, i / ataque)
                v = int(32000 * vol * env * math.sin(2 * math.pi * f * i / frec))
                for _ in range(canales):
                    datos.append(v)
        return pygame.mixer.Sound(buffer=datos.tobytes())

    def __call__(self, nombre):
        s = self.s.get(nombre)
        if s and self.app.datos.ajustes.get("sonido", True):
            s.play()


# --------------------------------------------------------------------------- rejilla
class Rejilla:
    """Navegación y desplazamiento vertical de una cuadrícula de mosaicos."""

    def __init__(self, cols, tam, sep, y0, y1):
        self.cols, self.tam, self.sep, self.y0, self.y1 = cols, tam, sep, y0, y1
        self.x0 = (BASE_W - (cols * tam + (cols - 1) * sep)) / 2
        self.sel = 0
        self.scroll = 0.0
        self.scroll_obj = 0.0
        self.libre = False  # desplazada con el dedo: no seguir a la selección

    def arrastrar(self, dy, n):
        filas = (n + self.cols - 1) // self.cols
        maximo = max(0.0, 26 + filas * (self.tam + self.sep) - (self.y1 - self.y0))
        self.scroll = self.scroll_obj = max(0.0, min(maximo, self.scroll_obj - dy))
        self.libre = True

    def mover(self, acc, n):
        self.libre = False
        s, c = self.sel, self.cols
        if n == 0:
            return False
        if acc == IZQ and s % c > 0:
            s -= 1
        elif acc == DER and s % c < c - 1 and s + 1 < n:
            s += 1
        elif acc == ARRIBA and s - c >= 0:
            s -= c
        elif acc == ABAJO:
            if s + c < n:
                s += c
            elif s // c < (n - 1) // c:
                s = n - 1
        if s == self.sel:
            return False
        self.sel = s
        return True

    def pos(self, i):
        f, c = divmod(i, self.cols)
        return (self.x0 + c * (self.tam + self.sep),
                self.y0 + 26 + f * (self.tam + self.sep) - self.scroll)

    def actualizar(self, dt):
        if self.libre:
            return
        fila_y = 26 + (self.sel // self.cols) * (self.tam + self.sep)
        alto = self.y1 - self.y0 - 26
        if fila_y - self.scroll_obj < 26:
            self.scroll_obj = fila_y - 26
        if fila_y + self.tam - self.scroll_obj > alto:
            self.scroll_obj = fila_y + self.tam - alto
        self.scroll_obj = max(0, self.scroll_obj)
        self.scroll = suavizar(self.scroll, self.scroll_obj, dt)


# --------------------------------------------------------------------------- pantallas
class Pantalla:
    def __init__(self, app):
        self.app = app

    def refrescar(self):
        pass

    def accion(self, a):
        pass

    def actualizar(self, dt):
        pass

    def dibujar(self, sup, t):
        pass

    def ayudas(self):
        return []

    def arrastrar(self, dx, dy):
        """Desplazamiento con el dedo (unidades base de 1920x1080)."""
        pass


class Inicio(Pantalla):
    T, SEP, X0, Y0 = 336, 24, 110, 300

    def __init__(self, app):
        super().__init__(app)
        self.zona = "juegos"
        self.sel = 0
        self.icono = 0
        self.perfil_sel = 0
        self.scroll = 0.0
        self.scroll_obj = 0.0
        self.libre = False  # fila desplazada con el dedo
        self.items = [None]
        self.refrescar()

    def refrescar(self):
        app = self.app
        actual = self.items[self.sel] if self.sel < len(self.items) else None
        # jugado → primero; nuevos → 2.º lugar en orden de llegada (ver Datos.fila_inicio)
        lista = app.datos.fila_inicio(app.juegos)
        self.items = lista[:12] + [None]  # None = «Ver todo»
        self.sel = 0
        if actual is not None:
            for i, it in enumerate(self.items):
                if it is not None and it.clave == actual.clave:
                    self.sel = i
        self.sel = min(self.sel, len(self.items) - 1)

    def perfiles_barra(self):
        """Avatares de la barra superior: perfiles + botón para agregar."""
        ps = list(self.app.datos.perfiles)
        return ps + ([None] if len(ps) < MAX_PERFILES else [])

    def accion_perfiles(self, a):
        app = self.app
        ps = self.perfiles_barra()
        self.perfil_sel = min(self.perfil_sel, len(ps) - 1)
        if a in (IZQ, DER):
            n = self.perfil_sel + (1 if a == DER else -1)
            if 0 <= n < len(ps):
                self.perfil_sel = n
                app.sonido("mover")
            else:
                app.sonido("tope")
        elif a == ABAJO:
            self.zona = "juegos"
            app.sonido("mover")
        elif a == A:
            p = ps[self.perfil_sel]
            if p is None:
                app.sonido("aceptar")
                nuevo = app.datos.crear_perfil()
                app.ir(Perfil(app, nuevo["id"]))
            elif p["id"] != app.datos.activo:
                app.datos.usar_perfil(p["id"])
                app.sonido("favorito")
                app.aviso("Hola, " + p["nombre"])
                self.zona = "juegos"
                self.sel = 0
                self.refrescar()
            else:
                app.sonido("aceptar")
                app.ir(Perfil(app, p["id"]))
        elif a == MAS and ps[self.perfil_sel] is not None:
            app.sonido("aceptar")
            app.ir(Perfil(app, ps[self.perfil_sel]["id"]))

    def accion(self, a):
        app = self.app
        if a in (IZQ, DER, ARRIBA, ABAJO):
            self.libre = False
        if self.zona == "perfiles":
            return self.accion_perfiles(a)
        if self.zona == "juegos":
            it = self.items[self.sel]
            if a == ARRIBA:
                self.zona = "perfiles"
                ids = [p and p["id"] for p in self.perfiles_barra()]
                self.perfil_sel = ids.index(app.datos.activo) if app.datos.activo in ids else 0
                app.sonido("mover")
            elif a in (IZQ, DER):
                n = self.sel + (1 if a == DER else -1)
                if 0 <= n < len(self.items):
                    self.sel = n
                    app.sonido("mover")
                else:
                    app.sonido("tope")
            elif a == ABAJO:
                self.zona = "iconos"
                app.sonido("mover")
            elif a == A:
                if it is None:
                    app.sonido("aceptar")
                    app.ir(Biblioteca(app))
                else:
                    app.lanzar(it)
            elif a == X and it is not None:
                app.alternar_favorito(it)
            elif a == MAS and it is not None:
                app.opciones_juego(it)
        else:
            if a in (IZQ, DER):
                n = self.icono + (1 if a == DER else -1)
                if 0 <= n < len(ICONOS):
                    self.icono = n
                    app.sonido("mover")
                else:
                    app.sonido("tope")
            elif a == ARRIBA:
                self.zona = "juegos"
                app.sonido("mover")
            elif a == A:
                app.sonido("aceptar")
                self.abrir_icono(ICONOS[self.icono][1])

    def abrir_icono(self, tipo):
        app = self.app
        if tipo == "biblioteca":
            app.ir(Biblioteca(app))
        elif tipo == "favoritos":
            app.ir(Biblioteca(app, favoritos=True))
        elif tipo == "steam":
            app.abrir_steam()
        elif tipo == "navegador":
            app.ir(Navegador(app))
        elif tipo == "capturas":
            app.ir(Galeria(app))
        elif tipo == "web":
            app.info_panel()
        elif tipo == "ajustes":
            app.ajustes()
        elif tipo == "apagar":
            app.energia()

    # ---- táctil ----
    def tocar_juego(self, i):
        app = self.app
        self.libre = False
        if self.zona == "juegos" and self.sel == i:
            self.accion(A)  # segundo toque sobre el elegido: iniciar
        else:
            self.zona, self.sel = "juegos", i
            app.sonido("mover")

    def mantener_juego(self, i):
        self.libre = False
        self.zona, self.sel = "juegos", i
        if self.items[i] is not None:
            self.app.opciones_juego(self.items[i])

    def tocar_icono(self, i):
        self.zona, self.icono = "iconos", i
        self.accion(A)

    def tocar_perfil(self, i, largo=False):
        self.zona, self.perfil_sel = "perfiles", i
        self.accion_perfiles(MAS if largo else A)

    def arrastrar(self, dx, dy):
        if abs(dx) < abs(dy):
            return
        ancho = len(self.items) * (self.T + self.SEP) - self.SEP
        maximo = max(0.0, ancho - (BASE_W - 110 - self.X0))
        self.scroll = self.scroll_obj = max(0.0, min(maximo, self.scroll_obj - dx))
        self.libre = True

    def actualizar(self, dt):
        if self.libre:
            return
        x = self.X0 + self.sel * (self.T + self.SEP)
        maxx = BASE_W - 110 - self.T
        if x - self.scroll_obj > maxx:
            self.scroll_obj = x - maxx
        if x - self.scroll_obj < self.X0:
            self.scroll_obj = x - self.X0
        self.scroll = suavizar(self.scroll, self.scroll_obj, dt)

    def dibujar_perfiles(self, sup, t):
        app, tm = self.app, self.app.tema
        for i, p in enumerate(self.perfiles_barra()):
            cx, cy, r = 120 + i * 104, 92, 42
            c = (app.X(cx), app.Y(cy))
            if p is None:
                app.circulo(sup, c, app.P(r), tm["icono"])
                app.anillo_sel(sup, c, app.P(r), max(1, app.P(2)), t, tm["linea"])
                g, l = app.P(5), app.P(34)
                barra_h = D.marco(l, g, g // 2, 1, tm["texto2"], relleno=True)
                barra_v = D.marco(g, l, g // 2, 1, tm["texto2"], relleno=True)
                sup.blit(barra_h, (c[0] - l // 2, c[1] - g // 2))
                sup.blit(barra_v, (c[0] - g // 2, c[1] - l // 2))
                nombre = "Agregar perfil"
            else:
                D.avatar(sup, c[0], c[1], app.P(r), p["color"], p["icono"])
                nombre = p["nombre"]
                if p["id"] == app.datos.activo:
                    app.circulo(sup, (c[0], c[1] + app.P(r + 12)), app.P(4), tm["texto"])
            app.tocable(app.rect(cx - r - 8, cy - r - 8, 2 * r + 16, 2 * r + 16),
                        lambda i=i: self.tocar_perfil(i), lambda i=i: self.tocar_perfil(i, True))
            if self.zona == "perfiles" and i == self.perfil_sel:
                app.anillo_sel(sup, c, app.P(r + 9), app.P(5), t)
                ts = app.texto(nombre, 28, tm["acento"])
                sup.blit(ts, (max(app.X(40), c[0] - ts.get_width() // 2), app.Y(cy + r + 22)))

    def dibujar(self, sup, t):
        app, tm = self.app, self.app.tema
        self.dibujar_perfiles(sup, t)
        app.reloj(sup)
        T = self.T
        for i, it in enumerate(self.items):
            x = self.X0 + i * (T + self.SEP) - self.scroll
            if x > BASE_W or x + T < 0:
                continue
            r = app.rect(x, self.Y0, T, T)
            sup.blit(app.mosaico(it, T), r.topleft)
            app.tocable(r, lambda i=i: self.tocar_juego(i), lambda i=i: self.mantener_juego(i))
            if it is not None and app.datos.es_favorito(it):
                app.insignia_favorito(sup, r)
            if i == self.sel and self.zona == "juegos":
                app.borde(sup, r, t)
                titulo = it.titulo if it is not None else "Biblioteca"
                ts = app.texto(titulo, 34, tm["acento"])
                tx = app.X(x)
                tx = max(app.X(60), min(tx, app.X(BASE_W - 60) - ts.get_width()))
                sup.blit(ts, (tx, app.Y(self.Y0 - 62)))
        if not app.juegos:
            self.dibujar_vacio(sup)
        # fila de iconos redondos
        D_, SEP, cy = 104, 28, 790
        total = len(ICONOS) * D_ + (len(ICONOS) - 1) * SEP
        cx0 = (BASE_W - total) / 2 + D_ / 2
        for i, (nombre, tipo, color) in enumerate(ICONOS):
            cx = cx0 + i * (D_ + SEP)
            c = (app.X(cx), app.Y(cy))
            app.circulo(sup, c, app.P(D_ / 2), tm["icono"])
            if tm is TEMAS["claro"]:
                app.anillo_sel(sup, c, app.P(D_ / 2), max(1, app.P(1.5)), t, tm["linea"])
            D.glifo(sup, tipo, c[0], c[1], app.P(D_ * 0.52), color or tm["texto2"])
            app.tocable(app.rect(cx - D_ / 2 - 10, cy - D_ / 2 - 10, D_ + 20, D_ + 20),
                        lambda i=i: self.tocar_icono(i))
            if self.zona == "iconos" and i == self.icono:
                app.anillo_sel(sup, c, app.P(D_ / 2 + 11), app.P(5), t)
                ts = app.texto(nombre, 28, tm["acento"])
                sup.blit(ts, (c[0] - ts.get_width() // 2, app.Y(cy + 76)))

    def dibujar_vacio(self, sup):
        app, tm = self.app, self.app.tema
        x, y = self.X0 + self.T + 70, self.Y0 + 40
        sup.blit(app.texto("Todavía no hay juegos", 44, tm["texto"], True), (app.X(x), app.Y(y)))
        sup.blit(app.texto("Desde tu PC o celular abre en el navegador:", 30, tm["texto2"]),
                 (app.X(x), app.Y(y + 80)))
        sup.blit(app.texto(app.url_panel(), 40, tm["acento"], True), (app.X(x), app.Y(y + 130)))
        sup.blit(app.texto("y sube tus ROMs. Aparecerán aquí al instante.", 30, tm["texto2"]),
                 (app.X(x), app.Y(y + 200)))

    def ayudas(self):
        if self.zona == "perfiles":
            ps = self.perfiles_barra()
            p = ps[min(self.perfil_sel, len(ps) - 1)]
            if p is None:
                return [("A", "Crear perfil")]
            if p["id"] == self.app.datos.activo:
                return [("A", "Ver perfil")]
            return [("+", "Ver perfil"), ("A", "Usar este perfil")]
        if self.zona == "juegos" and self.items[self.sel] is not None:
            return [("+", "Opciones"), ("X", "Favorito"), ("A", "Iniciar")]
        return [("A", "Abrir")]


class Biblioteca(Pantalla):
    def __init__(self, app, favoritos=False, sistema=None):
        super().__init__(app)
        self.favoritos = favoritos
        self.rejilla = Rejilla(6, 250, 30, 205, 880)
        self.tab = 0
        self.orden = "nombre"
        self.filtro = ""  # búsqueda (− / Select)
        self.lista = []
        self.tabs = []
        self.tabs_scroll = 0.0
        self.refrescar()
        if sistema and sistema in self.tabs:
            self.tab = self.tabs.index(sistema)
            self.refrescar()

    @property
    def titulo(self):
        return "Favoritos" if self.favoritos else "Biblioteca"

    def refrescar(self):
        app = self.app
        actual = self.lista[self.rejilla.sel] if self.rejilla.sel < len(self.lista) else None
        self.tabs = [] if self.favoritos else ["todos"] + [s.id for s in TODOS if s.id in app.juegos]
        self.tab = min(self.tab, max(0, len(self.tabs) - 1))
        if self.favoritos:
            lista = app.datos.lista_favoritos(app.juegos)
        elif self.tabs[self.tab] == "todos":
            lista = sorted((j for js in app.juegos.values() for j in js), key=lambda j: j.titulo.lower())
        else:
            lista = list(app.juegos.get(self.tabs[self.tab], []))
        if self.filtro:
            palabras = normalizar(self.filtro).split()
            lista = [j for j in lista if all(p in normalizar(j.titulo + " " + j.tags) for p in palabras)]
        if self.orden == "recientes":
            h = app.datos.historial
            lista.sort(key=lambda j: -h.get(j.clave, {}).get("ultima", 0))
        self.lista = lista
        self.rejilla.sel = 0
        if actual is not None:
            for i, j in enumerate(lista):
                if j.clave == actual.clave:
                    self.rejilla.sel = i
        self.rejilla.sel = min(self.rejilla.sel, max(0, len(lista) - 1))

    def cambiar_tab(self, d):
        if len(self.tabs) <= 1:
            self.app.sonido("tope")
            return
        self.tab = (self.tab + d) % len(self.tabs)
        self.lista = []
        self.rejilla.sel = 0
        self.rejilla.scroll = self.rejilla.scroll_obj = 0
        self.refrescar()
        self.app.sonido("mover")

    def accion(self, a):
        app = self.app
        j = self.lista[self.rejilla.sel] if self.lista else None
        if a in (IZQ, DER, ARRIBA, ABAJO):
            app.sonido("mover" if self.rejilla.mover(a, len(self.lista)) else "tope")
        elif a == L:
            self.cambiar_tab(-1)
        elif a == R:
            self.cambiar_tab(1)
        elif a == B:
            app.sonido("volver")
            if self.filtro:  # primero se quita la búsqueda
                self.buscar_texto("")
            else:
                app.volver()
        elif a == Y:
            self.orden = "recientes" if self.orden == "nombre" else "nombre"
            app.aviso("Orden: " + ("jugados recientemente" if self.orden == "recientes" else "por nombre"))
            self.refrescar()
            app.sonido("mover")
        elif a == MENOS:
            app.sonido("aceptar")
            app.ir(Teclado(app, "Buscar en " + self.titulo.lower(), self.buscar_texto, texto=self.filtro))
        elif a in (ZL, ZR):
            self.saltar_letra(-1 if a == ZL else 1)
        elif j is not None:
            if a == A:
                app.lanzar(j)
            elif a == X:
                app.alternar_favorito(j)
                if self.favoritos:
                    self.refrescar()
            elif a == MAS:
                app.opciones_juego(j)

    def buscar_texto(self, texto):
        self.filtro = texto.strip()
        self.rejilla.sel = 0
        self.rejilla.scroll = self.rejilla.scroll_obj = 0
        self.lista = []
        self.refrescar()
        if self.filtro:
            n = len(self.lista)
            self.app.aviso("«%s»: %d juego%s" % (self.filtro, n, "" if n == 1 else "s"))

    def saltar_letra(self, d):
        """ZL / ZR: al primer juego de la letra anterior / siguiente (y al principio de la actual)."""
        app, rj = self.app, self.rejilla
        if not self.lista:
            return app.sonido("tope")
        letras = [letra_de(j) for j in self.lista]
        i, actual = rj.sel, letras[rj.sel]
        if d > 0:
            while i < len(letras) and letras[i] == actual:
                i += 1
            if i >= len(letras):
                return app.sonido("tope")
        else:
            inicio = i
            while inicio > 0 and letras[inicio - 1] == actual:
                inicio -= 1
            if inicio < i:
                i = inicio
            elif i == 0:
                return app.sonido("tope")
            else:
                i -= 1
                while i > 0 and letras[i - 1] == letras[i]:
                    i -= 1
        rj.sel = i
        rj.libre = False
        app.sonido("mover")
        app.aviso(letras[i], 1.0)

    def actualizar(self, dt):
        self.rejilla.actualizar(dt)

    def arrastrar(self, dx, dy):
        self.rejilla.arrastrar(dy, len(self.lista))

    def tocar_juego(self, i):
        rj = self.rejilla
        rj.libre = False
        if rj.sel == i:
            self.accion(A)
        else:
            rj.sel = i
            self.app.sonido("mover")

    def mantener_juego(self, i):
        self.rejilla.sel = i
        self.rejilla.libre = False
        self.accion(MAS)

    def tocar_tab(self, i):
        if i != self.tab:
            self.cambiar_tab(i - self.tab)

    def dibujar(self, sup, t):
        app, tm = self.app, self.app.tema
        n = len(self.lista)
        app.cabecera(sup, self.titulo, ("Buscando «%s»  ·  " % self.filtro if self.filtro else "")
                     + "%d juego%s" % (n, "" if n == 1 else "s"))
        y_linea = 190
        if self.tabs:
            # pestañas desplazables
            xs, x = [], 0
            for tid in self.tabs:
                nombre = "Todos" if tid == "todos" else POR_ID[tid].nombre
                w = app.texto(nombre, 27, tm["texto"]).get_width() / app.S
                xs.append((tid, nombre, x, w))
                x += w + 54
            _, _, sx, sw = xs[self.tab]
            obj = max(0, sx + sw - (BASE_W - 220))
            obj = min(obj, sx)
            self.tabs_scroll = suavizar(self.tabs_scroll, obj, 1 / 60)
            ox = 110 - self.tabs_scroll
            for i, (tid, nombre, x, w) in enumerate(xs):
                if ox + x + w < 0 or ox + x > BASE_W:
                    continue
                sel = i == self.tab
                ts = app.texto(nombre, 27, tm["texto"] if sel else tm["texto2"], sel)
                sup.blit(ts, (app.X(ox + x), app.Y(128)))
                if sel:
                    pygame.draw.rect(sup, tm["acento"], app.rect(ox + x, 178, w, 5), border_radius=app.P(2))
                app.tocable(app.rect(ox + x - 20, 112, w + 40, 78), lambda i=i: self.tocar_tab(i))
            app.boton_en(sup, "L", 64, 147)
            app.boton_en(sup, "R", BASE_W - 64, 147)
            app.tocable(app.rect(24, 107, 80, 80), lambda: self.accion(L))
            app.tocable(app.rect(BASE_W - 104, 107, 80, 80), lambda: self.accion(R))
        pygame.draw.line(sup, tm["linea"], (app.X(60), app.Y(y_linea)), (app.X(BASE_W - 60), app.Y(y_linea)), max(1, app.P(2)))
        if not self.lista:
            msg = ("Ningún juego coincide con «%s». B quita la búsqueda." % self.filtro if self.filtro
                   else "Marca juegos con X para verlos aquí." if self.favoritos
                   else "No hay juegos. Súbelos desde " + app.url_panel())
            ts = app.texto(msg, 32, tm["texto2"])
            sup.blit(ts, (app.X(BASE_W / 2) - ts.get_width() // 2, app.Y(500)))
            return
        rj = self.rejilla
        clip = app.rect(0, rj.y0 + 2, BASE_W, rj.y1 - rj.y0)
        sup.set_clip(clip)
        for i, j in enumerate(self.lista):
            x, y = rj.pos(i)
            if y > rj.y1 or y + rj.tam < rj.y0:
                continue
            r = app.rect(x, y, rj.tam, rj.tam)
            sup.blit(app.mosaico(j, rj.tam), r.topleft)
            app.tocable(r.clip(clip), lambda i=i: self.tocar_juego(i), lambda i=i: self.mantener_juego(i))
            if app.datos.es_favorito(j):
                app.insignia_favorito(sup, r)
            if i == rj.sel:
                app.borde(sup, r, t)
        sup.set_clip(None)
        j = self.lista[rj.sel]
        sup.blit(app.texto(j.titulo, 34, tm["acento"], True), (app.X(110), app.Y(892)))
        partes = [j.sistema.nombre]
        if j.tags:
            partes.append(j.tags)
        h = app.datos.historial.get(j.clave)
        if h and h.get("veces"):
            mins = int(h.get("tiempo", 0) // 60)
            partes.append("Jugado %d ve%s%s" % (h["veces"], "z" if h["veces"] == 1 else "ces",
                                                ", %d min" % mins if mins else ""))
        sup.blit(app.texto("  ·  ".join(partes), 24, tm["texto2"]), (app.X(110), app.Y(940)))

    def ayudas(self):
        r = [("B", "Quitar búsqueda" if self.filtro else "Volver"), ("−", "Buscar"), ("Y", "Ordenar")]
        if len(self.lista) > 12 and self.orden == "nombre":
            r.append(("ZR", "Letra"))
        if self.lista:
            r += [("+", "Opciones"), ("X", "Favorito"), ("A", "Iniciar")]
        return r


# --------------------------------------------------------------------------- ajustes: listas
class PantallaLista(Pantalla):
    """Lista vertical de opciones al estilo de la configuración de una consola.
    Cada elemento es un dict: texto, detalle, accion, x (acción con X), titulo (encabezado), senal, clave."""
    titulo = ""
    FILA, Y0, Y1 = 88, 165, 965

    def __init__(self, app):
        super().__init__(app)
        self.items = []
        self.sel = 0
        self.scroll = 0.0
        self.scroll_obj = 0.0

    def seleccionables(self):
        return [i for i, it in enumerate(self.items) if not it.get("titulo")]

    def fijar(self, items):
        previo = self.items[self.sel].get("clave") if self.sel < len(self.items) else None
        self.items = items
        sels = self.seleccionables()
        self.sel = sels[0] if sels else 0
        for i in sels:
            if previo is not None and items[i].get("clave") == previo:
                self.sel = i

    def accion(self, a):
        app = self.app
        sels = self.seleccionables()
        if a in (ARRIBA, ABAJO) and sels:
            self.libre = False
            pos = sels.index(self.sel) if self.sel in sels else 0
            n = pos + (1 if a == ABAJO else -1)
            if 0 <= n < len(sels):
                self.sel = sels[n]
                app.sonido("mover")
            else:
                app.sonido("tope")
        elif a == B:
            app.sonido("volver")
            app.volver()
        elif a in (A, X) and self.sel in sels:
            self.libre = False
            fn = self.items[self.sel].get("accion" if a == A else "x")
            if fn:
                app.sonido("aceptar")
                fn()

    def tocar(self, i, largo=False):
        self.sel = i
        self.libre = False
        if largo:
            if self.items[i].get("x"):
                self.accion(X)
        else:
            self.accion(A)

    def arrastrar(self, dx, dy):
        maximo = max(0.0, len(self.items) * self.FILA - (self.Y1 - self.Y0))
        self.scroll = self.scroll_obj = max(0.0, min(maximo, self.scroll_obj - dy))
        self.libre = True

    def actualizar(self, dt):
        if getattr(self, "libre", False):
            return
        y = self.sel * self.FILA
        alto = self.Y1 - self.Y0
        if y - self.scroll_obj < 0:
            self.scroll_obj = y
        if y + self.FILA - self.scroll_obj > alto:
            self.scroll_obj = y + self.FILA - alto
        self.scroll = suavizar(self.scroll, max(0, self.scroll_obj), dt)

    def subtitulo(self):
        return None

    def dibujar(self, sup, t):
        app, tm = self.app, self.app.tema
        app.cabecera(sup, self.titulo, self.subtitulo())
        pygame.draw.line(sup, tm["linea"], (app.X(60), app.Y(140)), (app.X(BASE_W - 60), app.Y(140)), max(1, app.P(2)))
        sup.set_clip(app.rect(0, self.Y0 - 14, BASE_W, self.Y1 - self.Y0 + 28))
        X0, X1 = 170, BASE_W - 170
        for i, it in enumerate(self.items):
            y = self.Y0 + i * self.FILA - self.scroll
            if y + self.FILA < self.Y0 - 14 or y > self.Y1 + 14:
                continue
            if it.get("titulo"):
                ts = app.texto(it["texto"], 26, tm["texto2"])
                sup.blit(ts, (app.X(X0), app.Y(y + self.FILA - 34)))
                continue
            pygame.draw.line(sup, tm["linea"], (app.X(X0), app.Y(y + self.FILA)), (app.X(X1), app.Y(y + self.FILA)), max(1, app.P(1.5)))
            zona = app.rect(X0 - 6, y + 2, X1 - X0 + 12, self.FILA - 4).clip(
                app.rect(0, self.Y0 - 14, BASE_W, self.Y1 - self.Y0 + 28))
            app.tocable(zona, lambda i=i: self.tocar(i), lambda i=i: self.tocar(i, True))
            cy = app.Y(y + self.FILA / 2)
            xt = X0 + 24
            if it.get("avatar"):
                color, icono = it["avatar"]
                D.avatar(sup, app.X(X0 + 56), cy, app.P(30), color, icono)
                xt = X0 + 106
            ts = app.texto(it["texto"], 32, tm["texto"])
            sup.blit(ts, (app.X(xt), cy - ts.get_height() // 2))
            xd = app.X(X1 - 24)
            if it.get("detalle"):
                col = tm["acento"] if it.get("resaltar") else tm["texto2"]
                td = app.texto(it["detalle"], 28, col)
                xd -= td.get_width()
                sup.blit(td, (xd, cy - td.get_height() // 2))
                xd -= app.P(24)
            if it.get("senal") is not None:
                s = it["senal"]
                ic = D.icono_estado("wifi", app.P(28), tm["texto"], tm["linea"], 3 if s > 66 else 2 if s > 33 else 1)
                sup.blit(ic, (xd - ic.get_width(), cy - ic.get_height() // 2))
            if i == self.sel:
                app.marco_sel(sup, app.rect(X0 - 6, y + 4, X1 - X0 + 12, self.FILA - 8), app.P(12), app.P(4), t)
        sup.set_clip(None)

    def ayudas(self):
        r = [("B", "Volver")]
        if self.sel < len(self.items) and self.items[self.sel].get("x"):
            r.append(("X", self.items[self.sel].get("x_texto", "Olvidar")))
        if self.seleccionables():
            r.append(("A", "Aceptar"))
        return r


class Wifi(PantallaLista):
    titulo = "Wi-Fi"

    def __init__(self, app):
        super().__init__(app)
        self.encendido = True
        self.redes = []
        self.construir()
        self.cargar(True)

    def subtitulo(self):
        activa = next((r["ssid"] for r in self.redes if r["activa"]), None)
        return ("Conectado a " + activa) if activa else None

    def cargar(self, rescan):
        def fn():
            if not red.wifi_disponible():
                raise red.ErrorRed("No se encontró una tarjeta Wi-Fi administrable (¿falta NetworkManager?)")
            enc = red.wifi_encendido()
            return enc, (red.wifi_redes(rescan) if enc else [])

        def listo(res):
            self.encendido, self.redes = res
            self.construir()
        self.app.tarea("Buscando redes Wi-Fi…", fn, listo)

    def construir(self):
        items = [dict(clave="_on", texto="Wi-Fi", detalle="Activado" if self.encendido else "Desactivado",
                      accion=self.alternar)]
        if self.encendido:
            items.append(dict(clave="_buscar", texto="Buscar redes de nuevo", accion=lambda: self.cargar(True)))
            items.append(dict(titulo=True, texto="Redes disponibles" if self.redes else "No se encontraron redes"))
            for r in self.redes:
                det = ("Conectada" if r["activa"] else "Guardada" if r["guardada"] else
                       "Protegida" if r["segura"] else "Abierta")
                items.append(dict(clave="r:" + r["ssid"], texto=r["ssid"], detalle=det, senal=r["senal"],
                                  resaltar=r["activa"], accion=lambda r=r: self.elegir(r),
                                  x=(lambda r=r: self.olvidar(r["ssid"])) if r["guardada"] else None))
        self.fijar(items)

    def alternar(self):
        nuevo = not self.encendido

        def hacer():
            def fn():
                red.wifi_encender(nuevo)
                if nuevo:
                    time.sleep(3)
                    return red.wifi_redes(True)
                return []

            def listo(redes):
                self.encendido, self.redes = nuevo, redes
                self.construir()
            self.app.tarea("Encendiendo Wi-Fi…" if nuevo else "Apagando Wi-Fi…", fn, listo)

        if nuevo:
            hacer()
        else:
            self.app.dialogo = Dialogo(self.app, "¿Apagar el Wi-Fi?", [("Apagar", hacer), ("Cancelar", None)],
                                       "Si el equipo usa el Wi-Fi para conectarse, se perderá el acceso "
                                       "al panel web hasta que lo vuelvas a encender.")

    def elegir(self, r):
        app = self.app
        ssid = r["ssid"]
        if r["activa"]:
            app.dialogo = Dialogo(app, ssid, [("Olvidar esta red", lambda: self.olvidar(ssid)), ("Cerrar", None)],
                                  "Conectado. Señal: %d%%" % r["senal"])
        elif r["guardada"]:
            app.dialogo = Dialogo(app, ssid, [("Conectar", lambda: self.conectar(ssid, None)),
                                              ("Olvidar esta red", lambda: self.olvidar(ssid))])
        elif r["segura"]:
            self.pedir_clave(ssid)
        else:
            self.conectar(ssid, "")

    def pedir_clave(self, ssid):
        self.app.ir(Teclado(self.app, "Contraseña de «%s»" % ssid, lambda c: self.conectar(ssid, c), minimo=8))

    def conectar(self, ssid, clave):
        app = self.app

        def fn():
            red.wifi_conectar(ssid, clave)
            time.sleep(2)
            return red.wifi_redes(False)

        def listo(redes):
            self.redes = redes
            self.construir()
            app.ip = sistema_info.ip_local()
            app.sonido("favorito")
            app.aviso("Conectado a " + ssid)

        def fallo(e):
            app.sonido("error")
            ops = [("Escribir la contraseña", lambda: self.pedir_clave(ssid))] if "ontraseña" in str(e) else []
            app.dialogo = Dialogo(app, "No se pudo conectar", ops + [("Aceptar", None)], str(e))
        app.tarea("Conectando a «%s»…" % ssid, fn, listo, fallo)

    def olvidar(self, ssid):
        def fn():
            red.wifi_olvidar(ssid)
            return red.wifi_redes(False)

        def listo(redes):
            self.redes = redes
            self.construir()
            self.app.aviso("Red olvidada")
        self.app.tarea("Olvidando la red…", fn, listo)


class Bluetooth(PantallaLista):
    titulo = "Bluetooth"

    def __init__(self, app):
        super().__init__(app)
        self.encendido = True
        self.emparejados = []
        self.encontrados = []
        self.construir()

        def fn():
            if not red.bt_disponible():
                raise red.ErrorRed("No se encontró un adaptador Bluetooth")
            return red.bt_encendido(), red.bt_emparejados()

        def listo(res):
            self.encendido, self.emparejados = res
            self.construir()
        app.tarea("Cargando dispositivos…", fn, listo)

    def construir(self):
        items = [dict(clave="_on", texto="Bluetooth", detalle="Activado" if self.encendido else "Desactivado",
                      accion=self.alternar)]
        if self.encendido:
            items.append(dict(clave="_buscar", texto="Buscar dispositivos", accion=self.buscar))
            items.append(dict(titulo=True, texto="Dispositivos emparejados" if self.emparejados
                              else "No hay dispositivos emparejados"))
            for d in self.emparejados:
                items.append(dict(clave="p:" + d["mac"], texto=d["nombre"],
                                  detalle="Conectado" if d["conectado"] else "No conectado",
                                  resaltar=d["conectado"], accion=lambda d=d: self.opciones(d),
                                  x=lambda d=d: self.olvidar(d)))
            if self.encontrados:
                items.append(dict(titulo=True, texto="Encontrados: elige uno para emparejarlo"))
                for d in self.encontrados:
                    items.append(dict(clave="e:" + d["mac"], texto=d["nombre"], detalle="Emparejar",
                                      accion=lambda d=d: self.emparejar(d)))
        self.fijar(items)

    def alternar(self):
        nuevo = not self.encendido

        def fn():
            red.bt_encender(nuevo)
            time.sleep(1)
            return red.bt_encendido(), (red.bt_emparejados() if nuevo else [])

        def listo(res):
            self.encendido, self.emparejados = res
            self.encontrados = []
            self.construir()
        self.app.tarea("Cambiando Bluetooth…", fn, listo)

    def buscar(self):
        def fn():
            return red.bt_buscar(12), red.bt_emparejados()

        def listo(res):
            self.encontrados, self.emparejados = res
            self.construir()
            if not self.encontrados:
                self.app.aviso("No se encontraron dispositivos nuevos")
        self.app.tarea("Buscando dispositivos…\nPon tu mando, auriculares o teclado en modo de emparejamiento.", fn, listo)

    def emparejar(self, d):
        app = self.app

        def fn():
            red.bt_emparejar(d["mac"])
            return red.bt_emparejados()

        def listo(emp):
            self.emparejados = emp
            self.encontrados = [e for e in self.encontrados if e["mac"] != d["mac"]]
            self.construir()
            app.sonido("favorito")
            app.aviso("«%s» conectado" % d["nombre"])
        app.tarea("Emparejando con «%s»…" % d["nombre"], fn, listo)

    def opciones(self, d):
        app = self.app
        if d["conectado"]:
            principal = ("Desconectar", lambda: self.operar("Desconectando…", red.bt_desconectar, d))
        else:
            principal = ("Conectar", lambda: self.operar("Conectando con «%s»…" % d["nombre"], red.bt_conectar, d))
        app.dialogo = Dialogo(app, d["nombre"], [principal, ("Olvidar dispositivo", lambda: self.olvidar(d))], d["mac"])

    def operar(self, texto, fn_red, d):
        def fn():
            fn_red(d["mac"])
            time.sleep(1)
            return red.bt_emparejados()

        def listo(emp):
            self.emparejados = emp
            self.construir()
        self.app.tarea(texto, fn, listo)

    def olvidar(self, d):
        self.operar("Olvidando «%s»…" % d["nombre"], red.bt_olvidar, d)


# --------------------------------------------------------------------------- perfiles
class Perfiles(PantallaLista):
    titulo = "Perfiles de usuario"

    def __init__(self, app):
        super().__init__(app)
        self.refrescar()

    def refrescar(self):
        d = self.app.datos
        items = []
        for p in d.perfiles:
            det = formato_tiempo(d.tiempo_total(p["id"])) + " jugados"
            if p["id"] == d.activo:
                det = "En uso  ·  " + det
            items.append(dict(clave=p["id"], texto=p["nombre"], detalle=det, resaltar=p["id"] == d.activo,
                              avatar=(p["color"], p["icono"]), accion=lambda p=p: self.app.ir(Perfil(self.app, p["id"]))))
        if len(d.perfiles) < MAX_PERFILES:
            items.append(dict(clave="_nuevo", texto="Agregar perfil", accion=self.agregar))
        self.fijar(items)

    def agregar(self):
        p = self.app.datos.crear_perfil()
        self.app.ir(Perfil(self.app, p["id"]))


class Perfil(PantallaLista):
    def __init__(self, app, pid):
        super().__init__(app)
        self.pid = pid
        self.refrescar()

    @property
    def perfil(self):
        return self.app.datos.buscar_perfil(self.pid)

    @property
    def titulo(self):
        return self.perfil["nombre"]

    def subtitulo(self):
        return "En uso" if self.pid == self.app.datos.activo else None

    def refrescar(self):
        app, d, p = self.app, self.app.datos, self.perfil
        hist = d.historial_de(self.pid)
        jugados = [h for h in hist.values() if h.get("veces")]
        items = [
            dict(clave="nombre", texto="Nombre", detalle=p["nombre"], accion=self.cambiar_nombre),
            dict(clave="icono", texto="Icono y color", avatar=(p["color"], p["icono"]),
                 accion=lambda: app.ir(SelectorAvatar(app, self.pid))),
        ]
        if self.pid != d.activo:
            items.append(dict(clave="usar", texto="Usar este perfil", accion=self.usar))
        items += [
            dict(titulo=True, texto="Actividad"),
            dict(clave="tiempo", texto="Tiempo total de juego", detalle=formato_tiempo(d.tiempo_total(self.pid))),
            dict(clave="juegos", texto="Juegos jugados", detalle="%d  ›" % len(jugados),
                 accion=lambda: app.ir(Estadisticas(app, self.pid))),
        ]
        if len(d.perfiles) > 1:
            items += [dict(titulo=True, texto=""),
                      dict(clave="borrar", texto="Borrar perfil", accion=self.borrar)]
        self.fijar(items)

    def cambiar_nombre(self):
        def poner(texto):
            texto = " ".join(texto.split())[:20]
            if texto:
                self.perfil["nombre"] = texto
                self.app.datos.guardar()
                self.refrescar()
        self.app.ir(Teclado(self.app, "Nombre del perfil", poner, minimo=1, texto=self.perfil["nombre"]))

    def usar(self):
        self.app.datos.usar_perfil(self.pid)
        self.app.aviso("Hola, " + self.perfil["nombre"])
        for p in self.app.pila:
            p.refrescar()

    def borrar(self):
        def si():
            self.app.datos.borrar_perfil(self.pid)
            self.app.volver()
            self.app.aviso("Perfil borrado")
        self.app.dialogo = Dialogo(self.app, "¿Borrar «%s»?" % self.perfil["nombre"],
                                   [("Borrar", si), ("Cancelar", None)],
                                   "Se borrarán sus favoritos y su historial de juego. Las partidas guardadas no se tocan.")


COLS_AVATAR = 16  # iconos por fila en el selector


class SelectorAvatar(Pantalla):
    def __init__(self, app, pid):
        super().__init__(app)
        self.pid = pid
        p = app.datos.buscar_perfil(pid)
        self.fila = 0
        self.icono = D.ICONOS_AVATAR.index(p["icono"]) if p["icono"] in D.ICONOS_AVATAR else 0
        colores = [list(c) for c in D.COLORES_AVATAR]
        self.color = colores.index(list(p["color"])) if list(p["color"]) in colores else 0

    def aplicar(self):
        p = self.app.datos.buscar_perfil(self.pid)
        p["icono"] = D.ICONOS_AVATAR[self.icono]
        p["color"] = list(D.COLORES_AVATAR[self.color])

    def accion(self, a):
        app = self.app
        if a in (ARRIBA, ABAJO):
            n_iconos = len(D.ICONOS_AVATAR)
            if self.fila == 0 and 0 <= self.icono + (COLS_AVATAR if a == ABAJO else -COLS_AVATAR) < n_iconos:
                self.icono += COLS_AVATAR if a == ABAJO else -COLS_AVATAR  # otra fila de iconos
                self.aplicar()
                app.sonido("mover")
                return
            n = self.fila + (1 if a == ABAJO else -1)
            if 0 <= n <= 1:
                self.fila = n
                app.sonido("mover")
            else:
                app.sonido("tope")
        elif a in (IZQ, DER):
            d = 1 if a == DER else -1
            if self.fila == 0:
                self.icono = (self.icono + d) % len(D.ICONOS_AVATAR)
            else:
                self.color = (self.color + d) % len(D.COLORES_AVATAR)
            self.aplicar()
            app.sonido("mover")
        elif a in (A, B, MAS):
            self.aplicar()
            app.datos.guardar()
            app.sonido("aceptar" if a != B else "volver")
            app.volver()

    def tocar(self, fila, i):
        self.fila = fila
        if fila == 0:
            self.icono = i
        else:
            self.color = i
        self.aplicar()
        self.app.sonido("mover")

    def dibujar(self, sup, t):
        app, tm = self.app, self.app.tema
        p = app.datos.buscar_perfil(self.pid)
        app.cabecera(sup, "Icono y color")
        D.avatar(sup, app.X(BASE_W / 2), app.Y(240), app.P(95), D.COLORES_AVATAR[self.color], D.ICONOS_AVATAR[self.icono])
        ts = app.texto(p["nombre"], 40, tm["texto"], True)
        sup.blit(ts, (app.X(BASE_W / 2) - ts.get_width() // 2, app.Y(350)))
        filas = [("Icono", D.ICONOS_AVATAR, 500, 46, 110), ("Color", D.COLORES_AVATAR, 860, 38, 100)]
        for f, (nombre, lista, cy0, r, paso) in enumerate(filas):
            cols = COLS_AVATAR if f == 0 else len(lista)
            x0 = BASE_W / 2 - (min(cols, len(lista)) - 1) * paso / 2
            tl = app.texto(nombre, 26, tm["texto2"])
            sup.blit(tl, (app.X(x0 - r), app.Y(cy0 - r - 44)))
            for i, v in enumerate(lista):
                cy = cy0 + (i // cols) * 112
                c = (app.X(x0 + (i % cols) * paso), app.Y(cy))
                if f == 0:
                    D.avatar(sup, c[0], c[1], app.P(r), D.COLORES_AVATAR[self.color], v)
                else:
                    D.avatar(sup, c[0], c[1], app.P(r), v, D.ICONOS_AVATAR[self.icono])
                app.tocable(app.rect(x0 + (i % cols) * paso - paso / 2, cy - r - 10, paso, 2 * r + 20),
                            lambda f=f, i=i: self.tocar(f, i))
                elegido = (self.icono if f == 0 else self.color) == i
                if elegido:
                    if f == self.fila:
                        app.anillo_sel(sup, c, app.P(r + 9), app.P(5), t)
                    else:
                        app.anillo_sel(sup, c, app.P(r + 9), app.P(3), t, tm["texto2"])

    def ayudas(self):
        return [("B", "Listo")]


class Estadisticas(PantallaLista):
    def __init__(self, app, pid):
        super().__init__(app)
        self.pid = pid
        self.refrescar()

    @property
    def titulo(self):
        return "Actividad de " + self.app.datos.buscar_perfil(self.pid)["nombre"]

    def subtitulo(self):
        return formato_tiempo(self.app.datos.tiempo_total(self.pid)) + " en total"

    def refrescar(self):
        app = self.app
        idx = {j.clave: j for js in app.juegos.values() for j in js}
        hist = app.datos.historial_de(self.pid)
        items = []
        for clave, h in sorted(hist.items(), key=lambda kv: -kv[1].get("tiempo", 0)):
            if not h.get("veces"):
                continue
            j = idx.get(clave)
            sis = POR_ID.get(clave.split("/", 1)[0])
            titulo = j.titulo if j else h.get("titulo") or clave.split("/", 1)[-1]
            partes = [sis.nombre if sis else "", formato_tiempo(h.get("tiempo")),
                      "%d ve%s" % (h["veces"], "z" if h["veces"] == 1 else "ces")]
            if h.get("ultima"):
                partes.append(time.strftime("%d/%m/%Y", time.localtime(h["ultima"])))
            items.append(dict(clave=clave, texto=titulo + ("" if j else "  (borrado)"),
                              detalle="  ·  ".join(x for x in partes if x),
                              accion=(lambda j=j: app.lanzar(j)) if j else None))
        if not items:
            items.append(dict(titulo=True, texto="Todavía no hay partidas registradas en este perfil."))
        self.fijar(items)

    def ayudas(self):
        r = [("B", "Volver")]
        if self.sel < len(self.items) and self.items[self.sel].get("accion"):
            r.append(("A", "Jugar"))
        return r


def leeme_bloques():
    """Del README instalado: la introducción, «Funciones» y «Controles» como [(tipo, texto)], con tipo
    'h1' (sección), 'h2' (apartado), 'p' (párrafo) o 'li' (punto de una lista)."""
    ruta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "README.md")
    try:
        with open(ruta, encoding="utf-8") as f:
            lineas = f.read().splitlines()
    except OSError:
        return [("p", "No se encontró el Léeme (README.md) en esta instalación.")]

    def limpio(s):
        s = re.sub(r"\*\*(.+?)\*\*", r"\1", s)
        s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s)
        # la fuente de la interfaz no tiene «→» ni «−»
        return s.replace("`", "").replace("*", "").replace("→", "›").replace("−", "-").strip()
    res, seccion, actual = [], "intro", None
    for l in lineas:
        if l.startswith("## "):
            seccion = l[3:].strip()
            actual = None
            if seccion in ("Funciones", "Controles"):
                res.append(("h1", seccion))
            continue
        if l.startswith("# ") or not (seccion in ("intro", "Funciones", "Controles")):
            continue
        if l.startswith("### "):
            res.append(("h2", limpio(l[4:])))
            actual = None
        elif l.startswith("|"):
            celdas = [limpio(c) for c in l.strip().strip("|").split("|")]
            if len(celdas) >= 2 and not set("".join(celdas)) <= set("-: ") and celdas[0] != "Acción":
                teclas = celdas[1] + (" · teclado: " + celdas[2] if len(celdas) > 2 and celdas[2] not in ("", "—") else "")
                res.append(("li", celdas[0] + ":  " + teclas))
            actual = None
        elif l.strip() in ("", "---"):
            actual = None
        elif l.lstrip().startswith(("- ", "* ")):
            res.append(["li", limpio(l.lstrip()[2:])])
            actual = res[-1]
        elif actual is not None:
            actual[1] += " " + limpio(l)
        else:
            res.append(["p", limpio(l)])
            actual = res[-1]
    return [tuple(b) for b in res]


class Leeme(Pantalla):
    """Todo lo que trae y hace Arcadia (del README): se desplaza con la cruceta, L / R por apartados y
    el dedo."""
    X0, Y0, Y1 = 170, 165, 950

    def __init__(self, app):
        super().__init__(app)
        self.bloques = leeme_bloques()
        self.scroll = self.scroll_obj = 0.0
        self.cache = None  # (escala, filas [(y, tipo, texto)], alto_total)

    def filas(self):
        app = self.app
        if self.cache and self.cache[0] == app.P(100):
            return self.cache[1], self.cache[2]
        ancho = BASE_W - 2 * self.X0
        filas, y = [], 0
        for tipo, texto in self.bloques:
            tam, alto, sangria, antes = {"h1": (40, 56, 0, 40), "h2": (32, 46, 0, 24),
                                         "li": (28, 40, 34, 8), "p": (28, 40, 0, 12)}[tipo]
            y += antes if filas else 0
            f = D.fuente_px(app.P(tam), tipo in ("h1", "h2"))
            for i, l in enumerate(D.envolver(texto, f, app.P(ancho - sangria), 40)):
                filas.append((y, tipo, l, sangria, i == 0, tam))
                y += alto
        self.cache = (app.P(100), filas, y)
        return filas, y

    def maximo(self):
        return max(0.0, self.filas()[1] - (self.Y1 - self.Y0) + 40)

    def accion(self, a):
        app = self.app
        if a == B:
            app.sonido("volver")
            app.volver()
        elif a in (ARRIBA, ABAJO):
            self.scroll_obj = max(0.0, min(self.maximo(), self.scroll_obj + (120 if a == ABAJO else -120)))
        elif a in (IZQ, DER):
            pagina = (self.Y1 - self.Y0) - 120
            self.scroll_obj = max(0.0, min(self.maximo(), self.scroll_obj + (pagina if a == DER else -pagina)))
        elif a in (L, R):  # apartado anterior / siguiente
            ys = [y for y, tipo, _, _, primera, _ in self.filas()[0] if tipo in ("h1", "h2") and primera]
            if a == R:
                sig = [y for y in ys if y > self.scroll_obj + 1]
                destino = sig[0] if sig else self.maximo()
            else:
                ant = [y for y in ys if y < self.scroll_obj - 1]
                destino = ant[-1] if ant else 0
            self.scroll_obj = max(0.0, min(self.maximo(), destino))
            app.sonido("mover")

    def arrastrar(self, dx, dy):
        self.scroll = self.scroll_obj = max(0.0, min(self.maximo(), self.scroll_obj - dy))

    def actualizar(self, dt):
        self.scroll = suavizar(self.scroll, self.scroll_obj, dt)

    def dibujar(self, sup, t):
        app, tm = self.app, self.app.tema
        app.cabecera(sup, "Léeme", "Arcadia %s" % VERSION)
        pygame.draw.line(sup, tm["linea"], (app.X(60), app.Y(140)), (app.X(BASE_W - 60), app.Y(140)), max(1, app.P(2)))
        sup.set_clip(app.rect(0, self.Y0 - 14, BASE_W, self.Y1 - self.Y0 + 28))
        filas, total = self.filas()
        for y, tipo, l, sangria, primera, tam in filas:
            yy = self.Y0 + y - self.scroll
            if yy + 60 < self.Y0 - 14 or yy > self.Y1 + 14:
                continue
            color = tm["acento"] if tipo == "h1" else tm["texto"] if tipo == "h2" else \
                tm["texto"] if tipo == "li" else tm["texto2"]
            ts = app.texto(l, tam, color, tipo in ("h1", "h2"))
            sup.blit(ts, (app.X(self.X0 + sangria), app.Y(yy)))
            if tipo == "li" and primera:
                app.circulo(sup, (app.X(self.X0 + 12), app.Y(yy) + ts.get_height() // 2), app.P(5), tm["acento"])
        sup.set_clip(None)
        maximo = self.maximo()
        if maximo > 0:  # barra de desplazamiento
            alto = self.Y1 - self.Y0
            h = max(60, alto * alto / (alto + maximo))
            yb = self.Y0 + (alto - h) * (self.scroll / maximo)
            pygame.draw.rect(sup, tm["linea"], app.rect(BASE_W - 110, yb, 8, h), border_radius=app.P(4))

    def ayudas(self):
        return [("B", "Volver"), ("R", "Apartado siguiente"), ("L", "Apartado anterior")]


class Ajustes(PantallaLista):
    titulo = "Ajustes"

    def __init__(self, app):
        super().__init__(app)
        self.hay_luces = luces.hay()  # mando con luces RGB (Legion Go S)
        self.refrescar()

    def elegir_luces(self):
        app, aj = self.app, self.app.datos.ajustes
        actual = aj.get("luces", luces.DEF)

        def poner(oid):
            aj["luces"] = oid
            self.guardar()
            app.orden_botones("energia:")  # el servicio relee los ajustes y lo aplica
            app.aviso("Luces: " + luces.NOMBRES[oid])
        ops = [(("• " if oid == actual else "") + nombre, lambda oid=oid: poner(oid))
               for oid, nombre, _, _ in luces.OPCIONES]
        sel = [o[0] for o in luces.OPCIONES].index(actual) if actual in luces.NOMBRES else 0
        app.dialogo = Dialogo(app, "Luces de las palancas", ops,
                              "Según el modo de energía: rojo en Máximo rendimiento, blanco en Equilibrado y "
                              "verde en Ahorro. Respiración usa esos mismos colores.", sel=sel)

    def cambiar_brillo_luces(self):
        aj = self.app.datos.ajustes
        claves = [b[0] for b in luces.BRILLOS]
        actual = aj.get("luces_brillo", luces.BRILLO_DEF)
        aj["luces_brillo"] = claves[(claves.index(actual) + 1) % len(claves)] if actual in claves else luces.BRILLO_DEF
        self.guardar()
        self.app.orden_botones("energia:")

    def elegir_modo_tv(self):
        app, aj = self.app, self.app.datos.ajustes
        actual = aj.get("modo_tv", "1080")

        def poner(c):
            aj["modo_tv"] = c
            self.guardar()  # el vigilante de pantallas lo lee y lo aplica al momento si hay una tele
            app.aviso("Modo televisión: " + pantallas.NOMBRES[c])
        ops = [(("• " if c == actual else "") + pantallas.NOMBRES[c], lambda c=c: poner(c))
               for c in pantallas.CALIDADES]
        app.dialogo = Dialogo(app, "Modo televisión", ops,
                              "Como la Switch: al conectar una tele por HDMI se apaga la pantalla de la consola y "
                              "la imagen y el sonido pasan a la tele. 720p va más fluido en juegos pesados. "
                              "Apagado: la tele no se usa.",
                              sel=pantallas.CALIDADES.index(actual) if actual in pantallas.CALIDADES else 0)

    def refrescar(self):
        app, aj = self.app, self.app.datos.ajustes
        res = dict(video.RESOLUCIONES).get(aj.get("resolucion", "2"), "2x")
        self.fijar([
            dict(clave="perfiles", texto="Perfiles de usuario", detalle="%d  ›" % len(app.datos.perfiles),
                 accion=lambda: app.ir(Perfiles(app))),
            dict(clave="wifi", texto="Wi-Fi", detalle="›", accion=lambda: app.ir(Wifi(app))),
            dict(clave="bt", texto="Bluetooth", detalle="›", accion=lambda: app.ir(Bluetooth(app))),
            dict(clave="controles", texto="Controles del mando", detalle="›", accion=app.controles),
            dict(titulo=True, texto="Imagen"),
            dict(clave="formato", texto="Formato de pantalla",
                 detalle=video.NOMBRES_FORMATO.get(aj.get("formato", "normal"), "Normal"),
                 accion=self.elegir_formato),
        ] + ([
            dict(clave="modo_tv", texto="Modo televisión (HDMI)",
                 detalle=pantallas.NOMBRES.get(aj.get("modo_tv", "1080"), "1080p"), accion=self.elegir_modo_tv),
        ] if pantallas.tiene_pantalla_propia() else []) + [
            dict(clave="filtro", texto="Filtro de imagen",
                 detalle=video.NOMBRES.get(aj.get("filtro", "auto"), "Automático"), accion=self.elegir_filtro),
            dict(clave="res", texto="Resolución 3D (N64, Dreamcast, PSP, PS2)", detalle=res, accion=self.cambiar_res),
            dict(clave="pantallas3ds", texto="Pantallas de 3DS",
                 detalle=video.NOMBRES_PANTALLAS_3DS.get(aj.get("pantallas_3ds", "dos"), "Las dos"),
                 accion=self.elegir_pantallas_3ds),
            dict(clave="tema", texto="Tema", detalle="Oscuro" if aj.get("tema") == "oscuro" else "Claro",
                 accion=self.cambiar_tema),
            dict(clave="sonido", texto="Sonidos de la interfaz", detalle="Sí" if aj.get("sonido", True) else "No",
                 accion=self.cambiar_sonido),
            dict(clave="reposo_auto", texto=self.nombre_auto(),
                 detalle=self.texto_reposo(aj.get("reposo_auto", REPOSO_AUTO_DEF)),
                 accion=self.elegir_reposo),
        ] + ([
            dict(clave="energia", texto="Modo de energía",
                 detalle=energia.NOMBRES.get(aj.get("energia", energia.DEF), "Equilibrado"),
                 accion=lambda: app.elegir_energia(None)),
        ] if self.con_bateria() else []) + ([
            dict(clave="luces", texto="Luces de las palancas",
                 detalle=luces.NOMBRES.get(aj.get("luces", luces.DEF), "")
                 .replace("Según el modo de energía", "Modo de energía").split(" (")[0],
                 accion=self.elegir_luces),
            dict(clave="luces_brillo", texto="Brillo de las luces",
                 detalle=luces.NOMBRES_BRILLO.get(aj.get("luces_brillo", luces.BRILLO_DEF), "Medio"),
                 accion=self.cambiar_brillo_luces),
        ] if self.hay_luces else []) + [
            dict(clave="hora", texto="Formato de la hora",
                 detalle="12 horas (AM/PM)" if aj.get("hora") == "12" else "24 horas",
                 accion=self.cambiar_hora),
            dict(titulo=True, texto="Juegos"),
            dict(clave="ryubing", texto="Ryubing (emulador de Switch)",
                 detalle=ryubing.texto_version() + "  ›", accion=app.menu_ryubing),
            dict(clave="fritchii", texto="Fritchii (emulador de Switch 2)",
                 detalle=(fritchii.version_instalada() or "Instalado") + "  ›" if fritchii.instalado()
                 else "No instalado  ›", accion=app.menu_fritchii),
            dict(clave="rpcs3", texto="RPCS3 (emulador de PS3)",
                 detalle=(rpcs3.version_instalada() or "Instalado") + "  ›" if rpcs3.instalado()
                 else "No instalado  ›", accion=app.menu_rpcs3),
            dict(clave="hookshot", texto="Hookshot (Ocarina of Time de Switch 2)",
                 detalle=("Armando el juego…  ›" if hookshot.armando()
                          else (hookshot.version_instalada() or "Instalado") + "  ›" if hookshot.instalado()
                          else "No instalado  ›"), accion=app.menu_hookshot),
            dict(clave="caratulas", texto="Buscar carátulas en internet", accion=app.buscar_caratulas),
            dict(clave="rescan", texto="Volver a buscar juegos", accion=self.rescan),
            dict(titulo=True, texto="Sistema"),
            dict(clave="act_arcadia", texto="Actualizar Arcadia", detalle="Versión %s  ›" % VERSION,
                 accion=app.menu_actualizar_arcadia),
            dict(clave="act_sistema", texto="Actualizaciones de Debian", detalle="›", accion=app.buscar_sistema),
            dict(clave="info", texto="Panel web y PIN", detalle="›", accion=app.info_panel),
            dict(clave="leeme", texto="Léeme", detalle="Todo lo que hace Arcadia  ›",
                 accion=lambda: app.ir(Leeme(app))),
        ])

    def guardar(self):
        self.app.datos.guardar()
        self.refrescar()

    def elegir_filtro(self):
        app, aj = self.app, self.app.datos.ajustes
        actual = aj.get("filtro", "auto")

        def poner(fid):
            aj["filtro"] = fid
            self.guardar()
            app.aviso("Filtro: " + video.NOMBRES[fid])
        ops = [(("• " if fid == actual else "") + nombre, lambda fid=fid: poner(fid)) for fid, nombre, _ in video.FILTROS]
        sel = [f[0] for f in video.FILTROS].index(actual) if actual in video.NOMBRES else 0
        app.dialogo = Dialogo(app, "Filtro de imagen", ops,
                              "Automático: televisor CRT en consolas de sobremesa, pantalla LCD en portátiles "
                              "y sin filtro en las consolas 3D de alta resolución.", sel=sel)

    def elegir_formato(self):
        app, aj = self.app, self.app.datos.ajustes
        actual = aj.get("formato", "normal")

        def poner(fid):
            aj["formato"] = fid
            self.guardar()
            app.aviso("Pantalla: " + video.NOMBRES_FORMATO[fid])
        ops = [(("• " if fid == actual else "") + nombre, lambda fid=fid: poner(fid)) for fid, nombre, _ in video.FORMATOS]
        sel = [f[0] for f in video.FORMATOS].index(actual) if actual in video.NOMBRES_FORMATO else 0
        app.dialogo = Dialogo(app, "Formato de pantalla", ops,
                              "Normal muestra el juego como en el televisor original, con franjas negras a los "
                              "lados. Estirada lo agranda a 16:9, como un televisor panorámico. Pantalla "
                              "completa lo agranda hasta ocupar toda la pantalla, sin franjas.", sel=sel)

    def elegir_pantallas_3ds(self):
        app, aj = self.app, self.app.datos.ajustes
        actual = aj.get("pantallas_3ds", "dos")

        def poner(pid):
            aj["pantallas_3ds"] = pid
            self.guardar()
            app.aviso("Pantallas de 3DS: " + video.NOMBRES_PANTALLAS_3DS[pid])
        app.dialogo_pantallas_3ds(actual if actual in video.NOMBRES_PANTALLAS_3DS else "dos", poner,
                                  "Pantallas de 3DS")

    def cambiar_res(self):
        aj = self.app.datos.ajustes
        claves = [r[0] for r in video.RESOLUCIONES]
        actual = aj.get("resolucion", "2")
        aj["resolucion"] = claves[(claves.index(actual) + 1) % len(claves)] if actual in claves else "2"
        self.guardar()
        if aj["resolucion"] == "3":
            self.app.aviso("3x puede ir lento en juegos exigentes")

    def cambiar_tema(self):
        aj = self.app.datos.ajustes
        aj["tema"] = "claro" if aj.get("tema") == "oscuro" else "oscuro"
        self.app.cache_mosaicos.clear()
        self.guardar()

    @staticmethod
    def texto_reposo(minutos):
        return "Nunca" if not minutos else ("%d min" % minutos if minutos < 60 else "1 hora")

    @staticmethod
    def con_bateria():
        # misma regla que el servicio arcadia-botones: con batería se suspende en vez de reposo
        return sistema_info.bateria() is not None

    def nombre_auto(self):
        return "Suspender automático" if self.con_bateria() else "Reposo automático"

    def elegir_reposo(self):
        app, aj = self.app, self.app.datos.ajustes
        actual = aj.get("reposo_auto", REPOSO_AUTO_DEF)
        nombre = self.nombre_auto()

        def poner(m):
            aj["reposo_auto"] = m
            self.guardar()
            app.aviso(nombre + ": " + self.texto_reposo(m).lower()
                      + ("" if not m else " sin uso"))
        ops = [(("• " if m == actual else "") + ("Después de " + self.texto_reposo(m) if m else "Nunca"),
                lambda m=m: poner(m)) for m in OPCIONES_REPOSO]
        sel = OPCIONES_REPOSO.index(actual) if actual in OPCIONES_REPOSO else 0
        if self.con_bateria():
            nota = ("Si nadie usa el equipo (mando, pantalla táctil ni teclado) durante ese tiempo, "
                    "se suspende para ahorrar batería. Se despierta con el botón de encendido y el "
                    "juego continúa donde quedaste.")
        else:
            nota = ("Si nadie usa el equipo (mando, pantalla táctil ni teclado) durante ese "
                    "tiempo, se pausa el juego y se apaga la pantalla. Cualquier botón "
                    "continúa donde quedaste.")
        app.dialogo = Dialogo(app, nombre, ops, nota, sel=sel)

    def cambiar_hora(self):
        aj = self.app.datos.ajustes
        aj["hora"] = "24" if aj.get("hora") == "12" else "12"
        self.guardar()

    def cambiar_sonido(self):
        aj = self.app.datos.ajustes
        aj["sonido"] = not aj.get("sonido", True)
        self.guardar()

    def rescan(self):
        self.app.recargar()
        self.app.aviso("%d juegos encontrados" % sum(len(v) for v in self.app.juegos.values()))


# --------------------------------------------------------------------------- teclado en pantalla
DESCARGAS = os.path.join(os.path.expanduser("~"), "Downloads")


def tamano_legible(n):
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return ("%d %s" if u == "B" else "%.1f %s") % (n, u)
        n /= 1024.0


def pedir_caratulas():
    import urllib.request
    try:
        urllib.request.urlopen(urllib.request.Request(
            "http://127.0.0.1:%d/api/caratulas" % PUERTO_WEB, data=b"", method="POST"), timeout=5).close()
    except OSError:
        pass


class Descargas(PantallaLista):
    """Archivos descargados con el navegador: moverlos a la carpeta de una consola o borrarlos."""
    titulo = "Descargas"

    def __init__(self, app):
        super().__init__(app)
        self.refrescar()

    @staticmethod
    def archivos():
        try:
            rutas = [os.path.join(DESCARGAS, n) for n in os.listdir(DESCARGAS) if not n.startswith(".")]
        except OSError:
            return []
        rutas = [r for r in rutas if os.path.isfile(r)]
        return sorted(rutas, key=os.path.getmtime, reverse=True)

    def refrescar(self):
        items = []
        for r in self.archivos():
            n = os.path.basename(r)
            if n.endswith(".wkdownload"):  # el navegador se cerró a mitad: el archivo no sirve
                n = n[:-len(".wkdownload")]
                items.append(dict(clave=n + "~", texto=n if len(n) <= 40 else n[:39] + "…",
                                  detalle="Incompleta · %s" % tamano_legible(os.path.getsize(r)),
                                  accion=lambda r=r: self.borrar(r), x=lambda r=r: self.borrar(r), x_texto="Borrar"))
                continue
            items.append(dict(clave=n, texto=n if len(n) <= 46 else n[:45] + "…",
                              detalle=tamano_legible(os.path.getsize(r)),
                              accion=lambda r=r: self.opciones(r), x=lambda r=r: self.borrar(r), x_texto="Borrar"))
        if not items:
            items.append(dict(titulo=True, texto="No hay descargas"))
        self.fijar(items)

    def opciones(self, ruta):
        app = self.app
        app.dialogo = Dialogo(app, os.path.basename(ruta), [
            ("Mover a la carpeta de una consola…", lambda: app.ir(ElegirDestino(app, ruta))),
            ("Borrar", lambda: self.borrar(ruta)),
            ("Cancelar", None)])

    def borrar(self, ruta):
        app = self.app

        def si():
            try:
                os.remove(ruta)
                app.aviso("Borrado")
            except OSError as e:
                app.aviso("No se pudo borrar: %s" % e.strerror)
            self.refrescar()
        app.dialogo = Dialogo(app, "¿Borrar %s?" % os.path.basename(ruta), [("Borrar", si), ("Cancelar", None)])


class Trucos(PantallaLista):
    """Trucos del juego (base de libretro): A enciende o apaga cada uno; se aplican al iniciarlo."""

    def __init__(self, app, juego):
        super().__init__(app)
        self.juego = juego
        self.archivo = None
        self.lista = []
        self.cargar()

    @property
    def titulo(self):
        return "Trucos · " + self.juego.titulo

    def subtitulo(self):
        if self.archivo:
            return os.path.splitext(os.path.basename(self.archivo))[0]
        return None

    def activos(self):
        return set(self.app.datos.ajustes.get("trucos", {}).get(self.juego.clave, []))

    def cargar(self):
        aj = self.app.datos.ajustes
        self.archivo = None
        if trucos.hay_base():
            self.archivo = aj.get("trucos_archivo", {}).get(self.juego.clave) or trucos.buscar(self.juego)
        self.lista = trucos.leer(self.archivo) if self.archivo else []
        self.refrescar()

    def refrescar(self):
        app = self.app
        if not trucos.hay_base():
            self.fijar([dict(titulo=True, texto="Falta la base de trucos (se descarga una sola vez)."),
                        dict(clave="bajar", texto="Descargar la base de trucos", detalle="›",
                             accion=self.descargar)])
            return
        activos = self.activos()
        items = []
        if self.archivo and self.lista:
            items.append(dict(titulo=True, texto="A: activar o desactivar. Se aplican al iniciar el juego."))
            for i, (desc, _) in enumerate(self.lista):
                items.append(dict(clave=i, texto=desc if len(desc) <= 52 else desc[:51] + "…",
                                  detalle="Activado" if i in activos else "", resaltar=i in activos,
                                  accion=lambda i=i: self.alternar(i)))
            items.append(dict(titulo=True, texto="Más opciones"))
            if activos:
                items.append(dict(clave="ninguno", texto="Desactivar todos", accion=self.ninguno))
        else:
            items.append(dict(titulo=True, texto="No se encontraron trucos con el nombre de este archivo."))
        items.append(dict(clave="elegir", texto="Elegir el juego en la lista", detalle="›",
                          accion=lambda: app.ir(ElegirTrucos(app, self))))
        items.append(dict(clave="bajar", texto="Actualizar la base de trucos", accion=self.descargar))
        self.fijar(items)

    def guardar_activos(self, activos):
        por_juego = self.app.datos.ajustes.setdefault("trucos", {})
        if activos:
            por_juego[self.juego.clave] = sorted(activos)
        else:
            por_juego.pop(self.juego.clave, None)
        self.app.datos.guardar()
        self.refrescar()

    def alternar(self, i):
        activos = self.activos()
        activos ^= {i}
        self.guardar_activos(activos)

    def ninguno(self):
        self.guardar_activos(set())
        self.app.aviso("Trucos desactivados")

    def elegir_archivo(self, rel):
        aj = self.app.datos.ajustes
        aj.setdefault("trucos_archivo", {})[self.juego.clave] = rel
        aj.get("trucos", {}).pop(self.juego.clave, None)  # los números corresponden a otro archivo
        self.app.datos.guardar()
        self.cargar()

    def descargar(self):
        app = self.app

        def listo(n):
            app.aviso("Base de trucos lista: %d juegos" % n)
            self.cargar()

        def fallo(e):
            app.sonido("error")
            app.dialogo = Dialogo(app, "No se pudo descargar", [("Aceptar", None)],
                                  "Revisa la conexión a internet. (%s)" % e)
        app.tarea("Descargando la base de trucos…", trucos.descargar, listo, fallo)


class ElegirTrucos(PantallaLista):
    """Todos los juegos con trucos de la consola, para cuando el nombre del archivo no coincide."""
    titulo = "Elegir juego"

    def __init__(self, app, pantalla):
        super().__init__(app)
        self.pantalla = pantalla
        lista = trucos.lista(pantalla.juego.sistema.id)
        actual = pantalla.archivo
        items = [dict(clave=rel, texto=n if len(n) <= 56 else n[:55] + "…", resaltar=rel == actual,
                      detalle="actual" if rel == actual else "",
                      accion=lambda rel=rel: self.elegir(rel)) for n, rel in lista]
        self.fijar(items or [dict(titulo=True, texto="No hay trucos para esta consola.")])
        for i, it in enumerate(self.items):
            if it.get("clave") == actual:
                self.sel = i

    def subtitulo(self):
        return self.pantalla.juego.sistema.nombre

    def elegir(self, rel):
        self.app.volver()
        self.pantalla.elegir_archivo(rel)
        self.app.aviso("Trucos de: " + os.path.splitext(os.path.basename(rel))[0])


CAPTURAS = os.path.join(os.path.expanduser("~"), "capturas")


class Galeria(Pantalla):
    """Capturas de pantalla (Select + RB) en cuadrícula; A las muestra en grande."""
    COLS, W, H, SEP, Y0, Y1 = 4, 400, 225, 30, 170, 965

    def __init__(self, app):
        super().__init__(app)
        self.sel = 0
        self.scroll = self.scroll_obj = 0.0
        self.grande = False
        self.miniaturas = {}  # ruta -> Surface (se cargan de a poco al dibujar)
        self.imagen = None    # (ruta, Surface) de la vista en grande
        self.refrescar()

    def refrescar(self):
        try:
            rutas = [os.path.join(CAPTURAS, n) for n in os.listdir(CAPTURAS)
                     if os.path.splitext(n)[1].lower() in (".png", ".jpg")]
        except OSError:
            rutas = []
        self.rutas = sorted(rutas, key=os.path.getmtime, reverse=True)
        self.sel = min(self.sel, max(0, len(self.rutas) - 1))
        if not self.rutas:
            self.grande = False

    def accion(self, a):
        app, n = self.app, len(self.rutas)
        if a == B:
            if self.grande:
                self.grande = False
                app.sonido("volver")
            else:
                app.sonido("volver")
                app.volver()
            return
        if not n:
            return
        if self.grande:
            pasos = {IZQ: -1, DER: 1, L: -1, R: 1}
        else:
            pasos = {IZQ: -1, DER: 1, ARRIBA: -self.COLS, ABAJO: self.COLS}
        if a in pasos:
            m = self.sel + pasos[a]
            if 0 <= m < n:
                self.sel = m
                app.sonido("mover")
            else:
                app.sonido("tope")
        elif a == A and not self.grande:
            self.grande = True
            app.sonido("aceptar")
        elif a == X:
            self.borrar()

    def borrar(self):
        app, ruta = self.app, self.rutas[self.sel]

        def si():
            try:
                os.remove(ruta)
                app.aviso("Captura borrada")
            except OSError as e:
                app.aviso("No se pudo borrar: %s" % e.strerror)
            self.miniaturas.pop(ruta, None)
            self.refrescar()
        app.dialogo = Dialogo(app, "¿Borrar esta captura?", [("Borrar", si), ("Cancelar", None)])

    def tocar(self, i):
        if i == self.sel:
            self.accion(A)
        else:
            self.sel = i
            self.app.sonido("mover")

    def arrastrar(self, dx, dy):
        if not self.grande:
            filas = (len(self.rutas) + self.COLS - 1) // self.COLS
            maximo = max(0.0, filas * (self.H + self.SEP) - (self.Y1 - self.Y0))
            self.scroll = self.scroll_obj = max(0.0, min(maximo, self.scroll_obj - dy))

    def actualizar(self, dt):
        y = (self.sel // self.COLS) * (self.H + self.SEP)
        alto = self.Y1 - self.Y0
        if y - self.scroll_obj < 0:
            self.scroll_obj = y
        if y + self.H + self.SEP - self.scroll_obj > alto:
            self.scroll_obj = y + self.H + self.SEP - alto
        self.scroll = suavizar(self.scroll, max(0, self.scroll_obj), dt)

    def _cargar(self, ruta, w, h):
        try:
            img = pygame.image.load(ruta)
            iw, ih = img.get_size()
            k = min(w / iw, h / ih)
            return pygame.transform.smoothscale(img, (max(1, int(iw * k)), max(1, int(ih * k))))
        except (pygame.error, OSError, ValueError):
            return None

    def dibujar(self, sup, t):
        app, tm = self.app, self.app.tema
        if not self.rutas:
            app.cabecera(sup, "Capturas")
            ts = app.texto("Aún no hay capturas. Presiona Select + RB en un juego o en el menú.", 30, tm["texto2"])
            sup.blit(ts, (app.X(BASE_W / 2) - ts.get_width() // 2, app.Y(520)))
            return
        if self.grande:
            ruta = self.rutas[self.sel]
            w, h = sup.get_size()
            if not self.imagen or self.imagen[0] != (ruta, w, h):
                self.imagen = ((ruta, w, h), self._cargar(ruta, w, h - app.P(110)))
            sup.fill((0, 0, 0), (0, 0, w, app.Y(985)))
            img = self.imagen[1]
            if img:
                sup.blit(img, ((w - img.get_width()) // 2, (app.Y(985) - img.get_height()) // 2))
            ts = app.texto("%d de %d  ·  %s" % (self.sel + 1, len(self.rutas),
                           time.strftime("%d/%m/%Y %H:%M", time.localtime(os.path.getmtime(ruta)))), 26, (220, 220, 225))
            sup.blit(ts, (app.X(40), app.Y(30)))
            return
        app.cabecera(sup, "Capturas", "%d captura%s" % (len(self.rutas), "" if len(self.rutas) == 1 else "s"))
        x0 = (BASE_W - self.COLS * self.W - (self.COLS - 1) * self.SEP) / 2
        sup.set_clip(app.rect(0, self.Y0 - 14, BASE_W, self.Y1 - self.Y0 + 28))
        cargada = False
        for i, ruta in enumerate(self.rutas):
            x = x0 + (i % self.COLS) * (self.W + self.SEP)
            y = self.Y0 + (i // self.COLS) * (self.H + self.SEP) - self.scroll
            if y + self.H < self.Y0 - 14 or y > self.Y1 + 14:
                continue
            r = app.rect(x, y, self.W, self.H)
            pygame.draw.rect(sup, tm["linea"], r, border_radius=app.P(14))
            if ruta not in self.miniaturas and not cargada:
                self.miniaturas[ruta] = self._cargar(ruta, r.w, r.h)  # una por cuadro: no se traba
                cargada = True
            mini = self.miniaturas.get(ruta)
            if mini:
                sup.blit(mini, (r.centerx - mini.get_width() // 2, r.centery - mini.get_height() // 2))
            app.tocable(r, lambda i=i: self.tocar(i))
            if i == self.sel:
                app.marco_sel(sup, r.inflate(app.P(8), app.P(8)), app.P(16), app.P(4), t)
        sup.set_clip(None)

    def ayudas(self):
        if not self.rutas:
            return [("B", "Volver")]
        if self.grande:
            return [("B", "Volver"), ("X", "Borrar")]
        return [("B", "Volver"), ("X", "Borrar"), ("A", "Ver")]


class ElegirDestino(PantallaLista):
    titulo = "Mover a…"

    def __init__(self, app, ruta):
        super().__init__(app)
        self.ruta = ruta
        self.refrescar()

    def refrescar(self):
        from .sistemas import ROMS, BIOS
        items = [dict(titulo=True, texto="Juegos de")]
        for s in SISTEMAS:
            items.append(dict(clave=s.id, texto=s.nombre, detalle="roms/" + s.id,
                              accion=lambda s=s: self.mover(os.path.join(ROMS, s.id), True)))
        items += [dict(titulo=True, texto="Otras carpetas"),
                  dict(clave="_bios", texto="BIOS", detalle="bios", accion=lambda: self.mover(BIOS, False)),
                  dict(clave="_casa", texto="Carpeta personal", detalle="~",
                       accion=lambda: self.mover(os.path.expanduser("~"), False))]
        self.fijar(items)

    def mover(self, carpeta, es_juego):
        app = self.app
        base, ext = os.path.splitext(os.path.basename(self.ruta))
        destino, n = os.path.join(carpeta, base + ext), 1
        while os.path.exists(destino):
            destino = os.path.join(carpeta, "%s (%d)%s" % (base, n, ext))
            n += 1
        try:
            os.makedirs(carpeta, exist_ok=True)
            shutil.move(self.ruta, destino)
        except OSError as e:
            app.sonido("error")
            app.aviso("No se pudo mover: %s" % (e.strerror or e))
            return
        app.volver()
        if es_juego:
            app.recargar()
            # el servicio del panel web busca la carátula en segundo plano; la portada aparece sola
            threading.Thread(target=pedir_caratulas, daemon=True).start()
        app.aviso("Movido a %s" % os.path.relpath(carpeta, os.path.expanduser("~")))


class Navegador(PantallaLista):
    """Abrir el navegador web (Firefox manejado con el mando): página de inicio, dirección escrita
    o un favorito. Los favoritos y la página de inicio los elige el usuario."""
    titulo = "Navegador"

    def __init__(self, app):
        super().__init__(app)
        self.refrescar()

    @property
    def aj(self):
        return self.app.datos.ajustes

    def favoritos(self):
        return self.aj.setdefault("navegador_favoritos", [])

    def refrescar(self):
        inicio = self.aj.get("navegador_inicio", "")
        items = [
            dict(clave="abrir", texto="Abrir el navegador",
                 detalle=url_corta(inicio, 40) if inicio else "Página en blanco",
                 accion=lambda: self.abrir(inicio)),
            dict(clave="escribir", texto="Buscar o escribir una dirección", detalle="›",
                 accion=self.escribir),
            dict(clave="descargas", texto="Descargas", detalle="%d  ›" % len(Descargas.archivos()),
                 accion=lambda: self.app.ir(Descargas(self.app))),
            dict(titulo=True, texto="Favoritos"),
        ]
        for i, url in enumerate(self.favoritos()):
            items.append(dict(clave="fav%d" % i, texto=url_corta(url), accion=lambda u=url: self.abrir(u),
                              x=lambda i=i: self.quitar(i), x_texto="Quitar"))
        items.append(dict(clave="agregar", texto="Agregar favorito", detalle="+", accion=self.agregar))
        items += [
            dict(titulo=True, texto="Ajustes"),
            dict(clave="inicio", texto="Página de inicio",
                 detalle=url_corta(inicio, 36) if inicio else "En blanco", accion=self.elegir_inicio),
            dict(clave="bloq", texto="Bloquear anuncios y ventanas emergentes",
                 detalle="Sí" if self.aj.get("navegador_bloqueador", True) else "No",
                 accion=self.alternar_bloqueador),
            dict(clave="ayuda", texto="Controles del navegador", detalle="›", accion=self.app.ayuda_navegador),
        ]
        self.fijar(items)

    def guardar(self):
        self.app.datos.guardar()
        self.refrescar()

    def abrir(self, url):
        self.app.abrir_navegador(url)

    def escribir(self):
        self.app.ir(Teclado(self.app, "Buscar o escribir una dirección",
                            lambda t: self.abrir(normalizar_url(t)), minimo=1, maximo=300, url=True))

    def agregar(self):
        def poner(t):
            url = normalizar_url(t)
            if url and url not in self.favoritos():
                self.favoritos().append(url)
                self.guardar()
                self.app.aviso("★ Agregado a favoritos")
        self.app.ir(Teclado(self.app, "Dirección del favorito", poner, minimo=1, maximo=300, url=True))

    def quitar(self, i):
        favs = self.favoritos()
        if 0 <= i < len(favs):
            del favs[i]
            self.guardar()
            self.app.aviso("Quitado de favoritos")

    def alternar_bloqueador(self):
        self.aj["navegador_bloqueador"] = not self.aj.get("navegador_bloqueador", True)
        self.guardar()

    def elegir_inicio(self):
        app = self.app

        def poner(url):
            self.aj["navegador_inicio"] = url
            self.guardar()

        def escribir():
            app.ir(Teclado(app, "Página de inicio", lambda t: poner(normalizar_url(t)),
                           maximo=300, url=True, texto=self.aj.get("navegador_inicio", "")))
        ops = [("Escribir una dirección", escribir)]
        for url in self.favoritos()[:4]:
            ops.append((url_corta(url, 40), lambda u=url: poner(u)))
        ops.append(("Página en blanco", lambda: poner("")))
        app.dialogo = Dialogo(app, "Página de inicio", ops, "Lo que se abre al entrar al navegador")


class Teclado(Pantalla):
    FILAS = {
        "min": ["1234567890", "qwertyuiop", "asdfghjklñ", "zxcvbnm,.-"],
        "may": ["1234567890", "QWERTYUIOP", "ASDFGHJKLÑ", "ZXCVBNM;:_"],
        "sim": ["!@#$%&*()=", "+-/\\|~^`'\"", "<>[]{}?;:,", "._¿¡€£°§¬@"],
    }
    ESPECIALES = [("Mayús", 2), ("Símbolos", 2), ("Espacio", 3), ("Borrar", 1.5), ("Aceptar", 1.5)]
    U, SEP, Y0, PASO, ALTO = 120, 14, 330, 112, 96

    # direcciones web: «/» y «:» a mano en la última fila
    FILAS_URL = {
        "min": ["1234567890", "qwertyuiop", "asdfghjklñ", "zxcvbnm.:/"],
        "may": ["1234567890", "QWERTYUIOP", "ASDFGHJKLÑ", "ZXCVBNM-_?"],
    }

    def __init__(self, app, titulo, al_aceptar, minimo=0, texto="", maximo=63, url=False, oculto=False):
        super().__init__(app)
        self.oculto = oculto  # contraseñas: se ven puntos
        self.titulo = titulo
        self.al_aceptar = al_aceptar
        self.minimo = minimo
        self.maximo = maximo
        self.texto = texto
        self.FILAS = dict(Teclado.FILAS, **(self.FILAS_URL if url else {}))
        self.modo = "min"
        self.fila, self.col = 1, 0
        self.x0 = (BASE_W - (10 * self.U + 9 * self.SEP)) / 2

    def filas(self):
        """[[(etiqueta, x, ancho), ...], ...] en unidades base."""
        res = []
        for f in self.FILAS[self.modo]:
            res.append([(ch, self.x0 + i * (self.U + self.SEP), self.U) for i, ch in enumerate(f)])
        x, esp = self.x0, []
        for nombre, u in self.ESPECIALES:
            w = u * self.U + (u - 1) * self.SEP
            esp.append((nombre, x, w))
            x += w + self.SEP
        res.append(esp)
        return res

    def accion(self, a):
        app = self.app
        filas = self.filas()
        if a in (IZQ, DER):
            n = self.col + (1 if a == DER else -1)
            if 0 <= n < len(filas[self.fila]):
                self.col = n
                app.sonido("mover")
            else:
                app.sonido("tope")
        elif a in (ARRIBA, ABAJO):
            n = self.fila + (1 if a == ABAJO else -1)
            if 0 <= n < len(filas):
                _, x, w = filas[self.fila][self.col]
                centro = x + w / 2
                self.col = min(range(len(filas[n])), key=lambda i: abs(filas[n][i][1] + filas[n][i][2] / 2 - centro))
                self.fila = n
                app.sonido("mover")
            else:
                app.sonido("tope")
        elif a == A:
            self.pulsar(filas[self.fila][self.col][0])
        elif a == B:
            if self.texto:
                self.texto = self.texto[:-1]
                app.sonido("mover")
            else:
                app.sonido("volver")
                app.volver()
        elif a == Y:
            self.pulsar("Mayús")
        elif a == X:
            self.pulsar("Espacio")
        elif a == MAS:
            self.pulsar("Aceptar")

    def pulsar(self, k):
        app = self.app
        if k == "Mayús":
            self.modo = "min" if self.modo == "may" else "may"
        elif k == "Símbolos":
            self.modo = "min" if self.modo == "sim" else "sim"
        elif k == "Espacio":
            self.escribir(" ")
        elif k == "Borrar":
            self.texto = self.texto[:-1]
        elif k == "Aceptar":
            if len(self.texto) < self.minimo:
                app.sonido("error")
                app.aviso("Escribe al menos %d caracteres" % self.minimo)
                return
            app.sonido("aceptar")
            app.volver()
            self.al_aceptar(self.texto)
            return
        else:
            self.escribir(k)
            return
        app.sonido("mover")

    def tocar(self, fila, col, k):
        self.fila, self.col = fila, col
        self.pulsar(k)

    def escribir(self, s):
        if len(self.texto) + len(s) <= self.maximo:
            self.texto += s
            self.app.sonido("mover")
        else:
            self.app.sonido("tope")

    def evento_texto(self, ev):
        """Texto escrito con un teclado físico."""
        if ev.type == pygame.TEXTINPUT:
            self.escribir(ev.text)

    def dibujar(self, sup, t):
        app, tm = self.app, self.app.tema
        app.cabecera(sup, self.titulo)
        ancho = 10 * self.U + 9 * self.SEP
        caja = app.rect(self.x0, 170, ancho, 110)
        sup.blit(D.marco(caja.width, caja.height, app.P(18), 1, tm["panel"], relleno=True), caja.topleft)
        sup.blit(D.marco(caja.width, caja.height, app.P(18), app.P(3), tm["acento"]), caja.topleft)
        visible = "•" * len(self.texto) if self.oculto else self.texto
        ts = app.texto(visible, 44, tm["texto"]) if self.texto else None
        x = caja.x + app.P(30)
        if ts:
            if ts.get_width() > caja.width - app.P(80):  # mostrar el final si no cabe
                ts = ts.subsurface((ts.get_width() - (caja.width - app.P(80)), 0, caja.width - app.P(80), ts.get_height()))
            sup.blit(ts, (x, caja.centery - ts.get_height() // 2))
            x += ts.get_width()
        if int(t * 2) % 2 == 0:
            pygame.draw.rect(sup, tm["acento"], (x + app.P(4), caja.centery - app.P(26), app.P(4), app.P(52)))
        for f, fila in enumerate(self.filas()):
            y = self.Y0 + f * self.PASO
            for c, (k, kx, kw) in enumerate(fila):
                r = app.rect(kx, y, kw, self.ALTO)
                activa = (k == "Mayús" and self.modo == "may") or (k == "Símbolos" and self.modo == "sim")
                sup.blit(D.marco(r.width, r.height, app.P(14), 1, tm["acento"] if activa else tm["panel"], relleno=True), r.topleft)
                tk = app.texto(k, 28 if len(k) > 1 else 40, (255, 255, 255) if activa else tm["texto"], len(k) > 1)
                sup.blit(tk, (r.centerx - tk.get_width() // 2, r.centery - tk.get_height() // 2))
                app.tocable(r.inflate(app.P(self.SEP), app.P(self.PASO - self.ALTO)),
                            lambda f=f, c=c, k=k: self.tocar(f, c, k))
                if f == self.fila and c == self.col:
                    app.marco_sel(sup, r.inflate(app.P(12), app.P(12)), app.P(18), app.P(5), t)

    def ayudas(self):
        return [("B", "Borrar"), ("Y", "Mayús"), ("X", "Espacio"), ("+", "Aceptar"), ("A", "Escribir")]


class Tarea:
    """Operación lenta (red, Bluetooth) ejecutada en un hilo mientras se muestra «Espera…»."""

    def __init__(self, texto, fn, listo, fallo):
        self.texto, self.listo, self.fallo = texto, listo, fallo
        self.res = self.err = None
        self.fin = False
        self.t0 = time.monotonic()

        def correr():
            try:
                self.res = fn()
            except Exception as e:  # se muestra al usuario
                self.err = e
            self.fin = True
        threading.Thread(target=correr, daemon=True).start()


# --------------------------------------------------------------------------- diálogo
class Dialogo:
    def __init__(self, app, titulo, opciones, mensaje=None, sel=0):
        self.app = app
        self.titulo = titulo
        self.opciones = opciones  # [(texto, función o None)]
        self.mensaje = mensaje
        self.sel = min(sel, len(opciones) - 1)
        self.t0 = time.monotonic()
        self.primera = 0      # primera opción visible si no caben todas
        self.desplaz = 0.0    # desplazamiento con el dedo o la rueda (unidades base)
        self.libre = False

    def arrastrar(self, dx, dy):
        self.libre = True
        self.desplaz -= dy

    def accion(self, a):
        app = self.app
        if a in (ARRIBA, ABAJO):
            self.libre = False
            n = self.sel + (1 if a == ABAJO else -1)
            if 0 <= n < len(self.opciones):
                self.sel = n
                app.sonido("mover")
            else:
                app.sonido("tope")
        elif a == B:
            app.sonido("volver")
            app.dialogo = None
        elif a == A:
            app.sonido("aceptar")
            app.dialogo = None
            fn = self.opciones[self.sel][1]
            if fn:
                fn()

    def tocar(self, i):
        self.sel = i
        self.accion(A)

    def dibujar(self, sup, t):
        app, tm = self.app, self.app.tema
        k = min(1.0, (time.monotonic() - self.t0) / 0.15)
        velo = pygame.Surface(sup.get_size(), pygame.SRCALPHA)
        velo.fill((0, 0, 0, int(150 * k)))
        sup.blit(velo, (0, 0))
        W = 800
        # tocar fuera del cuadro = atrás (la barra inferior queda encima, ya registrada antes)
        app.zonas.insert(0, (pygame.Rect((0, 0), sup.get_size()), lambda: self.accion(B), None))
        f = D.fuente_px(app.P(28))
        lineas = []
        if self.mensaje:
            for parrafo in self.mensaje.split("\n"):
                lineas += D.envolver(parrafo, f, app.P(W - 100), 6) if parrafo else [""]
        alto_msg = len(lineas) * 40
        # si no caben todas las opciones se muestra una ventana que sigue a la elegida
        fijo = 50 + 60 + (alto_msg + 30 if lineas else 10) + 20
        visibles = max(3, min(len(self.opciones), int((BASE_H - 100 - fijo) // 80)))
        maxp = len(self.opciones) - visibles
        if not self.libre:  # con la cruceta la ventana sigue a la opción elegida
            self.primera = min(max(self.primera, self.sel - visibles + 1), self.sel)
            self.desplaz = self.primera * 80.0
        self.desplaz = max(0.0, min(self.desplaz, maxp * 80.0))
        self.primera = int(round(self.desplaz / 80))
        H = fijo + visibles * 80
        x0, y0 = (BASE_W - W) / 2, (BASE_H - H) / 2 + (1 - k) * 30
        panel = app.rect(x0, y0, W, H)
        sombra = D.marco(panel.width + app.P(16), panel.height + app.P(16), app.P(34), 1, (0, 0, 0), relleno=True)
        sombra.set_alpha(int(70 * k))
        sup.blit(sombra, (panel.x - app.P(8), panel.y - app.P(2)))
        sombra.set_alpha(None)
        sup.blit(D.marco(panel.width, panel.height, app.P(26), 1, tm["panel"], relleno=True), panel.topleft)
        app.tocable(panel, lambda: None)  # tocar el cuadro (fuera de las opciones) no hace nada
        ts = app.texto(self.titulo, 36, tm["texto"], True)
        sup.blit(ts, (app.X(BASE_W / 2) - ts.get_width() // 2, app.Y(y0 + 44)))
        y = y0 + 120
        for l in lineas:
            tl = app.texto(l, 28, tm["texto2"]) if l else None
            if tl:
                sup.blit(tl, (app.X(BASE_W / 2) - tl.get_width() // 2, app.Y(y)))
            y += 40
        if lineas:
            y += 30
        if self.primera > 0:
            ta = app.texto("▲", 22, tm["texto2"])
            sup.blit(ta, (app.X(x0 + W - 50), app.Y(y - 26)))
        if self.primera + visibles < len(self.opciones):
            ta = app.texto("▼", 22, tm["texto2"])
            sup.blit(ta, (app.X(x0 + W - 50), app.Y(y + visibles * 80 - 4)))
        for i, (texto, _) in enumerate(self.opciones):
            if not self.primera <= i < self.primera + visibles:
                continue
            pygame.draw.line(sup, tm["linea"], (app.X(x0 + 30), app.Y(y)), (app.X(x0 + W - 30), app.Y(y)), max(1, app.P(1.5)))
            r = app.rect(x0 + 30, y + 6, W - 60, 68)
            app.tocable(r, lambda i=i: self.tocar(i))
            if i == self.sel:
                app.marco_sel(sup, r, app.P(12), app.P(4), t)
            tt = app.texto(texto, 30, tm["acento"] if i == self.sel else tm["texto"])
            sup.blit(tt, (r.centerx - tt.get_width() // 2, r.centery - tt.get_height() // 2))
            y += 80

    def ayudas(self):
        return [("B", "Atrás"), ("A", "Aceptar")]


# --------------------------------------------------------------------------- app
class App:
    def __init__(self):
        pygame.mixer.pre_init(44100, -16, 2, 512)
        pygame.init()
        pygame.display.set_caption("Arcadia")
        self.crear_ventana()
        self.datos = Datos()
        # volumen, brillo, Wi-Fi y Bluetooth como los dejó el usuario antes de reiniciar
        threading.Thread(target=estado_sistema.restaurar, daemon=True).start()
        self.cache_textos = {}
        self.cache_mosaicos = {}
        self.sonido = Sonidos(self)
        self.entrada = Entrada()
        self.mandos = self.entrada.cantidad_mandos
        self.juegos = escanear()
        self.firma = firma_roms()
        self.t_firma = 0
        self.ip = sistema_info.ip_local()
        self.t_ip = time.monotonic()
        self.conexiones = {}
        threading.Thread(target=self.vigilar_conexiones, daemon=True).start()
        self.dialogo = None
        self.tarea_actual = None
        self.avisos = []
        self.codigo_salida = None
        self.zonas = []    # zonas tocables del cuadro actual
        self.toque = None  # dedo (o clic) en curso
        self.pos_toque = (0, 0)
        self.menu_rapido = None
        self.volumen_osd = None
        self.vol_mtime = None
        self.t_vol_rev = 0.0
        self.pila = [Inicio(self)]

    # ---- ventana y escala ----
    def crear_ventana(self):
        if os.environ.get("ARCADIA_VENTANA"):
            self.pantalla = pygame.display.set_mode((1280, 720))
        else:
            self.pantalla = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        pygame.mouse.set_visible(False)
        w, h = self.pantalla.get_size()
        self.S = min(w / BASE_W, h / BASE_H)
        self.ox = (w - BASE_W * self.S) / 2
        self.oy = (h - BASE_H * self.S) / 2

    def revisar_pantalla(self, ahora):
        """Modo televisión: el vigilante (arcadia.pantallas) cambió de pantalla → rehacer la ventana al
        nuevo tamaño (1920x1200 en la consola, 1920x1080 o 1280x720 en la tele) y avisar, como la Switch."""
        if ahora - getattr(self, "t_pantalla", 0) < 1:
            return
        self.t_pantalla = ahora
        try:
            m = os.stat(pantallas.ESTADO).st_mtime
        except OSError:
            return
        if m == getattr(self, "mtime_pantalla", None):
            return
        self.mtime_pantalla = m
        e = pantallas.estado() or {}
        tv_antes = getattr(self, "tv_pantalla", None)
        self.tv_pantalla = bool(e.get("tv"))
        if os.environ.get("ARCADIA_VENTANA"):
            return
        if (e.get("w"), e.get("h")) != self.pantalla.get_size():
            pygame.display.quit()
            pygame.display.init()
            pygame.display.set_caption("Arcadia")
            self.crear_ventana()
            self.cache_textos.clear()
            self.cache_mosaicos.clear()
            self.toque = None
        if tv_antes is None or tv_antes == self.tv_pantalla:
            return  # al arrancar o sin cambio de pantalla: sin aviso
        if self.tv_pantalla:
            self.aviso("Modo televisión · %dp" % e.get("h", 1080))
        else:
            self.aviso("Pantalla de la consola")

    def X(self, v):
        return int(self.ox + v * self.S)

    def Y(self, v):
        return int(self.oy + v * self.S)

    def P(self, v):
        return max(1, int(round(v * self.S)))

    def rect(self, x, y, w, h):
        return pygame.Rect(self.X(x), self.Y(y), self.P(w), self.P(h))

    @property
    def tema(self):
        return TEMAS.get(self.datos.ajustes.get("tema"), TEMAS["oscuro"])

    # ---- caché de gráficos ----
    def texto(self, s, tam, color, negrita=False):
        k = (s, tam, color, negrita)
        t = self.cache_textos.get(k)
        if t is None:
            if len(self.cache_textos) > 600:
                self.cache_textos.clear()
            t = D.fuente_px(self.P(tam), negrita).render(s, True, color)
            self.cache_textos[k] = t
        return t

    def mosaico(self, juego, tam_base):
        tam = self.P(tam_base)
        if juego is None:
            tm = self.tema
            k = ("vertodo", tam, tm["panel"])
            s = self.cache_mosaicos.get(k)
            if s is None:
                s = D.mosaico_ver_todo(tam, tm["panel"], tm["texto2"], tm["texto"])
                self.cache_mosaicos[k] = s
            return s
        k = ("j", juego.clave, tam, juego.portada)
        s = self.cache_mosaicos.get(k)
        if s is None:
            if len(self.cache_mosaicos) > 400:
                self.cache_mosaicos.clear()
            s = None
            if juego.portada:
                try:
                    s = D.mosaico_imagen(tam, juego.portada)
                except (pygame.error, OSError, ValueError):
                    s = None
            if s is None:
                s = D.mosaico_generado(tam, juego.sistema.color, juego.titulo, juego.sistema.nombre)
            self.cache_mosaicos[k] = s
        return s

    # ---- piezas comunes ----
    def borde(self, sup, r, t):
        pad = self.P(10)
        self.marco_sel(sup, r.inflate(pad * 2, pad * 2), int(r.width * 0.05) + pad, self.P(5), t)

    def pulso(self, t):
        return 0.5 + 0.5 * math.sin(t * 4)

    def marco_sel(self, sup, r, radio, grosor, t):
        """Borde de selección redondeado, suavizado, que late entre los dos tonos del acento."""
        tm = self.tema
        s1 = D.marco(r.width, r.height, radio, grosor, tm["acento"])
        s2 = D.marco(r.width, r.height, radio, grosor, tm["acento2"])
        D.blit_pulso(sup, s1, s2, r.topleft, self.pulso(t))

    def anillo_sel(self, sup, centro, radio, grosor, t, color=None):
        """Anillo de selección suavizado alrededor de un círculo."""
        tm = self.tema
        d = 2 * radio
        pos = (centro[0] - radio, centro[1] - radio)
        if color:
            sup.blit(D.aro(d, grosor, color), pos)
            return
        D.blit_pulso(sup, D.aro(d, grosor, tm["acento"]), D.aro(d, grosor, tm["acento2"]), pos, self.pulso(t))

    def circulo(self, sup, centro, radio, color):
        s = D.disco(2 * radio, color)
        sup.blit(s, (centro[0] - radio, centro[1] - radio))

    def insignia_favorito(self, sup, r):
        d = max(8, int(r.width * 0.16))
        c = (r.right - d * 0.7, r.top + d * 0.7)
        self.circulo(sup, (int(c[0]), int(c[1])), d // 2, (255, 255, 255))
        D.glifo(sup, "favoritos", c[0], c[1], d * 0.72, (255, 185, 0))

    def reloj(self, sup):
        """Hora y, a su izquierda, batería (si el equipo tiene), red (Wi-Fi/cable) y Bluetooth."""
        tm = self.tema
        ts = self.texto(self.texto_hora(), 34, tm["texto"])
        x = self.X(BASE_W - 100) - ts.get_width()
        y = self.Y(66)
        sup.blit(ts, (x, y))
        x_hora_fin = x + ts.get_width()
        cy = y + ts.get_height() // 2
        c = self.conexiones
        bat = c.get("bateria")
        if bat:  # equipos con batería: porcentaje e icono entre los de red y la hora
            tb = self.texto("%d%%" % bat["nivel"], 26, tm["texto"])
            x -= self.P(22) + tb.get_width()
            sup.blit(tb, (x, cy - tb.get_height() // 2))
            ibat = D.icono_estado("bateria", self.P(28), tm["texto"], tm["fondo"],
                                  bat["nivel"] + (1000 if bat["cargando"] else 0))
            x -= self.P(8) + ibat.get_width()
            sup.blit(ibat, (x, cy - ibat.get_height() // 2))
        if c.get("red") == "cable":
            ic = D.icono_estado("cable", self.P(30), tm["texto"], tm["linea"])
        else:
            nivel = c.get("senal", 0) if c.get("red") == "wifi" else 0
            ic = D.icono_estado("wifi", self.P(28), tm["texto"], tm["linea"], nivel)
        x -= self.P(22) + ic.get_width()
        sup.blit(ic, (x, cy - ic.get_height() // 2))
        if c.get("bt"):
            col = tm["texto"] if c["bt"] == "conectado" else tm["texto2"]
            ib = D.icono_estado("bt", self.P(30), col, tm["linea"])
            x -= self.P(18) + ib.get_width()
            sup.blit(ib, (x, cy - ib.get_height() // 2))
        # tocar la hora o los iconos de estado abre el menú rápido
        self.tocable(pygame.Rect(x - self.P(20), cy - self.P(44), x_hora_fin - x + self.P(60), self.P(88)),
                     self.abrir_menu_rapido)

    def texto_hora(self):
        ahora = time.localtime()
        if self.datos.ajustes.get("hora") == "12":
            return "%d:%02d %s" % ((ahora.tm_hour % 12) or 12, ahora.tm_min, "AM" if ahora.tm_hour < 12 else "PM")
        return "%02d:%02d" % (ahora.tm_hour, ahora.tm_min)

    def abrir_menu_rapido(self):
        if self.menu_rapido:  # se abre sobre cualquier pantalla, diálogo o espera
            return
        self.sonido("aceptar")
        self.menu_rapido = MenuRapido(self)

    def vigilar_conexiones(self):
        """Hilo: actualiza el estado de Wi-Fi y Bluetooth cada pocos segundos."""
        while True:
            try:
                self.conexiones = sistema_info.estado_conexiones()
            except Exception:
                pass
            time.sleep(6)


    def cabecera(self, sup, titulo, sub=None):
        tm = self.tema
        ts = self.texto(titulo, 46, tm["texto"], True)
        sup.blit(ts, (self.X(110), self.Y(52)))
        if sub:
            t2 = self.texto(sub, 28, tm["texto2"])
            sup.blit(t2, (self.X(110) + ts.get_width() + self.P(24), self.Y(52) + ts.get_height() - t2.get_height() - self.P(6)))
        self.reloj(sup)

    def boton_en(self, sup, letra, x, y):
        tm = self.tema
        D.boton(sup, letra, self.X(x), self.Y(y), self.P(40), tm["texto2"], tm["fondo"])

    def barra_inferior(self, sup, ayudas):
        tm = self.tema
        y = 985
        pygame.draw.line(sup, tm["linea"], (self.X(60), self.Y(y)), (self.X(BASE_W - 60), self.Y(y)), max(2, self.P(4)))
        cy = self.Y(1032)
        col = tm["texto"] if self.mandos else tm["linea"]
        D.glifo(sup, "mando", self.X(112), cy, self.P(52), col, tm["fondo"])
        if self.mandos > 1:
            t = self.texto("×%d" % self.mandos, 26, tm["texto2"])
            sup.blit(t, (self.X(148), cy - t.get_height() // 2))
        x = self.X(BASE_W - 100)
        for letra, txt in reversed(ayudas):
            t = self.texto(txt, 28, tm["texto"])
            x_fin = x
            x -= t.get_width()
            sup.blit(t, (x, cy - t.get_height() // 2))
            x -= self.P(12)
            d = self.P(40)
            ancho = max(d, D.fuente_px(d * 0.62, True).size(letra)[0] + d * 0.5) if len(letra) > 1 or letra in "LR" else d
            D.boton(sup, letra, x - ancho / 2, cy, d, tm["texto"], tm["fondo"])
            x -= int(ancho)
            a = BOTONES_TACTILES.get(letra)
            if a is not None:  # tocar la ayuda = apretar ese botón
                zona = pygame.Rect(x - self.P(14), self.Y(990), x_fin - x + self.P(28), self.Y(BASE_H) - self.Y(990))
                self.tocable(zona, lambda a=a: self.accion_tactil(a))
            x -= self.P(40)

    def aviso(self, texto, duracion=2.4):
        self.avisos = [(texto, time.monotonic(), duracion)]

    def revisar_pin_pedido(self):
        """Alguien abrió el panel web sin PIN: mostrarlo en pantalla un rato (como emparejar un mando)."""
        try:
            m = os.stat(panel_pin.PEDIDO).st_mtime_ns
        except OSError:
            m = 0
        antes = getattr(self, "pin_pedido_mtime", None)
        self.pin_pedido_mtime = m
        if antes is not None and m and m != antes:
            self.sonido("aceptar")
            self.aviso("Panel web: alguien quiere entrar  ·  PIN  %s" % panel_pin.pin(), 30)

    # ---- volumen (botones físicos; los atiende el servicio arcadia-botones) ----
    ARCHIVO_VOLUMEN = "/run/arcadia/volumen"

    def revisar_volumen(self, ahora):
        if ahora - self.t_vol_rev < 0.1:
            return
        self.t_vol_rev = ahora
        try:
            m = os.stat(self.ARCHIVO_VOLUMEN).st_mtime_ns
        except OSError:
            return
        if m == self.vol_mtime:
            return
        primera = self.vol_mtime is None
        self.vol_mtime = m
        if primera:
            return  # el valor que ya estaba al abrir la interfaz no se anuncia
        try:
            with open(self.ARCHIVO_VOLUMEN) as f:
                nivel, mudo = (int(x) for x in f.read().split()[:2])
        except (OSError, ValueError):
            return
        self.volumen_osd = (nivel, bool(mudo), ahora)
        estado_sistema.recordar(volumen=nivel, mudo=bool(mudo))  # teclas de volumen

    def dibujar_volumen(self, sup):
        if not self.volumen_osd:
            return
        nivel, mudo, t0 = self.volumen_osd
        edad = time.monotonic() - t0
        if edad > 1.8:
            self.volumen_osd = None
            return
        tm = self.tema
        k = min(1.0, edad / 0.12, (1.8 - edad) / 0.3)
        W, H = 520, 92
        caja = pygame.Surface((self.P(W), self.P(H)), pygame.SRCALPHA)
        caja.blit(D.marco(self.P(W), self.P(H), self.P(H / 2), 1, tm["panel"], relleno=True), (0, 0))
        caja.blit(D.marco(self.P(W), self.P(H), self.P(H / 2), max(1, self.P(2)), tm["linea"]), (0, 0))
        D.glifo(caja, "altavoz_mudo" if mudo or nivel == 0 else "altavoz", self.P(56), self.P(H / 2),
                self.P(48), tm["texto"])
        ts = self.texto("Silencio" if mudo else "%d%%" % nivel, 28, tm["texto"], True)
        x0, cyb = self.P(104), self.P(H / 2)
        x1 = min(self.P(W - 110), self.P(W - 28) - ts.get_width() - self.P(22))
        alto = self.P(10)
        caja.blit(D.marco(x1 - x0, alto, alto // 2, 1, tm["linea"], relleno=True), (x0, cyb - alto // 2))
        lleno = int((x1 - x0) * min(100, nivel) / 100)
        if lleno > alto and not mudo:
            caja.blit(D.marco(lleno, alto, alto // 2, 1, tm["acento"], relleno=True), (x0, cyb - alto // 2))
        caja.blit(ts, (self.P(W - 28) - ts.get_width(), cyb - ts.get_height() // 2))
        caja.set_alpha(int(255 * k))
        sup.blit(caja, (self.X(BASE_W / 2) - caja.get_width() // 2, self.Y(34) - int((1 - k) * self.P(16))))

    def dibujar_avisos(self, sup):
        if not self.avisos:
            return
        texto, t0, dur = self.avisos[0]
        edad = time.monotonic() - t0
        if edad > dur:
            self.avisos = []
            return
        tm = self.tema
        k = min(1.0, edad / 0.15, (dur - edad) / 0.3)
        ts = self.texto(texto, 28, tm["texto"])
        w, h = ts.get_width() + self.P(64), ts.get_height() + self.P(28)
        caja = pygame.Surface((w, h), pygame.SRCALPHA)
        caja.blit(D.marco(w, h, h // 2, 1, tm["panel"], relleno=True), (0, 0))
        caja.blit(D.marco(w, h, h // 2, max(1, self.P(2)), tm["linea"]), (0, 0))
        caja.blit(ts, (self.P(32), (h - ts.get_height()) // 2))
        caja.set_alpha(int(255 * k))
        sup.blit(caja, (self.X(BASE_W / 2) - w // 2, self.Y(40) - int((1 - k) * self.P(20))))

    def url_panel(self):
        return "http://%s:%d" % (self.ip or "<ip-del-equipo>", PUERTO_WEB)

    # ---- navegación ----
    def ir(self, p):
        self.pila.append(p)

    def volver(self):
        if len(self.pila) > 1:
            self.pila.pop()
            self.pila[-1].refrescar()

    def inicio(self):
        self.dialogo = None
        if len(self.pila) > 1:
            self.pila = self.pila[:1]
        self.pila[0].zona = "juegos"
        self.pila[0].refrescar()

    def recargar(self):
        self.juegos = escanear()
        self.firma = firma_roms()
        self.cache_mosaicos.clear()
        for p in self.pila:
            p.refrescar()

    # ---- acciones ----
    def alternar_favorito(self, juego):
        if self.datos.alternar_favorito(juego):
            self.sonido("favorito")
            self.aviso("★ Agregado a favoritos")
        else:
            self.sonido("volver")
            self.aviso("Quitado de favoritos")

    def opciones_juego(self, juego):
        self.sonido("aceptar")
        guardadas = lanzador.partidas(juego)
        ops = [("Iniciar", lambda: self.lanzar(juego))]
        if guardadas:
            ops.append(("Continuar partida guardada (%d)  ›" % len(guardadas),
                        lambda: self.elegir_partida(juego, guardadas)))
        ops.append(("Quitar de favoritos" if self.datos.es_favorito(juego) else "Agregar a favoritos",
                    lambda: self.alternar_favorito(juego)))
        if juego.sistema.id == "steam":
            msg = "Steam  ·  al cerrar el juego vuelves a Arcadia"
            if lanzador.modo_juego_disponible():
                interfaz = self.steam_con_interfaz(juego)

                def cambiar_modo_steam():
                    self.datos.ajustes.setdefault("steam_interfaz", {})[juego.clave] = not interfaz
                    self.datos.guardar()
                    self.aviso("Se abrirá " + ("con la interfaz de Steam" if not interfaz else "directo"))
                    self.opciones_juego(juego)
                ops.append(("Abrir con: " + ("Interfaz de Steam" if interfaz else "Directo (rápido)"),
                            cambiar_modo_steam))
                msg += ("\nInterfaz de Steam: más lento, para juegos en los que el mando no responde"
                        " en modo directo (p. ej. Skyrim).")
        else:
            if juego.sistema.programa != "rpcs3":  # RPCS3: lo ajusta el propio juego (16:9 o 4:3)
                ops.append(("Pantalla: " + video.NOMBRES_FORMATO[self.formato_de(juego)] + "  ›",
                            lambda: self.elegir_formato_juego(juego)))
            if juego.sistema.id == "3ds":
                ops.append(("Pantallas: " + video.NOMBRES_PANTALLAS_3DS[self.pantallas_de(juego)] + "  ›",
                            lambda: self.elegir_pantallas_3ds(juego)))
            msg = juego.sistema.nombre + ("  ·  " + juego.tags if juego.tags else "") + "\n" + juego.archivo
        if hookshot.es_juego(juego) and (hookshot.listo() or hookshot.armando()):
            motores = {"hookshot": "Hookshot (nativo)", "fritchii": "Fritchii (emulador)"}
            actual = self.datos.ajustes.get("motor_juego", {}).get(juego.clave, "hookshot")

            def cambiar_motor():
                nuevo = "fritchii" if actual == "hookshot" else "hookshot"
                por_juego = self.datos.ajustes.setdefault("motor_juego", {})
                if nuevo == "hookshot":
                    por_juego.pop(juego.clave, None)
                else:
                    por_juego[juego.clave] = nuevo
                self.datos.guardar()
                self.aviso("Se abrirá con " + motores[nuevo])
                self.opciones_juego(juego)
            ops.append(("Abrir con: " + motores.get(actual, actual), cambiar_motor))
            if actual == "hookshot":
                ops.append(("Resolución: " + hookshot.nombre_resolucion(hookshot.resolucion()) + "  ›",
                            lambda: self.elegir_resolucion_hookshot(juego)))
        if trucos.disponible(juego.sistema):
            n = len(self.datos.ajustes.get("trucos", {}).get(juego.clave, []))
            ops.append(("Trucos" + (" (%d activado%s)" % (n, "" if n == 1 else "s") if n else "") + "  ›",
                        lambda: self.ir(Trucos(self, juego))))
        if sistema_info.bateria() is not None:
            ops.append(("Energía: " + energia.NOMBRES[self.energia_de(juego)] + "  ›",
                        lambda: self.elegir_energia(juego)))
        if isinstance(self.pila[-1], Biblioteca):  # «Información» solo desde la biblioteca
            ops.append(("Información  ›", lambda: self.info_juego(juego)))
        if juego.sistema.id != "steam":
            ops.append(("Borrar juego…", lambda: self.borrar_juego(juego)))
        self.dialogo = Dialogo(self, juego.titulo, ops, msg)

    def borrar_juego(self, juego):
        """Borra la ROM (con sus pistas .bin, discos de un .m3u, etc.) y su carátula. Las partidas
        guardadas no se tocan: si se vuelve a subir el juego, siguen ahí."""
        from .web import archivos_asociados

        def si():
            ruta = juego.ruta
            carpeta = os.path.realpath(juego.sistema.carpeta)
            if not os.path.realpath(ruta).startswith(carpeta + os.sep):
                self.aviso("No se pudo borrar")
                return
            try:
                if os.path.isdir(ruta) and not os.path.islink(ruta):
                    shutil.rmtree(ruta)
                else:
                    asociados = archivos_asociados(ruta)
                    os.remove(ruta)
                    for a in asociados:
                        try:
                            os.remove(a)
                        except OSError:
                            pass
            except OSError as e:
                self.sonido("error")
                self.aviso("No se pudo borrar: %s" % (e.strerror or e))
                return
            if juego.portada and os.path.isfile(juego.portada) \
                    and os.path.realpath(juego.portada).startswith(os.path.realpath(juego.sistema.carpeta_media) + os.sep):
                try:
                    os.remove(juego.portada)
                except OSError:
                    pass
            if self.datos.es_favorito(juego):
                self.datos.alternar_favorito(juego)
            if self.datos.historial.get(juego.clave):
                self.datos.quitar_de_recientes(juego)
            self.recargar()
            self.aviso("Juego borrado")
        self.dialogo = Dialogo(self, "¿Borrar «%s»?" % juego.titulo, [("Borrar", si), ("Cancelar", None)],
                               "Se borra el archivo del juego y su carátula. Las partidas guardadas no se tocan.")

    def steam_con_interfaz(self, juego):
        """Juego de Steam marcado para abrirse con la interfaz de Steam (gamescope) en vez de directo.
        Por defecto directo, salvo los juegos que se sabe que necesitan Steam Input para el mando."""
        elegido = self.datos.ajustes.get("steam_interfaz", {}).get(juego.clave)
        if elegido is None:
            return getattr(juego, "appid", None) in STEAM_CON_INTERFAZ
        return bool(elegido)

    def energia_de(self, juego):
        """Modo de energía del juego: el elegido para él o, si no, el general de Ajustes (Switch y
        Switch 2, muy exigentes: Máximo rendimiento salvo que el juego tenga uno elegido)."""
        aj = self.datos.ajustes
        m = (aj.get("energia_juego", {}).get(juego.clave) if juego else None) or self.energia_base(juego)
        return m if m in energia.NOMBRES else energia.DEF

    def energia_base(self, juego):
        """Modo de energía de un juego que no tiene uno elegido: el general de Ajustes; Switch y
        Switch 2 (exigentes) al menos en Equilibrado."""
        general = self.datos.ajustes.get("energia", energia.DEF)
        if juego and juego.sistema.programa in ("ryujinx", "fritchii", "rpcs3") and general == "ahorro":
            return "equilibrado"
        return general

    def elegir_energia(self, juego):
        """Modo de energía general (juego=None) o solo para un juego."""
        aj = self.datos.ajustes
        actual = self.energia_de(juego)

        def poner(m):
            if juego is None:
                aj["energia"] = m
            else:
                por_juego = aj.setdefault("energia_juego", {})
                if m == self.energia_base(juego):
                    por_juego.pop(juego.clave, None)
                else:
                    por_juego[juego.clave] = m
            self.datos.guardar()
            if juego is None:
                self.orden_botones("energia:")  # el servicio vuelve a leer los ajustes y lo aplica ya
            for p in self.pila:
                p.refrescar()
            self.aviso("Energía: " + energia.NOMBRES[m])
            if juego is not None:
                self.opciones_juego(juego)
        ops = [(("• " if m == actual else "") + nombre, lambda m=m: poner(m)) for m, nombre in energia.MODOS]
        sel = [m for m, _ in energia.MODOS].index(actual)
        self.dialogo = Dialogo(self, "Modo de energía" + (" para este juego" if juego else ""), ops,
                               "Ahorro: la batería dura más; ideal para consolas antiguas. Máximo: más fluidez "
                               "en PS2, Switch y Steam, pero gasta más batería y calienta más."
                               + (" Se recuerda para este juego." if juego else ""), sel=sel)

    def elegir_resolucion_hookshot(self, juego):
        """Resolución a la que dibuja Hookshot (su output_res=)."""
        actual = hookshot.resolucion()

        def poner(r):
            try:
                hookshot.poner_resolucion(r)
                self.aviso("Resolución: " + hookshot.nombre_resolucion(r))
            except OSError as e:
                self.aviso("No se pudo cambiar la resolución: " + str(e))
            self.opciones_juego(juego)
        valores = [r for r, _ in hookshot.RESOLUCIONES]
        ops = [(("• " if r == actual else "") + nombre, lambda r=r: poner(r)) for r, nombre in hookshot.RESOLUCIONES]
        sel = valores.index(actual) if actual in valores else len(valores) - 1
        self.dialogo = Dialogo(self, "Resolución de Hookshot", ops,
                               "Menos resolución: más fluidez. La imagen se ajusta a toda la pantalla "
                               "de la consola. Se aplica la próxima vez que abras el juego.", sel=sel)

    def formato_de(self, juego):
        """Formato de pantalla del juego: el elegido para él o, si no, el general de Ajustes."""
        aj = self.datos.ajustes
        f = aj.get("formato_juego", {}).get(juego.clave) or aj.get("formato", "normal")
        return f if f in video.NOMBRES_FORMATO else "normal"

    def elegir_partida(self, juego, guardadas):
        ahora = time.localtime()
        ops = []
        for i, (ruta, fecha) in enumerate(guardadas):
            t = time.localtime(fecha)
            if t[:3] == ahora[:3]:
                cuando = "hoy a las " + time.strftime("%H:%M", t)
            else:
                cuando = "el " + time.strftime("%d/%m/%Y a las %H:%M", t)
            ops.append(("%s · guardada %s" % ("Más reciente" if i == 0 else "Partida %d" % (i + 1), cuando),
                        lambda ruta=ruta: self.lanzar(juego, ruta)))
        self.dialogo = Dialogo(self, "Continuar " + juego.titulo, ops,
                               "Mantén Select 2 segundos durante el juego para guardar. Se conservan "
                               "las 3 últimas: al guardar otra se borra la más antigua.")

    def pantallas_de(self, juego):
        """Pantallas de 3DS del juego: las elegidas para él o, si no, las generales de Ajustes."""
        aj = self.datos.ajustes
        p = aj.get("pantallas_3ds_juego", {}).get(juego.clave) or aj.get("pantallas_3ds", "dos")
        return p if p in video.NOMBRES_PANTALLAS_3DS else "dos"

    def dialogo_pantallas_3ds(self, actual, poner, titulo):
        ops = [(("• " if pid == actual else "") + nombre, lambda pid=pid: poner(pid))
               for pid, nombre, _ in video.PANTALLAS_3DS]
        sel = [p[0] for p in video.PANTALLAS_3DS].index(actual)
        self.dialogo = Dialogo(self, titulo, ops,
                               "Se aplica al iniciar el juego. Durante el juego, el botón de la palanca "
                               "izquierda (L3) intercambia las pantallas; con «Solo la principal» "
                               "alterna entre la principal y la táctil.", sel=sel)

    def elegir_pantallas_3ds(self, juego):
        aj = self.datos.ajustes

        def poner(pid):
            por_juego = aj.setdefault("pantallas_3ds_juego", {})
            if pid == aj.get("pantallas_3ds", "dos"):
                por_juego.pop(juego.clave, None)  # igual al general: no hace falta guardarlo
            else:
                por_juego[juego.clave] = pid
            self.datos.guardar()
            self.aviso("Pantallas: " + video.NOMBRES_PANTALLAS_3DS[pid])
        self.dialogo_pantallas_3ds(self.pantallas_de(juego), poner, "Pantallas de " + juego.titulo)

    def elegir_formato_juego(self, juego):
        aj = self.datos.ajustes
        actual = self.formato_de(juego)

        def poner(fid):
            por_juego = aj.setdefault("formato_juego", {})
            if fid == aj.get("formato", "normal"):
                por_juego.pop(juego.clave, None)  # igual al general: no hace falta guardarlo
            else:
                por_juego[juego.clave] = fid
            self.datos.guardar()
            self.aviso("Pantalla: " + video.NOMBRES_FORMATO[fid])
            self.opciones_juego(juego)
        ops = [(("• " if fid == actual else "") + nombre, lambda fid=fid: poner(fid))
               for fid, nombre, _ in video.FORMATOS]
        sel = [f[0] for f in video.FORMATOS].index(actual)
        self.dialogo = Dialogo(self, "Pantalla para este juego", ops,
                               "Normal: proporción original con franjas negras. Estirada: 16:9, como un "
                               "televisor panorámico. Pantalla completa: ocupa toda la pantalla, sin "
                               "franjas. Se recuerda para este juego.", sel=sel)

    def tarea(self, texto, fn, listo=None, fallo=None):
        self.tarea_actual = Tarea(texto, fn, listo, fallo)

    def revisar_tarea(self):
        t = self.tarea_actual
        if not t or not t.fin:
            return
        self.tarea_actual = None
        if t.err is not None:
            if t.fallo:
                t.fallo(t.err)
            else:
                self.sonido("error")
                self.dialogo = Dialogo(self, "Algo salió mal", [("Aceptar", None)], str(t.err))
        elif t.listo:
            t.listo(t.res)

    def dibujar_tarea(self, sup, t):
        tm = self.tema
        velo = pygame.Surface(sup.get_size(), pygame.SRCALPHA)
        velo.fill((0, 0, 0, 150))
        sup.blit(velo, (0, 0))
        lineas = []
        f = D.fuente_px(self.P(28))
        for parrafo in self.tarea_actual.texto.split("\n"):
            lineas += D.envolver(parrafo, f, self.P(700), 3)
        W, H = 820, 220 + len(lineas) * 42
        x0, y0 = (BASE_W - W) / 2, (BASE_H - H) / 2
        panel = self.rect(x0, y0, W, H)
        sup.blit(D.marco(panel.width, panel.height, self.P(26), 1, tm["panel"], relleno=True), panel.topleft)
        c = (self.X(BASE_W / 2), self.Y(y0 + 80))
        r = self.P(30)
        a0 = t * 5
        for k in range(8):  # rueda de carga
            ang = a0 - k * 0.45
            col = D.mezclar(tm["acento"], tm["panel"], k / 8)
            self.circulo(sup, (int(c[0] + r * math.cos(ang)), int(c[1] + r * math.sin(ang))), self.P(7), col)
        y = y0 + 140
        for i, l in enumerate(lineas):
            ts = self.texto(l, 28, tm["texto"] if i == 0 else tm["texto2"])
            sup.blit(ts, (self.X(BASE_W / 2) - ts.get_width() // 2, self.Y(y)))
            y += 42

    def ajustes(self):
        self.ir(Ajustes(self))

    # ---- información del juego ----
    def info_juego(self, juego):
        h = self.datos.historial.get(juego.clave, {})
        partes = ["Consola: %s (%s, %s)" % (juego.sistema.nombre, juego.sistema.fabricante, juego.sistema.anio)]
        if juego.sistema.id == "steam":
            partes.append("Steam · identificador %s" % juego.appid)
        else:
            try:
                partes.append("Archivo: %s  ·  %s" % (juego.archivo, tamano_legible(os.path.getsize(juego.ruta))))
            except OSError:
                partes.append("Archivo: " + juego.archivo)
            if juego.tags:
                partes.append("Etiquetas: " + juego.tags)
            partes.append("Emulador: " + ({"ryujinx": "Ryubing", "fritchii": "Fritchii",
                                           "rpcs3": "RPCS3"}.get(juego.sistema.programa)
                                          or "RetroArch · núcleo %s" % juego.sistema.nucleo))
        if juego.agregado:
            partes.append("Agregado: " + time.strftime("%d/%m/%Y", time.localtime(juego.agregado)))
        if h.get("veces"):
            partes.append("Jugado %d ve%s  ·  %s en total" % (h["veces"], "z" if h["veces"] == 1 else "ces",
                                                              formato_tiempo(h.get("tiempo", 0))))
            if h.get("ultima"):
                partes.append("Última vez: " + time.strftime("%d/%m/%Y %H:%M", time.localtime(h["ultima"])))
        else:
            partes.append("Aún no se ha jugado con este perfil")
        guardadas = lanzador.partidas(juego)
        if guardadas:
            partes.append("Partidas guardadas: %d" % len(guardadas))
        partes.append("Carátula: " + ("sí" if juego.portada else "no (súbela desde el panel web)"))
        self.dialogo = Dialogo(self, juego.titulo, [("Volver", lambda: self.opciones_juego(juego))],
                               "\n".join(partes))

    def buscar_caratulas(self):
        from . import caratulas

        def fn():
            def progreso(i, n, titulo):
                if self.tarea_actual:
                    self.tarea_actual.texto = "Buscando carátulas… %d de %d\n%s" % (i, n, titulo)
            return caratulas.buscar_todas(progreso, forzar=True)

        def listo(res):
            bajadas, revisados, sin = res
            self.recargar()
            if not revisados:
                self.aviso("Todos los juegos ya tienen carátula")
            else:
                self.dialogo = Dialogo(self, "Carátulas", [("Aceptar", None)],
                                       "Se descargaron %d carátulas.\n%s" % (
                                           bajadas, ("%d juegos no se encontraron: puedes subir su imagen "
                                                     "desde el panel web." % sin) if sin else ""))
        self.tarea("Buscando carátulas…", fn, listo)

    def info_panel(self):
        libre, total = sistema_info.espacio_libre()
        faltan = sistema_info.nucleos_faltantes()
        n = sum(len(v) for v in self.juegos.values())
        msg = ("Desde tu PC o celular (en la misma red) abre:\n%s\n"
               "PIN para entrar:  %s\n\n"
               "Ahí puedes subir juegos, BIOS y carátulas.\n\n"
               "%d juegos  ·  Libre: %s de %s\nArcadia %s"
               % (self.url_panel(), "  ".join(panel_pin.pin()), n, sistema_info.formato_bytes(libre),
                  sistema_info.formato_bytes(total), VERSION))
        if faltan:
            msg += "\nNúcleos faltantes: " + ", ".join(faltan)

        def cambiar():
            nuevo = panel_pin.cambiar_pin()
            self.sonido("favorito")
            self.aviso("PIN nuevo: %s  ·  hay que volver a escribirlo en cada navegador" % nuevo, 6)
            self.info_panel()
        self.dialogo = Dialogo(self, "Panel web", [("Aceptar", None), ("Cambiar el PIN", cambiar)], msg)

    def energia(self):
        def cmd(*args, texto):
            self.pantalla_mensaje(texto)
            try:
                ok = subprocess.run(["sudo", "-n"] + list(args), timeout=20).returncode == 0
            except (OSError, subprocess.SubprocessError):
                ok = False
            if ok:  # el sistema se está apagando: no dibujar más
                time.sleep(30)
            self.aviso("No se pudo: falta permiso de sudo")

        def terminal():
            self.codigo_salida = SALIR_TERMINAL

        self.dialogo = Dialogo(self, "Opciones de energía", [
            ("Suspender", self.suspender),
            ("Apagar", lambda: cmd("/usr/bin/systemctl", "poweroff", texto="Apagando…")),
            ("Reiniciar", lambda: cmd("/usr/bin/systemctl", "reboot", texto="Reiniciando…")),
            ("Salir al terminal", terminal),
        ], "Suspender: consume muy poco y se despierta con el botón de encendido del equipo.")

    def reiniciar(self):
        self.pantalla_mensaje("Reiniciando…")
        try:
            ok = subprocess.run(["sudo", "-n", "/usr/bin/systemctl", "reboot"], timeout=20).returncode == 0
        except (OSError, subprocess.SubprocessError):
            ok = False
        if ok:  # el sistema se está apagando: no dibujar más
            time.sleep(30)
        self.aviso("No se pudo reiniciar: falta permiso de sudo")

    def suspender(self):
        """Suspende el equipo; se despierta con el botón de encendido."""
        self.pantalla_mensaje("Suspendiendo…")
        try:
            ok = subprocess.run(["sudo", "-n", "/usr/bin/systemctl", "suspend"], timeout=20).returncode == 0
        except (OSError, subprocess.SubprocessError):
            ok = False
        if not ok:
            self.aviso("No se pudo suspender")
        pygame.event.clear()
        self.entrada.abrir_dispositivos()  # el mando pudo reconectarse mientras tanto

    @staticmethod
    def orden_botones(texto):
        try:
            fd = os.open("/run/arcadia/orden", os.O_WRONLY | os.O_NONBLOCK)
            try:
                os.write(fd, (texto + "\n").encode())
            finally:
                os.close(fd)
            return True
        except OSError:
            return False

    def controles(self):
        self.dialogo = Dialogo(self, "Controles del mando", [("Aceptar", None)],
                               "En el menú\n"
                               "A: aceptar  ·  B: volver  ·  X: favorito  ·  Y: ordenar\n"
                               "LB / RB: cambiar de consola  ·  Start (≡): opciones del juego\n"
                               "Biblioteca: − (Select) buscar  ·  ZL / ZR: letra anterior / siguiente\n"
                               "Home: volver al inicio\n\n"
                               "En cualquier momento\n"
                               "Reposo: desde el menú rápido  ·  cualquier botón: despertar\n"
                               "Mantener + (Start) 1,5 s: menú rápido (volumen, brillo, Wi-Fi…)\n"
                               "Select + RB: captura de pantalla (se ven en el panel web)\n\n"
                               "Dentro de un juego\n"
                               "Select + Start: salir y volver a Arcadia\n"
                               "Mantener Select 2 s: guardar la partida (se conservan las 3 últimas;\n"
                               "para continuar una: + sobre el juego → Continuar partida)\n"
                               "Home: menú de RetroArch (opciones)")

    def pantalla_mensaje(self, texto):
        tm = self.tema
        self.pantalla.fill(tm["fondo"])
        ts = self.texto(texto, 40, tm["texto"])
        self.pantalla.blit(ts, (self.X(BASE_W / 2) - ts.get_width() // 2, self.Y(BASE_H / 2) - ts.get_height() // 2))
        pygame.display.flip()

    def suspender_interfaz(self):
        """Libera pantalla, sonido y mandos para otro programa. Devuelve los GUID SDL de los mandos."""
        guids = []
        try:
            guids = [pygame.joystick.Joystick(i).get_guid() for i in range(pygame.joystick.get_count())]
        except pygame.error:
            pass
        # el mando que se usó por última vez va primero: será el jugador 1
        u = self.entrada.ultimo_guid
        if u in guids:
            guids.remove(u)
            guids.insert(0, u)
        lanzador.MAPEOS = self.entrada.mapeos()  # para escribir los mandos de Fritchii
        self.entrada.cerrar()
        pygame.mixer.quit()
        pygame.display.quit()
        return guids

    def reanudar_interfaz(self):
        pygame.display.init()
        self.crear_ventana()
        self.cache_textos.clear()
        self.cache_mosaicos.clear()
        self.sonido = Sonidos(self)
        self.entrada.reiniciar()
        self.mandos = self.entrada.cantidad_mandos
        pygame.event.clear()
        self.toque = None

    def abrir_steam(self):
        if not lanzador.steam_instalado():
            self.sonido("error")
            self.dialogo = Dialogo(self, "Steam no está instalado", [("Aceptar", None)],
                                   "Instálalo por SSH con:  sudo arcadia-steam-instalar")
            return
        self.sonido("iniciar")
        if lanzador.modo_juego_disponible():
            # Steam en modo juego (gamescope, como SteamOS): la interfaz se cierra y le deja la pantalla;
            # al salir de Steam, Arcadia vuelve a abrirse sola
            self.pantalla_mensaje("Abriendo Steam en modo juego…")
            modo_juego.pedir()
            self.datos.guardar()
            self.codigo_salida = MODO_JUEGO_STEAM
            return
        self.pantalla_mensaje("Abriendo Steam…")
        self.suspender_interfaz()
        error = None
        try:
            lanzador.abrir_steam()
        except lanzador.ErrorLanzar as e:
            error = str(e)
        self.reanudar_interfaz()
        self.recargar()
        if error:
            self.sonido("error")
            self.dialogo = Dialogo(self, "No se pudo abrir Steam", [("Aceptar", None)], error)

    def abrir_fritchii(self):
        """Fritchii sin juego: para configurar los mandos y los gráficos."""
        self.sonido("iniciar")
        self.pantalla_mensaje("Abriendo Fritchii…  (Select + Start: volver a Arcadia)")
        guids = self.suspender_interfaz()
        error = None
        try:
            lanzador.abrir_fritchii(guids)
        except lanzador.ErrorLanzar as e:
            error = str(e)
        self.reanudar_interfaz()
        if error:
            self.sonido("error")
            self.dialogo = Dialogo(self, "No se pudo abrir Fritchii", [("Aceptar", None)], error)

    def menu_fritchii(self):
        """Ajustes → Fritchii: instalar, buscar actualización o abrirlo para configurarlo."""
        v = fritchii.version_instalada() if fritchii.instalado() else None
        ops = [("Buscar actualización" if v else "Instalar Fritchii", self.buscar_fritchii)]
        if v:
            ops.append(("Abrir Fritchii (configurar mandos y gráficos)", self.abrir_fritchii))
        ops.append(("Cancelar", None))
        msg = ("Emulador de Switch 2 (y de Switch). Instalado: %s." % v if v else
               "Emulador de Switch 2 (y de Switch). Todavía no está instalado.")
        self.dialogo = Dialogo(self, "Fritchii", ops,
                               msg + " Cambia muy seguido: aquí se descarga la última versión publicada. "
                               "Usa las claves de Switch del panel web; los juegos van en roms/switch2.")

    def buscar_fritchii(self):
        def listo(info):
            actual = fritchii.version_instalada() if fritchii.instalado() else None
            if not fritchii.hay_actualizacion(info):
                self.aviso("Fritchii está al día (%s)" % actual)
                return
            tam = " · %d MB" % (info["tam"] >> 20) if info.get("tam") else ""
            self.dialogo = Dialogo(
                self, "Fritchii %s disponible" % info["version"],
                [("Instalar " + info["version"], self.instalar_fritchii), ("Más tarde", None)],
                ("Instalada: %s" % actual if actual else "Todavía no está instalado")
                + "  ·  publicada el %s%s" % (info["fecha"], tam))
        self.tarea("Buscando la última versión de Fritchii…", fritchii.ultima, listo)

    def instalar_fritchii(self):
        def progreso(texto):
            if self.tarea_actual:
                self.tarea_actual.texto = texto

        def listo(v):
            self.sonido("favorito")
            self.recargar()
            self.dialogo = Dialogo(self, "Fritchii %s instalado" % v, [("Aceptar", None)],
                                   "La versión anterior queda guardada por si esta falla. Si es la primera "
                                   "vez, ábrelo desde Ajustes → Fritchii para asignar los botones del mando.")
        self.tarea("Preparando la instalación de Fritchii…", lambda: fritchii.instalar(progreso), listo)

    # ---- RPCS3 (PS3) ----
    def menu_rpcs3(self):
        """Ajustes → RPCS3: instalar o buscar actualización, e instalar el firmware de PS3."""
        v = rpcs3.version_instalada() if rpcs3.instalado() else None
        ops = [("Buscar actualización" if v else "Instalar RPCS3", self.buscar_rpcs3)]
        if v and os.path.isfile(rpcs3.PUP):
            ops.append(("Reinstalar el firmware de PS3" if rpcs3.firmware_instalado()
                        else "Instalar el firmware de PS3", self.instalar_firmware_rpcs3))
        ops.append(("Cancelar", None))
        if rpcs3.firmware_instalado():
            fw = "Firmware de PS3 instalado."
        elif os.path.isfile(rpcs3.PUP):
            fw = "El firmware de PS3 se instala solo al abrir el primer juego."
        else:
            fw = "Falta el firmware (PS3UPDAT.PUP de la web de PlayStation): súbelo en la sección BIOS del panel web."
        msg = ("Emulador de PS3. Instalado: %s. " % v if v else "Emulador de PS3. Todavía no está instalado. ")
        self.dialogo = Dialogo(self, "RPCS3", ops,
                               msg + fw + " Los juegos van en roms/ps3, en .iso o en carpeta (con PS3_GAME). "
                               "Es muy exigente: muchos juegos no irán a velocidad completa.")

    def buscar_rpcs3(self):
        def listo(info):
            actual = rpcs3.version_instalada() if rpcs3.instalado() else None
            if not rpcs3.hay_actualizacion(info):
                self.aviso("RPCS3 está al día (%s)" % actual)
                return
            tam = " · %d MB" % (info["tam"] >> 20) if info.get("tam") else ""
            self.dialogo = Dialogo(
                self, "RPCS3 %s disponible" % info["version"],
                [("Instalar " + info["version"], self.instalar_rpcs3), ("Más tarde", None)],
                ("Instalada: %s" % actual if actual else "Todavía no está instalado")
                + "  ·  publicada el %s%s" % (info["fecha"], tam))
        self.tarea("Buscando la última versión de RPCS3…", rpcs3.ultima, listo)

    def _progreso_tarea(self, texto):
        if self.tarea_actual:
            self.tarea_actual.texto = texto

    def instalar_rpcs3(self):
        def listo(v):
            self.sonido("favorito")
            self.recargar()
            fw = ("" if rpcs3.firmware_instalado() else
                  " Falta el firmware de PS3 (PS3UPDAT.PUP): súbelo en la sección BIOS del panel web.")
            self.dialogo = Dialogo(self, "RPCS3 %s instalado" % v, [("Aceptar", None)],
                                   "La versión anterior queda guardada por si esta falla." + fw)
        self.tarea("Preparando la instalación de RPCS3…", lambda: rpcs3.instalar(self._progreso_tarea), listo)

    def instalar_firmware_rpcs3(self):
        def listo(_ok):
            self.sonido("favorito")
            self.aviso("Firmware de PS3 instalado")
        self.tarea("Instalando el firmware de PS3…", lambda: rpcs3.instalar_firmware(self._progreso_tarea), listo)

    # ---- Hookshot (Ocarina of Time de Switch 2) ----
    def menu_hookshot(self):
        """Ajustes → Hookshot: buscar la última versión estable, ver cómo va el armado del juego."""
        v = hookshot.version_instalada() if hookshot.instalado() else None
        est = hookshot.estado_armado()
        if est and est["en_curso"]:
            mins = max(0, int(time.time() - est["inicio"]) // 60)
            self.dialogo = Dialogo(
                self, "Armando Ocarina of Time", [("Actualizar estado", self.menu_hookshot), ("Cerrar", None)],
                "Hookshot %s vuelve a compilar el juego y a preparar los shaders: puede tardar varias horas. "
                "Mientras tanto el juego no se abre y la consola no se suspende sola; déjala enchufada. "
                "Lleva %d h %02d min.\nÚltimo paso: %s"
                % (est["version"] or "", mins // 60, mins % 60, est["linea"] or "…"))
            return
        ops = [("Buscar actualización" if v else "Instalar Hookshot", self.buscar_hookshot)]
        if v and not hookshot.listo() and (os.path.isfile(os.path.join(hookshot.JUEGO, "image.bin"))
                                           or hookshot.nup()):
            ops.append(("Armar el juego", self.armar_hookshot))
        ops.append(("Cancelar", None))
        if hookshot.listo():
            juego = "El juego está armado y listo."
        elif est and not est["ok"]:
            juego = "El último armado falló: %s" % (est["linea"] or "sin detalles") + \
                    " (registro en ~/.local/share/arcadia/hookshot/armado.log)."
        elif hookshot.nup():
            juego = "El juego todavía no está armado."
        else:
            juego = "Falta el .nup de Ocarina of Time (actualización v131072) en roms/switch2."
        msg = ("Port nativo de Ocarina of Time de Switch 2. Instalado: %s. " % v if v
               else "Port nativo de Ocarina of Time de Switch 2. Todavía no está instalado. ")
        self.dialogo = Dialogo(self, "Hookshot", ops,
                               msg + juego + " Solo se instalan versiones estables. Al actualizar se vuelve a "
                               "armar el juego (varias horas); se conservan partidas, opciones e idioma.")

    def buscar_hookshot(self):
        def listo(info):
            actual = hookshot.version_instalada() if hookshot.instalado() else None
            if not hookshot.hay_actualizacion(info):
                self.aviso("Hookshot está al día (%s)" % actual)
                return
            tam = " · %d MB" % (info["tam"] >> 20) if info.get("tam") else ""
            self.dialogo = Dialogo(
                self, "Hookshot %s disponible" % info["version"],
                [("Instalar " + info["version"], self.instalar_hookshot), ("Más tarde", None)],
                ("Instalada: %s" % actual if actual else "Todavía no está instalado")
                + "  ·  publicada el %s%s. Después de instalarla se vuelve a armar el juego en segundo plano "
                "(varias horas, con la consola enchufada)." % (info["fecha"], tam))
        self.tarea("Buscando la última versión de Hookshot…", hookshot.ultima, listo)

    def instalar_hookshot(self):
        def listo(v):
            self.sonido("favorito")
            self.recargar()
            if hookshot.armando():
                msg = ("Ahora se está armando el juego en segundo plano: puede tardar varias horas. Puedes "
                       "seguir usando la consola, pero Ocarina of Time no se abre hasta que termine. "
                       "El progreso está en Ajustes → Hookshot.")
            else:
                msg = "La versión anterior queda guardada."
            self.dialogo = Dialogo(self, "Hookshot %s instalado" % v, [("Aceptar", None)], msg)
        self.tarea("Preparando la instalación de Hookshot…", lambda: hookshot.instalar(self._progreso_tarea), listo)

    def armar_hookshot(self):
        hookshot.armar()
        self.recargar()
        self.menu_hookshot()

    # ---- Ryubing (Switch) ----
    def menu_ryubing(self):
        ops = [("Buscar actualización", self.buscar_ryubing)]
        if ryubing.hay_anterior():
            ops.append(("Volver a la versión anterior", self.ryubing_anterior))
        ops.append(("Cancelar", None))
        self.dialogo = Dialogo(self, "Ryubing", ops,
                               "Emulador de Switch. En uso: %s. Hay dos canales: estable (probado) y canary "
                               "(casi diario, con lo último). Las partidas, claves y firmware no cambian."
                               % ryubing.texto_version())

    def buscar_ryubing(self):
        def listo(lista):
            if not lista:
                self.aviso("Ryubing está al día (%s)" % ryubing.texto_version())
                return
            ops = [("Instalar %s %s · %s" % (ryubing.NOMBRES[i["canal"]], i["version"], i["fecha"]),
                    lambda i=i: self.instalar_ryubing(i)) for i in lista]
            self.dialogo = Dialogo(self, "Ryubing: hay versiones nuevas", ops + [("Más tarde", None)],
                                   "En uso: %s. Si la canary da problemas, vuelve a la anterior desde "
                                   "Ajustes → Ryubing." % ryubing.texto_version())
        self.tarea("Buscando versiones de Ryubing…", ryubing.novedades, listo)

    def instalar_ryubing(self, info):
        def progreso(texto):
            if self.tarea_actual:
                self.tarea_actual.texto = texto

        def listo(v):
            self.sonido("favorito")
            self.recargar()
            self.dialogo = Dialogo(self, "Ryubing %s instalado" % v, [("Aceptar", None)],
                                   "La versión anterior queda guardada: si esta falla, vuelve a ella desde "
                                   "Ajustes → Ryubing.")
        self.tarea("Preparando Ryubing %s…" % info["version"], lambda: ryubing.instalar(info, progreso), listo)

    def ryubing_anterior(self):
        def listo(v):
            self.recargar()
            self.aviso("Ryubing: ahora se usa %s" % v)
        self.tarea("Cambiando de versión…", ryubing.volver_a_anterior, listo)

    # ---- tareas de root (arcadia-botones) ----
    def _esperar_root(self, archivo, desde, fin, limite):
        """Espera a que /run/arcadia/<archivo> llegue a una de las etapas «fin» (escrito después de
        «desde»); mientras, muestra su mensaje. Devuelve el estado."""
        ruta = os.path.join("/run/arcadia", archivo)
        t0 = time.monotonic()
        while time.monotonic() - t0 < limite:
            try:
                with open(ruta) as f:
                    d = json.load(f)
            except (OSError, ValueError):
                d = None
            if d and d.get("fecha", 0) >= desde - 2:
                if self.tarea_actual and d.get("mensaje"):
                    self.tarea_actual.texto = d["mensaje"]
                if d.get("estado") in fin:
                    return d
            time.sleep(1)
        raise RuntimeError("No hubo respuesta a tiempo. Detalles en /var/log/%s.log"
                           % ("arcadia-actualizar" if "actualizar" in archivo else "arcadia-sistema-act"))

    # ---- actualizar Arcadia (paquete subido desde el panel web) ----
    ACT_DIR = os.path.join(CACHE, "actualizacion")  # la misma que usa el panel web

    def pendiente_arcadia(self):
        try:
            with open(os.path.join(self.ACT_DIR, "pendiente.json")) as f:
                d = json.load(f)
        except (OSError, ValueError):
            return None
        return d if os.path.isfile(os.path.join(self.ACT_DIR, "arcadia.tar.gz")) else None

    def descartar_actualizacion(self):
        for n in ("pendiente.json", "arcadia.tar.gz"):
            try:
                os.remove(os.path.join(self.ACT_DIR, n))
            except OSError:
                pass

    def menu_actualizar_arcadia(self):
        p = self.pendiente_arcadia()
        if p:
            return self.preguntar_actualizacion(p)
        self.dialogo = Dialogo(self, "Actualizar Arcadia",
                               [("Buscar actualización en GitHub", self.buscar_github), ("Cancelar", None)],
                               "Versión instalada: %s. Se busca la última versión en %s. También puedes "
                               "subir el archivo arcadia.tar.gz desde el panel web (%s) → «Actualizar "
                               "Arcadia»." % (VERSION, actualizar_github.PAGINA.replace("https://", ""),
                                              self.url_panel()))

    def buscar_github(self):
        def listo(info):
            if not actualizar_github.es_mas_nueva(info["version"]):
                self.aviso("Arcadia está al día (%s)" % VERSION)
                return
            notas = re.sub(r"\s+", " ", info.get("notas") or "").strip()
            detalle = "Instalada: %s" % VERSION
            if info.get("fecha"):
                detalle += "  ·  publicada el %s" % info["fecha"]
            if notas:
                detalle += ".  " + (notas[:300] + "…" if len(notas) > 300 else notas)
            self.dialogo = Dialogo(
                self, "Arcadia %s disponible" % info["version"],
                [("Descargar e instalar", lambda: self.descargar_github(info)), ("Más tarde", None)],
                detalle + "  La consola se reinicia al terminar; tus juegos, partidas y ajustes no se tocan.")
        self.tarea("Buscando la última versión en GitHub…", actualizar_github.ultima, listo)

    def descargar_github(self, info):
        def listo(_version):
            self.act_vista = (self.pendiente_arcadia() or {}).get("fecha")  # no volver a preguntar
            self.instalar_actualizacion()
        self.tarea("Descargando Arcadia %s…" % info["version"],
                   lambda: actualizar_github.descargar(info, self._progreso_tarea), listo)

    def preguntar_actualizacion(self, p):
        self.act_vista = p.get("fecha")
        self.dialogo = Dialogo(
            self, "Actualizar Arcadia a %s" % p.get("version", "?"),
            [("Instalar y reiniciar", self.instalar_actualizacion), ("Más tarde", None),
             ("Descartar", self.descartar_actualizacion)],
            "Se subió desde el panel web. Instalada: %s. La consola se reinicia al terminar (1 o 2 minutos); "
            "tus juegos, partidas y ajustes no se tocan." % VERSION)

    def instalar_actualizacion(self):
        desde = time.time()
        if not self.orden_botones("actualizar-arcadia"):
            self.dialogo = Dialogo(self, "No se pudo actualizar", [("Aceptar", None)],
                                   "El servicio arcadia-botones no responde.")
            return

        def listo(d):
            if d.get("estado") == "error":
                self.sonido("error")
                self.dialogo = Dialogo(self, "La actualización falló", [("Aceptar", None)], d.get("mensaje", ""))
        self.tarea("Instalando la actualización de Arcadia…\nNo apagues la consola.",
                   lambda: self._esperar_root("actualizar.json", desde, ("error", "reiniciando"), 900), listo)

    def revisar_actualizacion(self):
        """Cada pocos segundos: si llegó un paquete nuevo desde el panel, preguntar (una vez)."""
        if self.dialogo or self.tarea_actual or self.menu_rapido:
            return
        p = self.pendiente_arcadia()
        if p and p.get("fecha") != getattr(self, "act_vista", None):
            self.preguntar_actualizacion(p)

    # ---- actualizaciones de Debian ----
    def buscar_sistema(self):
        desde = time.time()
        if not self.orden_botones("sistema:buscar"):
            self.dialogo = Dialogo(self, "No disponible", [("Aceptar", None)],
                                   "El servicio arcadia-botones no responde.")
            return

        def listo(d):
            if d.get("estado") == "error":
                self.sonido("error")
                self.dialogo = Dialogo(self, "Actualizaciones de Debian", [("Aceptar", None)], d.get("mensaje"))
                return
            paq = d.get("paquetes", [])
            if not paq:
                self.aviso("Debian está al día")
                return
            muestra = ", ".join(paq[:8]) + (" y %d más" % (len(paq) - 8) if len(paq) > 8 else "")
            self.dialogo = Dialogo(
                self, "%d actualizaciones de Debian" % len(paq),
                [("Instalar ahora", self.instalar_sistema), ("Más tarde", None)],
                muestra + (".  Al terminar habrá que reiniciar." if d.get("reiniciar") else "."))
        self.tarea("Buscando actualizaciones de Debian…",
                   lambda: self._esperar_root("sistema.json", desde, ("listo", "error"), 300), listo)

    def instalar_sistema(self):
        desde = time.time()
        self.orden_botones("sistema:instalar")

        def listo(d):
            est = d.get("estado")
            if est == "reiniciar":
                self.dialogo = Dialogo(self, "Actualizaciones instaladas",
                                       [("Reiniciar ahora", self.reiniciar),
                                        ("Más tarde", None)], d.get("mensaje"))
            elif est == "hecho":
                self.sonido("favorito")
                self.aviso(d.get("mensaje") or "Actualizaciones instaladas")
            else:
                self.sonido("error")
                self.dialogo = Dialogo(self, "No se pudo actualizar", [("Aceptar", None)], d.get("mensaje"))
        self.tarea("Instalando actualizaciones de Debian…\nPuede tardar varios minutos.",
                   lambda: self._esperar_root("sistema.json", desde, ("hecho", "reiniciar", "error"), 3600), listo)

    def abrir_navegador(self, url=""):
        if not lanzador.navegador_instalado():
            self.sonido("error")
            self.dialogo = Dialogo(self, "Falta el navegador", [("Aceptar", None)],
                                   "Vuelve a instalar Arcadia para añadir el motor del navegador (WebKitGTK).")
            return
        self.sonido("iniciar")
        self.pantalla_mensaje("Abriendo el navegador…")
        self.suspender_interfaz()
        error = None
        try:
            lanzador.abrir_navegador(url)
        except lanzador.ErrorLanzar as e:
            error = str(e)
        self.reanudar_interfaz()
        # favoritos y bloqueador se pueden cambiar desde el navegador
        self.datos.recargar_ajustes(("navegador_favoritos", "navegador_bloqueador"))
        for p in self.pila:
            p.refrescar()
        if error:
            self.sonido("error")
            self.dialogo = Dialogo(self, "No se pudo abrir el navegador", [("Aceptar", None)], error)

    def ayuda_navegador(self):
        self.dialogo = Dialogo(self, "Controles del navegador", [("Aceptar", None)],
                               "Palanca izquierda: mover el puntero  ·  A: hacer clic  ·  Palanca derecha: desplazar\n"
                               "Y: teclado en pantalla  ·  X: escribir dirección o búsqueda  ·  B: atrás\n"
                               "L / R: pestaña anterior / siguiente  ·  +: pestaña nueva  ·  −: cerrar pestaña\n"
                               "ZL / ZR: alejar / acercar  ·  Mantener − y + 2 s: salir del navegador\n"
                               "En el teclado: A escribe, B borra, X espacio, + buscar o ir, Y lo cierra")

    def lanzar(self, juego, partida=None):
        if (hookshot.es_juego(juego) and hookshot.armando()
                and self.datos.ajustes.get("motor_juego", {}).get(juego.clave, "hookshot") == "hookshot"):
            self.sonido("error")  # sin esto se abriría con Fritchii mientras Hookshot rearma el juego
            self.dialogo = Dialogo(self, "Hookshot está armando el juego", [("Ver progreso", self.menu_hookshot),
                                                                            ("Aceptar", None)],
                                   "Ocarina of Time se podrá abrir cuando termine. Para jugarlo ya con el "
                                   "emulador, cambia «Abrir con» a Fritchii en sus opciones (+).")
            return
        self.sonido("iniciar")
        reloj = pygame.time.Clock()
        tam0 = self.P(336)
        portada = self.mosaico(juego, 336)
        inicio = time.monotonic()
        while True:  # transición: fundido a negro con el mosaico creciendo
            k = min(1.0, (time.monotonic() - inicio) / 0.45)
            self.dibujar(time.monotonic())
            velo = pygame.Surface(self.pantalla.get_size())
            velo.fill((0, 0, 0))
            velo.set_alpha(int(255 * k))
            self.pantalla.blit(velo, (0, 0))
            e = 1 + 0.15 * k
            s = pygame.transform.smoothscale(portada, (int(tam0 * e), int(tam0 * e)))
            s.set_alpha(int(255 * min(1, k * 2)))
            w, h = self.pantalla.get_size()
            self.pantalla.blit(s, ((w - s.get_width()) // 2, (h - s.get_height()) // 2 - self.P(30)))
            ts = self.texto(juego.titulo, 34, (255, 255, 255))
            ts.set_alpha(int(255 * k))
            self.pantalla.blit(ts, ((w - ts.get_width()) // 2, (h + s.get_height()) // 2))
            ts.set_alpha(255)
            pygame.display.flip()
            pygame.event.pump()
            if k >= 1:
                break
            reloj.tick(60)
        error, dur = None, 0
        if (juego.sistema.id == "steam" and self.steam_con_interfaz(juego)
                and lanzador.modo_juego_disponible() and os.path.isfile(juego.ruta)):
            # Opción del juego «Interfaz de Steam» (gamescope, con la interfaz de Steam): la única forma en
            # que Steam Input le pasa el mando a juegos que lo necesitan (Skyrim; con Steam oculto el mando
            # quedaba como ratón de escritorio). Por defecto se abre directo (lanzar_steam), mucho más
            # rápido. La interfaz se cierra; al cerrar el juego se vuelve a Arcadia y la partida se
            # registra al arrancar (modo_juego.pendiente)
            self.orden_botones("energia:" + self.energia_de(juego))
            modo_juego.pedir(juego.appid)
            self.datos.guardar()
            self.codigo_salida = MODO_JUEGO_STEAM
            return
        guids = self.suspender_interfaz()
        self.orden_botones("energia:" + self.energia_de(juego))
        try:
            aj = self.datos.ajustes
            if juego.sistema.id == "steam":
                dur = lanzador.lanzar_steam(juego)
            else:
                sel_trucos = None
                if trucos.disponible(juego.sistema) and aj.get("trucos", {}).get(juego.clave):
                    rel = aj.get("trucos_archivo", {}).get(juego.clave) or trucos.buscar(juego)
                    sel_trucos = (rel, aj["trucos"][juego.clave])
                dur = lanzador.lanzar(juego, aj.get("filtro", "auto"), aj.get("resolucion", "2"),
                                       self.formato_de(juego), guids, self.pantallas_de(juego), partida,
                                       sel_trucos, energia=self.energia_de(juego),
                                       motor=aj.get("motor_juego", {}).get(juego.clave, "hookshot"))
        except lanzador.ErrorLanzar as e:
            error = str(e)
        self.orden_botones("energia:")
        self.reanudar_interfaz()
        if dur:
            self.datos.registrar_partida(juego, dur)
        self.recargar()
        if error:
            self.sonido("error")
            self.dialogo = Dialogo(self, "No se pudo iniciar", [("Aceptar", None)], error)

    # ---- pantalla táctil (también funciona con ratón) ----
    def tocable(self, rect, fn, largo=None):
        """Registra una zona que responde al toque (fn) y, opcionalmente, a mantenerla presionada
        (largo). Se registran al dibujar: la última registrada queda encima."""
        self.zonas.append((pygame.Rect(rect), fn, largo))

    def accion_tactil(self, a):
        """Ejecuta una acción del mando desde un toque (barra inferior, etc.)."""
        if self.menu_rapido:
            self.menu_rapido.accion(a)
        elif self.dialogo:
            self.dialogo.accion(a)
        else:
            self.pila[-1].accion(a)

    def zona_en(self, pos):
        for r, fn, largo in reversed(self.zonas):
            if r.collidepoint(pos):
                return fn, largo
        return None, None

    def procesar_toques(self, eventos, ahora):
        """Toque = activar la zona; mantener 0,6 s = acción secundaria; deslizar = desplazar."""
        UMBRAL = max(8, self.P(22))
        bloqueado = bool(self.tarea_actual) and not self.menu_rapido
        for ev in eventos:
            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                self.toque = {"inicio": ev.pos, "ult": ev.pos, "t0": ahora, "arrastre": False, "hecho": False}
            elif ev.type == pygame.MOUSEMOTION and self.toque:
                tq = self.toque
                if not tq["arrastre"] and math.hypot(ev.pos[0] - tq["inicio"][0], ev.pos[1] - tq["inicio"][1]) > UMBRAL:
                    tq["arrastre"] = True
                    tq["ult"] = tq["inicio"]
                if tq["arrastre"] and self.menu_rapido:
                    self.menu_rapido.arrastre(ev.pos)  # deslizar sobre las barras de volumen/brillo
                elif tq["arrastre"] and not bloqueado and not tq["hecho"]:
                    dx, dy = ev.pos[0] - tq["ult"][0], ev.pos[1] - tq["ult"][1]
                    fn = getattr(self.dialogo or self.pila[-1], "arrastrar", None)
                    if fn:
                        fn(dx / self.S, dy / self.S)
                tq["ult"] = ev.pos
            elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and self.toque:
                tq, self.toque = self.toque, None
                if not tq["arrastre"] and not tq["hecho"] and not bloqueado:
                    self.pos_toque = tq["inicio"]
                    fn, _ = self.zona_en(tq["inicio"])
                    if fn:
                        fn()
            elif ev.type == pygame.MOUSEWHEEL and not bloqueado and not self.menu_rapido:
                fn = getattr(self.dialogo or self.pila[-1], "arrastrar", None)
                if fn:
                    fn(-ev.x * 80, ev.y * 80)
        tq = self.toque
        if tq and not tq["arrastre"] and not tq["hecho"] and ahora - tq["t0"] >= 0.6 and not bloqueado:
            tq["hecho"] = True
            _, largo = self.zona_en(tq["inicio"])
            if largo:
                largo()

    # ---- bucle ----
    def dibujar(self, t):
        tm = self.tema
        self.pantalla.fill(tm["fondo"])
        self.zonas = []
        p = self.pila[-1]
        p.dibujar(self.pantalla, t)
        menu = self.menu_rapido
        if self.dialogo or menu:
            self.zonas = []  # con un diálogo o el menú rápido abierto solo responden ellos
        self.barra_inferior(self.pantalla, self.dialogo.ayudas() if self.dialogo else
                            menu.ayudas() if menu else p.ayudas())
        if self.dialogo:
            self.dialogo.dibujar(self.pantalla, t)
        if self.tarea_actual:
            self.zonas = []
            self.dibujar_tarea(self.pantalla, t)
        if menu:  # el menú rápido queda encima de todo (diálogos y esperas incluidos)
            self.zonas = []
            menu.dibujar(self.pantalla, t)
        self.dibujar_avisos(self.pantalla)
        self.dibujar_volumen(self.pantalla)

    # Cuadros por segundo: 60 mientras se usa; sin tocar nada baja a 30 y luego a 15 (la interfaz
    # sigue animada, pero gasta mucha menos CPU y batería esperando en el menú).
    EVENTOS_USO = (pygame.KEYDOWN, pygame.KEYUP, pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION,
                   pygame.MOUSEWHEEL, pygame.JOYBUTTONDOWN, pygame.JOYBUTTONUP, pygame.JOYAXISMOTION,
                   pygame.JOYHATMOTION, pygame.TEXTINPUT, pygame.CONTROLLERBUTTONDOWN, pygame.CONTROLLERBUTTONUP,
                   pygame.CONTROLLERAXISMOTION)

    def fps(self, ahora):
        quieto = ahora - getattr(self, "t_uso", 0)
        if quieto < 5:
            return 60
        if quieto < 60 or self.avisos or self.volumen_osd or self.tarea_actual:
            return 30
        return 15

    def revisar_arranque(self, ahora):
        """Tras actualizar: la interfaz arrancó bien (20 s abierta) -> fin del periodo de prueba
        (ver arcadia-sesion). Y si se volvió a la versión anterior, contarlo una vez."""
        if getattr(self, "arranque_revisado", False) or ahora - self.t_inicio < 20:
            return
        self.arranque_revisado = True
        act = os.path.join(CACHE, "actualizacion")
        for n in ("prueba", "prueba.fallos"):
            try:
                os.remove(os.path.join(act, n))
            except OSError:
                pass
        ruta = os.path.join(act, "revertida.json")
        try:
            with open(ruta) as f:
                d = json.load(f)
            os.remove(ruta)
        except (OSError, ValueError):
            return
        self.sonido("error")
        self.dialogo = Dialogo(self, "Se volvió a la versión anterior", [("Aceptar", None)],
                               "Arcadia %s no lograba arrancar, así que la consola volvió sola a la versión %s. "
                               "Descarga los registros desde el panel web para ver qué pasó."
                               % (d.get("de", "?"), d.get("a", VERSION)))

    def registrar_modo_juego(self):
        """Al volver de un juego de Steam en modo juego: energía general y partida en el historial."""
        p = modo_juego.pendiente()
        if not p:
            return
        self.orden_botones("energia:")
        clave, segundos = p
        juego = next((j for js in self.juegos.values() for j in js if j.clave == clave), None)
        if juego and segundos > 0:
            self.datos.registrar_partida(juego, segundos)
            for pa in self.pila:
                pa.refrescar()

    def ejecutar(self):
        reloj = pygame.time.Clock()
        self.t_inicio = self.t_uso = time.monotonic()
        self.registrar_modo_juego()
        while self.codigo_salida is None:
            dt = min(0.1, reloj.tick(self.fps(time.monotonic())) / 1000.0)
            ahora = time.monotonic()
            eventos = pygame.event.get()
            for ev in eventos:
                if ev.type == pygame.QUIT:
                    return 0
                if ev.type in self.EVENTOS_USO:
                    self.t_uso = ahora
            self.revisar_tarea()
            arriba = self.pila[-1]
            if isinstance(arriba, Teclado) and not self.dialogo and not self.tarea_actual:
                # con teclado físico se escribe directamente; las teclas de letras no son acciones
                for ev in eventos:
                    arriba.evento_texto(ev)
                eventos = [ev for ev in eventos if not (ev.type in (pygame.KEYDOWN, pygame.KEYUP)
                                                        and getattr(ev, "unicode", "") and ev.unicode.isprintable())]
            self.procesar_toques(eventos, ahora)
            if self.codigo_salida is not None:
                break
            acciones = self.entrada.procesar(eventos, ahora)
            if self.tarea_actual and not self.menu_rapido:  # durante una espera solo se abre el menú rápido
                acciones = [a for a in acciones if a in ("mandos", MENU_RAPIDO)]
            for a in acciones:
                if a == "mandos":
                    n = self.entrada.cantidad_mandos
                    if n != self.mandos:
                        self.aviso("Mando conectado" if n > self.mandos else "Mando desconectado")
                        self.mandos = n
                elif self.menu_rapido:
                    self.menu_rapido.accion(a)
                elif a == MENU_RAPIDO:
                    self.abrir_menu_rapido()
                elif a == HOME:
                    self.sonido("volver")
                    self.inicio()
                elif self.dialogo:
                    self.dialogo.accion(a)
                else:
                    self.pila[-1].accion(a)
                if self.codigo_salida is not None:
                    break
            if ahora - self.t_firma > 3:
                self.t_firma = ahora
                f = firma_roms()
                if f != self.firma:
                    self.recargar()
                if self.datos.sincronizar():  # p. ej. un respaldo restaurado desde el panel web
                    for p in self.pila:
                        p.refrescar()
                self.revisar_actualizacion()
                self.revisar_pin_pedido()
                self.revisar_arranque(ahora)
            if ahora - self.t_ip > 15:
                self.t_ip = ahora
                self.ip = sistema_info.ip_local()
            self.revisar_volumen(ahora)
            self.revisar_pantalla(ahora)
            self.pila[-1].actualizar(dt)
            self.dibujar(ahora)
            pygame.display.flip()
        return self.codigo_salida


def main():
    os.makedirs(CACHE, exist_ok=True)
    try:
        app = App()
        codigo = app.ejecutar()
    except Exception:
        with open(os.path.join(CACHE, "arcadia.log"), "a") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + traceback.format_exc() + "\n")
        codigo = 1
    pygame.quit()
    sys.exit(codigo)


if __name__ == "__main__":
    main()
