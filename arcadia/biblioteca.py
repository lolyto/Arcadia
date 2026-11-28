"""Escaneo de ROMs y datos persistentes (favoritos, historial, ajustes)."""
import json
import os
import re
import stat
import time

from .sistemas import SISTEMAS, POR_ID, DATOS, IMAGENES, BIOS_ARCADE

_TAGS = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")


def limpiar_titulo(nombre, con_extension=True):
    base = os.path.splitext(nombre)[0] if con_extension else nombre
    tags = " ".join(t.strip() for t in _TAGS.findall(base))
    titulo = _TAGS.sub("", base).replace("_", " ").strip()
    return (titulo or base), tags


class Juego:
    __slots__ = ("sistema", "ruta", "archivo", "stem", "titulo", "tags", "clave", "portada", "agregado")

    def __init__(self, sistema, archivo, agregado=0, carpeta=False):
        """carpeta: el juego es una carpeta (PS3 en formato carpeta), no un archivo: su nombre
        completo es el título (aunque tenga puntos, como «Mr. Driller»)."""
        self.sistema = sistema
        self.agregado = agregado
        self.archivo = archivo
        self.ruta = os.path.join(sistema.carpeta, archivo)
        self.stem = archivo if carpeta else os.path.splitext(archivo)[0]
        self.titulo, self.tags = limpiar_titulo(archivo, not carpeta)
        if sistema.id in ("arcade", "mame"):  # sf2.zip → «Street Fighter II: The World Warrior»
            from . import arcade_nombres
            completo = arcade_nombres.titulo(sistema.id, archivo)
            if completo:
                self.titulo, self.tags = limpiar_titulo(completo + ".zip")
        self.clave = sistema.id + "/" + archivo
        self.portada = None
        for ext in IMAGENES:
            p = os.path.join(sistema.carpeta_media, self.stem + ext)
            if os.path.isfile(p):
                self.portada = p
                break


def es_carpeta_ps3(ruta):
    """Juego de PS3 en formato carpeta: <juego>/PS3_GAME/USRDIR/EBOOT.BIN (disco) o
    <juego>/USRDIR/EBOOT.BIN (juego de PSN extraído)."""
    return (os.path.isfile(os.path.join(ruta, "PS3_GAME", "USRDIR", "EBOOT.BIN"))
            or os.path.isfile(os.path.join(ruta, "USRDIR", "EBOOT.BIN")))


def escanear():
    """Devuelve {id_sistema: [Juego, ...]} solo con sistemas que tienen juegos."""
    res = {}
    for s in SISTEMAS:
        try:
            nombres = os.listdir(s.carpeta)
        except OSError:
            continue
        juegos = []
        for n in nombres:
            if n.startswith("."):
                continue
            if s.id == "ps3" and es_carpeta_ps3(os.path.join(s.carpeta, n)):
                try:
                    st = os.stat(os.path.join(s.carpeta, n))
                    juegos.append(Juego(s, n, max(st.st_mtime, st.st_ctime), carpeta=True))
                except OSError:
                    pass
                continue
            if not n.lower().endswith(s.exts):
                continue
            if s.id in ("arcade", "mame") and os.path.splitext(n)[0].lower() in BIOS_ARCADE:
                continue
            try:
                st = os.stat(os.path.join(s.carpeta, n))
            except OSError:
                continue
            if stat.S_ISREG(st.st_mode):
                # llegada: ctime cambia al copiar aunque la copia conserve la fecha original (WinSCP)
                juegos.append(Juego(s, n, max(st.st_mtime, st.st_ctime)))
        if juegos:
            juegos.sort(key=lambda j: j.titulo.lower())
            res[s.id] = juegos
    from . import steam
    try:
        de_steam = steam.juegos()
    except OSError:
        de_steam = []
    if de_steam:
        res["steam"] = de_steam
    return res


def firma_roms():
    """Valor barato que cambia cuando se agregan o quitan archivos."""
    f = []
    for s in SISTEMAS:
        for d in (s.carpeta, s.carpeta_media):
            try:
                f.append(os.stat(d).st_mtime_ns)
            except OSError:
                f.append(0)
    from . import steam
    return tuple(f) + steam.firma()


MAX_PERFILES = 8


