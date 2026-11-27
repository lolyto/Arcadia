"""Servicio (root) que vigila los mandos para el reposo.

- Mantener Home (botón Xbox/PS/Home) 2 segundos: reposo. Se pausan el juego y la interfaz
  y se apaga la pantalla.
- En reposo, cualquier botón del mando enciende la pantalla y continúa donde estabas.
- La interfaz pide el reposo escribiendo «reposo» en /run/arcadia/orden.
- Reposo automático: si nadie usa mandos, teclado, ratón ni pantalla táctil durante el tiempo
  elegido en Ajustes (datos.json → ajustes.reposo_auto, en minutos; 0 = nunca).
- Teclas de volumen: suben/bajan/silencian con wpctl.
"""
import json
import os
import pwd
import select
import signal
import socket
import subprocess
import threading
import time

import evdev
from evdev import ecodes as E

from . import energia, legion, luces, partidas

MANTENER = 2.0
MANTENER_GUARDAR = 2.0  # mantener Select solo: guardar la partida en RetroArch
MANTENER_MAS = 1.5      # mantener + solo con un juego o el navegador: menú rápido encima
MARCA_ENCIMA = "/run/arcadia/menu-encima"  # existe mientras el menú rápido está encima
DIR = "/run/arcadia"
FIFO = os.path.join(DIR, "orden")
USUARIO = os.environ.get("ARCADIA_USUARIO", "player1")
PUERTO_RA = 55355
# emuladores fuera de RetroArch, sin combinación propia para salir: Select + Start los cierra
# Ryubing, Fritchii, Hookshot (OoT de Switch 2) y RPCS3 (PS3: su AppRun ejecuta «AppRun.wrapped», que
# es el binario rpcs3)
EMULADORES_APARTE = (b"Ryujinx", b"lichii", b"hookshot", b"rpcs3", b"AppRun.wrapped")
RUNUSER = "/usr/sbin/runuser"  # ruta completa: el PATH que se pasa a los subprocesos no incluye sbin


def log(*a):
    print(*a, flush=True)


TECLAS_VOLUMEN = (E.KEY_VOLUMEUP, E.KEY_VOLUMEDOWN, E.KEY_MUTE)
PASO_VOLUMEN = "5%"
ARCHIVO_VOLUMEN = os.path.join(DIR, "volumen")  # la interfaz lo lee para mostrar el nivel


def tiene_volumen(dev):
    teclas = dev.capabilities().get(E.EV_KEY, [])
    return any(k in teclas for k in TECLAS_VOLUMEN)


def es_entrada(dev):
    """Teclado, ratón o pantalla táctil (cuentan como actividad para el reposo automático)."""
    caps = dev.capabilities()
    return E.EV_REL in caps or len(caps.get(E.EV_KEY, [])) > 0


REPOSO_AUTO_DEF = 15  # minutos, si el usuario no eligió otro valor


def tiene_bateria():
    """¿El equipo tiene batería propia? (no cuentan las de mandos y auriculares: scope=Device)."""
    base = "/sys/class/power_supply"

    def leer(n, campo):
        try:
            with open(os.path.join(base, n, campo)) as f:
                return f.read().strip()
        except OSError:
            return ""
    try:
        nombres = os.listdir(base)
    except OSError:
        return False
    return any(leer(n, "type") == "Battery" and leer(n, "scope") != "Device" for n in nombres)


def tiempo_suspendido():
    """Segundos que el equipo pasó suspendido desde el arranque (BOOTTIME cuenta la suspensión,
    MONOTONIC no)."""
    return time.clock_gettime(time.CLOCK_BOOTTIME) - time.monotonic()
EJES_GATILLO = (E.ABS_Z, E.ABS_RZ, E.ABS_GAS, E.ABS_BRAKE)


def es_mando(dev):
    caps = dev.capabilities()
    teclas = caps.get(E.EV_KEY, [])
    return E.EV_ABS in caps and any(b in teclas for b in (E.BTN_SOUTH, E.BTN_MODE, E.BTN_TRIGGER))


