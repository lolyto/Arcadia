"""Panel web de Arcadia: subir y borrar ROMs, BIOS y carátulas desde la red local."""
import html
import json
import os
import re
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from http.cookies import SimpleCookie

from . import caratulas, panel_pin, sistema_info
from .biblioteca import escanear
import shutil

# Intentos de PIN equivocados: tras 5 seguidos se espera 1 minuto (para todos)
INTENTOS = {"fallos": 0, "hasta": 0.0}
CANDADO = threading.Lock()
COOKIE = "arcadia_panel"

from .sistemas import SISTEMAS, POR_ID, BIOS, HOME, IMAGENES, PUERTO_WEB, ROMS

CAPTURAS = os.path.join(HOME, "capturas")  # Select + RB (arcadia-botones / RetroArch)


def lista_capturas():
    res = []
    try:
        for n in os.listdir(CAPTURAS):
            if os.path.splitext(n)[1].lower() in (".png", ".jpg"):
                st = os.stat(os.path.join(CAPTURAS, n))
                res.append({"nombre": n, "tam": st.st_size, "fecha": int(st.st_mtime)})
    except OSError:
        pass
    return sorted(res, key=lambda c: -c["fecha"])


def ruta_casa(rel):
    """Ruta dentro de la carpeta personal a partir de una ruta relativa («roms/nes»). Sin «..» ni
    archivos ocultos (configuración del sistema): devuelve None si se sale de la carpeta personal."""
    partes = [p for p in (rel or "").replace("\\", "/").split("/") if p and p != "."]
    if any(p == ".." or p.startswith(".") or "\x00" in p for p in partes):
        return None
    casa = os.path.realpath(HOME)
    r = os.path.realpath(os.path.join(casa, *partes))
    return r if r == casa or r.startswith(casa + os.sep) else None


def protegida(r):
    """Carpetas que usa Arcadia (roms, bios, capturas y la de cada consola)."""
    fijas = [ROMS, BIOS, CAPTURAS] + [s.carpeta for s in SISTEMAS]
    return r in {os.path.realpath(p) for p in fijas}


def listar_carpeta(rel):
    r = ruta_casa(rel)
    if not r or not os.path.isdir(r):
        return None
    carpetas, archivos = [], []
    for n in os.listdir(r):
        if n.startswith("."):
            continue
        p = os.path.join(r, n)
        try:
            st = os.stat(p)
        except OSError:
            continue
        if os.path.isdir(p):
            carpetas.append({"nombre": n, "fecha": int(st.st_mtime)})
        else:
            archivos.append({"nombre": n, "tam": st.st_size, "fecha": int(st.st_mtime)})
    clave = lambda x: x["nombre"].lower()
    return {"ruta": os.path.relpath(r, os.path.realpath(HOME)).replace(os.sep, "/").lstrip("."),
            "carpetas": sorted(carpetas, key=clave), "archivos": sorted(archivos, key=clave)}


def ruta_captura(q):
    n = os.path.basename(q.get("nombre", [""])[0])
    ruta = os.path.join(CAPTURAS, n)
    return ruta if n and not n.startswith(".") and os.path.isfile(ruta) else None
from .version import VERSION

# Archivos complementarios de juegos en CD (los .cue apuntan a ellos)
AUXILIARES = (".bin", ".img", ".raw", ".sub", ".ccd", ".wav", ".ogg", ".mp3", ".sbi", ".iso")

RUTAS_BIOS = {}
for _s in SISTEMAS:
    for _arch, _desc, _obl in _s.bios:
        if not _arch.endswith("/"):
            RUTAS_BIOS[os.path.basename(_arch).lower()] = _arch

BIOS_PS2 = "pcsx2/bios"


def ruta_bios(nombre):
    """Ruta relativa a ~/bios donde va un archivo de BIOS subido."""
    n = nombre.lower()
    if n.endswith(".zip") and ("firm" in n or "key" in n or n.startswith(("fw", "switch"))):
        return "switch/" + nombre  # firmware o claves de Switch: se instalan al terminar de subirlos
    if n in RUTAS_BIOS:
        return RUTAS_BIOS[n]
    # BIOS de PS2: scph*.bin/.nvm/.mec, ps2-*.bin (los de PS1 ya están en RUTAS_BIOS)
    if n.startswith(("scph", "ps2")) and n.endswith((".bin", ".nvm", ".mec", ".rom0", ".rom1", ".erom")):
        return os.path.join(BIOS_PS2, nombre)
    return nombre


FIRMWARE = {"estado": ""}  # mensaje de la instalación del firmware de Switch


def instalar_firmware(ruta):
    from . import switch
    if switch.zip_de_claves(ruta):  # zip con prod.keys / title.keys, no un firmware
        try:
            hechas = switch.instalar_claves(ruta)
            os.remove(ruta)
            FIRMWARE["estado"] = "Claves instaladas: %s (generación 0x%02x)" % (
                ", ".join(hechas), switch.generacion_claves())
        except Exception as e:
            FIRMWARE["estado"] = "No se pudieron instalar las claves: %s" % e
        return
    FIRMWARE["estado"] = "Instalando el firmware…"
    try:
        n = switch.instalar_firmware(ruta)
        os.remove(ruta)
        FIRMWARE["estado"] = "Firmware instalado (%d archivos)" % n
    except Exception as e:
        FIRMWARE["estado"] = "No se pudo instalar el firmware: %s" % e


def instalar_firmware_ps3():
    """Firmware de PS3 recién subido: RPCS3 lo instala sin ventanas (si RPCS3 ya está instalado;
    si no, se instala al instalar RPCS3 o al abrir el primer juego)."""
    from . import rpcs3
    if not rpcs3.instalado():
        FIRMWARE["estado"] = "Firmware de PS3 guardado: se instala al instalar RPCS3 (Ajustes → RPCS3)"
        return
    FIRMWARE["estado"] = "Instalando el firmware de PS3…"
    try:
        rpcs3.instalar_firmware()
        FIRMWARE["estado"] = "Firmware de PS3 instalado"
    except Exception as e:
        FIRMWARE["estado"] = "No se pudo instalar el firmware de PS3: %s" % e


def bios_presente(archivo):
    if archivo == "switch/firmware.zip":
        from . import switch
        return bool(switch.firmware())
    if archivo == "ps3/PS3UPDAT.PUP":
        from . import rpcs3
        if rpcs3.firmware_instalado():
            return True
    ruta = os.path.join(BIOS, archivo)
    if archivo.endswith("/"):  # carpeta: PS2 necesita algún .bin; las demás, que no esté vacía
        try:
            if "pcsx2" not in archivo:
                return bool(os.listdir(ruta))
            return any(f.lower().endswith(".bin") for f in os.listdir(ruta))
        except OSError:
            return False
    return os.path.isfile(ruta)

BLOQUE = 1024 * 1024


def nombre_seguro(n):
    n = os.path.basename((n or "").replace("\\", "/")).strip()
    if not n or n.startswith(".") or "\x00" in n:
        return None
    return n


class Buscador:
    """Busca carátulas en segundo plano: al subir juegos y cada 30 minutos."""

    def __init__(self):
        self.evento = threading.Event()
        self.buscando = False
        self.mensaje = ""
        self.forzar = False
        threading.Thread(target=self.bucle, daemon=True).start()

    def pedir(self, forzar=False):
        self.forzar = self.forzar or forzar
        self.evento.set()

    def bucle(self):
        time.sleep(20)
        while True:
            forzar, self.forzar = self.forzar, False
            self.buscando = True
            try:
                def progreso(i, n, titulo):
                    self.mensaje = "Buscando %d de %d: %s" % (i, n, titulo)
                bajadas, revisados, sin = caratulas.buscar_todas(progreso, forzar)
                self.mensaje = ("Última búsqueda: %d carátulas nuevas, %d sin encontrar" % (bajadas, sin)
                                if revisados else "Todos los juegos tienen carátula")
            except Exception as e:
                self.mensaje = "Error buscando carátulas: %s" % e
            self.buscando = False
            self.evento.wait(1800)
            self.evento.clear()
            time.sleep(3)  # agrupa varias subidas seguidas


