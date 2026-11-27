"""Convierte teclado y mandos en acciones abstractas, con repetición al mantener."""
import pygame

try:
    from pygame._sdl2 import controller as sdl_controller
except Exception:  # pygame sin soporte GameController
    sdl_controller = None

ARRIBA, ABAJO, IZQ, DER = "arriba", "abajo", "izq", "der"
A, B, X, Y, L, R, MAS, MENOS, HOME = "a", "b", "x", "y", "l", "r", "mas", "menos", "home"
ZL, ZR = "zl", "zr"  # gatillos (en la biblioteca: saltar a la letra anterior / siguiente)
MENU_RAPIDO = "menu_rapido"  # mantener + (Start) 1,5 s
DIRECCIONES = (ARRIBA, ABAJO, IZQ, DER)
MANTENER_MAS = 1.5

TECLAS = {
    pygame.K_UP: ARRIBA, pygame.K_DOWN: ABAJO, pygame.K_LEFT: IZQ, pygame.K_RIGHT: DER,
    pygame.K_RETURN: A, pygame.K_KP_ENTER: A, pygame.K_SPACE: A,
    pygame.K_ESCAPE: B, pygame.K_BACKSPACE: B,
    pygame.K_f: X, pygame.K_x: X, pygame.K_y: Y, pygame.K_s: Y,
    pygame.K_PAGEUP: L, pygame.K_q: L, pygame.K_PAGEDOWN: R, pygame.K_e: R,
    pygame.K_TAB: MAS, pygame.K_m: MAS, pygame.K_MINUS: MENOS, pygame.K_SLASH: MENOS,
    pygame.K_COMMA: ZL, pygame.K_PERIOD: ZR,
    pygame.K_HOME: HOME, pygame.K_h: HOME,
}

UMBRAL = 0.55
RETARDO = 0.38
INTERVALO = 0.075


