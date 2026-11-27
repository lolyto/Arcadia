"""Captura de la pantalla completa (X11) a ~/capturas. La lanza arcadia-botones con Select + R
cuando no hay un juego de RetroArch abierto (RetroArch hace sus propias capturas)."""
import os
import time

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")


def carpeta():
    return os.path.join(os.path.expanduser("~"), "capturas")


def capturar():
    from Xlib import X, display
    import pygame
    d = display.Display()
    raiz = d.screen().root
    geo = raiz.get_geometry()
    img = raiz.get_image(0, 0, geo.width, geo.height, X.ZPixmap, 0xFFFFFFFF)
    datos = bytearray(img.data)
    datos[3::4] = b"\xff" * (geo.width * geo.height)  # X deja el canal alfa en 0: opaco
    sup = pygame.image.frombuffer(bytes(datos), (geo.width, geo.height), "BGRA")
    os.makedirs(carpeta(), exist_ok=True)
    ruta = os.path.join(carpeta(), time.strftime("Arcadia-%Y%m%d-%H%M%S.png"))
    pygame.image.save(sup, ruta)
    return ruta


if __name__ == "__main__":
    print(capturar())
