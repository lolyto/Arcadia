"""Steam en modo juego (gamescope, como SteamOS) para los juegos de Steam de la biblioteca de Arcadia.

La interfaz de Arcadia anota el juego en ~/.cache/arcadia/modo-juego y se cierra (código 43); el
.bash_profile abre arcadia-steam-juego <appid>, que arranca gamescope con Steam y el juego, y en paralelo
«python3 -m arcadia.modo_juego vigilar <appid>»: cuenta el tiempo jugado y, cuando el juego se cierra,
cierra Steam para volver a Arcadia. Al volver a abrirse, la interfaz registra la partida (pendiente()).
"""
import json
import os
import subprocess
import sys
import time

from .sistemas import CACHE

MARCA = os.path.join(CACHE, "modo-juego")
JUGADO = os.path.join(CACHE, "steam-jugado.json")


def pedir(appid=None):
    """Lo que debe abrir el .bash_profile al cerrarse la interfaz: Steam solo o un juego."""
    os.makedirs(CACHE, exist_ok=True)
    with open(MARCA, "w") as f:
        f.write((str(appid) if appid else "") + "\n")


def pendiente():
    """(clave, segundos) de la última partida en modo juego, una sola vez; o None."""
    try:
        with open(JUGADO) as f:
            d = json.load(f)
        os.remove(JUGADO)
        return d.get("clave"), float(d.get("segundos", 0))
    except (OSError, ValueError, AttributeError):
        return None


def _reposo_total():
    try:
        with open("/run/arcadia/reposo_total") as f:
            return float(f.read().strip() or 0)
    except (OSError, ValueError):
        return 0.0


def _anotar(appid, segundos):
    tmp = JUGADO + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"clave": "steam/" + appid, "segundos": int(segundos)}, f)
    os.replace(tmp, JUGADO)


def _steam_vivo():
    return subprocess.run(["pgrep", "-u", str(os.getuid()), "-x", "steam"],
                          stdout=subprocess.DEVNULL).returncode == 0


def vigilar(appid):
    """Mientras dura la sesión de gamescope: tiempo jugado y, al cerrar el juego, cerrar Steam."""
    from .steam import juego_abierto
    jugado = 0.0
    t_ini = visto = None
    reposo_ini = 0.0
    inicio = time.time()
    while True:
        time.sleep(1)
        if time.time() - inicio > 20 and not _steam_vivo():
            break  # Steam se cerró (Cambiar a escritorio, Select + Start...)
        ahora = time.time()
        if juego_abierto(appid):
            if t_ini is None:
                t_ini, reposo_ini = ahora, _reposo_total()
            visto = ahora
            _anotar(appid, jugado + max(0.0, ahora - t_ini - max(0.0, _reposo_total() - reposo_ini)))
        elif t_ini is not None and ahora - visto > 6:
            # el juego terminó (con margen por si se reinicia, p. ej. tras un lanzador): volver a Arcadia
            if visto - t_ini < 20:
                # algo de Steam de pocos segundos, no el juego: seguir esperando con Steam abierto
                t_ini = visto = None
                continue
            jugado += max(0.0, visto - t_ini - max(0.0, _reposo_total() - reposo_ini))
            _anotar(appid, jugado)
            t_ini = None
            subprocess.run(["steam", "-shutdown"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=30)
            break
        # (si el juego tarda, p. ej. procesando shaders, se sigue esperando mientras Steam esté abierto)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "vigilar":
        try:
            vigilar(sys.argv[2])
        except (OSError, subprocess.SubprocessError):
            pass
