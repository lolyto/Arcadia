"""Modo de energía en equipos con batería (p. ej. Legion Go S). Lo aplica el servicio
arcadia-botones (root); la interfaz lo elige en Ajustes y en las opciones de cada juego."""
import glob
import os
import subprocess

MODOS = [
    ("ahorro", "Ahorro de batería"),
    ("equilibrado", "Equilibrado"),
    ("maximo", "Máximo rendimiento"),
]
NOMBRES = dict(MODOS)
DEF = "equilibrado"

# modo -> (preferencia del procesador, turbo, nivel de la gráfica AMD)
_VALORES = {
    "ahorro": ("power", "0", "low"),
    "equilibrado": ("balance_performance", "1", "auto"),
    "maximo": ("performance", "1", "auto"),
}


# perfil de plataforma del firmware (en la Legion Go S lo da lenovo-wmi-gamezone, kernel ≥ 6.17;
# es lo que fija los vatios del procesador): el primero que exista de cada lista
_PERFILES = {
    "ahorro": ("low-power", "quiet", "cool"),
    "equilibrado": ("balanced",),
    "maximo": ("performance", "balanced-performance"),
}
# vatios con ryzenadj (procesadores AMD móviles), en mW: (sostenido, lento, pico)
RYZENADJ = "/usr/local/bin/ryzenadj"
_VATIOS = {
    "ahorro": (8000, 8000, 10000),
    "equilibrado": (15000, 15000, 20000),
    "maximo": (25000, 25000, 30000),
}


def _rutas_perfil():
    return glob.glob("/sys/class/platform-profile/*/profile") or \
        [r for r in ["/sys/firmware/acpi/platform_profile"] if os.path.exists(r)]


def perfil_plataforma(modo):
    """Pone el perfil de plataforma. Devuelve el que quedó o None si no hay."""
    puesto = None
    for r in _rutas_perfil():
        d = os.path.dirname(r)
        opciones = os.path.join(d, "choices") if r.endswith("/profile") else r + "_choices"
        try:
            with open(opciones) as f:
                hay = f.read().split()
        except OSError:
            continue
        for p in _PERFILES.get(modo, ()):
            if p in hay:
                if _escribir(r, p):
                    puesto = p
                break
    return puesto


def vatios(modo):
    """Límites de potencia con ryzenadj, si está instalado. Devuelve True si los aplicó."""
    if not os.access(RYZENADJ, os.X_OK) or modo not in _VATIOS:
        return False
    stapm, lento, pico = _VATIOS[modo]
    try:
        r = subprocess.run([RYZENADJ, "--stapm-limit=%d" % stapm, "--slow-limit=%d" % lento,
                            "--fast-limit=%d" % pico, "--tctl-temp=90"],
                           capture_output=True, text=True, timeout=10)
        return "Successfully set stapm_limit" in r.stdout
    except (OSError, subprocess.SubprocessError):
        return False


def _escribir(ruta, valor):
    try:
        with open(ruta, "w") as f:
            f.write(valor)
        return True
    except OSError:
        return False


def aplicar(modo):
    """Necesita root. Devuelve True si pudo cambiar algo."""
    epp, turbo, gpu = _VALORES.get(modo, _VALORES[DEF])
    ok = False
    for r in glob.glob("/sys/devices/system/cpu/cpufreq/boost") + \
            glob.glob("/sys/devices/system/cpu/cpufreq/policy*/boost"):
        ok |= _escribir(r, turbo)
    for r in glob.glob("/sys/devices/system/cpu/cpufreq/policy*/energy_performance_preference"):
        ok |= _escribir(r, epp)
    for r in glob.glob("/sys/class/drm/card*/device/power_dpm_force_performance_level"):
        ok |= _escribir(r, gpu)
    ok |= bool(perfil_plataforma(modo))  # primero el perfil: el firmware fija sus vatios
    ok |= vatios(modo)                   # y después ryzenadj los ajusta
    return ok
