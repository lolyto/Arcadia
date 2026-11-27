"""Nintendo Switch con Ryubing (continuación de Ryujinx), programa aparte de RetroArch.

Se instala con «arcadia-switch» en /opt/ryujinx. Antes de cada juego se ajusta su
Config.json: Vulkan u OpenGL según la tarjeta gráfica, pantalla completa, sin
diálogos ni avisos de actualización, idioma español y el mando conectado como jugador 1.
Las claves (prod.keys) salen de la consola del propio usuario y se suben al panel web;
quedan en ~/bios/switch y se enlazan a la carpeta de sistema de Ryujinx.
"""
import json
import os

from .sistemas import BIOS, HOME

PROGRAMA = "/opt/ryujinx/Ryujinx"  # el de «arcadia-switch»; programa() da el que está en uso
DIR_RYU = os.path.join(HOME, ".config", "Ryujinx")
CONFIG = os.path.join(DIR_RYU, "Config.json")
BIOS_SW = os.path.join(BIOS, "switch")
CLAVES = ("prod.keys", "title.keys")

AJUSTES = {
    "start_fullscreen": True,
    "show_confirm_exit": False,
    "show_console": False,
    "show_title_bar": False,
    "hide_cursor": 2,                 # siempre
    "check_updates_on_start": False,
    "update_checker_type": "Off",
    "enable_discord_integration": False,
    "docked_mode": True,
    "res_scale": 1,
    "enable_shader_cache": True,
    "enable_ptc": True,
    "audio_backend": "SDL2",
    "system_language": "LatinAmericanSpanish",
    "language_code": "es_ES",
    "match_system_time": True,
    "skip_user_profiles": True,
    "enable_keyboard": False,
    "enable_mouse": False,
}

ASPECTO = {"normal": "Fixed16x9", "estirada": "Stretched", "completa": "Stretched"}


def backend():
    """Vulkan con gráficos AMD o NVIDIA; OpenGL con Intel (el Vulkan de Intel antiguo, «hasvk»,
    está incompleto)."""
    import glob
    for v in glob.glob("/sys/class/drm/card*/device/vendor"):
        try:
            with open(v) as f:
                if f.read().strip() in ("0x1002", "0x10de"):
                    return "Vulkan"
        except OSError:
            pass
    return "OpenGl"


def programa():
    """Ejecutable en uso: el actualizado desde Ajustes → Ryubing o, si no hay, el de /opt."""
    from . import ryubing
    return ryubing.programa()


def instalado():
    p = programa()
    return os.path.isfile(p) and os.access(p, os.X_OK)


def id_ryujinx(guid_sdl):
    """GUID SDL (32 hex) -> id de mando de Ryujinx: «0-» + Guid de .NET con los 4 primeros
    caracteres (la parte CRC) en cero, igual que hace Ryujinx para que el id sea estable."""
    b = bytes.fromhex(guid_sdl)
    if len(b) != 16:
        return None
    s = "%s-%s-%s-%s-%s" % (b[3::-1].hex(), b[5:3:-1].hex(), b[7:5:-1].hex(), b[8:10].hex(), b[10:].hex())
    return "0-0000" + s[4:]


def config_mando(guid_sdl):
    """Mando estilo Xbox como Pro Controller, con los botones en la posición de Nintendo
    (A a la derecha): A<-B, B<-A, X<-Y, Y<-X."""
    return {
        "left_joycon_stick": {"joystick": "Left", "invert_stick_x": False, "invert_stick_y": False,
                              "rotate90_cw": False, "stick_button": "LeftStick"},
        "right_joycon_stick": {"joystick": "Right", "invert_stick_x": False, "invert_stick_y": False,
                               "rotate90_cw": False, "stick_button": "RightStick"},
        "deadzone_left": 0.1, "deadzone_right": 0.1, "range_left": 1.0, "range_right": 1.0,
        "trigger_threshold": 0.5,
        "motion": {"motion_backend": "GamepadDriver", "sensitivity": 100, "gyro_deadzone": 1,
                   "enable_motion": False},
        "rumble": {"strong_rumble": 1.0, "weak_rumble": 1.0, "enable_rumble": True},
        "led": {"enable_led": False, "turn_off_led": False, "use_rainbow": False, "led_color": 0},
        "left_joycon": {"button_minus": "Minus", "button_l": "LeftShoulder", "button_zl": "LeftTrigger",
                        "button_sl": "Unbound", "button_sr": "Unbound", "dpad_up": "DpadUp",
                        "dpad_down": "DpadDown", "dpad_left": "DpadLeft", "dpad_right": "DpadRight"},
        "right_joycon": {"button_plus": "Plus", "button_r": "RightShoulder", "button_zr": "RightTrigger",
                         "button_sl": "Unbound", "button_sr": "Unbound", "button_x": "Y", "button_b": "A",
                         "button_y": "X", "button_a": "B"},
        "version": 1, "backend": "GamepadSDL2", "id": id_ryujinx(guid_sdl), "name": "Mando",
        "controller_type": "ProController", "player_index": "Player1",
    }


