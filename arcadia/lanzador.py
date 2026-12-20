"""Ejecuta un juego en RetroArch y espera a que termine."""
import os
import shutil
import subprocess
import time

from . import partidas as partidas_mod
from . import fritchii, hookshot, rpcs3, switch, trucos, video
from .sistemas import CACHE, HOME, RA_CFG_EXTRA, RA_DIR


CON_WM = "/usr/local/bin/arcadia-con-wm"
STEAM = "/usr/local/bin/arcadia-steam"
MAPEOS = {}  # {GUID SDL: mapeo de GameController}; lo llena la interfaz al ceder los mandos


class ErrorLanzar(Exception):
    pass


def retroarch():
    return shutil.which("retroarch") or "/usr/bin/retroarch"


def lanzar(juego, filtro="auto", resolucion="2", formato="normal", guids=(), pantallas_3ds="dos",
           partida=None, trucos_sel=None, energia=None, motor="hookshot"):
    """Bloquea hasta que el emulador termina. Devuelve los segundos jugados.
    partida: ruta de una partida guardada desde la que continuar (ver partidas())."""
    if not os.path.exists(juego.ruta):  # archivo o, en PS3, también carpeta
        raise ErrorLanzar("El archivo ya no existe.")
    if juego.sistema.programa == "ryujinx":
        return _ejecutar(_cmd_switch(juego, formato, guids))
    if juego.sistema.programa == "rpcs3":
        return _ejecutar(_cmd_rpcs3(juego, guids), "rpcs3.log")
    if juego.sistema.programa == "fritchii":
        if motor == "hookshot" and hookshot.es_juego(juego) and hookshot.listo():
            cmd = hookshot.comando()
            if os.path.isfile(CON_WM):
                cmd.insert(0, CON_WM)  # pantalla completa sin bordes
            return _ejecutar(cmd, "hookshot.log")
        return _ejecutar(_cmd_fritchii(juego.ruta, guids, energia), "switch2.log")
    if juego.sistema.id == "3ds" and juego.ruta.lower().endswith(".cia"):
        # el núcleo de Citra no arranca paquetes de instalación: falla con "Failed to obtain loader"
        raise ErrorLanzar("Los juegos .cia de 3DS no se pueden abrir: son paquetes de instalación, como los "
                          "de la eShop. Conviértelo a .3ds o .cci descifrado (por ejemplo con Batch CIA 3DS "
                          "Decryptor Redux) y súbelo a roms/3ds.")
    auto = None
    if partida:
        # RetroArch carga <juego>.state.auto al iniciar si savestate_auto_load está activo
        nucleo = os.path.basename(os.path.dirname(partida))
        auto = os.path.join(partidas_mod.estados(HOME), nucleo, _stem(juego) + ".state.auto")
        try:
            os.makedirs(os.path.dirname(auto), exist_ok=True)
            shutil.copyfile(partida, auto)
        except OSError as e:
            raise ErrorLanzar("No se pudo preparar la partida guardada: %s" % e)
    try:
        return _ejecutar(_cmd_retroarch(juego, filtro, resolucion, formato, pantallas_3ds, bool(auto), guids,
                                        trucos_sel))
    finally:
        if auto:
            try:
                os.remove(auto)
            except OSError:
                pass


def _stem(juego):
    """Nombre que RetroArch usa para las instantáneas: el del archivo sin extensión."""
    return os.path.splitext(os.path.basename(juego.ruta))[0]


def _nombre_nucleo(nucleo):
    """Nombre del núcleo (corename del .info): RetroArch guarda las instantáneas en states/<nombre>/."""
    info = os.path.join(RA_DIR, "info", nucleo + "_libretro.info")
    try:
        with open(info, encoding="utf-8", errors="ignore") as f:
            for linea in f:
                k, _, v = linea.partition("=")
                if k.strip() == "corename":
                    return v.strip().strip('"')
    except OSError:
        pass
    return None


def partidas(juego):
    """Partidas guardadas del juego: [(ruta, fecha)], de la más reciente a la más antigua (máx. 3)."""
    if juego.sistema.programa:  # Switch y Steam no usan RetroArch
        return []
    stem = _stem(juego)
    nombre = _nombre_nucleo(juego.sistema.nucleo)
    if nombre:
        nucleos = [nombre]
    else:  # sin .info: buscar en todas las carpetas
        try:
            nucleos = os.listdir(partidas_mod.carpeta(HOME))
        except OSError:
            nucleos = []
    res = []
    for n in nucleos:
        res += partidas_mod.lista(HOME, n, stem)
    return sorted(res, key=lambda x: -x[1])[:partidas_mod.MAX]


