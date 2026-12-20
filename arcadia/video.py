"""Filtros de imagen (shaders GLSL de libretro) y resolución interna de las consolas 3D."""
import os

from .sistemas import RA_DIR, CACHE

SHADERS = os.path.join(RA_DIR, "shaders")
OPCIONES_NUCLEO = os.path.join(RA_DIR, "retroarch-core-options.cfg")

# id -> (nombre visible, preset genérico)
FILTROS = [
    ("auto", "Automático", None),
    ("crt", "Televisor CRT", "crt/crt-easymode.glslp"),
    ("lcd", "Pantalla LCD", "handheld/lcd-grid-v2.glslp"),
    ("scan", "Líneas de escaneo", "interpolation/sharp-bilinear-scanlines.glslp"),
    ("nitido", "Píxeles nítidos", "interpolation/sharp-bilinear-simple.glslp"),
    ("xbrz", "Suavizado HD (xBRZ)", "xbrz/xbrz-freescale.glslp"),
    ("ninguno", "Sin filtro", None),
]
NOMBRES = {f[0]: f[1] for f in FILTROS}

# Pantallas LCD con la corrección de color de cada portátil
LCD_COLOR = {
    "gba": "handheld/lcd-grid-v2-gba-color.glslp",
    "gbc": "handheld/lcd-grid-v2-gbc-color.glslp",
    "nds": "handheld/lcd-grid-v2-nds-color.glslp",
    "psp": "handheld/lcd-grid-v2-psp-color.glslp",
}
PORTATILES = {"gb", "gbc", "gba", "gamegear", "lynx", "ngp", "wonderswan", "nds", "psp"}

# Filtro automático por consola
AUTO = {
    "psx": "crt/zfast-crt.glslp",       # liviano, se ve bien con la resolución nativa de PS1
    "n64": "nitido",                     # se usa con resolución aumentada
    "dreamcast": None,                   # ya es alta resolución
    "psp": None,
    "ps2": None,                         # sin filtro: el equipo ya va al límite
    "3ds": None,
    "nds": "lcd",
}

SOLO_CRUCETA = {"nes", "snes", "gb", "gbc", "gba", "nds", "mastersystem", "megadrive", "gamegear",
                "segacd", "sega32x", "pcengine", "atari2600", "atari7800", "lynx", "ngp", "wonderswan",
                "arcade", "mame", "msx", "msx2"}

RESOLUCIONES = [("1", "Nativa"), ("2", "2x"), ("3", "3x")]
NUCLEO_RES = {
    "1": {"mupen64plus-EnableNativeResFactor": "0", "reicast_internal_resolution": "640x480",
          "ppsspp_internal_resolution": "480x272", "pcsx2_upscale_multiplier": "1x (Native)"},
    "2": {"mupen64plus-EnableNativeResFactor": "2", "reicast_internal_resolution": "1280x960",
          "ppsspp_internal_resolution": "960x544", "pcsx2_upscale_multiplier": "2x"},
    "3": {"mupen64plus-EnableNativeResFactor": "3", "reicast_internal_resolution": "1920x1440",
          "ppsspp_internal_resolution": "1440x816", "pcsx2_upscale_multiplier": "3x"},
}


def equipo_modesto():
    """CPU de 2 núcleos o menos (p. ej. el Celeron del NUC): la PS2 ya va al límite en nativa."""
    return (os.cpu_count() or 1) <= 2


# Formato de pantalla: id -> (nombre visible, aspect_ratio_index de RetroArch)
FORMATOS = [
    ("normal", "Normal (proporción original)", "22"),   # la que indica el núcleo (4:3 en casi todas)
    ("estirada", "Estirada (16:9)", "1"),                # llena un televisor panorámico
    ("completa", "Pantalla completa", "24"),              # «Full» de RetroArch: toda la pantalla
]                                                        # (también la 16:10 de la Legion Go S)
NOMBRES_FORMATO = {"normal": "Normal", "estirada": "Estirada", "completa": "Pantalla completa"}
ASPECTO_COMPLETO = "24"  # aspect_ratio_index «Full» de RetroArch: ocupa toda la pantalla

# Pantallas de 3DS: id -> (nombre visible, citra_layout_option). El núcleo solo permite cambiar
# esto al iniciar el juego; durante el juego, L3 intercambia las pantallas.
PANTALLAS_3DS = [
    ("dos", "Las dos (arriba y abajo)", "Default Top-Bottom Screen"),
    ("principal", "Solo la principal", "Single Screen Only"),
    ("grande", "Principal grande y táctil pequeña", "Large Screen, Small Screen"),
    ("lado", "Una al lado de la otra", "Side by Side"),
]
NOMBRES_PANTALLAS_3DS = {p[0]: p[1] for p in PANTALLAS_3DS}


def _preset_de(filtro, sistema_id):
    if filtro == "lcd" and sistema_id in LCD_COLOR:
        return LCD_COLOR[sistema_id]
    for fid, _, preset in FILTROS:
        if fid == filtro:
            return preset
    return None


