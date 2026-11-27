"""Luces RGB de las palancas del mando integrado de la Legion Go S (USB 1a86:e310/e311, interfaz 3,
página HID 0xFFA0). Protocolo tomado de Handheld Daemon (hhd). Escribir en hidraw necesita root:
lo aplica el servicio arcadia-botones según datos.json → ajustes.luces y ajustes.luces_brillo."""
import glob
import os

VID, PIDS = "00001A86", ("0000E310", "0000E311")

# id -> (nombre visible, modo del mando o None = apagadas, color)
OPCIONES = [
    ("energia", "Según el modo de energía", "solido", None),
    ("apagadas", "Apagadas", None, None),
    ("arcoiris", "Arcoíris", "arcoiris", (255, 255, 255)),
    ("espiral", "Espiral", "espiral", (255, 255, 255)),
    ("pulso", "Respiración (color del modo de energía)", "pulso", None),
    ("rojo", "Rojo", "solido", (255, 0, 0)),
    ("naranja", "Naranja", "solido", (255, 90, 0)),
    ("amarillo", "Amarillo", "solido", (255, 200, 0)),
    ("verde", "Verde", "solido", (0, 255, 0)),
    ("cian", "Cian", "solido", (0, 220, 255)),
    ("azul", "Azul", "solido", (0, 60, 255)),
    ("morado", "Morado", "solido", (150, 0, 255)),
    ("rosa", "Rosa", "solido", (255, 40, 140)),
    ("blanco", "Blanco", "solido", (255, 255, 255)),
]
NOMBRES = {o[0]: o[1] for o in OPCIONES}
DEF = "energia"
BRILLOS = [("bajo", "Bajo", 0.25), ("medio", "Medio", 0.6), ("alto", "Alto", 1.0)]
NOMBRES_BRILLO = {b[0]: b[1] for b in BRILLOS}
BRILLO_DEF = "medio"

# color de cada modo de energía: rojo = máximo, blanco = equilibrado, verde = ahorro
COLOR_ENERGIA = {"maximo": (255, 0, 0), "equilibrado": (255, 255, 255), "ahorro": (0, 255, 0)}
_MODOS = {"solido": 0, "pulso": 1, "arcoiris": 2, "espiral": 3}


def dispositivo():
    """/dev/hidrawN de la interfaz de configuración del mando, o None si no es una Legion Go S."""
    for h in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        try:
            with open(os.path.join(h, "device", "uevent")) as f:
                ev = f.read().upper()
            real = os.path.realpath(os.path.join(h, "device"))
        except OSError:
            continue
        if VID in ev and any(p in ev for p in PIDS) and ":1.3/" in real + "/":
            return "/dev/" + os.path.basename(h)
    return None


def hay():
    return dispositivo() is not None


def _comandos(opcion, brillo_id, modo_energia):
    o = next((x for x in OPCIONES if x[0] == opcion), OPCIONES[0])
    modo, color = o[2], o[3]
    if modo is None:
        return [bytes([0x04, 0x06, 0x00])]
    if color is None:
        color = COLOR_ENERGIA.get(modo_energia, COLOR_ENERGIA["equilibrado"])
    brillo = dict((b[0], b[2]) for b in BRILLOS).get(brillo_id, 0.6)
    b = min(63, max(1, int(64 * brillo)))
    perfil = 3
    return [bytes([0x04, 0x06, 0x01]),
            bytes([0x10, 0x02, perfil]),
            bytes([0x10, perfil + 2, _MODOS[modo], color[0], color[1], color[2], b, 40])]


def aplicar(opcion, brillo_id, modo_energia):
    """Necesita root. Devuelve True si se escribió en el mando."""
    dev = dispositivo()
    if not dev:
        return False
    try:
        fd = os.open(dev, os.O_WRONLY | os.O_NONBLOCK)
    except OSError:
        return False
    try:
        for c in _comandos(opcion, brillo_id, modo_energia):
            os.write(fd, c.ljust(64, b"\0"))
        return True
    except OSError:
        return False
    finally:
        os.close(fd)