def _cmd_switch(juego, formato, guids):
    if not switch.instalado():
        raise ErrorLanzar("Falta el emulador de Switch (Ryubing). Ejecuta 'arcadia-switch' por SSH.")
    if not switch.hay_claves():
        raise ErrorLanzar("Faltan las claves de tu Switch (prod.keys). Súbelas en la sección BIOS "
                          "del panel web.")
    try:
        switch.configurar(formato, guids)
    except OSError:
        pass
    cmd = [switch.programa(), "--fullscreen", "--graphics-backend", switch.backend(), juego.ruta]
    if os.path.isfile(CON_WM):
        cmd.insert(0, CON_WM)  # Ryubing necesita un gestor de ventanas para la pantalla completa
    return cmd


def _cmd_rpcs3(juego, guids=()):
    if not rpcs3.instalado():
        raise ErrorLanzar("Falta el emulador de PS3 (RPCS3). Instálalo en Ajustes → RPCS3.")
    if not rpcs3.firmware_instalado():
        if not os.path.isfile(rpcs3.PUP):
            raise ErrorLanzar("Falta el firmware de PS3 (PS3UPDAT.PUP). Descárgalo de la web de PlayStation "
                              "y súbelo en la sección BIOS del panel web.")
        try:
            rpcs3.instalar_firmware()
        except rpcs3.ErrorRPCS3 as e:
            raise ErrorLanzar(str(e))
    try:
        rpcs3.preparar(_vid_pid(guids[0]) if guids else None)
    except OSError:
        pass
    cmd = rpcs3.comando(juego.ruta)
    if os.path.isfile(CON_WM):
        cmd.insert(0, CON_WM)  # pantalla completa sin bordes
    return cmd


def _cmd_fritchii(ruta=None, guids=(), energia=None):
    if not fritchii.instalado():
        raise ErrorLanzar("Falta el emulador de Switch 2 (Fritchii). Instálalo en Ajustes → Fritchii.")
    if ruta and not fritchii.hay_claves():
        raise ErrorLanzar("Faltan las claves de tu consola (prod.keys). Súbelas en la sección BIOS "
                          "del panel web.")
    # jugador 1: el mando con el que se eligió el juego (o el primero que sea GameController)
    mando = next(((g, MAPEOS[g]) for g in guids if g in MAPEOS), None)
    try:
        fritchii.preparar(mando, energia)
    except OSError:
        pass
    cmd = fritchii.comando(ruta)
    if os.path.isfile(CON_WM):
        cmd.insert(0, CON_WM)  # pantalla completa sin bordes
    return cmd


def abrir_fritchii(guids=()):
    """Fritchii sin juego, para configurar mandos y gráficos; bloquea hasta que se cierra."""
    _ejecutar(_cmd_fritchii(None, guids), "switch2.log", minimo=0)


def _mandos_ra():
    """Mandos en el orden en que los numera RetroArch (driver udev: por ruta en /sys): [(vid, pid)]."""
    import glob
    res = []
    for ev in glob.glob("/sys/class/input/event*"):
        try:
            with open(os.path.join(ev, "dev")) as f:
                numero = f.read().strip()
            with open("/run/udev/data/c" + numero) as f:
                if "E:ID_INPUT_JOYSTICK=1" not in f.read():
                    continue
            with open(os.path.join(ev, "device/id/vendor")) as f:
                vid = int(f.read(), 16)
            with open(os.path.join(ev, "device/id/product")) as f:
                pid = int(f.read(), 16)
        except (OSError, ValueError):
            continue
        res.append((os.path.realpath(ev), vid, pid))
    res.sort()
    return [(v, p) for _, v, p in res]


def _vid_pid(guid):
    """GUID de SDL -> (fabricante, producto)."""
    try:
        return int(guid[10:12] + guid[8:10], 16), int(guid[18:20] + guid[16:18], 16)
    except (TypeError, ValueError, IndexError):
        return None


def orden_jugadores(guids):
    """Índices de RetroArch para los jugadores 1..n: el primer mando de «guids» (el que se usó en
    Arcadia) es el jugador 1, aunque haya otros mandos (p. ej. un receptor con el mando apagado)."""
    mandos = _mandos_ra()
    orden = list(range(len(mandos)))
    preferido = _vid_pid(guids[0]) if guids else None
    if preferido in mandos:
        i = mandos.index(preferido)
        orden.remove(i)
        orden.insert(0, i)
    # siempre los 4 jugadores: los que no tienen mando reciben un índice libre (el siguiente mando que se
    # conecte). Si no, RetroArch usa el de retroarch.cfg, que puede ser el mismo del jugador 1 (con un
    # solo mando, el jugador 1 y el 2 se movían a la vez en arcade)
    libre = len(mandos)
    while len(orden) < 4:
        orden.append(libre)
        libre += 1
    return orden[:4]


