"""Wi-Fi (NetworkManager/nmcli) y Bluetooth (bluetoothctl) para la interfaz."""
import queue
import re
import subprocess
import threading
import time

NMCLI = ["sudo", "-n", "/usr/bin/nmcli"]


class ErrorRed(Exception):
    pass


def _run(cmd, timeout=30, entrada=None):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, input=entrada)
    except subprocess.TimeoutExpired:
        raise ErrorRed("La operación tardó demasiado")
    except OSError as e:
        raise ErrorRed(str(e))
    return r


def _campos(linea):
    """Separa una línea de 'nmcli -t' respetando los ':' escapados."""
    res, actual, esc = [], "", False
    for ch in linea:
        if esc:
            actual += ch
            esc = False
        elif ch == "\\":
            esc = True
        elif ch == ":":
            res.append(actual)
            actual = ""
        else:
            actual += ch
    res.append(actual)
    return res


# ------------------------------------------------------------------ Wi-Fi
def wifi_disponible():
    r = _run(NMCLI + ["-t", "-f", "TYPE,STATE", "device"], 10)
    if r.returncode != 0:
        return False
    return any(_campos(l)[0] == "wifi" for l in r.stdout.splitlines())


def wifi_encendido():
    r = _run(NMCLI + ["radio", "wifi"], 10)
    return r.stdout.strip() == "enabled"


def wifi_encender(si, recordar_estado=True):
    r = _run(NMCLI + ["radio", "wifi", "on" if si else "off"], 15)
    if r.returncode != 0:
        raise ErrorRed(r.stderr.strip() or "No se pudo cambiar el Wi-Fi")
    if recordar_estado:  # para volver a dejarlo igual después de reiniciar
        from . import estado_sistema
        estado_sistema.recordar(wifi=bool(si))


def wifi_guardadas():
    r = _run(NMCLI + ["-t", "-f", "NAME,TYPE", "connection", "show"], 10)
    return {c[0] for c in map(_campos, r.stdout.splitlines()) if len(c) >= 2 and c[1] == "802-11-wireless"}


def wifi_redes(rescan=True):
    """Lista [{'ssid', 'senal', 'segura', 'activa', 'guardada'}] ordenada por señal."""
    r = _run(NMCLI + ["-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi", "list",
                      "--rescan", "yes" if rescan else "no"], 40)
    if r.returncode != 0:
        raise ErrorRed(r.stderr.strip() or "No se pudo buscar redes")
    guardadas = wifi_guardadas()
    redes = {}
    for linea in r.stdout.splitlines():
        c = _campos(linea)
        if len(c) < 4 or not c[1]:
            continue
        ssid = c[1]
        try:
            senal = int(c[2])
        except ValueError:
            senal = 0
        actual = redes.get(ssid)
        activa = c[0].strip() == "*"
        if actual is None or senal > actual["senal"] or activa:
            redes[ssid] = {"ssid": ssid, "senal": senal, "segura": c[3] not in ("", "--"),
                           "activa": activa or bool(actual and actual["activa"]),
                           "guardada": ssid in guardadas}
    return sorted(redes.values(), key=lambda x: (not x["activa"], -x["senal"]))


def wifi_conectar(ssid, clave=None):
    if clave is None and ssid in wifi_guardadas():
        r = _run(NMCLI + ["connection", "up", "id", ssid], 60)
    else:
        cmd = NMCLI + ["device", "wifi", "connect", ssid]
        if clave:
            cmd += ["password", clave]
        r = _run(cmd, 60)
    if r.returncode != 0:
        msg = (r.stderr or r.stdout).strip()
        if "Secrets were required" in msg or "802-11-wireless-security.psk" in msg or "password" in msg.lower():
            raise ErrorRed("Contraseña incorrecta")
        raise ErrorRed(msg.replace("Error: ", "") or "No se pudo conectar")


def wifi_olvidar(ssid):
    r = _run(NMCLI + ["connection", "delete", "id", ssid], 20)
    if r.returncode != 0:
        raise ErrorRed(r.stderr.strip() or "No se pudo olvidar la red")


