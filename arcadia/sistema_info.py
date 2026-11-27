"""Información del equipo: IP, espacio libre, núcleos instalados."""
import os
import shutil
import subprocess

from .sistemas import SISTEMAS, ROMS


def ip_local():
    try:
        out = subprocess.run(["hostname", "-I"], capture_output=True, text=True, timeout=2).stdout
        for ip in out.split():
            if "." in ip and not ip.startswith("127."):
                return ip
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def espacio_libre():
    try:
        u = shutil.disk_usage(ROMS if os.path.isdir(ROMS) else os.path.expanduser("~"))
        return u.free, u.total
    except OSError:
        return 0, 0


def formato_bytes(n):
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            return ("%.0f %s" if u in ("B", "KB") else "%.1f %s") % (n, u)
        n /= 1024.0


def _interfaz_por_defecto():
    try:
        with open("/proc/net/route") as f:
            for linea in f.readlines()[1:]:
                p = linea.split()
                if len(p) > 2 and p[1] == "00000000":
                    return p[0]
    except OSError:
        pass
    return None


def bateria():
    """Batería del propio equipo: {'nivel': 0-100, 'cargando': bool} o None si no tiene
    (se ignoran las baterías de mandos y auriculares, que el kernel marca con scope=Device)."""
    base = "/sys/class/power_supply"
    try:
        nombres = sorted(os.listdir(base))
    except OSError:
        return None

    def leer(n, campo):
        try:
            with open(os.path.join(base, n, campo)) as f:
                return f.read().strip()
        except OSError:
            return ""
    for n in nombres:
        if leer(n, "type") != "Battery" or leer(n, "scope") == "Device":
            continue
        try:
            nivel = int(leer(n, "capacity"))
        except ValueError:
            continue
        estado = leer(n, "status")
        enchufado = any(leer(a, "type") in ("Mains", "USB") and leer(a, "online") == "1" for a in nombres)
        return {"nivel": max(0, min(100, nivel)),
                "cargando": estado == "Charging" or (enchufado and estado in ("Full", "Not charging"))}
    return None


def estado_conexiones():
    """{'red': 'wifi'|'cable'|None, 'senal': 0-3, 'bt': None|'encendido'|'conectado', 'bateria': ...}."""
    res = {"red": None, "senal": 0, "bt": None, "bateria": bateria()}
    iface = _interfaz_por_defecto()
    if iface:
        if iface.startswith("wl"):
            res["red"] = "wifi"
            try:
                with open("/proc/net/wireless") as f:
                    for linea in f.readlines()[2:]:
                        p = linea.split()
                        if p and p[0].rstrip(":") == iface:
                            calidad = float(p[2].rstrip(".")) / 70.0
                            res["senal"] = 3 if calidad > 0.6 else 2 if calidad > 0.35 else 1
            except (OSError, ValueError, IndexError):
                res["senal"] = 2
        else:
            res["red"] = "cable"
    try:
        show = subprocess.run(["bluetoothctl", "show"], capture_output=True, text=True, timeout=4).stdout
        if "Powered: yes" in show:
            con = subprocess.run(["bluetoothctl", "devices", "Connected"], capture_output=True, text=True,
                                 timeout=4).stdout
            res["bt"] = "conectado" if "Device " in con else "encendido"
    except (OSError, subprocess.SubprocessError):
        pass
    return res


def nucleos_faltantes():
    return sorted({s.nucleo for s in SISTEMAS if not s.ruta_nucleo()})