def _cmd_retroarch(juego, filtro, resolucion, formato, pantallas_3ds="dos", cargar_auto=False, guids=(),
                   trucos_sel=None):
    nucleo = juego.sistema.ruta_nucleo()
    if not nucleo:
        raise ErrorLanzar("Falta el núcleo «%s». Ejecuta 'arcadia-nucleos' por SSH."
                          % juego.sistema.nucleo)
    cmd = [retroarch(), "-f", "-L", nucleo, juego.ruta]
    extras = [RA_CFG_EXTRA] if os.path.isfile(RA_CFG_EXTRA) else []
    try:
        cfg_video, shader = video.preparar(juego.sistema.id, filtro, resolucion, formato, pantallas_3ds,
                                           cargar_auto)
        with open(cfg_video, "a") as f:
            for jugador, indice in enumerate(orden_jugadores(guids), 1):
                f.write('input_player%d_joypad_index = "%d"\n' % (jugador, indice))
            # trucos: RetroArch carga <carpeta>/<núcleo>/<juego>.cht y aplica los encendidos
            rel, activos = trucos_sel or (None, ())
            carpeta = trucos.preparar(_nombre_nucleo(juego.sistema.nucleo), _stem(juego), rel, set(activos))
            f.write('cheat_database_path = "%s"\n' % carpeta)
            f.write('apply_cheats_after_load = "true"\n')
        extras.append(cfg_video)
        if shader:
            cmd += ["--set-shader", shader]
    except OSError:
        if cargar_auto:
            raise ErrorLanzar("No se pudo preparar la partida guardada.")
    if extras:
        cmd += ["--appendconfig", "|".join(extras)]
    return cmd


def _ejecutar(cmd, nombre_log=None, minimo=5):
    os.makedirs(CACHE, exist_ok=True)
    log = os.path.join(CACHE, nombre_log or ("switch.log" if switch.programa() in cmd else "retroarch.log"))
    reposo0 = _reposo_total()
    t0 = time.time()
    try:
        with open(log, "w") as f:
            f.write("$ %s\n" % " ".join(cmd))
            f.flush()
            r = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT)
    except OSError as e:
        raise ErrorLanzar("No se pudo ejecutar el emulador: %s" % e)
    dur = time.time() - t0
    if r.returncode not in (0, -15, 143) and dur < max(minimo, 1):
        raise ErrorLanzar("El emulador se cerró con error (%d). ¿Falta la BIOS o el archivo "
                          "está dañado? Detalles en %s" % (r.returncode, log.replace(os.path.expanduser("~"), "~")))
    return max(0.0, dur - max(0.0, _reposo_total() - reposo0))


def steam_instalado():
    return os.path.isfile(STEAM) and bool(shutil.which("steam") or os.path.isfile("/usr/games/steam"))


STEAM_JUEGO = "/usr/local/bin/arcadia-steam-juego"


def modo_juego_disponible():
    """Steam en modo juego de verdad (dentro de gamescope, como SteamOS): lo arranca el .bash_profile
    cuando la interfaz se cierra con el código 43 (ver arcadia-sesion)."""
    return (os.path.isfile(STEAM_JUEGO) and steam_instalado()
            and bool(shutil.which("gamescope") or os.path.isfile("/usr/games/gamescope")))


def abrir_steam():
    """Steam en modo juego; bloquea hasta que se cierra Steam."""
    if not steam_instalado():
        raise ErrorLanzar("Steam no está instalado. Ejecuta 'sudo arcadia-steam-instalar' por SSH.")
    try:
        subprocess.run([STEAM])
    except OSError as e:
        raise ErrorLanzar("No se pudo abrir Steam: %s" % e)


NAVEGADOR = "/usr/local/bin/arcadia-navegador"


def navegador_instalado():
    import glob  # motor WebKitGTK para Python (paquete gir1.2-webkit2-4.1)
    return os.path.isfile(NAVEGADOR) and bool(glob.glob("/usr/lib/*/girepository-1.0/WebKit2-4.1.typelib"))


def abrir_navegador(url=""):
    """Arcadia Navegador manejado con el mando; bloquea hasta que se cierra."""
    t0 = time.monotonic()
    try:
        r = subprocess.run([CON_WM, NAVEGADOR] + ([url] if url else []))
    except OSError as e:
        raise ErrorLanzar("No se pudo abrir el navegador: %s" % e)
    # solo es un error si ni siquiera llegó a abrirse
    if r.returncode != 0 and time.monotonic() - t0 < 5:
        raise ErrorLanzar("El navegador se cerró con un error (código %d). Detalles en "
                          "~/.cache/arcadia/navegador.log" % r.returncode)


