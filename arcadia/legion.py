"""Botones Legion de la Lenovo Legion Go S (los dos de arriba: izquierdo y derecho).

En Debian estos botones no llegan como botones del mando: solo aparecen en la interfaz HID del
fabricante (USB 1a86:e310, interfaz 6), byte 0 del informe: bit 0 = Legion izquierdo,
bit 1 = Legion derecho. Steam en SteamOS los usa como botón Steam y como «…» (acceso rápido).

arcadia-botones (root) los lee mientras Steam está abierto y los pasa a Steam con un mando virtual:
  Legion izquierdo -> Guide (menú de Steam)
  Legion derecho   -> Guide + A (menú de acceso rápido de Steam)
"""
import os
import time

import evdev
from evdev import ecodes as E

VID, PID, INTERFAZ = "1a86", "e310", "06"
BOTONES = {0x01: "legion_l", 0x02: "legion_r"}


def ruta_hidraw():
    """/dev/hidrawN de la interfaz del fabricante de la Legion Go S, o None."""
    base = "/sys/class/hidraw"
    try:
        nombres = sorted(os.listdir(base))
    except OSError:
        return None
    for n in nombres:
        interfaz = os.path.realpath(os.path.join(base, n, "device", ".."))
        usb = os.path.dirname(interfaz)
        try:
            with open(os.path.join(interfaz, "bInterfaceNumber")) as f:
                num = f.read().strip()
            with open(os.path.join(usb, "idVendor")) as f:
                vid = f.read().strip()
            with open(os.path.join(usb, "idProduct")) as f:
                pid = f.read().strip()
        except OSError:
            continue
        if (vid, pid, num) == (VID, PID, INTERFAZ):
            return "/dev/" + n
    return None


class Botones:
    """Lee los informes HID y devuelve los cambios de los botones Legion."""

    def __init__(self, ruta):
        self.fd = os.open(ruta, os.O_RDONLY | os.O_NONBLOCK)
        self.estado = 0

    def leer(self):
        """[(nombre, pulsado)] de lo que cambió desde la última lectura (vacía todo lo pendiente:
        la interfaz envía también el giroscopio, cientos de informes por segundo)."""
        cambios = []
        while True:
            try:
                datos = os.read(self.fd, 64)
            except BlockingIOError:
                break
            if not datos:
                break
            nuevo = datos[0] & 0x03
            if nuevo != self.estado:
                for bit, nombre in BOTONES.items():
                    if (nuevo ^ self.estado) & bit:
                        cambios.append((nombre, bool(nuevo & bit)))
                self.estado = nuevo
        return cambios

    def cerrar(self):
        try:
            os.close(self.fd)
        except OSError:
            pass


class MandoVirtual:
    """Mando tipo Xbox 360 (uinput) que solo usa Guide y A, para que Steam reciba los botones Legion."""

    def __init__(self):
        caps = {
            E.EV_KEY: [E.BTN_SOUTH, E.BTN_EAST, E.BTN_NORTH, E.BTN_WEST, E.BTN_TL, E.BTN_TR,
                       E.BTN_SELECT, E.BTN_START, E.BTN_MODE, E.BTN_THUMBL, E.BTN_THUMBR],
            E.EV_ABS: [(E.ABS_X, evdev.AbsInfo(0, -32768, 32767, 16, 128, 0)),
                       (E.ABS_Y, evdev.AbsInfo(0, -32768, 32767, 16, 128, 0)),
                       (E.ABS_RX, evdev.AbsInfo(0, -32768, 32767, 16, 128, 0)),
                       (E.ABS_RY, evdev.AbsInfo(0, -32768, 32767, 16, 128, 0)),
                       (E.ABS_Z, evdev.AbsInfo(0, 0, 255, 0, 0, 0)),
                       (E.ABS_RZ, evdev.AbsInfo(0, 0, 255, 0, 0, 0)),
                       (E.ABS_HAT0X, evdev.AbsInfo(0, -1, 1, 0, 0, 0)),
                       (E.ABS_HAT0Y, evdev.AbsInfo(0, -1, 1, 0, 0, 0))],
        }
        self.ui = evdev.UInput(caps, name="Arcadia botones Legion", vendor=0x045e, product=0x028e,
                               version=0x110, bustype=E.BUS_USB)

    def boton(self, codigo, pulsado):
        self.ui.write(E.EV_KEY, codigo, 1 if pulsado else 0)
        self.ui.syn()

    def legion(self, nombre, pulsado):
        """Legion izquierdo = Guide; derecho = Guide + A (acceso rápido de Steam)."""
        if nombre == "legion_l":
            self.boton(E.BTN_MODE, pulsado)
        elif nombre == "legion_r":
            if pulsado:  # Guide primero y luego A: Steam lo reconoce como combinación
                self.boton(E.BTN_MODE, True)
                time.sleep(0.05)
                self.boton(E.BTN_SOUTH, True)
            else:
                self.boton(E.BTN_SOUTH, False)
                self.boton(E.BTN_MODE, False)

    def cerrar(self):
        try:
            self.ui.close()
        except OSError:
            pass
