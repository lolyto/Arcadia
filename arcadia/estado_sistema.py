"""Recuerda el volumen, el brillo, el Wi-Fi y el Bluetooth elegidos en Arcadia y los vuelve a
aplicar al arrancar. Linux no siempre los conserva (el Bluetooth vuelve a encenderse solo y el
brillo solo se guarda si el equipo se apaga de forma normal).

Se guardan en ~/.local/share/arcadia/sistema.json, aparte de datos.json.
"""
import json
import os
import subprocess
import threading
import time

from .sistemas import DATOS

RUTA = os.path.join(DATOS, "sistema.json")
_lock = threading.Lock()
_valores = None
_temporizador = None


def _cargar():
    global _valores
    if _valores is None:
        try:
            with open(RUTA, encoding="utf-8") as f:
                _valores = dict(json.load(f))
        except (OSError, ValueError, TypeError):
            _valores = {}
    return _valores


def guardar_ahora():
    """Escribe en el disco y fuerza la escritura (fsync) para que sobreviva a un apagado brusco."""
    with _lock:
        datos = dict(_cargar())
    try:
        os.makedirs(DATOS, exist_ok=True)
        tmp = RUTA + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(datos, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, RUTA)
    except OSError:
        pass


def recordar(**cambios):
    """Anota valores (volumen=60, mudo=False, brillo=40, wifi=True, bt=False). Agrupa los cambios
    seguidos (p. ej. al arrastrar una barra) y los escribe medio segundo después."""
    global _temporizador
    with _lock:
        v = _cargar()
        if all(v.get(k) == x for k, x in cambios.items()):
            return
        v.update(cambios)
        if _temporizador:
            _temporizador.cancel()
        _temporizador = threading.Timer(0.5, guardar_ahora)
        _temporizador.daemon = True
        _temporizador.start()


def _reintentar(fn, segundos):
    """Repite fn() hasta que devuelva True o pase el tiempo (al arrancar, el sonido y el
    Bluetooth pueden tardar unos segundos en estar listos)."""
    fin = time.monotonic() + segundos
    while time.monotonic() < fin:
        try:
            if fn():
                return True
        except Exception:
            pass
        time.sleep(2)
    return False


def _wpctl(*args):
    return subprocess.run(["wpctl"] + list(args), capture_output=True, text=True, timeout=5)


def restaurar():
    """Aplica los valores guardados. Se ejecuta en segundo plano al abrir la interfaz."""
    from . import red
    with _lock:
        v = dict(_cargar())
    if "brillo" in v:
        try:
            subprocess.run(["sudo", "-n", "/usr/local/bin/arcadia-brillo", str(int(v["brillo"]))],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    hilos = []
    if "volumen" in v or "mudo" in v:
        def sonido():
            if _wpctl("get-volume", "@DEFAULT_AUDIO_SINK@").returncode != 0:
                return False
            if "volumen" in v:
                _wpctl("set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", "%.2f" % (int(v["volumen"]) / 100))
            if "mudo" in v:
                _wpctl("set-mute", "@DEFAULT_AUDIO_SINK@", "1" if v["mudo"] else "0")
            return True
        hilos.append(lambda: _reintentar(sonido, 30))
    if "wifi" in v:
        def wifi():
            if red.wifi_encendido() != bool(v["wifi"]):
                red.wifi_encender(bool(v["wifi"]), recordar_estado=False)
            return True
        hilos.append(lambda: _reintentar(wifi, 30))
    if "bt" in v:
        def bt():
            if not red.bt_disponible():
                return False
            if red.bt_encendido() != bool(v["bt"]):
                red.bt_encender(bool(v["bt"]), recordar_estado=False)
                return red.bt_encendido() == bool(v["bt"])
            return True
        hilos.append(lambda: _reintentar(bt, 40))
    for fn in hilos:
        threading.Thread(target=fn, daemon=True).start()