def lanzar_steam(juego):
    """Abre el juego con Steam en segundo plano (sin su interfaz). Cuando el juego se cierra, cierra Steam
    para volver a Arcadia. Devuelve los segundos jugados (sin contar la carga de Steam)."""
    from . import steam
    if not steam_instalado():
        raise ErrorLanzar("Steam no está instalado. Ejecuta 'sudo arcadia-steam-instalar' por SSH.")
    if not os.path.isfile(juego.ruta):
        raise ErrorLanzar("El juego ya no está instalado en Steam.")
    if subprocess.run(["pgrep", "-u", str(os.getuid()), "-x", "steam"], stdout=subprocess.DEVNULL).returncode:
        steam.activar_steam_input()  # con Steam cerrado: si no, el mando no le llega al juego (Skyrim)
    try:
        p = subprocess.Popen([STEAM, "steam://rungameid/%s" % juego.appid])
    except OSError as e:
        raise ErrorLanzar("No se pudo abrir Steam: %s" % e)
    jugado = 0.0
    t_ini = visto = None
    reposo_ini = 0.0
    while p.poll() is None:
        abierto = steam.juego_abierto(juego.appid)
        ahora = time.time()
        if abierto:
            if t_ini is None:
                t_ini, reposo_ini = ahora, _reposo_total()
            visto = ahora
            if ahora - t_ini < 90:
                _foco_al_juego()
        elif t_ini is not None and ahora - visto > 6:
            # el juego terminó (con margen por si se reinicia, p. ej. tras un lanzador)
            if visto - t_ini < 20:
                # algo de Steam de pocos segundos, no el juego: seguir esperando con Steam abierto
                t_ini = visto = None
                time.sleep(1)
                continue
            jugado += max(0.0, visto - t_ini - max(0.0, _reposo_total() - reposo_ini))
            t_ini = None
            _cerrar_steam(p)
            break
        time.sleep(1)
    if t_ini is not None:  # se cerró Steam con el juego abierto
        jugado += max(0.0, time.time() - t_ini - max(0.0, _reposo_total() - reposo_ini))
    return jugado


def _foco_al_juego():
    """Si la ventana de Steam tiene el foco, se lo pasa a la ventana del juego (la de más arriba que no
    sea de Steam ni de Arcadia). Steam abre su ventana aunque vaya con -silent y matchbox le da el foco:
    el juego queda delante pero sin foco, y juegos como Skyrim ignoran el mando."""
    try:
        from Xlib import X, display
    except ImportError:
        return
    try:
        d = display.Display()
    except Exception:
        return
    try:
        raiz = d.screen().root
        lista = raiz.get_full_property(d.intern_atom("_NET_CLIENT_LIST_STACKING"), X.AnyPropertyType)
        if not lista:
            return
        clientes = list(lista.value)
        pid_atom = d.intern_atom("_NET_WM_PID")

        def es_steam(w):
            try:
                clase = w.get_wm_class() or ()
            except Exception:
                return False
            return any(c.lower() in ("steam", "steamwebhelper") for c in clase)

        # ¿quién tiene el foco? La primera ventana con WM_CLASS subiendo desde la enfocada (a veces es
        # una ventana interna de Steam sin clase, o nadie): si es de Steam o no se sabe, pasarlo al juego
        w = d.get_input_focus().focus
        while not isinstance(w, int) and w.id != raiz.id:
            try:
                clase = w.get_wm_class()
            except Exception:
                clase = None
            if clase:
                if not es_steam(w):
                    return  # ya lo tiene el juego (u otra ventana que no es de Steam)
                break
            padre = w.query_tree().parent
            if not padre or padre.id == w.id:
                break
            w = padre
        for wid in reversed(clientes):  # de arriba hacia abajo
            v = d.create_resource_object("window", wid)
            try:
                if v.get_attributes().map_state != X.IsViewable or es_steam(v):
                    continue
                pid = v.get_full_property(pid_atom, X.AnyPropertyType)
                if pid and pid.value[0] == os.getpid():
                    continue
            except Exception:
                continue
            v.configure(stack_mode=X.Above)
            v.set_input_focus(X.RevertToParent, X.CurrentTime)
            d.sync()
            return
    except Exception:
        pass
    finally:
        d.close()


def _cerrar_steam(p):
    exe = shutil.which("steam") or "/usr/games/steam"
    try:
        subprocess.run([exe, "-shutdown"], timeout=20, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        pass
    try:
        p.wait(45)
    except subprocess.TimeoutExpired:
        p.terminate()
        try:
            p.wait(10)
        except subprocess.TimeoutExpired:
            p.kill()


def _reposo_total():
    """Segundos acumulados en reposo según el servicio arcadia-botones."""
    try:
        with open("/run/arcadia/reposo_total") as f:
            return float(f.read().strip() or 0)
    except (OSError, ValueError):
        return 0.0