def enlazar_claves():
    """~/.config/Ryujinx/system/<clave> -> ~/bios/switch/<clave>."""
    sistema = os.path.join(DIR_RYU, "system")
    os.makedirs(sistema, exist_ok=True)
    os.makedirs(BIOS_SW, exist_ok=True)
    for n in CLAVES:
        origen, enlace = os.path.join(BIOS_SW, n), os.path.join(sistema, n)
        if os.path.isfile(origen) and not os.path.islink(enlace):
            if os.path.exists(enlace):
                os.replace(enlace, enlace + ".antes")
            os.symlink(origen, enlace)


REGISTRADOS = os.path.join(DIR_RYU, "bis", "system", "Contents", "registered")
INFO_FIRMWARE = os.path.join(BIOS_SW, "firmware.json")


def instalar_firmware(zip_ruta):
    """Instala el firmware (zip con los .nca volcados de la propia Switch) como lo hace Ryujinx:
    cada «<id>.nca» (o «<id>.cnmt.nca») queda como registered/<id>.nca/00. Devuelve cuántos instaló."""
    import re
    import shutil
    import zipfile
    tmp = REGISTRADOS + ".nuevo"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    n = 0
    with zipfile.ZipFile(zip_ruta) as z:
        for info in z.infolist():
            nombre = info.filename.replace("\\", "/")
            if nombre.endswith("/00"):  # zip de carpetas «x.nca/00»
                nombre = nombre[:-3]
            base = os.path.basename(nombre)
            if info.is_dir() or not base.lower().endswith(".nca"):
                continue
            destino = os.path.join(tmp, base.split(".")[0] + ".nca")
            os.makedirs(destino, exist_ok=True)
            with z.open(info) as src, open(os.path.join(destino, "00"), "wb") as dst:
                shutil.copyfileobj(src, dst, 1024 * 1024)
            n += 1
    if not n:
        shutil.rmtree(tmp, ignore_errors=True)
        raise ValueError("El zip no tiene archivos .nca de firmware")
    shutil.rmtree(REGISTRADOS, ignore_errors=True)
    os.makedirs(os.path.dirname(REGISTRADOS), exist_ok=True)
    os.replace(tmp, REGISTRADOS)
    m = re.search(r"(\d+\.\d+(?:\.\d+)?)", os.path.basename(zip_ruta))
    with open(INFO_FIRMWARE, "w") as f:
        json.dump({"version": m.group(1) if m else "", "archivos": n,
                   "zip": os.path.basename(zip_ruta)}, f)
    return n


def firmware():
    """{'version', 'archivos'} del firmware instalado, o None."""
    if not os.path.isdir(REGISTRADOS) or not os.listdir(REGISTRADOS):
        return None
    try:
        with open(INFO_FIRMWARE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"version": "", "archivos": len(os.listdir(REGISTRADOS))}


def hay_claves():
    return os.path.isfile(os.path.join(BIOS_SW, "prod.keys"))


def zip_de_claves(zip_ruta):
    import zipfile
    try:
        with zipfile.ZipFile(zip_ruta) as z:
            return any(os.path.basename(n).lower() == "prod.keys" for n in z.namelist())
    except (OSError, zipfile.BadZipFile):
        return False


def generacion_claves(ruta=None):
    """Generación más alta de master_key en prod.keys (p. ej. 0x15), o -1."""
    import re
    try:
        with open(ruta or os.path.join(BIOS_SW, "prod.keys"), encoding="utf-8", errors="ignore") as f:
            gens = [int(g, 16) for g in re.findall(r"^\s*master_key_([0-9a-fA-F]{2})\s*=", f.read(), re.M)]
    except OSError:
        return -1
    return max(gens, default=-1)


def instalar_claves(zip_ruta):
    """Saca prod.keys / title.keys de un zip a ~/bios/switch (las anteriores quedan como *.anterior).
    Devuelve los nombres instalados."""
    import zipfile
    os.makedirs(BIOS_SW, exist_ok=True)
    hechas = []
    with zipfile.ZipFile(zip_ruta) as z:
        for info in z.infolist():
            base = os.path.basename(info.filename.replace("\\", "/")).lower()
            if base not in CLAVES or info.is_dir():
                continue
            destino = os.path.join(BIOS_SW, base)
            tmp = destino + ".nuevo"
            with open(tmp, "wb") as f:
                f.write(z.read(info))
            if os.path.isfile(destino):
                os.replace(destino, destino + ".anterior")
            os.replace(tmp, destino)
            hechas.append(base)
    if "prod.keys" not in hechas:
        raise ValueError("El zip no tiene prod.keys")
    enlazar_claves()
    return hechas


def configurar(formato="normal", guids=()):
    """Ajusta Config.json (si Ryujinx ya lo creó) y enlaza las claves."""
    enlazar_claves()
    try:
        with open(CONFIG) as f:
            c = json.load(f)
    except (OSError, ValueError):
        return False
    c.update(AJUSTES)
    from . import pantallas
    c["docked_mode"] = pantallas.modo_dock()  # en la tele: dock; en la pantalla de la consola: portátil
    c["graphics_backend"] = backend()
    c["aspect_ratio"] = ASPECTO.get(formato, "Fixed16x9")
    guids = [g for g in guids if g and id_ryujinx(g)]
    if guids:
        c["input_config"] = [config_mando(guids[0])]
    tmp = CONFIG + ".tmp"
    with open(tmp, "w") as f:
        json.dump(c, f, indent=2)
    os.replace(tmp, CONFIG)
    return True
