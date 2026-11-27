"""Hookshot: port nativo (recompilación) del Ocarina of Time de Switch 2 (github.com/notquiteog/Hookshot).

El AppImage se descarga y se extrae en ~/.local/share/arcadia/hookshot/app; con él se «arma» el juego
desde el .nup del usuario (roms/switch2, title id 0400486024dec000, actualización v131072) en
~/.local/share/arcadia/hookshot/juego. Cuando el juego está armado, Arcadia abre Ocarina of Time con
Hookshot en vez de con Fritchii (se puede volver a Fritchii en las opciones del juego).

Armar a mano (por SSH, como player1; tarda y ocupa varias decenas de GB):
  ~/.local/share/arcadia/hookshot/app/AppRun --cli --nup <juego.nup> \\
      --out ~/.local/share/arcadia/hookshot/juego --language es-419 --jobs 4
"""
import os

from .sistemas import DATOS

DIR = os.path.join(DATOS, "hookshot")
APP = os.path.join(DIR, "app")
JUEGO = os.path.join(DIR, "juego")
TITLE_ID = "0400486024dec000"


def es_juego(juego):
    """¿Es el Ocarina of Time de Switch 2 que Hookshot sabe correr?"""
    return juego.sistema.id == "switch2" and TITLE_ID in juego.archivo.lower()


def ejecutable():
    for p in (os.path.join(JUEGO, "bin", "hookshot"), os.path.join(JUEGO, "hookshot")):
        if os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    return None


def listo():
    """El juego ya está armado."""
    return os.path.isfile(os.path.join(JUEGO, "image.bin")) and ejecutable() is not None


OPCIONES = os.path.join(JUEGO, "hookshot_options.ini")
# Output resolution de Hookshot (output_res= en hookshot_options.ini): el tamaño al que dibuja el juego.
RESOLUCIONES = [("1280x720", "720p (1280x720)"), ("1600x900", "900p (1600x900)"),
                ("1920x1080", "1080p (1920x1080)"), ("2048x1152", "Original (2048x1152)")]


def resolucion():
    """La resolución guardada en hookshot_options.ini (la original si no hay)."""
    try:
        with open(OPCIONES) as f:
            for linea in f:
                if linea.startswith("output_res="):
                    return linea.split("=", 1)[1].strip()
    except OSError:
        pass
    return "2048x1152"


def nombre_resolucion(r):
    return dict(RESOLUCIONES).get(r, r)


def poner_resolucion(r):
    """Escribe output_res= (Hookshot lo lee al arrancar; hay que cambiarlo con el juego cerrado,
    porque Hookshot vuelve a guardar sus opciones al salir)."""
    try:
        with open(OPCIONES) as f:
            lineas = f.readlines()
    except OSError:
        lineas = []
    lineas = [l for l in lineas if not l.startswith("output_res=")]
    lineas.insert(0, "output_res=%s\n" % r)
    tmp = OPCIONES + ".tmp"
    with open(tmp, "w") as f:
        f.writelines(lineas)
    os.replace(tmp, OPCIONES)


def comando():
    """Como el hookshot-launch del AppImage: desde la carpeta del juego, sin buscar actualizaciones,
    en pantalla completa. La primera vez (sin hookshot_options.ini) arranca con el preset mínimo, el
    adecuado para una gráfica integrada."""
    env = ["HOS_FULLSCREEN=1", "HOOKSHOT_NO_UPDATE_CHECK=1"]
    if not os.path.isfile(os.path.join(JUEGO, "hookshot_options.ini")):
        env.append("RX_VK_LOW_SPEC=1")
    rel = os.path.relpath(ejecutable(), JUEGO)
    # el proceso queda con el nombre «hookshot» (exec): arcadia-botones lo reconoce para Select + Start
    return ["env"] + env + ["sh", "-c", 'cd "$1" && exec ./"$2"', "hookshot", JUEGO, rel]
