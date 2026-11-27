"""Primitivas de dibujo: mosaicos de juegos, iconos vectoriales y glifos de botones."""
import math

import pygame

FUENTES = {
    False: ["/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"],
    True: ["/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
           "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
}

_fuentes = {}


def fuente_px(px, negrita=False):
    px = max(6, int(px))
    k = (px, negrita)
    f = _fuentes.get(k)
    if f is None:
        f = None
        for ruta in FUENTES[negrita]:
            try:
                f = pygame.font.Font(ruta, px)
                break
            except (OSError, pygame.error):
                continue
        if f is None:
            f = pygame.font.Font(None, int(px * 1.3))
            f.set_bold(negrita)
        _fuentes[k] = f
    return f


def mezclar(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def aclarar(c, t):
    return mezclar(c, (255, 255, 255), t)


def oscurecer(c, t):
    return mezclar(c, (0, 0, 0), t)


def redondear(surf, radio):
    """Recorta las esquinas de una superficie con alfa."""
    w, h = surf.get_size()
    mascara = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.rect(mascara, (255, 255, 255, 255), (0, 0, w, h), border_radius=radio)
    surf.blit(mascara, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    return surf


def envolver(texto, fuente, ancho, max_lineas=4):
    palabras = texto.split()
    lineas, actual = [], ""
    for p in palabras:
        prueba = (actual + " " + p).strip()
        if fuente.size(prueba)[0] <= ancho or not actual:
            actual = prueba
        else:
            lineas.append(actual)
            actual = p
    if actual:
        lineas.append(actual)
    if len(lineas) > max_lineas:
        lineas = lineas[:max_lineas]
        ultima = lineas[-1]
        while ultima and fuente.size(ultima + "…")[0] > ancho:
            ultima = ultima[:-1]
        lineas[-1] = ultima.rstrip() + "…"
    # palabras sueltas más anchas que el mosaico
    res = []
    for l in lineas:
        while fuente.size(l)[0] > ancho and len(l) > 2:
            l = l[:-2] + "…"
        res.append(l)
    return res


def degradado(tam, c1, c2):
    w, h = tam
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    for y in range(h):
        pygame.draw.line(s, mezclar(c1, c2, y / max(1, h - 1)) + (255,), (0, y), (w, y))
    return s


def _decoracion(s, tam):
    capa = pygame.Surface((tam, tam), pygame.SRCALPHA)
    pygame.draw.circle(capa, (255, 255, 255, 26), (int(tam * 0.9), int(tam * 0.12)), int(tam * 0.48))
    pygame.draw.circle(capa, (0, 0, 0, 30), (int(tam * 0.05), int(tam * 1.0)), int(tam * 0.4))
    s.blit(capa, (0, 0))


def mosaico_generado(tam, color, titulo, etiqueta):
    s = degradado((tam, tam), aclarar(color, 0.15), oscurecer(color, 0.35))
    _decoracion(s, tam)
    f = fuente_px(tam * 0.105, True)
    lineas = envolver(titulo, f, tam * 0.84)
    alto = len(lineas) * f.get_linesize()
    y = (tam - alto) // 2 - int(tam * 0.04)
    for l in lineas:
        sombra = f.render(l, True, (0, 0, 0))
        sombra.set_alpha(70)
        t = f.render(l, True, (255, 255, 255))
        x = (tam - t.get_width()) // 2
        s.blit(sombra, (x + max(1, tam // 160), y + max(1, tam // 160)))
        s.blit(t, (x, y))
        y += f.get_linesize()
    if etiqueta:
        fe = fuente_px(tam * 0.058, True)
        te = fe.render(etiqueta.upper(), True, (255, 255, 255))
        te.set_alpha(190)
        s.blit(te, (int(tam * 0.07), tam - int(tam * 0.07) - te.get_height()))
    return redondear(s, int(tam * 0.05))


def mosaico_imagen(tam, ruta):
    """La carátula entera estirada al cuadrado del mosaico (sin recortes ni bandas; el usuario prefiere
    que llene el recuadro aunque se deforme)."""
    img = pygame.image.load(ruta).convert_alpha()
    s = pygame.Surface((tam, tam), pygame.SRCALPHA)
    s.fill((0, 0, 0, 255))
    s.blit(pygame.transform.smoothscale(img, (tam, tam)), (0, 0))
    return redondear(s, int(tam * 0.05))


def mosaico_sistema(tam, sistema, cantidad):
    c = sistema.color
    s = degradado((tam, tam), aclarar(c, 0.12), oscurecer(c, 0.4))
    _decoracion(s, tam)
    f2 = fuente_px(tam * 0.058)
    arriba = "%s · %d" % (sistema.fabricante, sistema.anio)
    if getattr(sistema, "experimental", False):
        arriba += " · experimental"
    t = f2.render(arriba, True, (255, 255, 255))
    t.set_alpha(200)
    s.blit(t, ((tam - t.get_width()) // 2, int(tam * 0.06)))
    # ilustración de la consola con sombra suave
    from . import iconos_consola
    u = int(tam * 0.36)
    ic, sombra = iconos_consola.icono(sistema.id, u)
    cx, cy = tam // 2, int(tam * 0.365)
    s.blit(sombra, (cx - sombra.get_width() // 2, cy - sombra.get_height() // 2 + max(2, tam // 45)))
    s.blit(ic, (cx - ic.get_width() // 2, cy - ic.get_height() // 2))
    f = fuente_px(tam * 0.085, True)
    lineas = envolver(sistema.nombre, f, tam * 0.88, 2)
    y = int(tam * 0.565)
    if len(lineas) == 1:
        y += f.get_linesize() // 2
    for l in lineas:
        t = f.render(l, True, (255, 255, 255))
        s.blit(t, ((tam - t.get_width()) // 2, y))
        y += int(f.get_linesize() * 0.92)
    f3 = fuente_px(tam * 0.062, True)
    txt = "%d juego%s" % (cantidad, "" if cantidad == 1 else "s")
    t = f3.render(txt, True, (255, 255, 255))
    pw, ph = t.get_width() + int(tam * 0.08), t.get_height() + int(tam * 0.03)
    capa = pygame.Surface((pw, ph), pygame.SRCALPHA)
    pygame.draw.rect(capa, (0, 0, 0, 90), (0, 0, pw, ph), border_radius=ph // 2)
    capa.blit(t, ((pw - t.get_width()) // 2, (ph - t.get_height()) // 2))
    s.blit(capa, ((tam - pw) // 2, tam - ph - int(tam * 0.055)))
    return redondear(s, int(tam * 0.05))


def mosaico_ver_todo(tam, fondo, color, texto_color):
    s = pygame.Surface((tam, tam), pygame.SRCALPHA)
    s.fill(fondo + (255,))
    glifo(s, "biblioteca", tam // 2, int(tam * 0.42), int(tam * 0.36), color, fondo)
    f = fuente_px(tam * 0.075, True)
    t = f.render("Ver todo", True, texto_color)
    s.blit(t, ((tam - t.get_width()) // 2, int(tam * 0.7)))
    return redondear(s, int(tam * 0.05))


def estrella(sup, cx, cy, r, color):
    pts = []
    for k in range(10):
        ang = -math.pi / 2 + k * math.pi / 5
        rr = r if k % 2 == 0 else r * 0.45
        pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
    pygame.draw.polygon(sup, color, pts)


# ---------------------------------------------------------------- gráficos suavizados (dibujo 4x reducido)
_cache_hd = {}


def _hd(clave, w, h, dibujar):
    """Dibuja con dibujar(superficie, escala) a 4x, lo reduce con suavizado y lo guarda en caché."""
    s = _cache_hd.get(clave)
    if s is None:
        if len(_cache_hd) > 600:
            _cache_hd.clear()
        w, h = max(1, int(w)), max(1, int(h))
        grande = pygame.Surface((w * _SUPER, h * _SUPER), pygame.SRCALPHA)
        dibujar(grande, _SUPER)
        s = pygame.transform.smoothscale(grande, (w, h))
        _cache_hd[clave] = s
    return s


def disco(diam, color):
    d = max(2, int(diam))
    return _hd(("disco", d, tuple(color)), d, d,
               lambda b, k: pygame.draw.circle(b, tuple(color) + (255,), (d * k // 2, d * k // 2), d * k // 2))


def aro(diam, grosor, color):
    d, g = max(2, int(diam)), max(1, int(grosor))
    return _hd(("aro", d, g, tuple(color)), d, d,
               lambda b, k: pygame.draw.circle(b, tuple(color) + (255,), (d * k // 2, d * k // 2), d * k // 2, g * k))


def marco(w, h, radio, grosor, color, relleno=False):
    """Rectángulo redondeado (borde o relleno) con bordes suaves."""
    w, h, radio, grosor = int(w), int(h), int(radio), max(1, int(grosor))
    return _hd(("marco", w, h, radio, grosor, tuple(color), relleno), w, h,
               lambda b, k: pygame.draw.rect(b, tuple(color) + (255,), (0, 0, w * k, h * k),
                                             0 if relleno else grosor * k, border_radius=radio * k))


def blit_pulso(sup, s1, s2, pos, pulso):
    """Dibuja s1 y encima s2 con opacidad «pulso» (0-1): transición suave entre dos colores."""
    sup.blit(s1, pos)
    s2.set_alpha(int(255 * pulso))
    sup.blit(s2, pos)
    s2.set_alpha(None)


def glifo(sup, tipo, cx, cy, u, color, fondo=None):
    """Icono vectorial suavizado centrado en (cx, cy) dentro de un cuadro de lado u (px)."""
    u = max(6, int(u))
    tam = int(u * 1.2)
    s = _hd(("glifo", tipo, u, tuple(color)), tam, tam,
            lambda b, k: _dibujar_glifo(b, tipo, tam * k / 2, tam * k / 2, u * k, tuple(color) + (255,)))
    sup.blit(s, (int(cx - tam / 2), int(cy - tam / 2)))


def _dibujar_glifo(b, tipo, cx, cy, u, color):
    def P(x, y):
        return (cx + x * u, cy + y * u)

    def rect(x, y, w, h):
        return pygame.Rect(int(cx + x * u), int(cy + y * u), int(w * u), int(h * u))

    def circ(x, y, r, c=color, ancho=0):
        pygame.draw.circle(b, c, P(x, y), max(1, int(r * u)), int(ancho * u))

    if tipo == "biblioteca":
        c, e = 0.24, 0.075
        x0 = -(3 * c + 2 * e) / 2
        for i in range(3):
            for j in range(3):
                pygame.draw.rect(b, color, rect(x0 + i * (c + e), x0 + j * (c + e), c, c), border_radius=int(0.065 * u))
    elif tipo == "favoritos":
        pts = []
        for k in range(10):
            a = -math.pi / 2 + k * math.pi / 5
            r = 0.5 if k % 2 == 0 else 0.23
            pts.append(P(r * math.cos(a), 0.04 + r * math.sin(a)))
        pygame.draw.polygon(b, color, pts)
    elif tipo in ("consolas", "mando"):
        pygame.draw.rect(b, color, rect(-0.5, -0.25, 1.0, 0.42), border_radius=int(0.19 * u))
        circ(-0.31, 0.12, 0.2)
        circ(0.31, 0.12, 0.2)
        pygame.draw.rect(b, _HUECO, rect(-0.38, -0.07, 0.22, 0.075), border_radius=int(0.02 * u))
        pygame.draw.rect(b, _HUECO, rect(-0.3075, -0.145, 0.075, 0.22), border_radius=int(0.02 * u))
        for x, y in ((0.27, -0.12), (0.355, -0.035), (0.27, 0.05), (0.185, -0.035)):
            circ(x, y, 0.042, _HUECO)
    elif tipo == "brillo":  # sol
        circ(0, 0, 0.2)
        g = max(1, int(0.075 * u))
        for i in range(8):
            a = i * math.pi / 4
            p0, p1 = P(0.3 * math.cos(a), 0.3 * math.sin(a)), P(0.44 * math.cos(a), 0.44 * math.sin(a))
            pygame.draw.line(b, color, p0, p1, g)
            for p in (p0, p1):
                pygame.draw.circle(b, color, (int(p[0]), int(p[1])), g // 2)
    elif tipo == "luna":
        circ(0, 0, 0.38)
        circ(0.17, -0.14, 0.32, _HUECO)
    elif tipo in ("altavoz", "altavoz_mudo"):
        pygame.draw.rect(b, color, rect(-0.42, -0.14, 0.2, 0.28), border_radius=int(0.04 * u))
        pygame.draw.polygon(b, color, [P(-0.26, -0.14), P(0.02, -0.38), P(0.02, 0.38), P(-0.26, 0.14)])
        g = max(1, int(0.07 * u))
        if tipo == "altavoz":
            for r in (0.2, 0.36):
                caja = pygame.Rect(0, 0, int(2 * r * u), int(2 * r * u))
                caja.center = (int(cx + 0.02 * u), int(cy))
                pygame.draw.arc(b, color, caja, -0.85, 0.85, g)
        else:
            for a, bb in (((0.16, -0.14), (0.44, 0.14)), ((0.16, 0.14), (0.44, -0.14))):
                pygame.draw.line(b, color, P(*a), P(*bb), g)
                circ(a[0], a[1], 0.035)
                circ(bb[0], bb[1], 0.035)
    elif tipo == "steam":
        # nube (tienda y juego en línea) con un triángulo de «jugar» recortado
        circ(-0.2, 0.06, 0.22)
        circ(0.04, -0.08, 0.3)
        circ(0.28, 0.08, 0.2)
        pygame.draw.rect(b, color, rect(-0.42, 0.02, 0.9, 0.26), border_radius=int(0.13 * u))
        pygame.draw.polygon(b, _HUECO, [P(-0.04, -0.1), P(-0.04, 0.2), P(0.2, 0.05)])
    elif tipo == "capturas":  # cámara de fotos
        pygame.draw.rect(b, color, rect(-0.17, -0.34, 0.34, 0.16), border_radius=int(0.05 * u))
        pygame.draw.rect(b, color, rect(-0.44, -0.24, 0.88, 0.58), border_radius=int(0.12 * u))
        circ(0, 0.05, 0.2, _HUECO)
        circ(0, 0.05, 0.12)
        circ(0.3, -0.12, 0.045, _HUECO)
    elif tipo == "navegador":  # brújula
        circ(0, 0, 0.44, color, 0.075)
        pygame.draw.polygon(b, color, [P(0.24, -0.24), P(0.07, 0.07), P(-0.24, 0.24), P(-0.07, -0.07)])
        circ(0, 0, 0.055, _HUECO)
    elif tipo == "web":
        capa = pygame.Surface(b.get_size(), pygame.SRCALPHA)
        g = 0.065
        pygame.draw.ellipse(capa, color, rect(-0.19, -0.44, 0.38, 0.88), int(g * u))
        for y in (-0.2, 0.0, 0.2):
            pygame.draw.rect(capa, color, rect(-0.5, y - g / 2, 1.0, g))
        pygame.draw.rect(capa, color, rect(-g / 2, -0.5, g, 1.0))
        mascara = pygame.Surface(b.get_size(), pygame.SRCALPHA)
        pygame.draw.circle(mascara, (255, 255, 255, 255), P(0, 0), int(0.43 * u))
        capa.blit(mascara, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        b.blit(capa, (0, 0))
        circ(0, 0, 0.46, color, g)
    elif tipo == "ajustes":
        pts = []
        dientes = 8
        for k in range(dientes):
            a = k * 2 * math.pi / dientes
            for da, r in ((-0.3, 0.33), (-0.17, 0.47), (0.17, 0.47), (0.3, 0.33)):
                pts.append(P(r * math.cos(a + da), r * math.sin(a + da)))
        pygame.draw.polygon(b, color, pts)
        circ(0, 0, 0.35)
        circ(0, 0, 0.15, _HUECO)
    elif tipo == "apagar":
        g = 0.085
        circ(0, 0.04, 0.4, color, g)
        ang = math.radians(38)
        pygame.draw.polygon(b, _HUECO, [P(0, 0.04), P(-0.7 * math.sin(ang), 0.04 - 0.7 * math.cos(ang)),
                                        P(0.7 * math.sin(ang), 0.04 - 0.7 * math.cos(ang))])
        rm = 0.4 - g / 2
        for s in (-1, 1):
            circ(s * rm * math.sin(ang), 0.04 - rm * math.cos(ang), g / 2)
        pygame.draw.rect(b, color, rect(-g / 2, -0.44, g, 0.4))
        circ(0, -0.44, g / 2)
        circ(0, -0.04, g / 2)
    elif tipo == "red":
        bw = 0.16
        for k in range(4):
            h = 0.25 + 0.2 * k
            pygame.draw.rect(b, color, rect(-0.42 + k * (bw + 0.06), 0.4 - h, bw, h), border_radius=int(0.05 * u))


def senal(sup, x_der, cy, alto, nivel, color, apagado):
    """Cuatro barras de intensidad de señal (nivel 0-100) que terminan en x_der."""
    n = 4
    bw = max(2, int(alto * 0.2))
    sep = max(1, int(alto * 0.1))
    x = x_der - n * bw - (n - 1) * sep
    activas = 1 + int(min(99, max(0, nivel)) / 25)
    for k in range(n):
        h = int(alto * (0.3 + 0.7 * (k + 1) / n))
        pygame.draw.rect(sup, color if k < activas else apagado,
                         (x + k * (bw + sep), int(cy + alto / 2 - h), bw, h), border_radius=max(1, bw // 3))


ICONOS_AVATAR = ["persona", "estrella", "corazon", "rayo", "luna", "corona", "nota", "gato",
                 "robot", "fantasma", "cohete", "planeta", "mando", "flor", "alien", "dado"]
COLORES_AVATAR = [(255, 96, 80), (255, 150, 40), (240, 200, 30), (90, 200, 90), (30, 180, 160), (40, 170, 240),
                  (70, 110, 230), (150, 90, 220), (230, 90, 170), (120, 120, 130), (160, 110, 70), (40, 40, 48),
                  (255, 120, 140), (60, 200, 200), (180, 150, 255), (255, 190, 110)]

_SUPER = 4                 # se dibuja 4 veces más grande y se reduce: bordes suaves
_BLANCO = (255, 255, 255, 255)
_HUECO = (0, 0, 0, 0)      # dibujar con esto «recorta» el icono y deja ver el fondo
_avatares = {}


def avatar(sup, cx, cy, r, color, icono, blanco=None):
    """Avatar de perfil: círculo con degradado, brillo y un icono blanco con sombra suave."""
    r = max(4, int(r))
    color = tuple(int(c) for c in color)
    k = (r, color, icono)
    img = _avatares.get(k)
    if img is None:
        if len(_avatares) > 300:
            _avatares.clear()
        img = _crear_avatar(r, color, icono)
        _avatares[k] = img
    sup.blit(img, (int(cx) - img.get_width() // 2, int(cy) - img.get_height() // 2))


def _crear_avatar(r, color, icono):
    R = r * _SUPER
    D = 2 * R
    base = degradado((D, D), aclarar(color, 0.25), oscurecer(color, 0.2))
    brillo = pygame.Surface((D, D), pygame.SRCALPHA)
    pygame.draw.ellipse(brillo, (255, 255, 255, 34), (int(D * 0.1), int(D * 0.03), int(D * 0.8), int(D * 0.52)))
    base.blit(brillo, (0, 0))
    g = pygame.Surface((D, D), pygame.SRCALPHA)
    _glifo_avatar(g, icono, R)
    sombra = g.copy()
    sombra.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MIN)
    sombra.fill((255, 255, 255, 80), special_flags=pygame.BLEND_RGBA_MULT)
    base.blit(sombra, (0, int(R * 0.05)))
    base.blit(g, (0, 0))
    aro = pygame.Surface((D, D), pygame.SRCALPHA)
    pygame.draw.circle(aro, (255, 255, 255, 55), (R, R), R - _SUPER, max(2, int(R * 0.035)))
    base.blit(aro, (0, 0))
    mascara = pygame.Surface((D, D), pygame.SRCALPHA)
    pygame.draw.circle(mascara, (255, 255, 255, 255), (R, R), R)
    base.blit(mascara, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    return pygame.transform.smoothscale(base, (2 * r, 2 * r))


def _glifo_avatar(g, icono, R):
    """Dibuja el icono en blanco sobre g (superficie transparente de lado 2R), en unidades del radio."""
    def P(x, y):
        return (R + x * R, R + y * R)

    def L(v):
        return max(1, int(v * R))

    def rect(x, y, w, h):
        return pygame.Rect(int(R + x * R), int(R + y * R), int(w * R), int(h * R))

    def circ(x, y, rr, c=_BLANCO):
        pygame.draw.circle(g, c, P(x, y), L(rr))

    def elipse(x, y, w, h, c=_BLANCO):  # centrada en (x, y)
        pygame.draw.ellipse(g, c, rect(x - w / 2, y - h / 2, w, h))

    def poli(pts, c=_BLANCO):
        pygame.draw.polygon(g, c, [P(x, y) for x, y in pts])

    def girado(dibujar, angulo):
        tmp = pygame.Surface((2 * R, 2 * R), pygame.SRCALPHA)
        dibujar(tmp)
        rot = pygame.transform.rotate(tmp, angulo)
        g.blit(rot, (R - rot.get_width() // 2, R - rot.get_height() // 2))

    def estrella_u(x, y, ro, ri, puntas=5, c=_BLANCO, giro=0.0):
        pts = []
        for k in range(puntas * 2):
            a = -math.pi / 2 + giro + k * math.pi / puntas
            rr = ro if k % 2 == 0 else ri
            pts.append((x + rr * math.cos(a), y + rr * math.sin(a)))
        poli(pts, c)

    if icono == "estrella":
        estrella_u(0, 0.06, 0.62, 0.3)
        elipse(-0.11, 0.02, 0.07, 0.11, _HUECO)
        elipse(0.11, 0.02, 0.07, 0.11, _HUECO)
    elif icono == "corazon":
        circ(-0.24, -0.1, 0.27)
        circ(0.24, -0.1, 0.27)
        poli([(-0.505, -0.02), (0.505, -0.02), (0, 0.55)])
        elipse(-0.27, -0.18, 0.13, 0.09, _HUECO)  # destello
    elif icono == "rayo":
        poli([(0.16, -0.64), (-0.34, 0.07), (-0.02, 0.07), (-0.15, 0.64), (0.37, -0.1), (0.05, -0.1)])
    elif icono == "luna":
        circ(-0.06, 0.02, 0.5)
        circ(0.17, -0.14, 0.42, _HUECO)
        estrella_u(0.36, 0.28, 0.13, 0.05, 4)
        estrella_u(0.48, -0.08, 0.08, 0.03, 4)
        circ(-0.25, 0.2, 0.06, _HUECO)
        circ(-0.33, -0.02, 0.04, _HUECO)
    elif icono == "corona":
        poli([(-0.5, 0.16), (-0.56, -0.3), (-0.25, -0.05), (0, -0.4), (0.25, -0.05), (0.56, -0.3), (0.5, 0.16)])
        for x, y in ((-0.56, -0.35), (0, -0.46), (0.56, -0.35)):
            circ(x, y, 0.085)
        pygame.draw.rect(g, _BLANCO, rect(-0.52, 0.12, 1.04, 0.22), border_radius=L(0.05))
        for x in (-0.26, 0, 0.26):
            circ(x, 0.23, 0.055, _HUECO)
    elif icono == "nota":
        elipse(-0.27, 0.33, 0.34, 0.25)
        elipse(0.33, 0.23, 0.34, 0.25)
        pygame.draw.rect(g, _BLANCO, rect(-0.17, -0.38, 0.08, 0.7))
        pygame.draw.rect(g, _BLANCO, rect(0.43, -0.48, 0.08, 0.7))
        poli([(-0.17, -0.38), (0.51, -0.5), (0.51, -0.3), (-0.17, -0.18)])
    elif icono == "gato":
        poli([(-0.52, -0.02), (-0.46, -0.62), (-0.1, -0.34)])
        poli([(0.52, -0.02), (0.46, -0.62), (0.1, -0.34)])
        elipse(0, 0.06, 1.12, 0.9)
        poli([(-0.42, -0.2), (-0.41, -0.47), (-0.23, -0.33)], _HUECO)
        poli([(0.42, -0.2), (0.41, -0.47), (0.23, -0.33)], _HUECO)
        for s in (-1, 1):
            elipse(s * 0.22, 0.02, 0.15, 0.21, _HUECO)
            circ(s * 0.22 + 0.03, -0.01, 0.035)
        poli([(-0.07, 0.18), (0.07, 0.18), (0, 0.26)], _HUECO)
        for s in (-1, 1):
            for dy in (-0.03, 0.06):
                pygame.draw.line(g, _HUECO, P(s * 0.17, 0.23 + dy / 2), P(s * 0.5, 0.2 + dy), L(0.025))
    elif icono == "robot":
        pygame.draw.line(g, _BLANCO, P(0, -0.66), P(0, -0.4), L(0.06))
        circ(0, -0.68, 0.085)
        pygame.draw.rect(g, _BLANCO, rect(-0.64, -0.14, 0.12, 0.3), border_radius=L(0.05))
        pygame.draw.rect(g, _BLANCO, rect(0.52, -0.14, 0.12, 0.3), border_radius=L(0.05))
        pygame.draw.rect(g, _BLANCO, rect(-0.5, -0.43, 1.0, 0.86), border_radius=L(0.2))
        for s in (-1, 1):
            circ(s * 0.2, -0.08, 0.12, _HUECO)
            circ(s * 0.2, -0.08, 0.05)
        pygame.draw.rect(g, _HUECO, rect(-0.25, 0.16, 0.5, 0.13), border_radius=L(0.04))
        for x in (-0.09, 0.07):
            pygame.draw.rect(g, _BLANCO, rect(x, 0.16, 0.03, 0.13))
    elif icono == "fantasma":
        circ(0, -0.1, 0.46)
        pygame.draw.rect(g, _BLANCO, rect(-0.46, -0.1, 0.92, 0.46))
        for x in (-0.307, 0, 0.307):
            circ(x, 0.36, 0.155)
        for s in (-1, 1):
            elipse(s * 0.17, -0.14, 0.17, 0.25, _HUECO)
            circ(s * 0.17 + 0.03, -0.1, 0.045)
        elipse(0, 0.1, 0.12, 0.08, _HUECO)
    elif icono == "cohete":
        def dib(s):
            def p(x, y):
                return (R + x * R, R + y * R)
            pygame.draw.polygon(s, (255, 196, 60, 255), [p(-0.13, 0.36), p(0.13, 0.36), p(0, 0.7)])
            pygame.draw.polygon(s, (255, 240, 180, 255), [p(-0.07, 0.36), p(0.07, 0.36), p(0, 0.55)])
            pygame.draw.polygon(s, _BLANCO, [p(-0.2, 0.0), p(-0.42, 0.38), p(-0.16, 0.32)])
            pygame.draw.polygon(s, _BLANCO, [p(0.2, 0.0), p(0.42, 0.38), p(0.16, 0.32)])
            pygame.draw.ellipse(s, _BLANCO, pygame.Rect(int(R - 0.23 * R), int(R - 0.66 * R), int(0.46 * R), int(1.04 * R)))
            pygame.draw.rect(s, _BLANCO, pygame.Rect(int(R - 0.15 * R), int(R + 0.28 * R), int(0.3 * R), int(0.1 * R)))
            pygame.draw.circle(s, _HUECO, p(0, -0.2), int(0.13 * R))
            pygame.draw.circle(s, _BLANCO, p(0, -0.2), int(0.08 * R))
        girado(dib, -35)
    elif icono == "planeta":
        circ(0, 0, 0.33)
        elipse(-0.1, -0.12, 0.12, 0.07, _HUECO)

        def anillo(c, grosor):
            def dib(s):
                pygame.draw.ellipse(s, c, pygame.Rect(int(R - 0.7 * R), int(R - 0.17 * R), int(1.4 * R), int(0.34 * R)), grosor)
            return dib
        tmp = pygame.Surface((2 * R, 2 * R), pygame.SRCALPHA)
        anillo((255, 255, 255, 255), L(0.15))(tmp)
        rot = pygame.transform.rotate(tmp, 20)
        g.blit(rot, (R - rot.get_width() // 2, R - rot.get_height() // 2), special_flags=pygame.BLEND_RGBA_SUB)
        girado(anillo(_BLANCO, L(0.065)), 20)
        circ(0.5, -0.48, 0.07)
        estrella_u(-0.5, 0.45, 0.1, 0.04, 4)
    elif icono == "mando":
        pygame.draw.rect(g, _BLANCO, rect(-0.62, -0.3, 1.24, 0.6), border_radius=L(0.28))
        circ(-0.42, 0.2, 0.23)
        circ(0.42, 0.2, 0.23)
        pygame.draw.rect(g, _HUECO, rect(-0.47, -0.05, 0.27, 0.09), border_radius=L(0.02))
        pygame.draw.rect(g, _HUECO, rect(-0.38, -0.14, 0.09, 0.27), border_radius=L(0.02))
        for x, y in ((0.36, -0.13), (0.48, -0.01), (0.36, 0.11), (0.24, -0.01)):
            circ(x, y, 0.055, _HUECO)
        circ(-0.08, -0.12, 0.035, _HUECO)
        circ(0.08, -0.12, 0.035, _HUECO)
    elif icono == "flor":
        for k in range(6):
            a = k * math.pi / 3
            circ(0.3 * math.cos(a), 0.3 * math.sin(a), 0.21)
        circ(0, 0, 0.2, _HUECO)
        circ(0, 0, 0.15, (255, 214, 90, 255))
    elif icono == "alien":
        elipse(0, -0.12, 0.92, 0.8)
        poli([(-0.42, -0.02), (0.42, -0.02), (0.12, 0.47), (-0.12, 0.47)])
        circ(0, 0.44, 0.13)
        for s in (-1, 1):
            pygame.draw.line(g, _BLANCO, P(s * 0.16, -0.48), P(s * 0.3, -0.72), L(0.05))
            circ(s * 0.31, -0.73, 0.07)

            def ojo(sup, s=s):
                pygame.draw.ellipse(sup, (35, 35, 48, 255), pygame.Rect(int(R - 0.11 * R), int(R - 0.07 * R), int(0.22 * R), int(0.14 * R)))
                pygame.draw.circle(sup, _BLANCO, (int(R + 0.04 * R), int(R - 0.02 * R)), max(1, int(0.025 * R)))
            tmp = pygame.Surface((2 * R, 2 * R), pygame.SRCALPHA)
            ojo(tmp)
            rot = pygame.transform.rotate(tmp, -28 * s)
            g.blit(rot, (R + s * 0.2 * R - rot.get_width() // 2, R - 0.05 * R - rot.get_height() // 2))
        elipse(0, 0.27, 0.14, 0.05, _HUECO)
    elif icono == "dado":
        def dib(s):
            pygame.draw.rect(s, _BLANCO, pygame.Rect(int(R - 0.44 * R), int(R - 0.44 * R), int(0.88 * R), int(0.88 * R)),
                             border_radius=int(0.18 * R))
            for x, y in ((-0.22, -0.22), (0.22, -0.22), (0, 0), (-0.22, 0.22), (0.22, 0.22)):
                pygame.draw.circle(s, _HUECO, (int(R + x * R), int(R + y * R)), int(0.085 * R))
        girado(dib, 14)
    elif icono in _PERSONAJES:
        _PERSONAJES[icono](g, R, P, L, rect, circ, elipse, poli, estrella_u)
    else:  # persona
        circ(0, -0.2, 0.27)
        elipse(0, 0.68, 1.16, 1.0)


# ---- caras de personajes (diseños propios de arquetipos de videojuegos) ----
def _arco(g, R, x, y, w, h, a0, a1, grosor, c=_HUECO):
    pygame.draw.arc(g, c, pygame.Rect(int(R + x * R), int(R + y * R), int(w * R), int(h * R)), a0, a1,
                    max(1, int(grosor * R)))


def _caballero(g, R, P, L, rect, circ, elipse, poli, est):
    elipse(0.02, -0.6, 0.2, 0.34)  # penacho
    pygame.draw.rect(g, _BLANCO, rect(-0.42, -0.48, 0.84, 1.0), border_radius=L(0.3))
    pygame.draw.rect(g, _HUECO, rect(-0.34, -0.1, 0.68, 0.08), border_radius=L(0.03))
    pygame.draw.rect(g, _HUECO, rect(-0.035, -0.04, 0.07, 0.34), border_radius=L(0.03))
    for s in (-1, 1):
        for dy in (0.16, 0.3):
            circ(s * 0.2, dy, 0.035, _HUECO)


def _ninja(g, R, P, L, rect, circ, elipse, poli, est):
    poli([(0.4, -0.12), (0.74, -0.34), (0.66, -0.06)])
    poli([(0.4, 0.0), (0.7, 0.14), (0.58, 0.24)])
    circ(0, 0, 0.5)
    pygame.draw.rect(g, _HUECO, rect(-0.52, -0.16, 1.04, 0.24))
    for s in (-1, 1):
        poli([(s * 0.06, -0.06), (s * 0.34, -0.1), (s * 0.3, 0.02), (s * 0.08, 0.02)])


def _pirata(g, R, P, L, rect, circ, elipse, poli, est):
    circ(0, 0.14, 0.42)
    pygame.draw.rect(g, _HUECO, rect(-0.6, -0.26, 1.2, 0.08))
    poli([(-0.66, -0.2), (-0.3, -0.5), (0, -0.62), (0.3, -0.5), (0.66, -0.2), (0.3, -0.3), (-0.3, -0.3)])
    circ(0, -0.44, 0.07, _HUECO)
    pygame.draw.line(g, _HUECO, P(-0.42, -0.1), P(0.38, 0.26), L(0.035))
    circ(-0.16, 0.08, 0.11, _HUECO)
    circ(0.17, 0.08, 0.05, _HUECO)
    _arco(g, R, -0.15, 0.16, 0.3, 0.22, math.pi * 1.1, math.pi * 1.9, 0.035)


def _mago(g, R, P, L, rect, circ, elipse, poli, est):
    circ(0, 0.14, 0.3)
    poli([(-0.32, 0.12), (0.32, 0.12), (0.18, 0.5), (0, 0.72), (-0.18, 0.5)])
    elipse(0, -0.05, 1.12, 0.2, _HUECO)
    elipse(0, -0.11, 1.16, 0.17)
    poli([(-0.42, -0.12), (0.42, -0.12), (0.2, -0.5), (0.38, -0.74), (0.02, -0.6)])
    est(0, -0.32, 0.1, 0.04, 5, _HUECO)
    for s in (-1, 1):
        circ(s * 0.12, 0.08, 0.045, _HUECO)
    elipse(0, 0.3, 0.18, 0.05, _HUECO)


def _vikingo(g, R, P, L, rect, circ, elipse, poli, est):
    for s in (-1, 1):
        poli([(s * 0.36, -0.12), (s * 0.6, -0.28), (s * 0.7, -0.68), (s * 0.5, -0.42), (s * 0.28, -0.32)])
    circ(0, 0.02, 0.44)
    poli([(-0.44, 0.06), (0.44, 0.06), (0.32, 0.5), (0, 0.68), (-0.32, 0.5)])
    pygame.draw.rect(g, _HUECO, rect(-0.5, -0.12, 1.0, 0.06))
    for x in (-0.2, 0, 0.2):
        circ(x, -0.26, 0.03, _HUECO)
    for s in (-1, 1):
        circ(s * 0.15, 0.06, 0.05, _HUECO)
    _arco(g, R, -0.24, 0.18, 0.48, 0.2, 0, math.pi, 0.04)


def _astronauta(g, R, P, L, rect, circ, elipse, poli, est):
    pygame.draw.line(g, _BLANCO, P(0.22, -0.5), P(0.32, -0.72), L(0.04))
    circ(0.33, -0.74, 0.06)
    for s in (-1, 1):
        pygame.draw.rect(g, _BLANCO, rect(s * 0.6 - 0.07, -0.14, 0.14, 0.28), border_radius=L(0.05))
    circ(0, 0, 0.55)
    elipse(0, 0.03, 0.76, 0.54, _HUECO)
    elipse(-0.18, -0.07, 0.16, 0.1)
    circ(0.2, 0.12, 0.035)


def _zombi(g, R, P, L, rect, circ, elipse, poli, est):
    poli([(-0.44, -0.4), (-0.3, -0.56), (-0.12, -0.44), (0.06, -0.6), (0.24, -0.46), (0.44, -0.56),
          (0.44, 0.0), (-0.44, 0.0)])
    pygame.draw.rect(g, _BLANCO, rect(-0.44, -0.44, 0.88, 0.94), border_radius=L(0.14))
    pygame.draw.line(g, _HUECO, P(0.08, -0.36), P(0.36, -0.24), L(0.03))
    for k in range(3):
        x = 0.14 + k * 0.09
        pygame.draw.line(g, _HUECO, P(x - 0.03, -0.38 + k * 0.04), P(x + 0.03, -0.26 + k * 0.04), L(0.025))
    circ(-0.18, -0.04, 0.12, _HUECO)
    circ(-0.16, -0.03, 0.04)
    for d in (1, -1):
        pygame.draw.line(g, _HUECO, P(0.1, -0.12 * d), P(0.3, 0.06 * d), L(0.05))
    pygame.draw.rect(g, _HUECO, rect(-0.24, 0.2, 0.48, 0.13), border_radius=L(0.03))
    for x in (-0.1, 0.04):
        pygame.draw.rect(g, _BLANCO, rect(x, 0.2, 0.05, 0.07))


def _calavera(g, R, P, L, rect, circ, elipse, poli, est):
    circ(0, -0.12, 0.48)
    pygame.draw.rect(g, _BLANCO, rect(-0.28, 0.14, 0.56, 0.4), border_radius=L(0.08))
    for s in (-1, 1):
        elipse(s * 0.2, -0.08, 0.25, 0.27, _HUECO)
    poli([(0, 0.1), (-0.07, 0.24), (0.07, 0.24)], _HUECO)
    pygame.draw.line(g, _HUECO, P(-0.22, 0.42), P(0.22, 0.42), L(0.03))
    for x in (-0.11, 0, 0.11):
        pygame.draw.line(g, _HUECO, P(x, 0.32), P(x, 0.52), L(0.03))


def _slime(g, R, P, L, rect, circ, elipse, poli, est):
    poli([(-0.16, -0.26), (0.16, -0.26), (0.04, -0.62)])
    circ(0, -0.02, 0.38)
    elipse(0, 0.2, 1.12, 0.7)
    for s in (-1, 1):
        elipse(s * 0.18, 0.08, 0.14, 0.21, _HUECO)
        circ(s * 0.18 + 0.03, 0.04, 0.035)
    _arco(g, R, -0.12, 0.1, 0.24, 0.22, math.pi * 1.1, math.pi * 1.9, 0.035)
    elipse(-0.3, -0.06, 0.12, 0.07, _HUECO)


def _dragon(g, R, P, L, rect, circ, elipse, poli, est):
    for s in (-1, 1):
        poli([(s * 0.3, -0.2), (s * 0.56, -0.68), (s * 0.12, -0.32)])
        poli([(s * 0.38, -0.05), (s * 0.74, -0.18), (s * 0.44, 0.18)])
    poli([(-0.09, -0.32), (0, -0.52), (0.09, -0.32)])
    elipse(0, 0.0, 0.86, 0.72)
    elipse(0, 0.3, 0.62, 0.4)
    for s in (-1, 1):
        poli([(s * 0.34, -0.1), (s * 0.08, -0.01), (s * 0.3, 0.06)], _HUECO)
        circ(s * 0.22, -0.02, 0.03)
        circ(s * 0.1, 0.3, 0.04, _HUECO)
    pygame.draw.line(g, _HUECO, P(-0.2, 0.42), P(0.2, 0.42), L(0.03))


def _ciclope(g, R, P, L, rect, circ, elipse, poli, est):
    for s in (-1, 1):
        poli([(s * 0.18, -0.42), (s * 0.34, -0.7), (s * 0.4, -0.34)])
    circ(0, 0.04, 0.52)
    circ(0, -0.1, 0.22, _HUECO)
    circ(0, -0.1, 0.16)
    circ(0.03, -0.08, 0.07, _HUECO)
    elipse(0, 0.3, 0.4, 0.15, _HUECO)
    for s in (-1, 1):
        poli([(s * 0.13, 0.23), (s * 0.05, 0.23), (s * 0.09, 0.32)])


def _oso(g, R, P, L, rect, circ, elipse, poli, est):
    for s in (-1, 1):
        circ(s * 0.36, -0.36, 0.17)
        circ(s * 0.36, -0.36, 0.08, _HUECO)
    circ(0, 0.05, 0.48)
    elipse(0, 0.22, 0.42, 0.32, _HUECO)
    elipse(0, 0.22, 0.34, 0.24)
    elipse(0, 0.15, 0.13, 0.08, _HUECO)
    for s in (-1, 1):
        circ(s * 0.18, -0.06, 0.055, _HUECO)


def _zorro(g, R, P, L, rect, circ, elipse, poli, est):
    for s in (-1, 1):
        poli([(s * 0.52, -0.06), (s * 0.44, -0.64), (s * 0.1, -0.28)])
        poli([(s * 0.42, -0.2), (s * 0.4, -0.48), (s * 0.24, -0.3)], _HUECO)
    elipse(0, -0.12, 1.08, 0.4)
    poli([(-0.54, -0.12), (0.54, -0.12), (0.12, 0.44), (0, 0.5), (-0.12, 0.44)])
    for s in (-1, 1):
        pygame.draw.line(g, _HUECO, P(s * 0.5, -0.02), P(s * 0.1, 0.3), L(0.03))
        elipse(s * 0.18, -0.04, 0.08, 0.12, _HUECO)
    circ(0, 0.42, 0.07, _HUECO)


def _panda(g, R, P, L, rect, circ, elipse, poli, est):
    for s in (-1, 1):
        circ(s * 0.37, -0.34, 0.17)
    elipse(0, 0.06, 1.08, 0.94, _HUECO)
    elipse(0, 0.06, 1.0, 0.86)
    for s in (-1, 1):
        elipse(s * 0.2, -0.02, 0.2, 0.26, _HUECO)
        circ(s * 0.19, -0.04, 0.045)
    elipse(0, 0.18, 0.13, 0.08, _HUECO)
    _arco(g, R, -0.1, 0.16, 0.2, 0.16, math.pi * 1.15, math.pi * 1.85, 0.03)


def _buho(g, R, P, L, rect, circ, elipse, poli, est):
    for s in (-1, 1):
        poli([(s * 0.42, -0.18), (s * 0.4, -0.62), (s * 0.14, -0.36)])
    elipse(0, 0.08, 0.92, 1.04)
    for s in (-1, 1):
        circ(s * 0.19, -0.08, 0.2, _HUECO)
        circ(s * 0.19, -0.08, 0.15)
        circ(s * 0.19, -0.06, 0.065, _HUECO)
    poli([(-0.07, 0.1), (0.07, 0.1), (0, 0.26)], _HUECO)
    for x in (-0.16, 0, 0.16):
        _arco(g, R, x - 0.08, 0.34, 0.16, 0.12, math.pi * 1.1, math.pi * 1.9, 0.025)


def _pinguino(g, R, P, L, rect, circ, elipse, poli, est):
    for s in (-1, 1):
        poli([(s * 0.36, -0.02), (s * 0.6, 0.32), (s * 0.36, 0.3)])
    elipse(0, 0.08, 0.8, 1.14)
    elipse(0, 0.3, 0.56, 0.64, _HUECO)
    elipse(0, 0.3, 0.46, 0.54)
    for s in (-1, 1):
        circ(s * 0.13, -0.24, 0.06, _HUECO)
    poli([(-0.1, -0.12), (0.1, -0.12), (0, 0.0)], (255, 190, 60, 255))


_PERSONAJES = {
    "caballero": _caballero, "ninja": _ninja, "pirata": _pirata, "mago": _mago, "vikingo": _vikingo,
    "astronauta": _astronauta, "zombi": _zombi, "calavera": _calavera, "slime": _slime, "dragon": _dragon,
    "ciclope": _ciclope, "oso": _oso, "zorro": _zorro, "panda": _panda, "buho": _buho, "pinguino": _pinguino,
}
ICONOS_AVATAR += list(_PERSONAJES)


_iconos_estado = {}


def icono_estado(tipo, alto, color, apagado, nivel=3):
    """Iconos de la barra superior con bordes suaves: 'wifi' (nivel 0-3), 'cable' o 'bt'."""
    alto = max(8, int(alto))
    k = (tipo, alto, tuple(color), tuple(apagado), nivel)
    s = _iconos_estado.get(k)
    if s is not None:
        return s
    S = alto * _SUPER
    if tipo == "bateria":
        s = _icono_bateria(alto, color, apagado, nivel)
        _iconos_estado[k] = s
        return s
    W = _SUPER * int(alto * (1.5 if tipo == "wifi" else 1.0 if tipo == "cable" else 0.7))
    s = pygame.Surface((W, S), pygame.SRCALPHA)
    c1, c0 = tuple(color) + (255,), tuple(apagado) + (255,)
    if tipo == "wifi":
        # abanico de 90° (±45°): el ancho necesario es 2·R·sen45 ≈ 1.25·S, cabe holgado en 1.5·S
        cx, cy, R = W / 2, S * 0.93, S * 0.88
        capas = [(1.0, 3), (0.75, None), (0.63, 2), (0.38, None), (0.26, 1)]
        for f, nv in capas:
            col = _HUECO if nv is None else (c1 if nivel >= nv else c0)
            pygame.draw.circle(s, col, (int(cx), int(cy)), int(R * f))
        cuña = pygame.Surface((W, S), pygame.SRCALPHA)
        d = R * 1.3
        a = math.radians(45)
        pygame.draw.polygon(cuña, (255, 255, 255, 255),
                            [(cx, cy + 2), (cx - d * math.sin(a), cy - d * math.cos(a)), (cx, cy - d * 1.1),
                             (cx + d * math.sin(a), cy - d * math.cos(a))])
        s.blit(cuña, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        # puntas redondeadas en los extremos de cada arco
        for f0, f1, nv in ((0.75, 1.0, 3), (0.38, 0.63, 2)):
            rm, rr = R * (f0 + f1) / 2, R * (f1 - f0) / 2
            for sg in (-1, 1):
                pygame.draw.circle(s, c1 if nivel >= nv else c0,
                                   (int(cx + sg * rm * math.sin(a)), int(cy - rm * math.cos(a))), int(rr))
    elif tipo == "cable":
        g = max(2, int(S * 0.1))
        pygame.draw.rect(s, c1, (int(W * 0.3), int(S * 0.06), int(W * 0.4), int(S * 0.3)), border_radius=g)
        pygame.draw.rect(s, c1, (int(W * 0.46), int(S * 0.36), g, int(S * 0.22)))
        pygame.draw.rect(s, c1, (int(W * 0.12), int(S * 0.55), int(W * 0.76), g))
        for x in (0.12, 0.88 - 0.1, 0.45):
            pygame.draw.rect(s, c1, (int(W * x), int(S * 0.55), g, int(S * 0.2)))
            pygame.draw.rect(s, c1, (int(W * x - W * 0.1), int(S * 0.72), int(W * 0.3), int(S * 0.22)), border_radius=g // 2)
    else:  # bt
        g = max(2, int(S * 0.1))
        cx = W * 0.45
        pts_a = [(W * 0.1, S * 0.3), (W * 0.88, S * 0.7), (cx, S * 0.95), (cx, S * 0.05), (W * 0.88, S * 0.3), (W * 0.1, S * 0.7)]
        for a, b in zip(pts_a, pts_a[1:]):
            pygame.draw.line(s, c1, a, b, g)
        for p in pts_a:
            pygame.draw.circle(s, c1, (int(p[0]), int(p[1])), g // 2)
    s = pygame.transform.smoothscale(s, (max(1, W // _SUPER), alto))
    _iconos_estado[k] = s
    return s


BAT_ROJO = (255, 80, 70)
BAT_VERDE = (70, 215, 110)


def _icono_bateria(alto, color, apagado, nivel):
    """Batería horizontal. nivel = porcentaje (0-100); +1000 si está cargando."""
    cargando = nivel >= 1000
    pct = nivel % 1000
    S = alto * _SUPER
    W = int(alto * 1.65) * _SUPER  # el mismo largo de siempre, pero más grueso (alto mayor)
    s = pygame.Surface((W, S), pygame.SRCALPHA)
    c1 = tuple(color) + (255,)
    g = max(2, int(S * 0.1))
    cuerpo = pygame.Rect(0, int(S * 0.08), int(W * 0.9), int(S * 0.84))
    pygame.draw.rect(s, c1, cuerpo, g, border_radius=int(S * 0.2))
    pygame.draw.rect(s, c1, (cuerpo.right + int(W * 0.015), int(S * 0.36), int(W * 0.07), int(S * 0.28)),
                     border_top_right_radius=int(S * 0.1), border_bottom_right_radius=int(S * 0.1))
    dentro = cuerpo.inflate(-2 * g - int(S * 0.1), -2 * g - int(S * 0.1))
    relleno = BAT_VERDE if cargando else BAT_ROJO if pct <= 15 else tuple(color)
    ancho = max(int(S * 0.06), int(dentro.width * pct / 100))
    pygame.draw.rect(s, relleno + (255,), (dentro.x, dentro.y, ancho, dentro.height), border_radius=int(S * 0.08))
    if cargando:  # rayo con borde del color de fondo para que se lea sobre el relleno
        cx, cy = cuerpo.centerx, cuerpo.centery
        h = cuerpo.height * 0.9
        rayo = [(cx + h * 0.08, cy - h * 0.5), (cx - h * 0.3, cy + h * 0.06), (cx - h * 0.02, cy + h * 0.06),
                (cx - h * 0.1, cy + h * 0.5), (cx + h * 0.3, cy - h * 0.08), (cx + h * 0.02, cy - h * 0.08)]
        pygame.draw.polygon(s, tuple(apagado) + (255,), rayo)
        pygame.draw.polygon(s, c1, rayo, max(1, g // 2))
    return pygame.transform.smoothscale(s, (max(1, W // _SUPER), alto))


def boton(sup, letra, cx, cy, d, color, fondo):
    """Glifo de botón del mando (círculo con letra o píldora para L/R/+/-)."""
    d = int(d)
    f = fuente_px(d * 0.62, True)
    t = f.render(letra, True, fondo)
    if len(letra) > 1 or letra in ("L", "R"):
        w = int(max(d, t.get_width() + d * 0.5))
        fondo_b = marco(w, d, d // 2, 1, color, relleno=True)
    else:
        w = d
        fondo_b = disco(d, color)
    sup.blit(fondo_b, (int(cx - w / 2), int(cy - d / 2)))
    sup.blit(t, (int(cx - t.get_width() / 2), int(cy - t.get_height() / 2)))
    return int(w)