class Servicio:
    def __init__(self):
        pw = pwd.getpwnam(USUARIO)
        self.uid, self.gid, self.casa = pw.pw_uid, pw.pw_gid, pw.pw_dir
        os.makedirs(DIR, exist_ok=True)
        if not os.path.exists(FIFO):
            os.mkfifo(FIFO)
        os.chown(FIFO, self.uid, self.gid)
        os.chmod(FIFO, 0o620)
        self.fifo = os.open(FIFO, os.O_RDWR | os.O_NONBLOCK)
        self.mandos = {}
        self.otros = {}         # teclados, táctiles, ratones y teclas de volumen (sin acapararlos)
        self.t_actividad = time.monotonic()  # último uso de cualquier dispositivo
        self.reposo_auto = 0    # segundos sin uso para entrar en reposo (0 = nunca)
        self.t_ajustes = 0.0
        self.ajustes_mtime = None
        self.rangos = {}        # (ruta, eje) -> (mínimo, máximo) de los ejes de los mandos
        self.t_volumen = 0.0
        self.ignorados = set()
        self.home = {}
        self.reposo = False
        self.pausados = []
        self.cerrar_menu_ra = False
        self.ignorar_hasta = 0.0
        self.soltar_en = None
        self.t_escaneo = 0.0
        self.t_pantalla = 0.0
        self.vista_apagada = False
        self.t_reposo = 0.0
        self.total_reposo = 0.0
        self.pulsados = {}      # ruta -> botones apretados (para Select + Start)
        self.matar_en = None    # (momento, pids) para forzar el cierre si no terminó
        self.t_combo = None     # desde cuándo se mantienen Select + Start
        self.t_select = None    # desde cuándo se mantiene Select solo (guardar partida)
        self.suspendido0 = tiempo_suspendido()  # para descontar las suspensiones del tiempo de juego
        self.con_bateria = tiene_bateria()
        self.energia_general = energia.DEF  # Ajustes → Modo de energía
        self.energia_juego = None           # el del juego abierto, si tiene uno propio
        self.energia_puesta = None
        self.t_vatios = 0.0
        self.t_captura = 0.0
        self.luces = (luces.DEF, luces.BRILLO_DEF)  # ajustes de las luces de las palancas
        self.luces_puestas = None
        self.t_mas = None             # desde cuándo se mantiene + solo (menú rápido)
        self.encima = None            # proceso del menú rápido encima de un juego o del navegador
        self.encima_pausados = []
        self.encima_ejes = {}
        self.encima_dir = None        # (acción, cuándo repetirla) con una dirección mantenida
        self.encima_agarrar_al_soltar = False
        self.legion_hid = None        # botones Legion (Legion Go S), solo con Steam abierto
        self.legion_virtual = None
        try:
            os.remove(MARCA_ENCIMA)  # de una ejecución anterior que terminó mal
        except OSError:
            pass

    # ---- dispositivos ----
    def escanear(self):
        actuales = set(evdev.list_devices())
        for p in list(self.mandos):
            if p not in actuales:
                self.quitar(p)
        for p in list(self.otros):
            if p not in actuales:
                try:
                    self.otros.pop(p).close()
                except OSError:
                    pass
        self.ignorados &= actuales
        for p in actuales - set(self.mandos) - set(self.otros) - self.ignorados:
            try:
                d = evdev.InputDevice(p)
            except OSError:
                continue
            if d.name == "Arcadia botones Legion":  # nuestro mando virtual (ver legion.py)
                d.close()
                self.ignorados.add(p)
                continue
            if es_mando(d):
                self.mandos[p] = d
                log("mando conectado:", d.name, p)
                if self.reposo:
                    self.agarrar(d)
            elif tiene_volumen(d) or es_entrada(d):
                # teclados, pantallas táctiles, ratones y botones de volumen: se leen sin
                # acapararlos (siguen funcionando normal) para el volumen y para medir la actividad
                self.otros[p] = d
                if tiene_volumen(d):
                    log("teclas de volumen:", d.name, p)
            else:
                d.close()
                self.ignorados.add(p)

    def quitar(self, p):
        d = self.mandos.pop(p, None)
        self.home.pop(p, None)
        self.pulsados.pop(p, None)
        if d:
            try:
                d.close()
            except OSError:
                pass

    @staticmethod
    def agarrar(d):
        try:
            d.grab()
        except OSError:
            pass

    def soltar_todos(self):
        for d in self.mandos.values():
            try:
                d.ungrab()
            except OSError:
                pass

    # ---- procesos y pantalla ----
    def procesos(self):
        pids = []
        for p in os.listdir("/proc"):
            if not p.isdigit():
                continue
            try:
                if os.stat("/proc/" + p).st_uid != self.uid:
                    continue
                with open("/proc/%s/cmdline" % p, "rb") as f:
                    cmd = f.read().split(b"\0")
            except OSError:
                continue
            exe = os.path.basename(cmd[0]) if cmd and cmd[0] else b""
            if exe in (b"retroarch",) + EMULADORES_APARTE or b"arcadia.frontend" in cmd:
                pids.append(int(p))
        return pids

    def pids_switch(self):
        res = []
        for pid in self.procesos():
            try:
                with open("/proc/%d/cmdline" % pid, "rb") as f:
                    if os.path.basename(f.read().split(b"\0")[0]) in EMULADORES_APARTE:
                        res.append(pid)
            except OSError:
                pass
        return res

    def steam_abierto(self):
        for p in os.listdir("/proc"):
            if not p.isdigit():
                continue
            try:
                if os.stat("/proc/" + p).st_uid != self.uid:
                    continue
                with open("/proc/%s/cmdline" % p, "rb") as f:
                    exe = f.read().split(b"\0")[0]
            except OSError:
                continue
            # cliente antiguo: ubuntu12_32/steam; el actual (64 bits): steamrt64/steam
            if os.path.basename(exe) == b"steam" and (b"ubuntu12_32" in exe or b"steamrt64" in exe):
                return True
        return False

    def cerrar_steam(self):
        """Select + Start mantenidos 2 s con Steam abierto (y sin emulador): cierra Steam
        ordenadamente y la interfaz de Arcadia vuelve sola."""
        if self.hay_juego() or self.pids_switch() or not self.steam_abierto():
            return
        log("cerrar Steam")
        env = {"HOME": self.casa, "DISPLAY": ":0", "XAUTHORITY": os.path.join(self.casa, ".Xauthority"),
               "PATH": "/usr/local/bin:/usr/games:/usr/bin:/bin"}
        try:
            subprocess.Popen([RUNUSER, "-u", USUARIO, "--", "steam", "-shutdown"], env=env,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass

    @staticmethod
    def orden_ra(texto):
        """Comando de red local de RetroArch (network_cmd_enable, puerto 55355)."""
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.sendto(texto.encode(), ("127.0.0.1", PUERTO_RA))
            s.close()
        except OSError:
            pass

    def guardar_partida(self):
        """Select mantenido 2 s en un juego de RetroArch: guarda una instantánea y Arcadia la copia
        a sus partidas guardadas (conserva las 3 últimas, ver partidas.py)."""
        if self.reposo or not self.hay_juego():
            return
        log("guardar partida")
        threading.Thread(target=self._guardar_partida, daemon=True).start()

    def _guardar_partida(self):
        t0 = time.time() - 0.2
        self.orden_ra("SAVE_STATE")
        origen, fin = None, time.time() + 10
        while time.time() < fin and not origen:
            time.sleep(0.3)
            origen = partidas.reciente(self.casa, t0)
        if origen:
            try:  # esperar a que RetroArch termine de escribirlo
                tam = -1
                while time.time() < fin and os.path.getsize(origen) != tam:
                    tam = os.path.getsize(origen)
                    time.sleep(0.4)
                partidas.guardar_copia(self.casa, origen, self.uid, self.gid)
            except OSError as e:
                log("no se pudo copiar la partida: %s" % e)
                origen = None
        self.orden_ra("SHOW_MSG " + ("Partida guardada (se conservan las 3 últimas)" if origen
                                      else "No se pudo guardar la partida"))

    def salir_switch(self):
        """Select + Start: cierra el emulador de Switch (no tiene combinación propia)."""
        pids = self.pids_switch()
        if not pids:
            return
        log("salir de Switch")
        for pid in pids:
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
        self.matar_en = (time.monotonic() + 4.0, pids)

    def hay_juego(self):
        for pid in self.procesos():
            try:
                with open("/proc/%d/cmdline" % pid, "rb") as f:
                    if os.path.basename(f.read().split(b"\0")[0]) == b"retroarch":
                        return True
            except OSError:
                pass
        return False

    def xset(self, *args):
        env = {"DISPLAY": ":0", "XAUTHORITY": os.path.join(self.casa, ".Xauthority"),
               "PATH": "/usr/bin:/bin"}
        try:
            return subprocess.run(["xset"] + list(args), env=env, timeout=5,
                                  capture_output=True, text=True).stdout
        except (OSError, subprocess.SubprocessError):
            return ""

    # ---- reposo ----
    def entrar_reposo(self, por_home):
        if self.reposo:
            return
        log("reposo")
        self.reposo = True
        self.t_reposo = time.monotonic()
        self.cerrar_menu_ra = por_home and self.hay_juego()  # Home también abrió el menú de RetroArch
        self.soltar_en = None
        for d in self.mandos.values():
            self.agarrar(d)
        self.pausados = self.procesos()
        for pid in self.pausados:
            try:
                os.kill(pid, signal.SIGSTOP)
            except OSError:
                pass
        self.xset("+dpms")
        self.xset("dpms", "force", "off")
        self.ignorar_hasta = time.monotonic() + 1.0
        self.t_pantalla = time.monotonic() + 2.0
        self.vista_apagada = False

    def salir_reposo(self):
        if not self.reposo:
            return
        log("despertar")
        self.reposo = False
        # tiempo acumulado en reposo: la interfaz lo descuenta del tiempo de juego
        self.total_reposo += time.monotonic() - self.t_reposo
        self.escribir_reposo_total()
        self.xset("dpms", "force", "on")
        self.xset("-dpms")
        self.xset("s", "reset")
        for pid in self.pausados:
            try:
                os.kill(pid, signal.SIGCONT)
            except OSError:
                pass
        self.pausados = []
        if self.cerrar_menu_ra:
            time.sleep(0.3)
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.sendto(b"MENU_TOGGLE", ("127.0.0.1", PUERTO_RA))
                s.close()
            except OSError:
                pass
        # se mantiene el agarre un momento para que el botón que despertó no llegue al juego
        self.soltar_en = time.monotonic() + 0.6
        self.t_actividad = time.monotonic()  # el tiempo sin uso se cuenta de nuevo desde aquí

    def escribir_reposo_total(self):
        try:
            with open(os.path.join(DIR, "reposo_total"), "w") as f:
                f.write("%.1f\n" % self.total_reposo)
        except OSError:
            pass

    def revisar_suspension(self):
        """Tras una suspensión (automática o desde el menú), el tiempo suspendido no cuenta
        como jugado y el contador de inactividad empieza de nuevo."""
        s = tiempo_suspendido()
        if s - self.suspendido0 > 1.0:
            log("el equipo estuvo suspendido %d s" % (s - self.suspendido0))
            self.total_reposo += s - self.suspendido0
            self.escribir_reposo_total()
            self.t_actividad = time.monotonic()
            if self.con_bateria:
                self.aplicar_luces(forzar=True)  # el mando pierde la configuración al suspender
        self.suspendido0 = s

    def suspender(self):
        log("suspender")
        try:
            subprocess.run(["/usr/bin/systemctl", "suspend"], timeout=30,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError) as e:
            log("no se pudo suspender:", e)
        # si falla o vuelve enseguida, no reintentar hasta otro periodo completo sin uso
        self.t_actividad = time.monotonic()

    # ---- reposo automático ----
    def actividad(self, ahora):
        self.t_actividad = ahora

    def eje_movido(self, ruta, ev):
        """¿El eje se movió de verdad? (no cuenta el temblor de un stick suelto)."""
        if ev.code in (E.ABS_HAT0X, E.ABS_HAT0Y):
            return ev.value != 0
        k = (ruta, ev.code)
        if k not in self.rangos:
            try:
                info = self.mandos[ruta].absinfo(ev.code)
                self.rangos[k] = (info.min, info.max)
            except (KeyError, OSError):
                self.rangos[k] = (-32768, 32767)
        lo, hi = self.rangos[k]
        if hi <= lo:
            return False
        if lo >= 0 and ev.code in EJES_GATILLO:  # gatillo: reposa en el mínimo
            return (ev.value - lo) > 0.3 * (hi - lo)
        centro, medio = (lo + hi) / 2, (hi - lo) / 2
        return abs(ev.value - centro) > 0.4 * medio

    def leer_ajustes(self, ahora):
        """Lee el tiempo de reposo automático de los ajustes de la interfaz (datos.json)."""
        if ahora - self.t_ajustes < 15:
            return
        self.t_ajustes = ahora
        ruta = os.path.join(self.casa, ".local", "share", "arcadia", "datos.json")
        try:
            m = os.stat(ruta).st_mtime_ns
            if m == self.ajustes_mtime:
                return
            with open(ruta, encoding="utf-8") as f:
                aj = json.load(f).get("ajustes", {})
            minutos = aj.get("reposo_auto", REPOSO_AUTO_DEF)
            self.energia_general = aj.get("energia", energia.DEF)
            self.luces = (aj.get("luces", luces.DEF), aj.get("luces_brillo", luces.BRILLO_DEF))
            self.ajustes_mtime = m
        except (OSError, ValueError, AttributeError):
            minutos = REPOSO_AUTO_DEF
        self.aplicar_energia()
        try:
            seg = max(0, int(minutos)) * 60
        except (TypeError, ValueError):
            seg = REPOSO_AUTO_DEF * 60
        if seg != self.reposo_auto:
            self.reposo_auto = seg
            log("reposo automático:", "nunca" if not seg else "%d min" % (seg // 60))

    # ---- modo de energía (solo equipos con batería) ----
    def aplicar_energia(self):
        if not self.con_bateria:
            return
        modo = self.energia_juego or self.energia_general
        if modo in energia.NOMBRES and modo != self.energia_puesta:
            if energia.aplicar(modo):
                log("modo de energía:", modo)
            self.energia_puesta = modo
            try:  # el menú rápido muestra el modo que está puesto ahora
                with open(os.path.join(DIR, "energia"), "w") as f:
                    f.write(modo + "\n")
            except OSError:
                pass
        self.aplicar_luces()

    def aplicar_luces(self, forzar=False):
        """Luces RGB de las palancas (Legion Go S); también pueden mostrar el modo de energía."""
        estado = self.luces + (self.energia_puesta,)
        if estado == self.luces_puestas and not forzar:
            return
        if luces.aplicar(self.luces[0], self.luces[1], self.energia_puesta or energia.DEF):
            log("luces:", *estado)
            self.luces_puestas = estado

    # ---- capturas de pantalla (Select + R) ----
    def capturar(self):
        ahora = time.monotonic()
        if self.reposo or ahora - self.t_captura < 1.0:
            return
        self.t_captura = ahora
        log("captura de pantalla")
        if self.hay_juego():
            self.orden_ra("SCREENSHOT")  # RetroArch la guarda en ~/capturas sin el menú encima
            return
        env = {"HOME": self.casa, "DISPLAY": ":0", "XAUTHORITY": os.path.join(self.casa, ".Xauthority"),
               "PATH": "/usr/bin:/bin", "PYTHONPATH": os.path.dirname(os.path.dirname(os.path.abspath(__file__)))}
        try:
            subprocess.Popen([RUNUSER, "-u", USUARIO, "--", "python3", "-m", "arcadia.captura"], env=env,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            log("no se pudo capturar:", e)

    def revisar_inactividad(self, ahora):
        self.leer_ajustes(ahora)
        if self.reposo or not self.reposo_auto:
            return
        if ahora - self.t_actividad >= self.reposo_auto:
            log("sin uso durante %d min" % (self.reposo_auto // 60))
            if tiene_bateria():
                self.suspender()  # en portátiles: suspender gasta mucho menos que el reposo
            else:
                self.entrar_reposo(False)

    def evento(self, ruta, ev, ahora):
        if ev.type == E.EV_KEY or (ev.type == E.EV_ABS and self.eje_movido(ruta, ev)):
            self.actividad(ahora)
        if self.encima is not None:  # el mando es del menú rápido mientras está abierto
            self.evento_encima(ruta, ev, ahora)
            return
        if ev.type == E.EV_KEY and ev.code == E.BTN_START:  # mantener + solo: menú rápido
            if ev.value == 1 and not self.pulsados.get(ruta):
                self.t_mas = ahora
            elif ev.value == 0:
                self.t_mas = None
        elif ev.type == E.EV_KEY and ev.value == 1:
            self.t_mas = None  # + con otro botón: es otra combinación
        if ev.type == E.EV_KEY:
            if ev.code == E.BTN_MODE:
                if ev.value == 1:
                    self.home[ruta] = ahora
                elif ev.value == 0:
                    self.home.pop(ruta, None)
            if self.reposo and ev.value == 1 and ahora > self.ignorar_hasta:
                self.salir_reposo()
            if ev.code == E.BTN_TR and ev.value == 1 and E.BTN_SELECT in self.pulsados.get(ruta, ()):
                self.t_select = None  # es la captura, no guardar partida
                self.capturar()
            if ev.code in (E.BTN_SELECT, E.BTN_START):
                p = self.pulsados.setdefault(ruta, set())
                if ev.value == 1:
                    p.add(ev.code)
                    if not self.reposo and p >= {E.BTN_SELECT, E.BTN_START}:
                        self.t_select = None  # es la combinación para salir, no guardar
                        if self.pids_switch():
                            self.salir_switch()
                        else:
                            self.t_combo = ahora  # mantener 2 s cierra Steam
                    elif not self.reposo and p == {E.BTN_SELECT}:
                        self.t_select = ahora
                elif ev.value == 0:
                    p.discard(ev.code)
                    self.t_combo = None
                    if ev.code == E.BTN_SELECT:
                        self.t_select = None
        elif ev.type == E.EV_ABS and self.reposo and ahora > self.ignorar_hasta:
            if ev.code in (E.ABS_HAT0X, E.ABS_HAT0Y) and ev.value != 0:
                self.salir_reposo()

    # ---- menú rápido encima de un juego o del navegador (mantener + 1,5 s) ----
    def navegador_abierto(self):
        for p in os.listdir("/proc"):
            if not p.isdigit():
                continue
            try:
                if os.stat("/proc/" + p).st_uid != self.uid:
                    continue
                with open("/proc/%s/cmdline" % p, "rb") as f:
                    cmd = f.read()
            except OSError:
                continue
            if b"arcadia-navegador" in cmd or b"arcadia.navegador" in cmd:
                return True
        return False

    def pids_juego(self):
        """Emuladores abiertos (RetroArch, Ryubing, Fritchii): se pausan mientras está el menú."""
        res = []
        for pid in self.procesos():
            try:
                with open("/proc/%d/cmdline" % pid, "rb") as f:
                    exe = os.path.basename(f.read().split(b"\0")[0])
            except OSError:
                continue
            if exe in (b"retroarch",) + EMULADORES_APARTE:
                res.append(pid)
        return res

    def abrir_menu_encima(self):
        """Solo con un juego o el navegador delante: si está la interfaz de Arcadia, ella misma abre
        su menú rápido; Steam tiene su propio sistema y no se toca."""
        if self.encima is not None or self.reposo:
            return
        pids = self.pids_juego()
        if not pids and not self.navegador_abierto():
            return
        log("menú rápido encima de", "juego" if pids else "navegador")
        for pid in pids:
            try:
                os.kill(pid, signal.SIGSTOP)
            except OSError:
                pass
        # El + sigue apretado. Un juego pausado debe ver que se suelta (si no, al seguir lo creería
        # apretado): a él se le quita el mando al soltarlo. El navegador no está pausado y al soltar
        # + abriría una pestaña: a él se le quita ya (y olvida lo apretado, ver arcadia-navegador).
        self.encima_agarrar_al_soltar = bool(pids)
        if not pids:
            for d in self.mandos.values():
                self.agarrar(d)
        self.pulsados.clear()
        self.t_combo = self.t_select = None
        try:
            open(MARCA_ENCIMA, "w").close()
        except OSError:
            pass
        self.encima_pausados = pids
        self.encima_ejes = {}
        self.encima_dir = None
        env = {"HOME": self.casa, "DISPLAY": ":0", "XAUTHORITY": os.path.join(self.casa, ".Xauthority"),
               "XDG_RUNTIME_DIR": "/run/user/%d" % self.uid, "PATH": "/usr/local/bin:/usr/bin:/bin",
               "PYTHONPATH": os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "LANG": "es_ES.UTF-8"}
        registro = os.path.join(self.casa, ".cache", "arcadia", "menu-encima.log")
        try:
            err = open(registro, "w")
            os.chown(registro, self.uid, self.gid)
        except OSError:
            err = subprocess.DEVNULL
        try:
            self.encima = subprocess.Popen([RUNUSER, "-u", USUARIO, "--", "python3", "-m", "arcadia.menu_encima"],
                                           env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err,
                                           text=True, bufsize=1, cwd=self.casa)
        except OSError as e:
            log("no se pudo abrir el menú rápido:", e)
            self.encima = subprocess.Popen(["true"])  # se cierra solo y todo se reanuda
        finally:
            if err is not subprocess.DEVNULL:
                err.close()

    def enviar_encima(self, accion):
        try:
            self.encima.stdin.write(accion + "\n")
            self.encima.stdin.flush()
        except (OSError, ValueError, AttributeError):
            pass

    def evento_encima(self, ruta, ev, ahora):
        """Botones del mando -> acciones del menú («a», «b», «arriba»…)."""
        if self.encima_agarrar_al_soltar and ev.type == E.EV_KEY:
            self.encima_agarrar_al_soltar = False
            for d in self.mandos.values():
                self.agarrar(d)
            if ev.code == E.BTN_START and ev.value == 0:
                return  # el + de abrir el menú, ya soltado
        accion = None
        if ev.type == E.EV_KEY and ev.value == 1:
            accion = {E.BTN_SOUTH: "a", E.BTN_EAST: "b", E.BTN_START: "mas", E.BTN_MODE: "home",
                      E.BTN_DPAD_UP: "arriba", E.BTN_DPAD_DOWN: "abajo",
                      E.BTN_DPAD_LEFT: "izq", E.BTN_DPAD_RIGHT: "der"}.get(ev.code)
            if accion in ("arriba", "abajo", "izq", "der"):
                self.encima_dir = (accion, ahora + 0.4)
        elif ev.type == E.EV_KEY and ev.value == 0 and ev.code in (
                E.BTN_DPAD_UP, E.BTN_DPAD_DOWN, E.BTN_DPAD_LEFT, E.BTN_DPAD_RIGHT):
            self.encima_dir = None
        elif ev.type == E.EV_ABS and ev.code in (E.ABS_HAT0X, E.ABS_HAT0Y, E.ABS_X, E.ABS_Y):
            if ev.code in (E.ABS_HAT0X, E.ABS_HAT0Y):
                v = max(-1, min(1, ev.value))
            else:  # palanca izquierda: dirección al pasar la mitad del recorrido
                k = (ruta, ev.code)
                if k not in self.rangos:
                    self.eje_movido(ruta, ev)
                lo, hi = self.rangos.get(k, (-32768, 32767))
                pos = (ev.value - (lo + hi) / 2) / max(1, (hi - lo) / 2)
                antes = self.encima_ejes.get(k, 0)
                v = (1 if pos > 0 else -1) if abs(pos) > (0.5 if not antes else 0.3) else 0
            k = (ruta, ev.code)
            if v != self.encima_ejes.get(k, 0):
                self.encima_ejes[k] = v
                if v:
                    horizontal = ev.code in (E.ABS_HAT0X, E.ABS_X)
                    accion = ("der" if v > 0 else "izq") if horizontal else ("abajo" if v > 0 else "arriba")
                    self.encima_dir = (accion, ahora + 0.4)
                else:
                    self.encima_dir = None
        if accion:
            self.enviar_encima(accion)

    def revisar_menu_encima(self, ahora):
        if self.encima_dir and ahora >= self.encima_dir[1]:  # dirección mantenida: repetir
            self.enviar_encima(self.encima_dir[0])
            self.encima_dir = (self.encima_dir[0], ahora + 0.1)
        if self.encima.poll() is None:
            return
        salida = ""
        try:
            salida = self.encima.stdout.read() or ""
        except (OSError, ValueError, AttributeError):
            pass
        log("menú rápido cerrado")
        self.encima = None
        self.encima_agarrar_al_soltar = False
        try:
            os.remove(MARCA_ENCIMA)
        except OSError:
            pass
        for pid in self.encima_pausados:
            try:
                os.kill(pid, signal.SIGCONT)
            except OSError:
                pass
        self.encima_pausados = []
        # el botón que cerró el menú no debe llegar al juego: soltar el mando un momento después
        self.soltar_en = time.monotonic() + 0.4
        if "suspender" in salida:
            self.suspender()

    # ---- botones Legion (Legion Go S) con Steam abierto ----
    def revisar_legion(self):
        """Con Steam abierto y una Legion Go S: leer sus botones Legion y pasarlos a Steam (legion.py).
        Sin Steam se cierra todo (la interfaz envía cientos de informes por segundo)."""
        ruta = legion.ruta_hidraw() if self.con_bateria else None
        activo = bool(ruta) and not self.reposo and self.steam_abierto()
        if activo and self.legion_hid is None:
            try:
                self.legion_hid = legion.Botones(ruta)
                self.legion_virtual = legion.MandoVirtual()
                log("botones Legion -> Steam: activos")
            except OSError as e:
                log("botones Legion: no disponibles:", e)
                self.cerrar_legion()
        elif not activo and self.legion_hid is not None:
            self.cerrar_legion()
            log("botones Legion -> Steam: inactivos")

    def cerrar_legion(self):
        if self.legion_hid:
            self.legion_hid.cerrar()
        if self.legion_virtual:
            self.legion_virtual.cerrar()
        self.legion_hid = self.legion_virtual = None

    def evento_legion(self, ahora):
        try:
            cambios = self.legion_hid.leer()
        except OSError:  # se desconectó el mando
            self.cerrar_legion()
            return
        for nombre, pulsado in cambios:
            self.actividad(ahora)
            log("botón", nombre, "pulsado" if pulsado else "soltado")
            try:
                self.legion_virtual.legion(nombre, pulsado)
            except OSError as e:
                log("botones Legion: error del mando virtual:", e)

    # ---- volumen ----
    def wpctl(self, *args):
        """wpctl (PipeWire) como el usuario de Arcadia, que es quien tiene la sesión de sonido."""
        env = {"XDG_RUNTIME_DIR": "/run/user/%d" % self.uid, "HOME": self.casa, "PATH": "/usr/bin:/bin"}
        try:
            return subprocess.run([RUNUSER, "-u", USUARIO, "--", "wpctl"] + list(args), env=env,
                                  capture_output=True, text=True, timeout=3).stdout
        except (OSError, subprocess.SubprocessError):
            return ""

    def evento_volumen(self, ev):
        if ev.type != E.EV_KEY or ev.value == 0 or self.reposo:
            return
        ahora = time.monotonic()
        if ev.code == E.KEY_MUTE:
            if ev.value != 1:
                return
            self.wpctl("set-mute", "@DEFAULT_AUDIO_SINK@", "toggle")
        elif ev.code in (E.KEY_VOLUMEUP, E.KEY_VOLUMEDOWN):
            if ev.value == 2 and ahora - self.t_volumen < 0.08:  # al mantener: repetición moderada
                return
            signo = "+" if ev.code == E.KEY_VOLUMEUP else "-"
            if signo == "+":
                self.wpctl("set-mute", "@DEFAULT_AUDIO_SINK@", "0")
            self.wpctl("set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", PASO_VOLUMEN + signo)
        else:
            return
        self.t_volumen = ahora
        salida = self.wpctl("get-volume", "@DEFAULT_AUDIO_SINK@")  # «Volume: 0.45 [MUTED]»
        try:
            nivel = float(salida.split()[1])
        except (IndexError, ValueError):
            return
        try:
            tmp = ARCHIVO_VOLUMEN + ".tmp"
            with open(tmp, "w") as f:
                f.write("%d %d\n" % (round(nivel * 100), 1 if "MUTED" in salida else 0))
            os.chmod(tmp, 0o644)
            os.replace(tmp, ARCHIVO_VOLUMEN)
        except OSError:
            pass

    def ordenes(self):
        try:
            datos = os.read(self.fifo, 4096).decode(errors="ignore")
        except BlockingIOError:
            return
        for linea in datos.split():
            if linea == "reposo":
                self.entrar_reposo(False)
            elif linea == "despertar":
                self.salir_reposo()
            elif linea.startswith("energia:"):  # «energia:maximo» al abrir un juego, «energia:» al volver
                self.energia_juego = linea[8:] or None
                self.t_ajustes, self.ajustes_mtime = 0.0, None  # releer ajustes (pudo cambiar el general)
                self.aplicar_energia()
            elif linea == "actualizar-arcadia":
                # paquete subido desde el panel web y confirmado en la pantalla de la consola
                paquete = os.path.join(self.casa, ".cache", "arcadia", "actualizacion", "arcadia.tar.gz")
                self.tarea_root("arcadia-actualizar", "/opt/arcadia/bin/arcadia-actualizar", paquete)
            elif linea in ("sistema:buscar", "sistema:instalar"):
                self.tarea_root("arcadia-sistema-act", "/opt/arcadia/bin/arcadia-sistema-act", linea[8:])

    @staticmethod
    def tarea_root(unidad, *cmd):
        """Ejecuta una tarea larga de root en su propia unidad de systemd: sigue aunque este servicio
        se reinicie (la actualización de Arcadia lo reinicia) y no se lanzan dos a la vez."""
        try:
            r = subprocess.run(["/usr/bin/systemd-run", "--unit=" + unidad, "--collect", "--quiet",
                                "--property=Type=exec", "/bin/bash"] + list(cmd),
                               timeout=20, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
            if r.returncode:
                log("arcadia-botones: no se pudo lanzar %s: %s" % (unidad, r.stderr.strip()))
        except (OSError, subprocess.SubprocessError) as e:
            log("arcadia-botones: no se pudo lanzar %s: %s" % (unidad, e))

    def ejecutar(self):
        log("arcadia-botones: vigilando mandos (usuario %s)" % USUARIO)
        while True:
            ahora = time.monotonic()
            if ahora - self.t_escaneo > 2:
                self.t_escaneo = ahora
                self.escanear()
                self.revisar_legion()
            if self.energia_puesta and ahora - self.t_vatios > 15:
                # el firmware (o AMD PMF) puede volver a sus límites: se reponen los de ryzenadj
                self.t_vatios = ahora
                energia.vatios(self.energia_puesta)
            fds = {d.fd: (p, d) for p, d in self.mandos.items()}
            fds_vol = {d.fd: (p, d) for p, d in self.otros.items()}
            fd_legion = [self.legion_hid.fd] if self.legion_hid else []
            try:
                listos, _, _ = select.select(list(fds) + list(fds_vol) + [self.fifo] + fd_legion, [], [],
                                             0.05 if self.encima is not None else 0.2)
            except (OSError, ValueError):
                self.t_escaneo = 0
                continue
            ahora = time.monotonic()
            for fd in listos:
                if fd == self.fifo:
                    self.ordenes()
                    continue
                if fd_legion and fd == fd_legion[0]:
                    if self.legion_hid:
                        self.evento_legion(ahora)
                    continue
                if fd in fds_vol:
                    ruta, d = fds_vol[fd]
                    try:
                        for ev in d.read():
                            if ev.type in (E.EV_KEY, E.EV_REL):
                                self.actividad(ahora)
                            if ev.code in TECLAS_VOLUMEN:
                                self.evento_volumen(ev)
                    except BlockingIOError:
                        pass
                    except OSError:
                        self.otros.pop(ruta, None)
                    continue
                ruta, d = fds[fd]
                try:
                    for ev in d.read():
                        self.evento(ruta, ev, ahora)
                except (OSError, BlockingIOError) as e:
                    if not isinstance(e, BlockingIOError):
                        self.quitar(ruta)
            if not self.reposo:
                for ruta, t in list(self.home.items()):
                    if ahora - t >= MANTENER:
                        self.home.clear()
                        self.entrar_reposo(True)
                        break
            self.revisar_suspension()
            self.revisar_inactividad(time.monotonic())
            if self.t_combo and ahora - self.t_combo >= MANTENER:
                self.t_combo = None
                self.cerrar_steam()
            if self.t_mas and ahora - self.t_mas >= MANTENER_MAS:
                self.t_mas = None
                self.abrir_menu_encima()
            if self.encima is not None:
                self.revisar_menu_encima(time.monotonic())
            if self.t_select and ahora - self.t_select >= MANTENER_GUARDAR:
                self.t_select = None  # una sola vez por pulsación
                self.guardar_partida()
            if self.matar_en and ahora >= self.matar_en[0]:
                vivos = set(self.pids_switch())
                for pid in self.matar_en[1]:
                    if pid not in vivos:
                        continue
                    try:
                        os.kill(pid, signal.SIGKILL)
                    except OSError:
                        pass
                self.matar_en = None
            if self.soltar_en and ahora >= self.soltar_en:
                self.soltar_en = None
                self.soltar_todos()
            # si la pantalla se encendió por otra vía (teclado o ratón), despertar también
            if self.reposo and ahora >= self.t_pantalla:
                self.t_pantalla = ahora + 1.0
                q = self.xset("q")
                if "Monitor is Off" in q:
                    self.vista_apagada = True
                elif self.vista_apagada and "Monitor is On" in q:
                    self.salir_reposo()


def main():
    Servicio().ejecutar()


if __name__ == "__main__":
    main()
