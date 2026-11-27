"""Menú rápido: panel que entra desde la derecha (mantener + / Start 1,5 s, o tocar la hora).

Volumen y brillo con barras, Wi-Fi y Bluetooth con interruptores, y suspender.
"""
import glob
import os
import subprocess
import threading
import time

import pygame

from . import dibujo as D
from . import energia, estado_sistema, red, sistema_info
from .entrada import ARRIBA, ABAJO, IZQ, DER, A, B, MAS, HOME, MENU_RAPIDO

BASE_W, BASE_H = 1920, 1080
ANCHO = 620
DUR = 0.2
PASO = 5


def _brillo_dispositivo():
    d = sorted(glob.glob("/sys/class/backlight/*"))
    return d[0] if d else None


def leer_brillo():
    d = _brillo_dispositivo()
    if not d:
        return None
    try:
        with open(os.path.join(d, "brightness")) as f:
            actual = int(f.read())
        with open(os.path.join(d, "max_brightness")) as f:
            maximo = int(f.read())
        return max(0, min(100, round(actual * 100 / maximo))) if maximo > 0 else None
    except (OSError, ValueError):
        return None


def leer_volumen():
    try:
        s = subprocess.run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"], capture_output=True,
                           text=True, timeout=3).stdout
        return min(100, round(float(s.split()[1]) * 100)), "MUTED" in s
    except (OSError, subprocess.SubprocessError, IndexError, ValueError):
        return None, False


