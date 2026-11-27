"""Menú rápido encima de un juego o del navegador.

Mientras hay un juego (RetroArch, Ryubing, Fritchii) o el navegador abierto, la interfaz de Arcadia
está esperando detrás y no puede dibujar. Entonces arcadia-botones (al mantener + 1,5 s) pausa el
juego, se queda con el mando y abre este programa: una ventana con el mismo menú rápido de la
interfaz, por encima de todo (override-redirect: ningún gestor de ventanas la mueve ni la tapa).
Detrás se ve una foto de la pantalla tomada justo antes (el juego pausado no puede redibujarse).

El mando lo lee arcadia-botones y llega por la entrada estándar, una acción por línea («arriba»,
«a», «b»…). Se cierra al cerrar el menú (o al terminar la entrada). Si se elige «Suspender»,
escribe «suspender» en la salida y arcadia-botones suspende el equipo después de reanudar.
Steam no lo usa: tiene su propio sistema y su propio menú.
"""
import os
import queue
import sys
import threading
import time

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402

from . import frontend as F  # noqa: E402
from .menu_rapido import MenuRapido  # noqa: E402


class _Pantalla:
    """Lo mínimo de una pantalla de la pila de la interfaz (procesar_toques la consulta)."""
    def ayudas(self):
        return []


class AppEncima(F.App):
    """La App de la interfaz, sin su pantalla principal: solo lo que usa el menú rápido."""

    def __init__(self):
        pygame.mixer.pre_init(44100, -16, 2, 512)
        pygame.init()
        info = pygame.display.Info()
        W, H = info.current_w, info.current_h
        # Foto de la pantalla antes de taparla: el juego está pausado y no puede redibujarse, así que
        # se ve esta imagen detrás del menú (oscurecida, como en la interfaz).
        self.fondo = foto_pantalla()
        os.environ["SDL_VIDEO_WINDOW_POS"] = "0,0"
        self.pantalla = pygame.display.set_mode((W, H), pygame.NOFRAME)
        pygame.display.set_caption("Arcadia: menú rápido")
        pygame.mouse.set_visible(False)
        if self.fondo is not None:
            self.fondo = self.fondo.convert()  # (necesita la ventana creada)
        self.S = min(W / F.BASE_W, H / F.BASE_H)
        self.ox, self.oy = (W - F.BASE_W * self.S) / 2, (H - F.BASE_H * self.S) / 2
        self.encima = _Encima(0, W, H)
        self.datos = F.Datos()
        self.cache_textos = {}
        self.cache_mosaicos = {}
        self.sonido = F.Sonidos(self)
        self.conexiones = {}
        threading.Thread(target=self.vigilar_conexiones, daemon=True).start()
        self.dialogo = None
        self.tarea_actual = None
        self.avisos = []
        self.zonas = []
        self.toque = None
        self.pos_toque = (0, 0)
        self.pila = [_Pantalla()]
        self.salida = None
        self.menu_rapido = MenuRapido(self)

    def suspender(self):
        self.salida = "suspender"
        self.menu_rapido = None

    def aviso(self, texto, duracion=2.4):  # dentro del panel (abajo), no en el centro de la pantalla
        self.avisos = [(texto, time.monotonic(), duracion)]

    def ejecutar(self):
        acciones = queue.Queue()

        def leer():
            for linea in sys.stdin:
                acciones.put(linea.strip())
            acciones.put(None)  # arcadia-botones cerró la tubería: terminar
        threading.Thread(target=leer, daemon=True).start()
        reloj = pygame.time.Clock()
        while True:
            reloj.tick(60)
            ahora = time.monotonic()
            eventos = pygame.event.get()
            if any(ev.type == pygame.QUIT for ev in eventos):
                break
            self.procesar_toques(eventos, ahora)
            fin = False
            while not acciones.empty():
                a = acciones.get()
                if a is None:
                    fin = True
                elif a and self.menu_rapido:
                    self.menu_rapido.accion(a)
            menu = self.menu_rapido
            if fin or menu is None:  # (al cerrarse, el menú termina su animación y se quita solo)
                break
            self.encima.subir(ahora)
            if self.fondo is not None:
                self.pantalla.blit(self.fondo, (0, 0))
            else:
                self.pantalla.fill(self.tema["fondo"])
            self.zonas = []
            menu.dibujar(self.pantalla, ahora)
            self.dibujar_avisos(self.pantalla)
            pygame.display.flip()
        if self.salida:
            print(self.salida, flush=True)
        pygame.quit()

def foto_pantalla():
    """Imagen de toda la pantalla (X11) como superficie de pygame, o None."""
    try:
        from Xlib import X, display
        d = display.Display()
        raiz = d.screen().root
        geo = raiz.get_geometry()
        img = raiz.get_image(0, 0, geo.width, geo.height, X.ZPixmap, 0xFFFFFFFF)
        datos = bytearray(img.data)
        datos[3::4] = b"\xff" * (geo.width * geo.height)
        d.close()
        return pygame.image.frombuffer(bytes(datos), (geo.width, geo.height), "BGRA")
    except Exception as e:
        print("aviso: sin foto de la pantalla:", repr(e), file=sys.stderr, flush=True)
        return None


class _Encima:
    """Hace que la ventana de pygame no la maneje ningún gestor de ventanas (matchbox la pondría a
    pantalla completa) y la mantiene por encima del juego o del navegador."""

    def __init__(self, x, w, h):
        self.d = self.win = None
        self.t = 0.0
        try:
            from Xlib import X, display
            self.X = X
            self.d = display.Display()
            wid = pygame.display.get_wm_info()["window"]
            self.win = self.d.create_resource_object("window", wid)
            self.win.unmap()
            self.d.sync()
            self.win.change_attributes(override_redirect=True)
            self.win.map()
            self.win.configure(x=x, y=0, width=w, height=h, stack_mode=X.Above)
            self.d.sync()
        except Exception as e:  # sin python3-xlib: ventana normal (puede quedar detrás)
            print("aviso: no se pudo poner encima:", repr(e), file=sys.stderr, flush=True)
            self.win = None

    def subir(self, ahora):
        if self.win is None or ahora - self.t < 0.5:
            return
        self.t = ahora
        try:
            self.win.configure(stack_mode=self.X.Above)
            self.d.flush()
        except Exception:
            pass


def main():
    AppEncima().ejecutar()


if __name__ == "__main__":
    main()