def preset(filtro, sistema_id):
    """Ruta absoluta del preset a usar, o None para no aplicar filtro."""
    if filtro == "ninguno":
        return None
    if filtro == "auto":
        if sistema_id in AUTO:
            v = AUTO[sistema_id]
            if v is None:
                return None
            rel = _preset_de(v, sistema_id) if "/" not in v else v
        elif sistema_id in PORTATILES:
            rel = _preset_de("lcd", sistema_id)
        else:
            rel = _preset_de("crt", sistema_id)
    else:
        rel = _preset_de(filtro, sistema_id)
    if not rel:
        return None
    ruta = os.path.join(SHADERS, rel)
    return ruta if os.path.isfile(ruta) else None


def preparar(sistema_id, filtro, resolucion, formato="normal", pantallas_3ds="dos", cargar_auto=False):
    """Escribe la configuración de este lanzamiento. Devuelve (archivo_cfg_extra, preset_o_None)."""
    os.makedirs(CACHE, exist_ok=True)
    p = preset(filtro, sistema_id)
    indice = dict((f[0], f[2]) for f in FORMATOS).get(formato, "22")
    if sistema_id == "ps2" and formato == "estirada":
        indice = ASPECTO_COMPLETO  # llena toda la pantalla, también la 16:10 de la Legion Go S
    extra = os.path.join(CACHE, "lanzamiento.cfg")
    with open(extra, "w") as f:
        f.write('video_shader_enable = "%s"\n' % ("true" if p else "false"))
        f.write('aspect_ratio_index = "%s"\n' % indice)
        f.write('video_aspect_ratio_auto = "false"\n')
        f.write('video_scale_integer = "false"\n')
        f.write('global_core_options = "true"\n')
        f.write('core_options_path = "%s"\n' % OPCIONES_NUCLEO)
        # continuar una partida guardada: RetroArch carga <juego>.state.auto al iniciar
        f.write('savestate_auto_load = "%s"\n' % ("true" if cargar_auto else "false"))
        # consolas sin palanca analógica: la palanca izquierda también mueve como la cruceta
        modo = "1" if sistema_id in SOLO_CRUCETA else "0"
        for jugador in range(1, 5):
            f.write('input_player%d_analog_dpad_mode = "%s"\n' % (jugador, modo))
        # la palanca como cruceta cuenta a partir de este recorrido: con 0,5 (el de RetroArch) había que
        # empujarla hasta la mitad y se sentía con retraso frente a la cruceta (1943 con un GameSir)
        f.write('input_axis_threshold = "%s"\n' % ("0.300000" if modo == "1" else "0.500000"))
    opciones = dict(NUCLEO_RES.get(resolucion, NUCLEO_RES["2"]))
    if sistema_id == "3ds":
        layout = dict((x[0], x[2]) for x in PANTALLAS_3DS).get(pantallas_3ds, PANTALLAS_3DS[0][2])
        opciones["citra_layout_option"] = layout
        opciones["citra_swap_screen"] = "Top"  # empezar siempre con la pantalla principal
        opciones["citra_swap_screen_mode"] = "Toggle"
        # idioma de la consola: los juegos de 3DS eligen su idioma según este (Citra trae English)
        opciones["citra_language"] = "Spanish"
    if sistema_id == "ps2":
        if equipo_modesto():
            opciones["pcsx2_upscale_multiplier"] = "1x (Native)"
            opciones["pcsx2_anisotropic_filtering"] = "disabled"
        else:
            # texturas nítidas en el suelo y las paredes lejanas (casi no cuesta en la GPU)
            opciones["pcsx2_anisotropic_filtering"] = "16x"
        # formato estirado: parches de pantalla panorámica del propio núcleo (en los juegos que
        # los tienen se ve más escena en lugar de estirarse)
        opciones["pcsx2_widescreen_hint"] = ("enabled (16:9)" if formato in ("estirada", "completa")
                                             else "disabled")
    escribir_opciones(opciones)
    return extra, p


def escribir_opciones(valores):
    """Actualiza retroarch-core-options.cfg conservando las demás opciones."""
    lineas, vistos = [], set()
    try:
        with open(OPCIONES_NUCLEO) as f:
            for linea in f:
                k = linea.split("=", 1)[0].strip()
                if k in valores:
                    lineas.append('%s = "%s"\n' % (k, valores[k]))
                    vistos.add(k)
                else:
                    lineas.append(linea if linea.endswith("\n") else linea + "\n")
    except OSError:
        pass
    for k, v in valores.items():
        if k not in vistos:
            lineas.append('%s = "%s"\n' % (k, v))
    os.makedirs(os.path.dirname(OPCIONES_NUCLEO), exist_ok=True)
    tmp = OPCIONES_NUCLEO + ".tmp"
    with open(tmp, "w") as f:
        f.writelines(lineas)
    os.replace(tmp, OPCIONES_NUCLEO)