class MenuRapido:
    def __init__(self, app):
        self.app = app
        self.t0 = time.monotonic()
        self.cerrando = None
        self.sel = 0
        self.volumen, self.mudo = leer_volumen()
        self.brillo = leer_brillo()
        self.wifi = None   # None = consultando
        self.bt = None
        self.bt_hay = True
        self.energia = self._energia_actual() if sistema_info.bateria() is not None else None
        self.ocupado = set()  # interruptores que se están cambiando
        self.barras = {}      # clave -> (x0, x1) en píxeles, para tocar/arrastrar
        self.zonas_barras = {}
        threading.Thread(target=self._consultar, daemon=True).start()

    def _consultar(self):
        try:
            self.wifi = red.wifi_encendido()
        except Exception:
            self.wifi = False
        try:
            self.bt_hay = red.bt_disponible()
            self.bt = self.bt_hay and red.bt_encendido()
        except Exception:
            self.bt_hay, self.bt = False, False

    def _energia_actual(self):
        """El modo puesto ahora (lo anota arcadia-botones; puede ser el propio del juego abierto)."""
        try:
            with open("/run/arcadia/energia") as f:
                m = f.read().strip()
            if m in energia.NOMBRES:
                return m
        except OSError:
            pass
        m = self.app.datos.ajustes.get("energia", energia.DEF)
        return m if m in energia.NOMBRES else energia.DEF

    def cambiar_energia(self, d):
        """Izquierda/derecha o A: siguiente modo. Queda como modo general (Ajustes) y se aplica ya,
        también encima de un juego que tenga su propio modo (hasta volver a Arcadia)."""
        ids = [m for m, _ in energia.MODOS]
        i = ids.index(self.energia) + d
        if not 0 <= i < len(ids):
            if d == 1 and self.energia == ids[-1]:  # A en el último: vuelve al primero
                i = 0
            else:
                return self.app.sonido("tope")
        self.energia = ids[i]
        datos = self.app.datos
        datos.sincronizar()
        datos.ajustes["energia"] = self.energia
        try:
            datos.guardar()
        except OSError:
            pass
        self.app.orden_botones("energia:" + self.energia)
        self.app.sonido("mover")

    # ---- filas ----
    def filas(self):
        f = []
        if self.volumen is not None:
            f.append("volumen")
        if self.brillo is not None:
            f.append("brillo")
        if self.energia is not None:
            f.append("energia")
        f.append("wifi")
        if self.bt_hay:
            f.append("bt")
        f.append("reposo")
        return f

    # ---- acciones ----
    def cerrar(self):
        if self.cerrando is None:
            self.cerrando = time.monotonic()
            self.app.sonido("volver")

    def accion(self, a):
        app = self.app
        filas = self.filas()
        self.sel = min(self.sel, len(filas) - 1)
        fila = filas[self.sel]
        if a in (B, MAS, MENU_RAPIDO, HOME):
            self.cerrar()
        elif a in (ARRIBA, ABAJO):
            n = self.sel + (1 if a == ABAJO else -1)
            if 0 <= n < len(filas):
                self.sel = n
                app.sonido("mover")
            else:
                app.sonido("tope")
        elif a in (IZQ, DER) and fila in ("volumen", "brillo"):
            self.ajustar(fila, (PASO if a == DER else -PASO), relativo=True)
        elif a in (IZQ, DER) and fila == "energia":
            self.cambiar_energia(1 if a == DER else -1)
        elif a == A:
            self.activar(fila)

    def activar(self, fila):
        app = self.app
        if fila == "volumen":
            self.mudo = not self.mudo
            self._wpctl("set-mute", "@DEFAULT_AUDIO_SINK@", "1" if self.mudo else "0")
            estado_sistema.recordar(mudo=self.mudo)
            app.sonido("aceptar")
        elif fila in ("wifi", "bt"):
            self.alternar(fila)
        elif fila == "energia":
            self.cambiar_energia(1)
        elif fila == "reposo":
            app.sonido("aceptar")
            app.menu_rapido = None
            app.suspender()

    def ajustar(self, fila, valor, relativo=False):
        actual = self.volumen if fila == "volumen" else self.brillo
        nuevo = max(0 if fila == "volumen" else 5, min(100, (actual + valor) if relativo else valor))
        nuevo = int(round(nuevo / PASO) * PASO) if relativo else int(nuevo)
        if nuevo == actual:
            self.app.sonido("tope")
            return
        if fila == "volumen":
            self.volumen, self.mudo = nuevo, False
            self._wpctl("set-mute", "@DEFAULT_AUDIO_SINK@", "0")
            self._wpctl("set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", "%.2f" % (nuevo / 100))
            estado_sistema.recordar(volumen=nuevo, mudo=False)
        else:
            self.brillo = nuevo
            estado_sistema.recordar(brillo=nuevo)
            try:
                subprocess.Popen(["sudo", "-n", "/usr/local/bin/arcadia-brillo", str(nuevo)],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                pass
        self.app.sonido("mover")

    @staticmethod
    def _wpctl(*args):
        try:
            subprocess.Popen(["wpctl"] + list(args), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass

    def alternar(self, fila):
        app = self.app
        actual = self.wifi if fila == "wifi" else self.bt
        if actual is None or fila in self.ocupado:
            return
        nuevo = not actual
        if fila == "wifi":
            self.wifi = nuevo
        else:
            self.bt = nuevo
        self.ocupado.add(fila)
        app.sonido("aceptar")

        def hacer():
            try:
                (red.wifi_encender if fila == "wifi" else red.bt_encender)(nuevo)
            except Exception:
                if fila == "wifi":
                    self.wifi = actual
                else:
                    self.bt = actual
                app.aviso("No se pudo cambiar " + ("el Wi-Fi" if fila == "wifi" else "el Bluetooth"))
            self.ocupado.discard(fila)
        threading.Thread(target=hacer, daemon=True).start()

    # ---- toque ----
    def tocar_fila(self, i):
        self.sel = i
        fila = self.filas()[i]
        if fila not in ("volumen", "brillo"):
            self.activar(fila)

    def tocar_barra(self, fila, x):
        x0, x1 = self.barras.get(fila, (0, 1))
        pct = (x - x0) * 100 / max(1, x1 - x0)
        self.sel = self.filas().index(fila)
        self.ajustar(fila, max(0, min(100, pct)))

    def arrastre(self, pos):
        for fila, (x0, x1, r) in self.zonas_barras.items():
            if r.collidepoint(pos):
                self.tocar_barra(fila, pos[0])

    # ---- dibujo ----
    def progreso(self):
        ahora = time.monotonic()
        if self.cerrando is not None:
            k = 1 - min(1.0, (ahora - self.cerrando) / DUR)
            if k <= 0:
                self.app.menu_rapido = None
            return k
        return min(1.0, (ahora - self.t0) / DUR)

    def dibujar(self, sup, t):
        app, tm = self.app, self.app.tema
        k = self.progreso()
        e = 1 - (1 - k) ** 3  # salida suave
        velo = pygame.Surface(sup.get_size(), pygame.SRCALPHA)
        velo.fill((0, 0, 0, int(120 * e)))
        sup.blit(velo, (0, 0))
        app.zonas.insert(0, (pygame.Rect((0, 0), sup.get_size()), self.cerrar, None))
        x0 = BASE_W - ANCHO * e
        panel = app.rect(x0, 0, ANCHO + 40, BASE_H)
        sombra = D.marco(panel.width + app.P(30), panel.height, app.P(40), 1, (0, 0, 0), relleno=True).copy()
        sombra.fill((255, 255, 255, int(80 * e)), special_flags=pygame.BLEND_RGBA_MULT)
        sup.blit(sombra, (panel.x - app.P(24), panel.y))
        sup.blit(D.marco(panel.width, panel.height, app.P(36), 1, tm["panel"], relleno=True), panel.topleft)
        app.tocable(panel, lambda: None)
        X = x0 + 50
        W = ANCHO - 100
        # cabecera: título, hora y batería
        sup.blit(app.texto("Menú rápido", 40, tm["texto"], True), (app.X(X), app.Y(60)))
        hora = app.texto(app.texto_hora(), 30, tm["texto2"])
        sup.blit(hora, (app.X(X + W) - hora.get_width(), app.Y(70)))
        bat = app.conexiones.get("bateria")
        if bat:
            tb = app.texto("Batería %d%%%s" % (bat["nivel"], " · cargando" if bat["cargando"] else ""),
                           26, tm["texto2"])
            sup.blit(tb, (app.X(X), app.Y(122)))
        pygame.draw.line(sup, tm["linea"], (app.X(X), app.Y(170)), (app.X(X + W), app.Y(170)), max(1, app.P(2)))
        self.zonas_barras = {}
        y = 200
        for i, fila in enumerate(self.filas()):
            alto = 150 if fila in ("volumen", "brillo") else 104
            r = app.rect(X - 14, y, W + 28, alto - 14)
            app.tocable(r, lambda i=i: self.tocar_fila(i))
            if i == self.sel and self.cerrando is None:
                app.marco_sel(sup, r, app.P(16), app.P(4), t)
            self.dibujar_fila(sup, fila, X, y, W, alto - 14)
            y += alto
        self.ayuda(sup, X, W)

    def dibujar_fila(self, sup, fila, X, y, W, alto):
        app, tm = self.app, self.app.tema
        cy = app.Y(y + (46 if fila in ("volumen", "brillo") else alto / 2))
        icx = app.X(X + 30)
        if fila == "volumen":
            D.glifo(sup, "altavoz_mudo" if self.mudo or not self.volumen else "altavoz", icx, cy, app.P(50), tm["texto"])
            nombre, valor = "Volumen", ("Silencio" if self.mudo else "%d%%" % self.volumen)
        elif fila == "brillo":
            D.glifo(sup, "brillo", icx, cy, app.P(50), tm["texto"])
            nombre, valor = "Brillo", "%d%%" % self.brillo
        elif fila == "wifi":
            ic = D.icono_estado("wifi", app.P(32), tm["texto"], tm["linea"], 3 if self.wifi else 0)
            sup.blit(ic, (icx - ic.get_width() // 2, cy - ic.get_height() // 2))
            nombre, valor = "Wi-Fi", None
        elif fila == "bt":
            ic = D.icono_estado("bt", app.P(36), tm["texto"] if self.bt else tm["texto2"], tm["linea"])
            sup.blit(ic, (icx - ic.get_width() // 2, cy - ic.get_height() // 2))
            nombre, valor = "Bluetooth", None
        elif fila == "energia":  # batería más o menos llena según el modo
            nivel = {"ahorro": 30, "equilibrado": 65, "maximo": 100}.get(self.energia, 65)
            ic = D.icono_estado("bateria", app.P(28), tm["texto"], tm["panel"], nivel)
            sup.blit(ic, (icx - ic.get_width() // 2, cy - ic.get_height() // 2))
            nombre, valor = "Energía", "‹  %s  ›" % energia.NOMBRES[self.energia]
        else:
            D.glifo(sup, "luna", icx, cy, app.P(46), tm["texto"])
            nombre, valor = "Suspender", None
        tn = app.texto(nombre, 32, tm["texto"])
        sup.blit(tn, (app.X(X + 74), cy - tn.get_height() // 2))
        if valor is not None:
            tv = app.texto(valor, 28, tm["texto2"])
            sup.blit(tv, (app.X(X + W) - tv.get_width(), cy - tv.get_height() // 2))
        if fila in ("volumen", "brillo"):
            pct = 0 if (fila == "volumen" and self.mudo) else (self.volumen if fila == "volumen" else self.brillo)
            bx0, bx1, by = app.X(X + 10), app.X(X + W - 10), app.Y(y + 106)
            h = app.P(12)
            sup.blit(D.marco(bx1 - bx0, h, h // 2, 1, tm["linea"], relleno=True), (bx0, by - h // 2))
            lleno = int((bx1 - bx0) * pct / 100)
            if lleno > h:
                sup.blit(D.marco(lleno, h, h // 2, 1, tm["acento"], relleno=True), (bx0, by - h // 2))
            pomo = app.P(30)
            sup.blit(D.disco(pomo, (255, 255, 255)), (bx0 + lleno - pomo // 2, by - pomo // 2))
            zona = pygame.Rect(bx0 - app.P(10), by - app.P(30), bx1 - bx0 + app.P(20), app.P(60))
            self.barras[fila] = (bx0, bx1)
            self.zonas_barras[fila] = (bx0, bx1, zona)
            app.tocable(zona, lambda f=fila: self.tocar_barra(f, app.pos_toque[0]))
        elif fila in ("wifi", "bt"):
            estado = self.wifi if fila == "wifi" else self.bt
            self.interruptor(sup, app.X(X + W) - app.P(84), cy, estado, fila in self.ocupado or estado is None)
        elif fila == "reposo":
            ta = app.texto("Ahorra energía", 24, tm["texto2"])
            sup.blit(ta, (app.X(X + W) - ta.get_width(), cy - ta.get_height() // 2))

    def interruptor(self, sup, x, cy, encendido, pendiente):
        app, tm = self.app, self.app.tema
        w, h = app.P(84), app.P(44)
        col = tm["acento"] if encendido else tm["linea"]
        fondo = D.marco(w, h, h // 2, 1, col, relleno=True)
        if pendiente:  # atenuado mientras se consulta o se cambia (sobre una copia: el original está en caché)
            fondo = fondo.copy()
            fondo.fill((255, 255, 255, 120), special_flags=pygame.BLEND_RGBA_MULT)
        sup.blit(fondo, (x, cy - h // 2))
        d = h - app.P(8)
        px = x + (w - d - app.P(4) if encendido else app.P(4))
        sup.blit(D.disco(d, (255, 255, 255)), (px, cy - d // 2))

    def ayuda(self, sup, X, W):
        app, tm = self.app, self.app.tema
        fila = self.filas()[min(self.sel, len(self.filas()) - 1)]
        texto = {"volumen": "Izquierda/derecha: ajustar  ·  A: silenciar", "brillo": "Izquierda/derecha: ajustar",
                 "wifi": "A: encender o apagar", "bt": "A: encender o apagar",
                 "energia": "Izquierda/derecha: cambiar el modo de energía",
                 "reposo": "A: suspender (se despierta con el botón de encendido)"}[fila]
        if fila == "wifi" and self.wifi:
            texto += "  (sin Wi-Fi no hay panel web)"
        ts = app.texto(texto, 24, tm["texto2"])
        sup.blit(ts, (app.X(X), app.Y(BASE_H - 140)))

    def ayudas(self):
        return [("B", "Cerrar"), ("A", "Aceptar")]
