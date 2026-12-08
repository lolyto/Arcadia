"""Hookshot: port nativo (recompilación) del Ocarina of Time de Switch 2 (github.com/notquiteog/Hookshot).

El AppImage se descarga y se extrae en ~/.local/share/arcadia/hookshot/app; con él se «arma» el juego
desde el .nup del usuario (roms/switch2, title id 0400486024dec000, actualización v131072) en
~/.local/share/arcadia/hookshot/juego. Cuando el juego está armado, Arcadia abre Ocarina of Time con
Hookshot en vez de con Fritchii (se puede volver a Fritchii en las opciones del juego).

Armar a mano (por SSH, como player1; tarda y ocupa varias decenas de GB):
  ~/.local/share/arcadia/hookshot/app/AppRun --cli --nup <juego.nup> \\
      --out ~/.local/share/arcadia/hookshot/juego --language es-419 --jobs 4

Actualizar (Ajustes → Hookshot, o «arcadia-hookshot» por SSH): solo versiones estables (releases/latest de
GitHub, que no incluye las «rc»). Se baja el AppImage nuevo, se comprueba su sha256, se extrae en
versiones/<versión> («app» pasa a ser un enlace a ella; se conserva la anterior) y se vuelve a armar el
juego con «--update», como el botón Update de Hookshot: conserva partidas (~/.local/share/hookshot),
hookshot_options.ini, hookshot_env.txt e idioma, y no necesita el .nup. El armado corre en segundo plano
(horas: compila y vuelve a preparar los shaders); mientras dura, el juego no se abre y la consola no se
suspende sola (arcadia-botones mira armando()).
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.request

from .sistemas import DATOS, HOME, ROMS

DIR = os.path.join(DATOS, "hookshot")
APP = os.path.join(DIR, "app")
JUEGO = os.path.join(DIR, "juego")
VERSIONES = os.path.join(DIR, "versiones")
TITLE_ID = "0400486024dec000"

REPO = "notquiteog/Hookshot"
API = "https://api.github.com/repos/%s/releases/latest" % REPO  # «latest» = la última estable (sin rc)
AGENTE = {"User-Agent": "arcadia", "Accept": "application/vnd.github+json"}
PARTIDAS = os.path.join(HOME, ".local", "share", "hookshot")
# armado en segundo plano: pid del proceso, su registro y el código de salida al terminar
ARMANDO = "armando.json"
REGISTRO = "armado.log"
FIN = "armado.fin"


class ErrorHookshot(Exception):
    pass


def es_juego(juego):
    """¿Es el Ocarina of Time de Switch 2 que Hookshot sabe correr?"""
    return juego.sistema.id == "switch2" and TITLE_ID in juego.archivo.lower()


def ejecutable():
    for p in (os.path.join(JUEGO, "bin", "hookshot"), os.path.join(JUEGO, "hookshot")):
        if os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    return None


def listo():
    """El juego ya está armado (y no se está volviendo a armar)."""
    return (os.path.isfile(os.path.join(JUEGO, "image.bin")) and ejecutable() is not None
            and not armando())


# ---------------------------------------------------------------- versión
def instalado():
    return os.path.isfile(os.path.join(APP, "AppRun"))


def version_instalada():
    """Versión del AppImage en uso (su usr/share/hookshot/VERSION, p. ej. «v2.2.0») o None."""
    try:
        with open(os.path.join(APP, "usr", "share", "hookshot", "VERSION"), encoding="utf-8") as f:
            return f.readline().strip() or None
    except OSError:
        return None


def _num(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or ""))


def ultima():
    """Última versión estable: {'version', 'url', 'sha256', 'tam', 'fecha'}."""
    try:
        with urllib.request.urlopen(urllib.request.Request(API, headers=AGENTE), timeout=20) as r:
            rel = json.load(r)
    except (OSError, ValueError) as e:
        raise ErrorHookshot("No se pudo consultar GitHub: %s" % e)
    if rel.get("prerelease") or rel.get("draft"):
        raise ErrorHookshot("GitHub no devolvió una versión estable de Hookshot.")
    for a in rel.get("assets", []):
        if a.get("name", "").endswith("-x86_64.AppImage"):
            dig = a.get("digest") or ""
            return {"version": rel.get("tag_name", ""), "url": a["browser_download_url"],
                    "tam": a.get("size", 0), "sha256": dig[7:] if dig.startswith("sha256:") else None,
                    "fecha": (rel.get("published_at") or "")[:10]}
    raise ErrorHookshot("La última versión de Hookshot no trae AppImage para Linux.")


def hay_actualizacion(info):
    v = version_instalada()
    return not v or _num(info["version"]) > _num(v)


# ---------------------------------------------------------------- armado en segundo plano
def _leer_armando(d=DIR):
    try:
        with open(os.path.join(d, ARMANDO)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def armando(d=DIR):
    """¿Hay un armado de Hookshot en curso? (d: la carpeta de Hookshot; arcadia-botones, que corre como
    root, pasa la de player1)."""
    a = _leer_armando(d)
    if not a or os.path.exists(os.path.join(d, FIN)):
        return False
    try:
        with open("/proc/%d/cmdline" % int(a["pid"]), "rb") as f:
            return b"hookshot" in f.read()
    except (OSError, ValueError, KeyError, TypeError):
        return False


def estado_armado():
    """None si nunca se armó desde Arcadia; si no {'en_curso', 'ok', 'version', 'inicio', 'linea'}."""
    a = _leer_armando()
    if not a:
        return None
    linea = ""
    try:
        with open(os.path.join(DIR, REGISTRO), "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 8192))
            for l in reversed(f.read().decode("utf-8", "replace").replace("\r", "\n").splitlines()):
                if l.strip():
                    linea = l.strip()[-160:]
                    break
    except OSError:
        pass
    codigo = None
    try:
        with open(os.path.join(DIR, FIN)) as f:
            codigo = int(f.read().strip() or "1")
    except (OSError, ValueError):
        pass
    en_curso = armando()
    if not en_curso and codigo is None:
        codigo = 1  # el proceso terminó sin escribir su código (equipo apagado a medias)
    return {"en_curso": en_curso, "ok": codigo == 0, "version": a.get("version"),
            "inicio": a.get("inicio", 0), "linea": linea}


def nup():
    """El .nup de Ocarina of Time en roms/switch2 (para el primer armado) o None."""
    carpeta = os.path.join(ROMS, "switch2")
    try:
        for n in sorted(os.listdir(carpeta)):
            if TITLE_ID in n.lower() and n.lower().endswith(".nup"):
                return os.path.join(carpeta, n)
    except OSError:
        pass
    return None


def armar():
    """Arma el juego en segundo plano: «--update» si ya estaba armado (conserva opciones e idioma),
    si no desde el .nup. No espera: el estado se ve con estado_armado()."""
    if not instalado():
        raise ErrorHookshot("Hookshot no está instalado.")
    if armando():
        raise ErrorHookshot("Ya se está armando el juego.")
    if os.path.isfile(os.path.join(JUEGO, "image.bin")):
        args = ["--update", JUEGO]
    else:
        origen = nup()
        if not origen:
            raise ErrorHookshot("Falta el .nup de Ocarina of Time (title id %s, actualización v131072) "
                                "en roms/switch2." % TITLE_ID)
        args = ["--nup", origen, "--out", JUEGO, "--language", "es-419"]
    if os.path.isdir(PARTIDAS):  # Hookshot recomienda copiar las partidas antes de actualizar
        destino = os.path.join(DIR, "partidas-respaldo")
        shutil.rmtree(destino, ignore_errors=True)
        shutil.copytree(PARTIDAS, destino, symlinks=True)
    for n in (FIN, REGISTRO):
        if os.path.exists(os.path.join(DIR, n)):
            os.remove(os.path.join(DIR, n))
    cmd = [os.path.join(APP, "AppRun"), "--cli"] + args + ["--jobs", "4"]
    inhibir = ["systemd-inhibit", "--what=sleep:idle", "--who=Hookshot", "--why=Armando Ocarina of Time"]
    try:  # solo si polkit lo permite a este usuario (si no, el armado no arrancaría)
        if subprocess.run(inhibir + ["true"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          timeout=15).returncode == 0:
            cmd = inhibir + cmd
    except (OSError, subprocess.TimeoutExpired):
        pass
    # el sh deja el código de salida en armado.fin; el nombre «hookshot» identifica el proceso (armando())
    script = '"$@" > "%s" 2>&1; echo $? > "%s"' % (os.path.join(DIR, REGISTRO), os.path.join(DIR, FIN))
    p = subprocess.Popen(["sh", "-c", script, "hookshot-armar"] + cmd, cwd=DIR, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    threading.Thread(target=p.wait, daemon=True).start()  # sin procesos zombi en la interfaz
    with open(os.path.join(DIR, ARMANDO), "w") as f:
        json.dump({"pid": p.pid, "version": version_instalada(), "inicio": int(time.time())}, f)
    return p.pid


# ---------------------------------------------------------------- instalación
def _descargar(url, destino, progreso=None, texto="Descargando"):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "arcadia"}),
                                timeout=60) as r, open(destino, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        hecho = 0
        while True:
            b = r.read(1024 * 1024)
            if not b:
                break
            f.write(b)
            hecho += len(b)
            if progreso and total:
                progreso("%s… %d %%  (%d de %d MB)" % (texto, hecho * 100 // total, hecho >> 20, total >> 20))


def _sha256(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def _borrar(p):
    if os.path.islink(p) or os.path.isfile(p):
        os.remove(p)
    elif os.path.isdir(p):
        shutil.rmtree(p, ignore_errors=True)


def instalar(progreso=None, appimage=None, rearmar=True):
    """Instala la última versión estable (o el AppImage indicado) y, si el juego ya estaba armado,
    empieza a armarlo de nuevo en segundo plano. Devuelve la versión instalada."""
    if armando():
        raise ErrorHookshot("Se está armando el juego: espera a que termine antes de actualizar.")
    os.makedirs(VERSIONES, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="hookshot-", dir=DIR)
    try:
        if appimage:
            origen = appimage
        else:
            if progreso:
                progreso("Buscando la última versión de Hookshot…")
            info = ultima()
            origen = os.path.join(tmp, "Hookshot.AppImage")
            _descargar(info["url"], origen, progreso, "Descargando Hookshot " + info["version"])
            if info["sha256"]:
                if progreso:
                    progreso("Comprobando la descarga…")
                if _sha256(origen) != info["sha256"]:
                    raise ErrorHookshot("La descarga está dañada (sha256 distinto). Prueba otra vez.")
        if progreso:
            progreso("Extrayendo Hookshot…")
        os.chmod(origen, 0o755)
        r = subprocess.run([os.path.abspath(origen), "--appimage-extract"], cwd=tmp,
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        raiz = os.path.realpath(os.path.join(tmp, "squashfs-root"))
        if r.returncode or not os.path.isfile(os.path.join(raiz, "AppRun")):
            raise ErrorHookshot("El AppImage no tiene el formato esperado. " + (r.stderr or "")[-200:])
        try:
            with open(os.path.join(raiz, "usr", "share", "hookshot", "VERSION"), encoding="utf-8") as f:
                version = f.readline().strip() or "local"
        except OSError:
            version = "local"
        final = os.path.join(VERSIONES, version)
        if os.path.realpath(APP) == os.path.realpath(final):
            final += "-" + str(int(time.time()))
        _borrar(final)
        os.replace(raiz, final)
        # la primera instalación de Hookshot se extrajo a mano en «app» (carpeta, no enlace): pasa a versiones/
        if os.path.isdir(APP) and not os.path.islink(APP):
            vieja = os.path.join(VERSIONES, (version_instalada() or "anterior") + "-previa")
            _borrar(vieja)
            os.replace(APP, vieja)
            anterior = vieja
        else:
            anterior = os.path.realpath(APP) if os.path.islink(APP) else None
        enlace = APP + ".nuevo"
        if os.path.lexists(enlace):
            os.remove(enlace)
        os.symlink(final, enlace)
        os.replace(enlace, APP)
        for n in os.listdir(VERSIONES):  # conservar solo la versión en uso y la anterior
            p = os.path.join(VERSIONES, n)
            if p not in (final, anterior):
                _borrar(p)
        if rearmar and (os.path.isfile(os.path.join(JUEGO, "image.bin")) or nup()):
            if progreso:
                progreso("Empezando a armar el juego…")
            armar()
        return version
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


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


def main():
    import sys
    args = sys.argv[1:]
    if args and args[0] in ("-h", "--help"):
        print("uso: arcadia-hookshot [Hookshot-vX-x86_64.AppImage]\n"
              "Sin argumentos instala la última versión estable de GitHub y vuelve a armar el juego.\n"
              "arcadia-hookshot estado   muestra cómo va el armado\n"
              "arcadia-hookshot armar    vuelve a armar el juego con la versión instalada")
        return
    try:
        if args and args[0] == "estado":
            print("Hookshot", version_instalada() or "no instalado")
            print(json.dumps(estado_armado(), ensure_ascii=False))
            return
        if args and args[0] == "armar":
            print("Armando en segundo plano (pid %d); registro en %s" % (armar(), os.path.join(DIR, REGISTRO)))
            return
        v = instalar(lambda t: print(t), args[0] if args else None)
    except ErrorHookshot as e:
        print("Error:", e)
        sys.exit(1)
    print("Hookshot %s instalado en %s" % (v, os.path.realpath(APP)))
    if armando():
        print("Armando el juego en segundo plano; registro en", os.path.join(DIR, REGISTRO))


if __name__ == "__main__":
    main()