def formato_tiempo(seg):
    seg = int(seg or 0)
    if seg < 60:
        return "menos de 1 min"
    h, m = divmod(seg // 60, 60)
    return ("%d h %d min" % (h, m)) if h else ("%d min" % m)


class Datos:
    """Datos persistentes. Cada perfil tiene sus propios favoritos e historial
    (veces jugadas, tiempo total y última partida de cada ROM)."""

    def __init__(self):
        self.ruta = os.path.join(DATOS, "datos.json")
        self.ajustes = {}
        self.perfiles = []
        self.activo = None
        self.por_perfil = {}
        self._cargar()

    def _mtime(self):
        try:
            return os.stat(self.ruta).st_mtime_ns
        except OSError:
            return None

    def _cargar(self):
        """Lee datos.json. Los diccionarios y listas se rellenan en su sitio: quien tenga una
        referencia (p. ej. aj = datos.ajustes) sigue viendo los datos actuales."""
        self.mtime = self._mtime()
        d = {}
        try:
            with open(self.ruta, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            pass
        self.ajustes.clear()
        self.ajustes.update({"tema": "oscuro", "sonido": True})
        self.ajustes.update(d.get("ajustes", {}))
        self.perfiles[:] = [p for p in d.get("perfiles", []) if isinstance(p, dict) and p.get("id")]
        self.por_perfil.clear()
        self.por_perfil.update(d.get("por_perfil", {}))
        if not self.perfiles:
            self.perfiles.append({"id": "p1", "nombre": "Jugador 1", "color": [255, 96, 80], "icono": "persona"})
            # versión anterior sin perfiles: su historial pasa al primer perfil
            self.por_perfil["p1"] = {"favoritos": list(d.get("favoritos", [])),
                                     "historial": dict(d.get("historial", {}))}
        ids = [p["id"] for p in self.perfiles]
        self.activo = d.get("activo") if d.get("activo") in ids else ids[0]
        for i in ids:
            self.por_perfil.setdefault(i, {"favoritos": [], "historial": {}})
        self._foto = self._fotografiar()

    def _fotografiar(self):
        return {k: json.dumps(v, sort_keys=True) for k, v in self.ajustes.items()}

    def cambiado_fuera(self):
        """¿Otro programa escribió datos.json (restaurar un respaldo desde el panel, el navegador…)?"""
        return self._mtime() != self.mtime

    def sincronizar(self):
        """Si otro programa cambió datos.json, volver a leerlo conservando los ajustes que esta
        interfaz cambió y aún no guardó. Devuelve True si se recargó."""
        if not self.cambiado_fuera():
            return False
        propios = {k: v for k, v in self.ajustes.items() if self._foto.get(k) != json.dumps(v, sort_keys=True)}
        self._cargar()
        self.ajustes.update(propios)
        return True

    def recargar_ajustes(self, claves):
        """Compatibilidad: ahora se recarga todo lo que cambió otro programa."""
        self.sincronizar()

    def guardar(self):
        self.sincronizar()  # no pisar lo que escribió otro programa (p. ej. un respaldo restaurado)
        os.makedirs(DATOS, exist_ok=True)
        tmp = self.ruta + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"ajustes": self.ajustes, "perfiles": self.perfiles, "activo": self.activo,
                       "por_perfil": self.por_perfil}, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())  # que el cambio sobreviva aunque se apague de golpe
        os.replace(tmp, self.ruta)
        self.mtime = self._mtime()
        self._foto = self._fotografiar()

    # ---- perfiles ----
    @property
    def perfil(self):
        return self.buscar_perfil(self.activo)

    def buscar_perfil(self, pid):
        return next((p for p in self.perfiles if p["id"] == pid), self.perfiles[0])

    @property
    def favoritos(self):
        return self.por_perfil[self.activo]["favoritos"]

    @property
    def historial(self):
        return self.por_perfil[self.activo]["historial"]

    def historial_de(self, pid):
        return self.por_perfil.get(pid, {}).get("historial", {})

    def tiempo_total(self, pid):
        return sum(h.get("tiempo", 0) for h in self.historial_de(pid).values())

    def usar_perfil(self, pid):
        self.sincronizar()  # partir de lo último del disco
        self.activo = pid
        self.guardar()

    def crear_perfil(self):
        self.sincronizar()  # partir de lo último del disco
        usados = {p["id"] for p in self.perfiles}
        n = 1
        while "p%d" % n in usados:
            n += 1
        nombres = {p["nombre"] for p in self.perfiles}
        k = len(self.perfiles) + 1
        while "Jugador %d" % k in nombres:
            k += 1
        from .dibujo import COLORES_AVATAR, ICONOS_AVATAR
        p = {"id": "p%d" % n, "nombre": "Jugador %d" % k,
             "color": list(COLORES_AVATAR[(n * 5) % len(COLORES_AVATAR)]),
             "icono": ICONOS_AVATAR[n % len(ICONOS_AVATAR)]}
        self.perfiles.append(p)
        self.por_perfil[p["id"]] = {"favoritos": [], "historial": {}}
        self.guardar()
        return p

    def borrar_perfil(self, pid):
        self.sincronizar()  # partir de lo último del disco
        if len(self.perfiles) <= 1:
            return
        self.perfiles = [p for p in self.perfiles if p["id"] != pid]
        self.por_perfil.pop(pid, None)
        if self.activo == pid:
            self.activo = self.perfiles[0]["id"]
        self.guardar()

    def es_favorito(self, juego):
        return juego.clave in self.favoritos

    def alternar_favorito(self, juego):
        self.sincronizar()  # partir de lo último del disco
        if juego.clave in self.favoritos:
            self.favoritos.remove(juego.clave)
            r = False
        else:
            self.favoritos.append(juego.clave)
            r = True
        self.guardar()
        return r

    def registrar_partida(self, juego, segundos):
        self.sincronizar()  # partir de lo último del disco
        h = self.historial.setdefault(juego.clave, {"veces": 0, "ultima": 0, "tiempo": 0})
        h["veces"] = h.get("veces", 0) + 1
        h["ultima"] = time.time()
        h["tiempo"] = h.get("tiempo", 0) + int(segundos)
        h["titulo"] = juego.titulo  # para las estadísticas aunque se borre la ROM
        h.pop("oculto", None)
        fila = self.por_perfil[self.activo].get("fila")
        if fila is not None:  # el jugado pasa al primer lugar; los demás se corren uno
            if juego.clave in fila:
                fila.remove(juego.clave)
            fila.insert(0, juego.clave)
        self.guardar()

    def quitar_de_recientes(self, juego):
        self.sincronizar()  # partir de lo último del disco
        h = self.historial.get(juego.clave)
        fila = self.por_perfil[self.activo].get("fila")
        if fila is not None and juego.clave in fila:
            fila.remove(juego.clave)
            fila.append(juego.clave)  # al final de la fila de Inicio
        if h:
            h["oculto"] = True
        self.guardar()

    def fila_inicio(self, todos):
        """Orden de la fila de Inicio del perfil activo, guardado en datos.json («fila»):
        - jugar un juego lo pone primero y los demás se corren un lugar;
        - los juegos nuevos entran en el 2.º lugar (detrás del primero), en el orden en que llegan:
          el último agregado queda 2.º y los anteriores se corren.
        Las claves de juegos que no están (disco desconectado, ROM borrada) se conservan en la fila
        guardada pero no se muestran, para que al volver no cuenten como nuevos."""
        self.sincronizar()  # partir de lo último del disco
        idx = {j.clave: j for js in todos.values() for j in js}
        pp = self.por_perfil[self.activo]
        fila = pp.get("fila")
        cambio = False
        if not isinstance(fila, list):
            # primera vez: el orden de antes (jugados del más reciente al más antiguo; los agregados
            # después de la última partida, justo detrás del primero; el resto por llegada)
            rec = self.recientes(todos, limite=len(idx))
            vistos = {j.clave for j in rec}
            resto = sorted((j for j in idx.values() if j.clave not in vistos), key=lambda j: -j.agregado)
            ultima = self.historial.get(rec[0].clave, {}).get("ultima", 0) if rec else 0
            nuevos = [j for j in resto if j.agregado > ultima]
            viejos = [j for j in resto if j.agregado <= ultima]
            fila = [j.clave for j in (rec[:1] + nuevos + rec[1:] + viejos)]
            pp["fila"] = fila
            cambio = True
        conocidos = set(fila)
        nuevos = sorted((j for k, j in idx.items() if k not in conocidos), key=lambda j: (j.agregado, j.clave))
        for j in nuevos:  # del más antiguo al más nuevo: el último en llegar termina 2.º
            primero = next((i for i, k in enumerate(fila) if k in idx), None)
            fila.insert(0 if primero is None else primero + 1, j.clave)
            cambio = True
        if cambio:
            self.guardar()
        return [idx[k] for k in fila if k in idx]

    def recientes(self, todos, limite=12):
        """Juegos jugados ordenados del más reciente al más antiguo."""
        idx = {j.clave: j for js in todos.values() for j in js}
        orden = sorted((k for k, v in self.historial.items() if v.get("ultima") and not v.get("oculto")),
                       key=lambda k: -self.historial[k]["ultima"])
        return [idx[k] for k in orden if k in idx][:limite]

    def lista_favoritos(self, todos):
        idx = {j.clave: j for js in todos.values() for j in js}
        return sorted((idx[k] for k in self.favoritos if k in idx), key=lambda j: j.titulo.lower())


def sistema_de(clave):
    return POR_ID.get(clave.split("/", 1)[0])