BUSCADOR = None


def carpeta_chd(archivo):
    """MAME busca los discos (.chd) de un juego en una carpeta con el nombre de su .zip:
    roms/mame/kinst.zip → roms/mame/kinst/*.chd"""
    return os.path.join(POR_ID["mame"].carpeta, os.path.splitext(archivo)[0])


def chds_de(archivo):
    """[(nombre, tamaño)] de los .chd de un juego de MAME."""
    c = carpeta_chd(archivo)
    try:
        return sorted((n, os.path.getsize(os.path.join(c, n))) for n in os.listdir(c)
                      if n.lower().endswith(".chd") and os.path.isfile(os.path.join(c, n)))
    except OSError:
        return []


def archivos_asociados(ruta):
    """Archivos que forman parte del mismo juego: pistas de un .cue/.gdi/.ccd o discos de un .m3u."""
    ext = os.path.splitext(ruta)[1].lower()
    carpeta = os.path.dirname(ruta)
    nombres = []
    try:
        with open(ruta, encoding="utf-8", errors="ignore") as f:
            texto = f.read(200000)
    except OSError:
        return []
    if ext == ".cue":
        nombres = re.findall(r'^\s*FILE\s+"?(.+?)"?\s+\w+\s*$', texto, re.M | re.I)
    elif ext == ".gdi":
        for linea in texto.splitlines()[1:]:
            m = re.match(r'^\s*\d+\s+\d+\s+\d+\s+\d+\s+"?(.+?)"?\s+\d+\s*$', linea)
            if m:
                nombres.append(m.group(1))
    elif ext == ".m3u":
        nombres = [l.strip() for l in texto.splitlines() if l.strip() and not l.startswith("#")]
    elif ext == ".ccd":
        stem = os.path.splitext(ruta)[0]
        return [stem + e for e in (".img", ".sub") if os.path.isfile(stem + e)]
    res = []
    for n in nombres:
        p = os.path.normpath(os.path.join(carpeta, n))
        if os.path.dirname(p) == carpeta and os.path.isfile(p) and p != ruta:
            res.append(p)
            if p.lower().endswith((".cue", ".gdi", ".ccd")):  # discos de un .m3u
                res += archivos_asociados(p)
    return res


def _info_firmware():
    from . import switch
    fw = switch.firmware()
    partes = []
    if fw:
        partes.append("instalado" + (" versión " + fw["version"] if fw.get("version") else ""))
    if FIRMWARE["estado"]:
        partes.append(FIRMWARE["estado"])
    return "  ·  " + "  ·  ".join(partes) if partes else ""


ACTUALIZACION = os.path.join(HOME, ".cache", "arcadia", "actualizacion")  # paquete subido, por confirmar


from .actualizar_github import version_paquete  # noqa: E402  (la misma comprobación para los dos caminos)


def zip_registros():
    """Zip temporal con los registros de Arcadia, para diagnosticar problemas. Devuelve la ruta."""
    import glob
    import subprocess
    import tempfile
    import zipfile
    cache = os.path.join(HOME, ".cache", "arcadia")
    os.makedirs(cache, exist_ok=True)
    fd, ruta = tempfile.mkstemp(prefix="registros-", suffix=".zip", dir=cache)
    os.close(fd)

    def salida(cmd):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
            return r.stdout + r.stderr
        except (OSError, subprocess.SubprocessError) as e:
            return "(%s: %s)\n" % (" ".join(cmd), e)
    try:
        with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as z:
            for p in sorted(glob.glob(os.path.join(cache, "*.log")) + glob.glob("/var/log/arcadia-*.log")):
                try:
                    if os.path.getsize(p) > 20 << 20:  # muy grande: solo el final
                        with open(p, "rb") as f:
                            f.seek(-(20 << 20), 2)
                            z.writestr(os.path.basename(p), f.read())
                    else:
                        z.write(p, os.path.basename(p))
                except OSError:
                    pass
            info = "Arcadia %s\n%s\n%s\n%s" % (
                VERSION, salida(["uname", "-a"]), salida(["df", "-h", HOME, os.path.join(HOME, "roms")]),
                salida(["free", "-h"]))
            z.writestr("sistema.txt", info)
            z.writestr("servicios.txt", salida(["journalctl", "-b", "--no-pager", "-n", "3000", "-u", "arcadia-botones",
                                                "-u", "arcadia-web", "-u", "arcadia-revertir"]))
    except Exception:
        os.remove(ruta)
        raise
    return ruta


def _leer_json(ruta):
    try:
        with open(ruta) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def estado_actualizacion():
    return {"pendiente": _leer_json(os.path.join(ACTUALIZACION, "pendiente.json")),
            "instalacion": _leer_json("/run/arcadia/actualizar.json")}


def estado():
    from . import respaldo
    juegos = escanear()
    libre, total = sistema_info.espacio_libre()
    sistemas = []
    for s in SISTEMAS:
        lista = []
        for j in juegos.get(s.id, []):
            try:
                tam = os.path.getsize(j.ruta)
            except OSError:
                tam = 0
            chd = chds_de(j.archivo) if s.id == "mame" else []
            lista.append({"archivo": j.archivo, "titulo": j.titulo, "tags": j.tags,
                          "tam": tam + sum(t for _, t in chd), "portada": bool(j.portada),
                          "chd": [n for n, _ in chd]})
        sistemas.append({
            "id": s.id, "nombre": s.nombre, "fabricante": s.fabricante, "anio": s.anio,
            "color": "#%02x%02x%02x" % s.color,
            "exts": [e[1:] for e in s.exts], "nucleo": s.nucleo,
            "nucleo_ok": bool(s.ruta_nucleo()), "juegos": lista,
            "bios": [{"archivo": a, "desc": d + (_info_firmware() if a == "switch/firmware.zip" else ""),
                      "obligatoria": o, "presente": bios_presente(a)} for a, d, o in s.bios],
        })
    extra = []
    for raiz, _dirs, archivos in os.walk(BIOS):
        for a in archivos:
            extra.append(os.path.relpath(os.path.join(raiz, a), BIOS).replace(os.sep, "/"))
    car = caratulas.resumen()
    car.update({"buscando": bool(BUSCADOR and BUSCADOR.buscando), "mensaje": BUSCADOR.mensaje if BUSCADOR else ""})
    return {"version": VERSION, "ip": sistema_info.ip_local(), "libre": libre, "total": total,
            "sistemas": sistemas, "bios_archivos": sorted(extra), "caratulas": car,
            "capturas": lista_capturas(), "respaldo": respaldo.resumen(),
            "actualizacion": estado_actualizacion()}