class Entrada:
    def __init__(self):
        self.controles = {}   # instance_id -> Controller
        self.joysticks = {}   # instance_id -> Joystick (sin mapeo de GameController)
        self.presionadas = {}  # acción -> próximo instante de repetición
        self.ejes = {}        # (dispositivo, eje) -> acción activa
        self.mas_desde = None  # desde cuándo se mantiene + (Start)
        self.mas_largo = False
        self.ultimo_guid = None  # mando que se usó por última vez (será el jugador 1 en los juegos)
        self.abrir_dispositivos()

    # ---- dispositivos ----
    def abrir_dispositivos(self):
        for c in self.controles.values():
            try:
                c.quit()
            except Exception:
                pass
        for j in self.joysticks.values():
            try:
                j.quit()
            except Exception:
                pass
        self.controles, self.joysticks = {}, {}
        if not pygame.joystick.get_init():
            pygame.joystick.init()
        if sdl_controller and not sdl_controller.get_init():
            try:
                sdl_controller.init()
            except Exception:
                pass
        for i in range(pygame.joystick.get_count()):
            try:
                if sdl_controller and sdl_controller.is_controller(i):
                    c = sdl_controller.Controller(i)
                    self.controles[c.as_joystick().get_instance_id()] = c
                else:
                    j = pygame.joystick.Joystick(i)
                    j.init()
                    self.joysticks[j.get_instance_id()] = j
            except Exception:
                continue

    def _recordar(self, iid):
        try:
            if iid in self.controles:
                self.ultimo_guid = self.controles[iid].as_joystick().get_guid()
            elif iid in self.joysticks:
                self.ultimo_guid = self.joysticks[iid].get_guid()
        except Exception:
            pass

    def mapeos(self):
        """{GUID SDL: mapeo de GameController} de los mandos abiertos, p. ej. {'a': 'b0', 'dpup': 'h0.1',
        'lefttrigger': 'a2', ...}: los índices son los del joystick, que otros programas SDL entienden."""
        res = {}
        for c in self.controles.values():
            try:
                res.setdefault(c.as_joystick().get_guid(), c.get_mapping())
            except Exception:
                pass
        return res

    def reiniciar(self):
        """Reinicia del todo el sistema de mandos de SDL (al volver de otro programa). Reabrir sin
        más dejaba sin responder algunos mandos (p. ej. el de PlayStation por Bluetooth)."""
        for j in self.joysticks.values():
            try:
                j.quit()
            except Exception:
                pass
        self.cerrar()
        try:
            if sdl_controller and sdl_controller.get_init():
                sdl_controller.quit()
            pygame.joystick.quit()
        except Exception:
            pass
        self.abrir_dispositivos()

    def cerrar(self):
        for c in self.controles.values():
            try:
                c.quit()
            except Exception:
                pass
        self.controles, self.joysticks = {}, {}
        self.presionadas.clear()
        self.ejes.clear()
        self.mas_desde = None

    @property
    def cantidad_mandos(self):
        return len(self.controles) + len(self.joysticks)

    # ---- estado ----
    def _presionar(self, accion, salida, ahora):
        if accion == MAS:
            # + se resuelve al soltarlo (pulsación corta = MAS) o a 1,5 s (menú rápido)
            if self.mas_desde is None:
                self.mas_desde, self.mas_largo = ahora, False
            return
        salida.append(accion)
        if accion in DIRECCIONES:
            self.presionadas[accion] = ahora + RETARDO

    def _soltar(self, accion, salida=None):
        if accion == MAS:
            if self.mas_desde is not None and not self.mas_largo and salida is not None:
                salida.append(MAS)
            self.mas_desde = None
            return
        self.presionadas.pop(accion, None)

    def _eje(self, clave, valor, neg, pos, salida, ahora):
        nueva = neg if valor < -UMBRAL else pos if valor > UMBRAL else None
        vieja = self.ejes.get(clave)
        if nueva == vieja:
            return
        if vieja:
            self._soltar(vieja)
        if nueva:
            self._presionar(nueva, salida, ahora)
            self.ejes[clave] = nueva
        else:
            self.ejes.pop(clave, None)

    def procesar(self, eventos, ahora):
        """Devuelve la lista de acciones de este cuadro."""
        salida = []
        for ev in eventos:
            t = ev.type
            if t in (pygame.JOYBUTTONDOWN, pygame.JOYHATMOTION) or (
                    sdl_controller and t == pygame.CONTROLLERBUTTONDOWN):
                self._recordar(getattr(ev, "instance_id", None))
            if t == pygame.KEYDOWN:
                acc = TECLAS.get(ev.key)
                if acc and acc not in self.presionadas:
                    self._presionar(acc, salida, ahora)
            elif t == pygame.KEYUP:
                acc = TECLAS.get(ev.key)
                if acc:
                    self._soltar(acc, salida)
            elif sdl_controller and t == pygame.CONTROLLERBUTTONDOWN:
                acc = BOTONES_CTRL.get(ev.button)
                if acc:
                    self._presionar(acc, salida, ahora)
            elif sdl_controller and t == pygame.CONTROLLERBUTTONUP:
                acc = BOTONES_CTRL.get(ev.button)
                if acc:
                    self._soltar(acc, salida)
            elif sdl_controller and t == pygame.CONTROLLERAXISMOTION:
                v = ev.value / 32767.0
                if ev.axis == pygame.CONTROLLER_AXIS_LEFTX:
                    self._eje((ev.instance_id, "x"), v, IZQ, DER, salida, ahora)
                elif ev.axis == pygame.CONTROLLER_AXIS_LEFTY:
                    self._eje((ev.instance_id, "y"), v, ARRIBA, ABAJO, salida, ahora)
                elif ev.axis == pygame.CONTROLLER_AXIS_TRIGGERLEFT:
                    self._eje((ev.instance_id, "zl"), v, None, ZL, salida, ahora)
                elif ev.axis == pygame.CONTROLLER_AXIS_TRIGGERRIGHT:
                    self._eje((ev.instance_id, "zr"), v, None, ZR, salida, ahora)
            elif t in (pygame.JOYBUTTONDOWN, pygame.JOYBUTTONUP, pygame.JOYHATMOTION,
                       pygame.JOYAXISMOTION):
                if getattr(ev, "instance_id", None) not in self.joysticks:
                    continue  # lo maneja la capa GameController
                if t == pygame.JOYBUTTONDOWN:
                    acc = BOTONES_JOY.get(ev.button)
                    if acc:
                        self._presionar(acc, salida, ahora)
                elif t == pygame.JOYBUTTONUP:
                    acc = BOTONES_JOY.get(ev.button)
                    if acc:
                        self._soltar(acc, salida)
                elif t == pygame.JOYHATMOTION:
                    x, y = ev.value
                    self._eje((ev.instance_id, "hx"), x, IZQ, DER, salida, ahora)
                    self._eje((ev.instance_id, "hy"), -y, ARRIBA, ABAJO, salida, ahora)
                elif ev.axis in (0, 1):
                    self._eje((ev.instance_id, ev.axis), ev.value,
                              *((IZQ, DER) if ev.axis == 0 else (ARRIBA, ABAJO)),
                              salida=salida, ahora=ahora)
            elif t in (pygame.JOYDEVICEADDED, pygame.JOYDEVICEREMOVED):
                self.abrir_dispositivos()
                salida.append("mandos")
        if self.mas_desde is not None and not self.mas_largo and ahora - self.mas_desde >= MANTENER_MAS:
            self.mas_largo = True
            salida.append(MENU_RAPIDO)
        for acc, prox in list(self.presionadas.items()):
            if ahora >= prox:
                salida.append(acc)
                self.presionadas[acc] = ahora + INTERVALO
        return salida


BOTONES_JOY = {0: A, 1: B, 2: X, 3: Y, 4: L, 5: R, 6: MENOS, 7: MAS, 8: HOME}
BOTONES_CTRL = {}
if sdl_controller:
    BOTONES_CTRL = {
        pygame.CONTROLLER_BUTTON_A: A, pygame.CONTROLLER_BUTTON_B: B,
        pygame.CONTROLLER_BUTTON_X: X, pygame.CONTROLLER_BUTTON_Y: Y,
        pygame.CONTROLLER_BUTTON_LEFTSHOULDER: L, pygame.CONTROLLER_BUTTON_RIGHTSHOULDER: R,
        pygame.CONTROLLER_BUTTON_START: MAS, pygame.CONTROLLER_BUTTON_BACK: MENOS,
        pygame.CONTROLLER_BUTTON_GUIDE: HOME,
        pygame.CONTROLLER_BUTTON_DPAD_UP: ARRIBA, pygame.CONTROLLER_BUTTON_DPAD_DOWN: ABAJO,
        pygame.CONTROLLER_BUTTON_DPAD_LEFT: IZQ, pygame.CONTROLLER_BUTTON_DPAD_RIGHT: DER,
    }