# ------------------------------------------------------------------ Bluetooth
_DISP = re.compile(r"^Device ([0-9A-F:]{17}) (.*)$")


def _btctl(*args, timeout=15):
    return _run(["bluetoothctl"] + list(args), timeout)


def bt_disponible():
    r = _btctl("show", timeout=8)
    return r.returncode == 0 and "Controller" in r.stdout


def bt_encendido():
    return "Powered: yes" in _btctl("show", timeout=8).stdout


def bt_encender(si, recordar_estado=True):
    _btctl("power", "on" if si else "off")
    if recordar_estado:  # Linux lo vuelve a encender al arrancar: Arcadia lo deja como estaba
        from . import estado_sistema
        estado_sistema.recordar(bt=bool(si))


def _lista(filtro=None):
    args = ["devices"] + ([filtro] if filtro else [])
    res = []
    for linea in _btctl(*args).stdout.splitlines():
        m = _DISP.match(linea.strip())
        if m:
            res.append((m.group(1), m.group(2)))
    return res


def bt_info(mac):
    info = {}
    for linea in _btctl("info", mac).stdout.splitlines():
        if ":" in linea:
            k, v = linea.strip().split(":", 1)
            info[k.strip()] = v.strip()
    return info


def bt_emparejados():
    res = []
    for mac, nombre in _lista("Paired"):
        info = bt_info(mac)
        res.append({"mac": mac, "nombre": info.get("Alias", nombre), "conectado": info.get("Connected") == "yes",
                    "icono": info.get("Icon", "")})
    return res


def bt_buscar(segundos=12):
    bt_encender(True)
    _run(["bluetoothctl", "--timeout", str(segundos), "scan", "on"], segundos + 10)
    emparejados = {m for m, _ in _lista("Paired")}
    res = []
    for mac, nombre in _lista():
        if mac in emparejados:
            continue
        # se omiten dispositivos sin nombre (el nombre es la propia MAC con guiones)
        if re.fullmatch(r"[0-9A-F]{2}(-[0-9A-F]{2}){5}", nombre):
            continue
        res.append({"mac": mac, "nombre": nombre})
    return res


def bt_emparejar(mac):
    """Empareja, confía y conecta usando un agente sin PIN (mandos, auriculares, teclados)."""
    p = subprocess.Popen(["bluetoothctl"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, bufsize=1)
    salida = queue.Queue()

    def leer():
        for linea in p.stdout:
            salida.put(linea)
        salida.put(None)

    threading.Thread(target=leer, daemon=True).start()

    def enviar(cmd):
        p.stdin.write(cmd + "\n")
        p.stdin.flush()

    try:
        enviar("agent NoInputNoOutput")
        enviar("default-agent")
        enviar("pair " + mac)
        ok = _esperar(p, salida, ("Pairing successful", "AlreadyExists"), ("Failed to pair", "not available"), 30)
        if not ok:
            raise ErrorRed("No se pudo emparejar. Pon el dispositivo en modo de emparejamiento y reintenta.")
        enviar("trust " + mac)
        enviar("connect " + mac)
        if not _esperar(p, salida, ("Connection successful",), ("Failed to connect",), 20):
            raise ErrorRed("Emparejado, pero no se pudo conectar todavía.")
    finally:
        try:
            enviar("quit")
        except (OSError, ValueError):
            pass
        try:
            p.wait(3)
        except subprocess.TimeoutExpired:
            p.kill()


def _esperar(p, salida, bien, mal, segundos):
    fin = time.monotonic() + segundos
    while time.monotonic() < fin:
        try:
            linea = salida.get(timeout=0.5)
        except queue.Empty:
            continue
        if linea is None:
            return False
        if any(b in linea for b in bien):
            return True
        if any(m in linea for m in mal):
            return False
    return False


def bt_conectar(mac):
    r = _btctl("connect", mac, timeout=25)
    if "Connection successful" not in r.stdout:
        raise ErrorRed("No se pudo conectar. ¿Está encendido y cerca?")


def bt_desconectar(mac):
    _btctl("disconnect", mac)


def bt_olvidar(mac):
    _btctl("remove", mac)