class Manejador(BaseHTTPRequestHandler):
    server_version = "Arcadia/" + VERSION

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

    def responder(self, codigo, cuerpo, tipo="application/json; charset=utf-8", extra=()):
        if isinstance(cuerpo, (dict, list)):
            cuerpo = json.dumps(cuerpo, ensure_ascii=False)
        if isinstance(cuerpo, str):
            cuerpo = cuerpo.encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(cuerpo)

    # ---- PIN ----
    def autorizado(self):
        """Navegador que ya escribió el PIN (cookie) o programa que lo manda en X-Arcadia-PIN."""
        cab = self.headers.get("X-Arcadia-PIN")
        if cab:
            return panel_pin.comprobar(cab)
        try:
            c = SimpleCookie(self.headers.get("Cookie", ""))
        except Exception:
            return False
        return COOKIE in c and panel_pin.sesion_valida(c[COOKIE].value)

    def puerta(self, u):
        """True si la petición puede seguir; si no, ya respondió (página del PIN o 401)."""
        if self.autorizado():
            return True
        local = self.client_address[0] in ("127.0.0.1", "::1")
        if u.path == "/api/caratulas" and self.command == "POST" and local:
            return True  # la propia consola (descargas del navegador) pide buscar carátulas
        if u.path == "/api/entrar" and self.command == "POST":
            self.post_entrar()
        elif u.path == "/" and self.command == "GET":
            panel_pin.avisar_pedido()
            equipo = html.escape(socket.gethostname() or "Arcadia")
            self.responder(200, PAGINA_PIN.replace("@EQUIPO@", equipo), "text/html; charset=utf-8")
        else:
            self.error(401, "Falta el PIN del panel: recarga la página.")
        return False

    def post_entrar(self):
        try:
            n = min(int(self.headers.get("Content-Length", "0")), 1000)
            intento = json.loads(self.rfile.read(n) or b"{}").get("pin", "")
        except (ValueError, AttributeError):
            intento = ""
        with CANDADO:
            espera = INTENTOS["hasta"] - time.time()
            if espera > 0:
                return self.error(429, "Demasiados intentos. Espera %d segundos." % (espera + 1))
            if not panel_pin.comprobar(intento):
                INTENTOS["fallos"] += 1
                if INTENTOS["fallos"] >= 5:
                    INTENTOS.update(fallos=0, hasta=time.time() + 60)
                return self.error(403, "PIN incorrecto. Míralo en la pantalla de la consola.")
            INTENTOS["fallos"] = 0
        token = panel_pin.crear_sesion()
        self.responder(200, {"ok": True}, extra=[(
            "Set-Cookie", "%s=%s; Path=/; Max-Age=31536000; HttpOnly; SameSite=Lax" % (COOKIE, token))])

    def error(self, codigo, msg):
        self.responder(codigo, {"error": msg})

    def enviar_archivo(self, ruta, nombre):
        from urllib.parse import quote
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(os.path.getsize(ruta)))
        self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(nombre))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        with open(ruta, "rb") as f:
            shutil.copyfileobj(f, self.wfile, BLOQUE)

    def destino(self, q, crear=False):
        """Resuelve la ruta del archivo a partir de los parámetros. Devuelve (ruta, error)."""
        dest = q.get("destino", ["roms"])[0]
        nombre = nombre_seguro(q.get("nombre", [""])[0])
        if not nombre:
            return None, "Nombre de archivo no válido"
        ext = os.path.splitext(nombre)[1].lower()
        if dest == "bios":
            ruta = os.path.join(BIOS, ruta_bios(nombre))
        elif dest == "archivos":
            carpeta = ruta_casa(q.get("carpeta", [""])[0])
            if not carpeta or not os.path.isdir(carpeta):
                return None, "Carpeta no válida"
            ruta = os.path.join(carpeta, nombre)
        elif dest == "roms":
            s = POR_ID.get(q.get("sistema", [""])[0])
            if not s:
                return None, "Consola desconocida"
            if ext in IMAGENES:
                ruta = os.path.join(s.carpeta_media, nombre)
            elif s.id == "mame" and ext == ".chd":
                # disco de un juego de MAME: a la carpeta del juego (botón «CHD» del juego en el panel,
                # o un .chd con el mismo nombre que el .zip del juego)
                juego = nombre_seguro(q.get("juego", [""])[0])
                if not juego:
                    stem = os.path.splitext(nombre)[0]
                    juego = next((stem + e for e in s.exts if os.path.isfile(os.path.join(s.carpeta, stem + e))), None)
                if not juego or not os.path.isfile(os.path.join(s.carpeta, juego)):
                    return None, ("«%s»: los .chd de MAME van en la carpeta de su juego. Sube primero el "
                                  ".zip del juego y luego usa su botón «CHD» en la lista." % nombre)
                ruta = os.path.join(carpeta_chd(juego), nombre)
            elif ext in s.exts or ext in AUXILIARES:
                ruta = os.path.join(s.carpeta, nombre)
            else:
                return None, "«%s» no es un formato de %s (usa: %s)" % (
                    nombre, s.nombre, ", ".join(e[1:] for e in s.exts))
        else:
            return None, "Destino no válido"
        if crear:
            os.makedirs(os.path.dirname(ruta), exist_ok=True)
        return ruta, None

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if not self.puerta(u):
            return
        if u.path == "/api/registros":
            try:
                ruta = zip_registros()
            except OSError as e:
                return self.error(500, "No se pudieron reunir los registros: %s" % e)
            try:
                self.enviar_archivo(ruta, "registros-%s-%s.zip" % (
                    re.sub(r"[^A-Za-z0-9_-]", "", socket.gethostname() or "arcadia"), time.strftime("%Y-%m-%d_%H%M")))
            finally:
                os.remove(ruta)
            return
        if u.path == "/":
            equipo = html.escape(socket.gethostname() or "Arcadia")
            self.responder(200, PAGINA.replace("@EQUIPO@", equipo), "text/html; charset=utf-8")
        elif u.path == "/api/estado":
            self.responder(200, estado())
        elif u.path == "/api/portada":
            s = POR_ID.get(q.get("sistema", [""])[0])
            nombre = nombre_seguro(q.get("archivo", [""])[0])
            if not s or not nombre:
                return self.error(404, "No encontrada")
            stem = os.path.splitext(nombre)[0]
            for ext in IMAGENES:
                p = os.path.join(s.carpeta_media, stem + ext)
                if os.path.isfile(p):
                    with open(p, "rb") as f:
                        datos = f.read()
                    tipo = "image/png" if ext == ".png" else "image/webp" if ext == ".webp" else "image/jpeg"
                    return self.responder(200, datos, tipo)
            self.error(404, "No encontrada")
        elif u.path == "/api/archivos":
            res = listar_carpeta(q.get("ruta", [""])[0])
            self.responder(200, res) if res else self.error(404, "La carpeta no existe")
        elif u.path == "/api/descargar":
            ruta = ruta_casa(q.get("ruta", [""])[0])
            if not ruta or not os.path.isfile(ruta):
                return self.error(404, "El archivo no existe")
            self.enviar_archivo(ruta, os.path.basename(ruta))
        elif u.path == "/api/captura":
            ruta = ruta_captura(q)
            if not ruta:
                return self.error(404, "No encontrada")
            with open(ruta, "rb") as f:
                datos = f.read()
            self.responder(200, datos, "image/png" if ruta.lower().endswith(".png") else "image/jpeg")
        elif u.path == "/api/respaldo":
            from . import respaldo
            auto = q.get("automatico", [""])[0]
            if auto:
                ruta = respaldo.ruta_automatico(auto)
                if not ruta:
                    return self.error(404, "No existe")
                return self.enviar_archivo(ruta, os.path.basename(ruta))
            try:
                ruta = respaldo.zip_temporal()
            except OSError as e:
                return self.error(500, "No se pudo crear el respaldo: %s" % e)
            try:
                self.enviar_archivo(ruta, respaldo.nombre_zip())
            finally:
                os.remove(ruta)
        else:
            self.error(404, "No encontrado")

    def recibir(self, ruta, maximo=None):
        """Guarda el cuerpo de la petición en «ruta». Devuelve un mensaje de error o None."""
        try:
            restante = int(self.headers.get("Content-Length", "-1"))
        except ValueError:
            restante = -1
        if restante < 0:
            return "Falta Content-Length"
        if maximo and restante > maximo:
            return "El archivo es demasiado grande"
        libre, _ = sistema_info.espacio_libre()
        if restante > libre - 50 * 1024 * 1024:
            return "No hay espacio suficiente en el disco"
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        try:
            with open(ruta, "wb") as f:
                while restante > 0:
                    trozo = self.rfile.read(min(BLOQUE, restante))
                    if not trozo:
                        raise OSError("conexión interrumpida")
                    f.write(trozo)
                    restante -= len(trozo)
        except OSError as e:
            try:
                os.remove(ruta)
            except OSError:
                pass
            return "Error al guardar: %s" % e
        return None

    def put_restaurar(self):
        from . import respaldo
        tmp = os.path.join(HOME, ".cache", "arcadia", ".restaurar-%d.zip" % os.getpid())
        err = self.recibir(tmp, 4 << 30)
        if err:
            return self.error(400, err)
        try:
            n, previo = respaldo.restaurar(tmp)
        except respaldo.ErrorRespaldo as e:
            return self.error(400, str(e))
        except OSError as e:
            return self.error(500, "No se pudo restaurar: %s" % e)
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass
        self.responder(200, {"ok": True, "restaurados": n, "previo": previo})

    def put_actualizar(self):
        """Paquete arcadia.tar.gz: queda pendiente hasta que se confirma en la pantalla de la consola."""
        tmp = os.path.join(ACTUALIZACION, ".subiendo.tar.gz")
        err = self.recibir(tmp, 200 << 20)
        if err:
            return self.error(400, err)
        version = version_paquete(tmp)
        if not version:
            os.remove(tmp)
            return self.error(400, "Ese archivo no es un paquete de Arcadia (arcadia.tar.gz).")
        os.replace(tmp, os.path.join(ACTUALIZACION, "arcadia.tar.gz"))
        with open(os.path.join(ACTUALIZACION, "pendiente.json"), "w") as f:
            json.dump({"version": version, "fecha": int(time.time())}, f)
        self.responder(200, {"ok": True, "version": version})

    def do_PUT(self):
        u = urlparse(self.path)
        if not self.puerta(u):
            return
        if u.path == "/api/restaurar":
            return self.put_restaurar()
        if u.path == "/api/actualizar":
            return self.put_actualizar()
        if u.path != "/api/subir":
            return self.error(404, "No encontrado")
        q = parse_qs(u.query)
        ruta, err = self.destino(q, crear=True)
        if err:
            return self.error(400, err)
        try:
            restante = int(self.headers.get("Content-Length", "-1"))
        except ValueError:
            restante = -1
        if restante < 0:
            return self.error(411, "Falta Content-Length")
        libre, _ = sistema_info.espacio_libre()
        if restante > libre - 50 * 1024 * 1024:
            return self.error(507, "No hay espacio suficiente en el disco")
        tmp = os.path.join(os.path.dirname(ruta), ".subiendo-" + os.path.basename(ruta))
        try:
            with open(tmp, "wb") as f:
                while restante > 0:
                    trozo = self.rfile.read(min(BLOQUE, restante))
                    if not trozo:
                        raise OSError("conexión interrumpida")
                    f.write(trozo)
                    restante -= len(trozo)
            os.replace(tmp, ruta)
            # una carátula nueva reemplaza a las anteriores del mismo juego con otra extensión
            stem, ext = os.path.splitext(ruta)
            if ext.lower() in IMAGENES and os.path.basename(os.path.dirname(ruta)) == "media":
                for otra in IMAGENES:
                    if otra != ext.lower() and os.path.isfile(stem + otra):
                        os.remove(stem + otra)
        except OSError as e:
            try:
                os.remove(tmp)
            except OSError:
                pass
            return self.error(500, "Error al guardar: %s" % e)
        if q.get("destino", [""])[0] == "bios" and os.path.dirname(ruta) == os.path.join(BIOS, "switch") \
                and ruta.lower().endswith(".zip"):
            threading.Thread(target=instalar_firmware, args=(ruta,), daemon=True).start()
        if q.get("destino", [""])[0] == "bios" and os.path.basename(ruta).upper() == "PS3UPDAT.PUP":
            threading.Thread(target=instalar_firmware_ps3, daemon=True).start()
        en_roms = q.get("destino", ["roms"])[0] == "roms" or ruta.startswith(os.path.realpath(ROMS) + os.sep)
        if BUSCADOR and en_roms and os.path.splitext(ruta)[1].lower() not in IMAGENES:
            BUSCADOR.pedir()
        self.responder(200, {"ok": True, "ruta": ruta})

    def do_POST(self):
        u = urlparse(self.path)
        if not self.puerta(u):
            return
        if u.path == "/api/entrar":
            return self.post_entrar()
        if u.path == "/api/caratulas":
            if BUSCADOR:
                BUSCADOR.pedir(forzar=True)
            return self.responder(200, {"ok": True})
        q = parse_qs(u.query)
        ruta = ruta_casa(q.get("ruta", [""])[0])
        if u.path in ("/api/carpeta", "/api/renombrar", "/api/mover"):
            if not ruta or not os.path.exists(ruta):
                return self.error(404, "No existe")
            if u.path != "/api/carpeta" and (protegida(ruta) or ruta == os.path.realpath(HOME)):
                return self.error(400, "Esta carpeta la usa Arcadia: no se puede renombrar ni mover")
            try:
                if u.path == "/api/carpeta":  # crear una carpeta dentro de «ruta»
                    nombre = nombre_seguro(q.get("nombre", [""])[0])
                    if not nombre:
                        return self.error(400, "Nombre no válido")
                    os.makedirs(os.path.join(ruta, nombre), exist_ok=True)
                elif u.path == "/api/renombrar":
                    nombre = nombre_seguro(q.get("nombre", [""])[0])
                    if not nombre:
                        return self.error(400, "Nombre no válido")
                    nueva = os.path.join(os.path.dirname(ruta), nombre)
                    if os.path.exists(nueva):
                        return self.error(409, "Ya existe «%s»" % nombre)
                    os.rename(ruta, nueva)
                else:  # mover a otra carpeta de la carpeta personal
                    destino = ruta_casa(q.get("destino", [""])[0])
                    if not destino or not os.path.isdir(destino):
                        return self.error(400, "La carpeta de destino no existe")
                    nueva = os.path.join(destino, os.path.basename(ruta))
                    if os.path.exists(nueva):
                        return self.error(409, "En el destino ya hay un archivo con ese nombre")
                    if os.path.isdir(ruta) and (destino + os.sep).startswith(ruta + os.sep):
                        return self.error(400, "No se puede mover una carpeta dentro de sí misma")
                    shutil.move(ruta, nueva)
                    if BUSCADOR and nueva.startswith(os.path.realpath(ROMS) + os.sep):
                        BUSCADOR.pedir()
            except OSError as e:
                return self.error(500, str(e))
            return self.responder(200, {"ok": True})
        self.error(404, "No encontrado")

    def do_DELETE(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if not self.puerta(u):
            return
        if u.path == "/api/captura":
            ruta = ruta_captura(q)
            if not ruta:
                return self.error(404, "No encontrada")
            os.remove(ruta)
            return self.responder(200, {"ok": True})
        if u.path == "/api/archivo":
            ruta = ruta_casa(q.get("ruta", [""])[0])
            if not ruta or ruta == os.path.realpath(HOME) or not os.path.exists(ruta):
                return self.error(404, "No existe")
            if protegida(ruta):
                return self.error(400, "Esta carpeta la usa Arcadia y no se puede borrar")
            try:
                shutil.rmtree(ruta) if os.path.isdir(ruta) and not os.path.islink(ruta) else os.remove(ruta)
            except OSError as e:
                return self.error(500, str(e))
            return self.responder(200, {"ok": True})
        if u.path != "/api/borrar":
            return self.error(404, "No encontrado")
        if q.get("destino", ["roms"])[0] == "roms" and q.get("sistema", [""])[0] == "ps3":
            # juego de PS3 en formato carpeta (<juego>/PS3_GAME/…): se borra la carpeta entera
            from .biblioteca import es_carpeta_ps3
            n = nombre_seguro(q.get("nombre", [""])[0])
            p = os.path.join(POR_ID["ps3"].carpeta, n) if n else ""
            if p and os.path.isdir(p) and not os.path.islink(p) and es_carpeta_ps3(p):
                shutil.rmtree(p)
                for ext in IMAGENES:
                    try:
                        os.remove(os.path.join(POR_ID["ps3"].carpeta_media, n + ext))
                    except OSError:
                        pass
                return self.responder(200, {"ok": True})
        ruta, err = self.destino(q)
        if err:
            return self.error(400, err)
        if not os.path.isfile(ruta):
            return self.error(404, "El archivo no existe")
        asociados = archivos_asociados(ruta)
        os.remove(ruta)
        for a in asociados:  # pistas .bin de un .cue, discos de un .m3u, etc.
            try:
                os.remove(a)
            except OSError:
                pass
        if q.get("destino", ["roms"])[0] == "roms" and q.get("sistema", [""])[0] == "mame" \
                and os.path.splitext(ruta)[1].lower() != ".chd":
            c = carpeta_chd(os.path.basename(ruta))  # sus discos .chd
            if os.path.isdir(c) and not os.path.islink(c):
                shutil.rmtree(c, ignore_errors=True)
        # al borrar un juego se borra también su carátula
        if q.get("destino", ["roms"])[0] == "roms" and os.path.splitext(ruta)[1].lower() not in IMAGENES:
            s = POR_ID[q["sistema"][0]]
            stem = os.path.splitext(os.path.basename(ruta))[0]
            for ext in IMAGENES:
                p = os.path.join(s.carpeta_media, stem + ext)
                if os.path.isfile(p):
                    os.remove(p)
        self.responder(200, {"ok": True})


PAGINA_PIN = r"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Arcadia · @EQUIPO@</title>
<style>
body{margin:0;min-height:100vh;display:grid;place-items:center;background:#28282c;color:#f0f0f2;
  font-family:"Noto Sans","Segoe UI",system-ui,sans-serif}
.caja{background:#3a3a3f;border-radius:26px;padding:36px 40px;width:min(420px,90vw);text-align:center}
.logo{width:64px;height:64px;border-radius:50%;background:#ff6050;display:grid;place-items:center;font-weight:800;
  font-size:30px;margin:0 auto 14px}
h1{margin:0 0 6px;font-size:26px}p{color:#a0a0a8;font-size:15px;line-height:1.45}
input{font:inherit;font-size:34px;letter-spacing:12px;text-align:center;width:100%;box-sizing:border-box;color:#f0f0f2;
  background:#46464c;border:2px solid #525258;border-radius:18px;padding:12px}
input:focus{outline:none;border-color:#00c4f0}
button{font:inherit;font-size:18px;margin-top:18px;width:100%;color:#f0f0f2;background:#46464c;border:2px solid #00c4f0;
  border-radius:999px;padding:12px;cursor:pointer}
#err{color:#ff5a50;min-height:22px;margin-top:12px;font-size:15px}
</style></head><body>
<form class="caja" id="f"><div class="logo">A</div><h1>@EQUIPO@</h1>
<p>Escribe el PIN que aparece ahora en la pantalla de la consola.<br>
También está en <b>Panel web</b> (inicio) y en <b>Ajustes → Panel web y PIN</b>.</p>
<input id="pin" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="······" autofocus>
<button>Entrar</button><div id="err"></div></form>
<script>
document.getElementById("f").onsubmit=async e=>{e.preventDefault();
  const r=await fetch("/api/entrar",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({pin:document.getElementById("pin").value})});
  if(r.ok)return location.reload();
  let d={};try{d=await r.json()}catch(_){}document.getElementById("err").textContent=d.error||"Error "+r.status;};
</script></body></html>"""

PAGINA = r"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Arcadia · @EQUIPO@</title>
<style>
:root{--fondo:#28282c;--panel:#3a3a3f;--panel2:#46464c;--texto:#f0f0f2;--texto2:#a0a0a8;--acento:#00c4f0;--linea:#525258;--rojo:#ff5a50;--verde:#3fcf6e}
*{box-sizing:border-box}body{margin:0;background:var(--fondo);color:var(--texto);font-family:"Noto Sans","Segoe UI",system-ui,sans-serif}
header{display:flex;align-items:center;gap:16px;padding:22px 32px;border-bottom:2px solid var(--linea)}
header .logo{width:46px;height:46px;border-radius:50%;background:#ff6050;display:grid;place-items:center;font-weight:800;font-size:22px}
header h1{margin:0;font-size:26px}header .info{margin-left:auto;color:var(--texto2);text-align:right;font-size:14px}
header{position:relative}
header .equipo{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);display:flex;align-items:center;gap:10px;
  background:var(--panel);border:2px solid var(--linea);border-radius:999px;padding:8px 22px;font-size:20px;font-weight:700;white-space:nowrap}
header .equipo::before{content:"";width:12px;height:12px;border-radius:50%;background:var(--verde);box-shadow:0 0 8px var(--verde)}
@media(max-width:760px){header{flex-wrap:wrap}header .equipo{position:static;transform:none;order:3;margin:6px auto 0}}
main{max-width:1100px;margin:0 auto;padding:24px}
section{background:var(--panel);border-radius:22px;padding:22px 26px;margin-bottom:22px}
h2{margin:0 0 14px;font-size:20px}
select,button,input[type=text]{font:inherit;color:var(--texto);background:var(--panel2);border:2px solid var(--linea);border-radius:999px;padding:9px 18px}
button{cursor:pointer}button:hover,select:hover{border-color:var(--acento)}button.peligro:hover{border-color:var(--rojo);color:var(--rojo)}
.zona{margin-top:14px;border:3px dashed var(--linea);border-radius:20px;padding:34px;text-align:center;color:var(--texto2);cursor:pointer;transition:.15s}
.zona.activa,.zona:hover{border-color:var(--acento);color:var(--texto)}
.cola{margin-top:12px;display:grid;gap:8px}.item{background:var(--panel2);border-radius:14px;padding:10px 14px;font-size:14px}
.barra{height:6px;border-radius:3px;background:var(--linea);margin-top:6px;overflow:hidden}.barra i{display:block;height:100%;width:0;background:var(--acento);transition:width .1s}
.item.ok .barra i{background:var(--verde)}.item.mal{color:var(--rojo)}
.ayuda{color:var(--texto2);font-size:14px;margin-top:8px}
.sis{border-top:2px solid var(--linea);padding:12px 0}.sis:first-of-type{border-top:0}
.sis>summary{cursor:pointer;display:flex;align-items:center;gap:12px;font-weight:700;list-style:none}
.sis>summary::-webkit-details-marker{display:none}
.chip{width:16px;height:16px;border-radius:5px;flex:none}.cuenta{color:var(--texto2);font-weight:400}
.aviso{color:#ffb84d;font-weight:400;font-size:14px}
.juegos{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:14px;margin-top:14px}
.juego{background:var(--panel2);border-radius:14px;overflow:hidden;font-size:13px;display:flex;flex-direction:column}
.juego .tapa{aspect-ratio:1;display:grid;place-items:center;text-align:center;padding:10px;font-weight:700;color:#fff;background-size:cover;background-position:center}
.juego .pie{padding:8px 10px;display:flex;flex-direction:column;gap:6px}.juego .pie span{color:var(--texto2);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.juego .acc{display:flex;gap:6px}.juego button{padding:4px 10px;font-size:12px;flex:1}
.juego{position:relative;border:3px solid transparent}.juego.marcado{border-color:var(--rojo)}
.check{position:absolute;top:8px;left:8px;background:rgba(0,0,0,.55);border-radius:8px;padding:4px 6px;line-height:0}
.check input{width:20px;height:20px;cursor:pointer;accent-color:var(--rojo)}
button.mini{margin-left:auto;padding:4px 12px;font-size:12px;font-weight:400}
#barra{display:none;position:fixed;left:50%;bottom:20px;transform:translateX(-50%);background:var(--panel2);border:2px solid var(--rojo);
  border-radius:999px;padding:10px 12px 10px 24px;gap:14px;align-items:center;box-shadow:0 8px 30px rgba(0,0,0,.5);z-index:9}
#barra .peligro{border-color:var(--rojo);color:var(--rojo)}
table{width:100%;border-collapse:collapse;font-size:14px}td{padding:8px 6px;border-top:1px solid var(--linea)}
a{color:var(--acento);text-decoration:none}a:hover{text-decoration:underline}
#tablaArch td{padding:9px 10px}#tablaArch button.mini{margin-left:4px}
.si{color:var(--verde)}.no{color:var(--texto2)}.no.obl{color:#ffb84d}
</style></head><body>
<header><div class="logo">A</div><h1>Arcadia</h1><div class="equipo" title="Nombre de este equipo">@EQUIPO@</div><div class="info" id="info"></div></header>
<main>
<section><h2>Subir juegos</h2>
<select id="sistema"></select>
<div class="ayuda" id="formatos"></div>
<div class="zona" id="zonaRoms">Arrastra aquí tus ROMs (o haz clic para elegirlas).<br>Las imágenes .png/.jpg con el mismo nombre que el juego se usan como carátula.</div>
<input type="file" id="archRoms" multiple hidden>
<div class="cola" id="colaRoms"></div></section>
<section><h2>Tus juegos</h2>
<div class="ayuda" style="display:flex;gap:14px;align-items:center;flex-wrap:wrap;margin-bottom:10px">
<button onclick="buscarTapas()">Buscar carátulas en internet</button><span id="estadoTapas"></span></div>
<div id="lista"></div></section>
<section><h2>Archivos</h2>
<div class="ayuda">Carpeta personal de la consola: juegos (roms), BIOS, descargas del navegador, capturas… Arrastra archivos aquí para subirlos a la carpeta abierta.</div>
<div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:12px 0">
<div id="migas" style="flex:1;min-width:200px;font-weight:700"></div>
<button onclick="nuevaCarpeta()">Nueva carpeta</button><button onclick="$('#archSubir').click()">Subir archivos</button>
<input type="file" id="archSubir" multiple hidden></div>
<div class="zona" id="zonaArch" style="padding:0;cursor:default;border-style:solid"><table id="tablaArch"></table></div>
<div class="cola" id="colaArch"></div></section>
<section><h2>Capturas de pantalla</h2>
<div class="ayuda">Durante el juego (o en el menú) presiona Select + RB. Haz clic en una para verla en grande o descargarla.</div>
<div class="juegos" id="capturas"></div></section>
<section><h2>Partidas guardadas</h2>
<div class="ayuda">Un respaldo con todas las partidas: memoria de los cartuchos, estados guardados, Switch y Switch 2,
y tus favoritos, historial y perfiles. Sirve para guardarlo en tu PC o pasar las partidas a otra consola con Arcadia.
No incluye juegos ni BIOS.</div>
<div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin-top:14px">
<a href="/api/respaldo" id="btnRespaldo"><button>Descargar respaldo</button></a>
<button onclick="$('#archRestaurar').click()">Restaurar un respaldo…</button><input type="file" id="archRestaurar" accept=".zip" hidden>
<span class="ayuda" id="infoRespaldo" style="margin:0"></span></div>
<div class="cola" id="colaRestaurar"></div>
<div class="ayuda" id="autoRespaldo"></div></section>
<section><h2>Actualizar Arcadia</h2>
<div class="ayuda">Sube el archivo <code>arcadia.tar.gz</code> de una versión nueva. La consola pide confirmación en su
pantalla, la instala y se reinicia sola. Tus juegos, partidas y ajustes no se tocan.</div>
<div class="zona" id="zonaAct">Arrastra aquí arcadia.tar.gz (o haz clic para elegirlo)</div><input type="file" id="archAct" accept=".gz" hidden>
<div class="cola" id="colaAct"></div><div class="ayuda" id="estadoAct"></div></section>
<section><h2>Registros para diagnosticar</h2>
<div class="ayuda">Si algo falla (un juego no abre, la interfaz se cierra…), descarga los registros de Arcadia en un
zip para revisarlos o enviarlos a quien te ayude.</div>
<div style="margin-top:14px"><a href="/api/registros"><button>Descargar registros</button></a></div></section>
<section><h2>BIOS</h2>
<div class="ayuda">Algunas consolas necesitan el archivo de BIOS de la consola original. Súbelo con el nombre exacto indicado.</div>
<div class="zona" id="zonaBios">Arrastra aquí archivos de BIOS</div><input type="file" id="archBios" multiple hidden>
<div class="cola" id="colaBios"></div><table id="tablaBios"></table></section>
</main>
<div id="barra"><span id="barraN"></span><button onclick="marcados.clear();cargar()">Cancelar</button>
<button class="peligro" onclick="borrarMarcados()">Borrar seleccionados</button></div>
<script>
// sin sesión (se cambió el PIN en la consola): volver a la página del PIN
const _fetch=window.fetch;window.fetch=async(...a)=>{const r=await _fetch(...a);if(r.status==401)location.reload();return r};
let E=null;const $=s=>document.querySelector(s);
const fmt=n=>{const u=["B","KB","MB","GB","TB"];let i=0;while(n>=1024&&i<4){n/=1024;i++}return (i<2?n.toFixed(0):n.toFixed(1))+" "+u[i]};
const esc=s=>s.replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
async function cargar(){
  E=await (await fetch("/api/estado")).json();
  const enc=(E.caratulas||{}).encontradas;if(enc!==ultEnc){ultEnc=enc;tapaT=Date.now();}
  $("#info").innerHTML=`v${E.version}<br>Libre: ${fmt(E.libre)} de ${fmt(E.total)}`;
  const sel=$("#sistema"),prev=sel.value;
  sel.innerHTML=E.sistemas.map(s=>`<option value="${s.id}">${esc(s.nombre)} (${s.fabricante})</option>`).join("");
  if(prev)sel.value=prev;mostrarFormatos();
  $("#lista").innerHTML=E.sistemas.filter(s=>s.juegos.length).map(s=>`
   <details class="sis" ${cerrados.has(s.id)?"":"open"} data-id="${s.id}"><summary><span class="chip" style="background:${s.color}"></span>${esc(s.nombre)}
   <span class="cuenta">${s.juegos.length} juego${s.juegos.length==1?"":"s"}</span>
   ${s.nucleo_ok?"":`<span class="aviso">· falta el núcleo ${s.nucleo}</span>`}
   ${s.bios.some(b=>b.obligatoria&&!b.presente)&&!s.bios.some(b=>b.presente)?`<span class="aviso">· falta BIOS</span>`:""}
   <button class="mini" onclick="event.preventDefault();marcarTodos('${s.id}')">Seleccionar todos</button></summary>
   <div class="juegos">${s.juegos.map(j=>{const k=s.id+"|"+j.archivo;return `<div class="juego ${marcados.has(k)?"marcado":""}">
     <label class="check"><input type="checkbox" ${marcados.has(k)?"checked":""} data-k="${esc(k)}" onchange="marcar(this)"></label>
     <div class="tapa" style="background-color:${s.color};${j.portada?`background-image:url('/api/portada?sistema=${s.id}&archivo=${encodeURIComponent(j.archivo).replace(/'/g,"%27")}&t=${tapaT}')`:""}">${j.portada?"":esc(j.titulo)}</div>
     <div class="pie"><span title="${esc(j.archivo)}">${esc(j.archivo)}</span><span>${fmt(j.tam)}</span>
     ${j.chd&&j.chd.length?`<span class="ayuda" title="${esc(j.chd.join("\n"))}">${j.chd.length} disco${j.chd.length==1?"":"s"} CHD</span>`:""}
     <div class="acc"><button onclick="subirTapa('${s.id}',this)" data-a="${esc(j.archivo)}">Carátula</button>
     ${s.id=="mame"?`<button onclick="subirChd(this)" data-a="${esc(j.archivo)}" title="Discos .chd del juego (van en roms/mame/&lt;juego&gt;/)">CHD</button>`:""}
     <button class="peligro" onclick="borrar('${s.id}',this)" data-a="${esc(j.archivo)}">Borrar</button></div></div></div>`}).join("")}</div></details>`).join("")||'<div class="ayuda">Aún no hay juegos.</div>';
  document.querySelectorAll(".sis").forEach(d=>d.ontoggle=()=>{d.open?cerrados.delete(d.dataset.id):cerrados.add(d.dataset.id)});
  const existentes=new Set(E.sistemas.flatMap(s=>s.juegos.map(j=>s.id+"|"+j.archivo)));
  [...marcados].forEach(k=>{if(!existentes.has(k))marcados.delete(k)});actualizarBarra();
  const filas=[];E.sistemas.forEach(s=>s.bios.forEach(b=>filas.push(`<tr><td>${esc(s.nombre)}</td><td><code>${esc(b.archivo)}</code></td><td>${esc(b.desc)}</td>
   <td class="${b.presente?"si":"no"+(b.obligatoria?" obl":"")}">${b.presente?"✔ instalada":"falta"}</td></tr>`)));
  $("#tablaBios").innerHTML=filas.join("");
  const caps=E.capturas||[],firma=caps.map(c=>c.nombre).join("|");
  if(firma!==capFirma){capFirma=firma;$("#capturas").innerHTML=caps.map(c=>{const u="/api/captura?nombre="+encodeURIComponent(c.nombre);
    return `<div class="juego"><a href="${u}" target="_blank"><div class="tapa" style="aspect-ratio:16/9;background-image:url('${u.replace(/'/g,"%27")}')"></div></a>
    <div class="pie"><span>${new Date(c.fecha*1000).toLocaleString()}</span><div class="acc"><a href="${u}" download="${esc(c.nombre)}" style="flex:1"><button style="width:100%">Descargar</button></a>
    <button class="peligro" data-a="${esc(c.nombre)}" onclick="borrarCaptura(this)">Borrar</button></div></div></div>`}).join("")||'<div class="ayuda">Aún no hay capturas.</div>';}
  const rs=E.respaldo||{};$("#infoRespaldo").textContent=`${rs.archivos||0} archivos · ${fmt(rs.bytes||0)}`;
  $("#autoRespaldo").innerHTML=(rs.automaticos||[]).length?"Copias automáticas (de antes de cada restauración): "+
    rs.automaticos.map(n=>`<a href="/api/respaldo?automatico=${encodeURIComponent(n)}">${esc(n)}</a>`).join(" · "):"";
  const ac=E.actualizacion||{},ins=ac.instalacion||{};
  $("#estadoAct").textContent=ins.estado=="error"?"La última actualización falló: "+ins.mensaje:
    ac.pendiente?`Versión ${ac.pendiente.version} recibida: confírmala en la pantalla de la consola.`:"";
  const c=E.caratulas||{};
  $("#estadoTapas").textContent=(c.mensaje||"")+(c.encontradas?`  ·  ${c.encontradas} descargadas en total`:"");
  if(c.buscando&&!sondeo){sondeo=setTimeout(()=>{sondeo=null;cargar()},4000)}
}
let sondeo=null,capFirma=null;
async function borrarCaptura(b){if(!confirm("¿Borrar esta captura?"))return;
  await fetch("/api/captura?nombre="+encodeURIComponent(b.dataset.a),{method:"DELETE"});cargar();}
async function buscarTapas(){await fetch("/api/caratulas",{method:"POST"});$("#estadoTapas").textContent="Buscando…";
  setTimeout(cargar,2500);}
const cerrados=new Set(),marcados=new Set();let tapaT=Date.now(),ultEnc=null;
function marcar(c){const k=c.dataset.k;c.checked?marcados.add(k):marcados.delete(k);c.closest(".juego").classList.toggle("marcado",c.checked);actualizarBarra();}
function marcarTodos(sid){const s=E.sistemas.find(x=>x.id==sid);const ks=s.juegos.map(j=>sid+"|"+j.archivo);
  const todos=ks.every(k=>marcados.has(k));ks.forEach(k=>todos?marcados.delete(k):marcados.add(k));cargar();}
function actualizarBarra(){const n=marcados.size;$("#barra").style.display=n?"flex":"none";$("#barraN").textContent=n+" seleccionado"+(n==1?"":"s");}
async function borrarMarcados(){const n=marcados.size;if(!n||!confirm("¿Borrar "+n+" juego"+(n==1?"":"s")+"? También se borran sus carátulas y pistas (.bin)."))return;
  let mal=0;for(const k of [...marcados]){const i=k.indexOf("|");
    const r=await fetch("/api/borrar?"+new URLSearchParams({destino:"roms",sistema:k.slice(0,i),nombre:k.slice(i+1)}),{method:"DELETE"});
    if(r.ok||r.status==404)marcados.delete(k);else mal++;}
  if(mal)alert(mal+" no se pudieron borrar");cargar();}
function mostrarFormatos(){const s=E.sistemas.find(x=>x.id==$("#sistema").value);if(s)$("#formatos").textContent="Formatos: "+s.exts.join(", ")+(s.id=="mame"?"  ·  discos .chd: botón «CHD» del juego en la lista (o con el mismo nombre que el .zip)":"")+(s.nucleo_ok?"":"  ·  ¡falta el núcleo "+s.nucleo+"!");}
$("#sistema").onchange=mostrarFormatos;
function subir(archivo,params,cola){
  return new Promise(res=>{
    const d=document.createElement("div");d.className="item";d.innerHTML=`${esc(archivo.name)} <span class="ayuda">${fmt(archivo.size)}</span><div class="barra"><i></i></div>`;
    cola.prepend(d);const x=new XMLHttpRequest();
    x.open("PUT","/api/subir?"+new URLSearchParams({...params,nombre:archivo.name}));
    x.upload.onprogress=e=>{if(e.lengthComputable)d.querySelector("i").style.width=(100*e.loaded/e.total)+"%"};
    x.onload=()=>{let r={};try{r=JSON.parse(x.responseText)}catch(e){}
      if(x.status==200){d.classList.add("ok");d.querySelector("i").style.width="100%"}else{d.classList.add("mal");d.innerHTML=esc(archivo.name)+": "+esc(r.error||("error "+x.status))}res()};
    x.onerror=()=>{d.classList.add("mal");d.textContent=archivo.name+": error de red";res()};
    x.send(archivo);
  });
}
async function subirVarios(lista,params,cola){for(const f of lista)await subir(f,params,cola);cargar();}
function enviar(url,archivo,cola,listo){  // PUT con barra de progreso; listo(respuesta) devuelve el texto final
  const d=document.createElement("div");d.className="item";d.innerHTML=`${esc(archivo.name)} <span class="ayuda">${fmt(archivo.size)}</span><div class="barra"><i></i></div>`;
  cola.prepend(d);const x=new XMLHttpRequest();x.open("PUT",url);
  x.upload.onprogress=e=>{if(e.lengthComputable)d.querySelector("i").style.width=(100*e.loaded/e.total)+"%"};
  x.onload=()=>{let r={};try{r=JSON.parse(x.responseText)}catch(e){}
    if(x.status==200){d.classList.add("ok");d.innerHTML=esc(listo(r))}else{d.classList.add("mal");d.innerHTML=esc(archivo.name+": "+(r.error||("error "+x.status)))}cargar()};
  x.onerror=()=>{d.classList.add("mal");d.textContent=archivo.name+": error de red"};x.send(archivo);}
$("#archRestaurar").onchange=e=>{const f=e.target.files[0];e.target.value="";if(!f)return;
  if(!confirm("¿Restaurar las partidas de «"+f.name+"»?\nSe reemplazan las partidas actuales que estén en el respaldo. Antes se guarda una copia automática de las actuales."))return;
  enviar("/api/restaurar",f,$("#colaRestaurar"),r=>`Listo: ${r.restaurados} archivos restaurados. Copia de lo anterior: ${r.previo}`);};
zona($("#zonaAct"),$("#archAct"),l=>{if(l[0])enviar("/api/actualizar",l[0],$("#colaAct"),r=>`Arcadia ${r.version} recibida. Confírmala en la pantalla de la consola.`)});
function zona(z,inp,fn){z.onclick=()=>inp.click();inp.onchange=()=>{fn([...inp.files]);inp.value=""};
  z.ondragover=e=>{e.preventDefault();z.classList.add("activa")};z.ondragleave=()=>z.classList.remove("activa");
  z.ondrop=e=>{e.preventDefault();z.classList.remove("activa");fn([...e.dataTransfer.files])};}
zona($("#zonaRoms"),$("#archRoms"),l=>subirVarios(l,{destino:"roms",sistema:$("#sistema").value},$("#colaRoms")));
zona($("#zonaBios"),$("#archBios"),l=>subirVarios(l,{destino:"bios"},$("#colaBios")));
async function borrar(sid,b){const a=b.dataset.a;if(!confirm("¿Borrar "+a+"?"))return;
  const r=await fetch("/api/borrar?"+new URLSearchParams({destino:"roms",sistema:sid,nombre:a}),{method:"DELETE"});
  if(!r.ok)alert((await r.json()).error);cargar();}
function subirTapa(sid,b){const a=b.dataset.a,inp=document.createElement("input");inp.type="file";inp.accept="image/png,image/jpeg,image/webp";
  inp.onchange=async()=>{const f=inp.files[0];if(!f)return;let ext=f.name.split(".").pop().toLowerCase();if(ext=="jpeg")ext="jpg";
    const nombre=a.replace(/\.[^.]+$/,"")+"."+ext;await subir(new File([f],nombre,{type:f.type}),{destino:"roms",sistema:sid},$("#colaRoms"));tapaT=Date.now();cargar();};inp.click();}
function subirChd(b){const a=b.dataset.a,inp=document.createElement("input");inp.type="file";inp.accept=".chd";inp.multiple=true;
  inp.onchange=()=>subirVarios([...inp.files],{destino:"roms",sistema:"mame",juego:a},$("#colaRoms"));inp.click();}
let carpeta="";
const unir=(a,b)=>a?a+"/"+b:b;
async function abrirCarpeta(r){carpeta=r;const x=await fetch("/api/archivos?"+new URLSearchParams({ruta:r}));
  if(!x.ok){if(r){abrirCarpeta("")}return}const d=await x.json();carpeta=d.ruta;
  const partes=carpeta?carpeta.split("/"):[];let acc="";
  $("#migas").innerHTML=`<a href="#" onclick="abrirCarpeta('');return false">Inicio</a>`+partes.map(p=>{acc=unir(acc,p);
    return ` / <a href="#" data-r="${esc(acc)}" onclick="abrirCarpeta(this.dataset.r);return false">${esc(p)}</a>`}).join("");
  const fila=(n,carp,tam,fecha)=>{const r=esc(unir(carpeta,n));
    return `<tr><td style="width:34px;text-align:center">${carp?"📁":"📄"}</td>
    <td>${carp?`<a href="#" data-r="${r}" onclick="abrirCarpeta(this.dataset.r);return false">${esc(n)}</a>`:esc(n)}</td>
    <td class="no">${carp?"":fmt(tam)}</td><td class="no">${new Date(fecha*1000).toLocaleDateString()}</td>
    <td style="text-align:right;white-space:nowrap">${carp?"":`<a href="/api/descargar?${new URLSearchParams({ruta:unir(carpeta,n)})}"><button class="mini">Descargar</button></a>`}
    <button class="mini" data-r="${r}" onclick="renombrar(this.dataset.r)">Renombrar</button>
    <button class="mini" data-r="${r}" onclick="mover(this.dataset.r)">Mover</button>
    <button class="mini peligro" data-r="${r}" onclick="borrarArch(this.dataset.r,${carp})">Borrar</button></td></tr>`};
  $("#tablaArch").innerHTML=(carpeta?`<tr><td style="text-align:center">⬆</td><td colspan="4"><a href="#" onclick="abrirCarpeta(carpeta.split('/').slice(0,-1).join('/'));return false">.. (subir)</a></td></tr>`:"")+
    d.carpetas.map(c=>fila(c.nombre,true,0,c.fecha)).join("")+d.archivos.map(a=>fila(a.nombre,false,a.tam,a.fecha)).join("")+
    (d.carpetas.length+d.archivos.length?"":`<tr><td></td><td colspan="4" class="no">Carpeta vacía</td></tr>`);}
async function accionArch(url,params){const r=await fetch(url+"?"+new URLSearchParams(params),{method:url=="/api/archivo"?"DELETE":"POST"});
  if(!r.ok){let e={};try{e=await r.json()}catch(_){}alert(e.error||("Error "+r.status))}abrirCarpeta(carpeta);cargar();}
function nuevaCarpeta(){const n=prompt("Nombre de la carpeta nueva:");if(n)accionArch("/api/carpeta",{ruta:carpeta,nombre:n});}
function renombrar(r){const v=r.split("/").pop(),n=prompt("Nuevo nombre:",v);if(n&&n!=v)accionArch("/api/renombrar",{ruta:r,nombre:n});}
function mover(r){const d=prompt("Mover a la carpeta (ruta desde Inicio, p. ej. roms/nes):",carpeta);if(d!==null&&d!=carpeta)accionArch("/api/mover",{ruta:r,destino:d});}
function borrarArch(r,carp){if(confirm("¿Borrar «"+r.split("/").pop()+"»"+(carp?" y todo lo que contiene":"")+"?"))accionArch("/api/archivo",{ruta:r});}
async function subirArch(l){const c=carpeta;for(const f of l)await subir(f,{destino:"archivos",carpeta:c},$("#colaArch"));abrirCarpeta(c);cargar();}
zona($("#zonaArch"),$("#archSubir"),subirArch);$("#zonaArch").onclick=null;
abrirCarpeta("");
cargar();setInterval(()=>{if(!document.hidden)cargar()},20000);
</script></body></html>"""


def main():
    global BUSCADOR
    BUSCADOR = Buscador()
    puerto = int(os.environ.get("ARCADIA_PUERTO", PUERTO_WEB))
    srv = ThreadingHTTPServer(("0.0.0.0", puerto), Manejador)
    print("Panel de Arcadia en http://%s:%d" % (sistema_info.ip_local() or "0.0.0.0", puerto), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
