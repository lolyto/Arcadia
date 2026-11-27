"""Ilustraciones propias (genéricas, sin logos) de cada consola para los mosaicos de «Consolas».

Estilo: cuerpo claro con caras superiores en un tono más suave (sensación de volumen), pantallas
oscuras con brillo, ranuras y puertos en relieve oscuro y pequeños acentos de color (LEDs,
botones). Se dibujan a 4x y se reducen con suavizado; resultado y sombra quedan en caché.
"""
import pygame

SUPER = 4
_cache = {}

# paleta
B = (248, 248, 250)      # cuerpo
T = (222, 226, 234)      # caras superiores
M = (176, 182, 196)      # gris medio (botones, bordes)
K = (32, 34, 42)         # oscuro (ranuras, puertos)
K2 = (60, 64, 78)        # oscuro suave (marcos)
SC = (44, 70, 106)       # pantalla
ROJO = (238, 66, 58)
VERDE = (80, 214, 118)
AZUL = (64, 156, 255)
NARANJA = (255, 150, 40)
AMARILLO = (255, 198, 58)
MORADO = (128, 100, 196)
MAGENTA = (168, 42, 98)
JC_AZUL = (0, 174, 228)
JC_ROJO = (255, 86, 78)
MADERA = (156, 98, 54)
MADERA2 = (126, 76, 38)


class _Lienzo:
    def __init__(self, b, cx, cy, u):
        self.b, self.cx, self.cy, self.u = b, cx, cy, u

    def P(self, x, y):
        return (self.cx + x * self.u, self.cy + y * self.u)

    def rect(self, x, y, w, h):
        return pygame.Rect(round(self.cx + x * self.u), round(self.cy + y * self.u),
                           max(1, round(w * self.u)), max(1, round(h * self.u)))

    def R(self, x, y, w, h, c, rad=0.0):
        pygame.draw.rect(self.b, c, self.rect(x, y, w, h), border_radius=round(rad * self.u))

    def C(self, x, y, r, c):
        pygame.draw.circle(self.b, c, self.P(x, y), max(1, round(r * self.u)))

    def E(self, x, y, w, h, c):
        pygame.draw.ellipse(self.b, c, self.rect(x, y, w, h))

    def poly(self, pts, c):
        pygame.draw.polygon(self.b, c, [self.P(x, y) for x, y in pts])

    def linea(self, x0, y0, x1, y1, g, c):
        pygame.draw.line(self.b, c, self.P(x0, y0), self.P(x1, y1), max(1, round(g * self.u)))

    def cruz(self, x, y, t, g, c):
        self.R(x - t / 2, y - g / 2, t, g, c, g * 0.3)
        self.R(x - g / 2, y - t / 2, g, t, c, g * 0.3)

    def pantalla(self, x, y, w, h, margen=0.03, marco=K2, rad=0.03, color=SC):
        """Marco oscuro, pantalla y un brillo diagonal translúcido."""
        self.R(x, y, w, h, marco, rad)
        r = self.rect(x + margen, y + margen, w - 2 * margen, h - 2 * margen)
        pygame.draw.rect(self.b, color, r, border_radius=max(1, round(rad * 0.5 * self.u)))
        brillo = pygame.Surface(r.size, pygame.SRCALPHA)
        pygame.draw.polygon(brillo, (255, 255, 255, 46),
                            [(r.w * 0.45, 0), (r.w * 0.78, 0), (r.w * 0.38, r.h), (r.w * 0.05, r.h)])
        self.b.blit(brillo, r.topleft)

    def botones4(self, x, y, d, r, c):
        for dx, dy in ((0, -d), (d, 0), (0, d), (-d, 0)):
            self.C(x + dx, y + dy, r, c)

    def stick(self, x, y, r):
        self.C(x, y, r, M)
        self.C(x, y, r * 0.68, K2)

    def rejilla(self, x0, y0, n, paso, largo, c, g=0.016):
        for i in range(n):
            self.linea(x0 + i * paso, y0, x0 + i * paso + largo * 0.5, y0 - largo, g, c)


def _dibujar(L, sid):
    if sid == "nes":
        L.poly([(-0.46, -0.21), (0.46, -0.21), (0.5, -0.12), (-0.5, -0.12)], T)
        L.R(-0.5, -0.12, 1.0, 0.36, B, 0.02)
        L.R(-0.5, 0.07, 1.0, 0.17, K2, 0.02)
        L.R(-0.5, 0.07, 1.0, 0.03, K2)
        L.R(-0.38, -0.1, 0.66, 0.14, T, 0.012)
        for y in (-0.07, -0.035):
            L.R(-0.34, y, 0.58, 0.012, M)
        L.R(-0.44, 0.115, 0.1, 0.08, K, 0.015)
        L.R(-0.3, 0.115, 0.1, 0.08, K, 0.015)
        L.R(0.02, 0.13, 0.1, 0.05, M, 0.01)
        L.R(0.16, 0.13, 0.1, 0.05, M, 0.01)
        L.C(0.38, 0.155, 0.022, ROJO)
    elif sid == "snes":
        L.E(-0.48, -0.19, 0.96, 0.24, T)
        L.R(-0.5, -0.08, 1.0, 0.32, B, 0.13)
        L.R(-0.25, -0.31, 0.5, 0.19, M, 0.05)
        L.R(-0.22, -0.29, 0.44, 0.15, T, 0.04)
        L.R(-0.17, -0.26, 0.34, 0.045, K, 0.02)
        L.R(-0.43, -0.15, 0.12, 0.05, MORADO, 0.025)
        L.R(-0.43, -0.07, 0.12, 0.05, MORADO, 0.025)
        L.C(0.36, -0.11, 0.055, MORADO)
        L.R(-0.3, 0.07, 0.12, 0.09, K, 0.035)
        L.R(-0.13, 0.07, 0.12, 0.09, K, 0.035)
        L.C(0.3, 0.11, 0.02, ROJO)
    elif sid == "n64":
        L.poly([(-0.44, -0.05), (0.44, -0.05), (0.36, -0.15), (-0.36, -0.15)], T)
        L.poly([(-0.5, 0.22), (0.5, 0.22), (0.44, -0.05), (-0.44, -0.05)], B)
        L.R(-0.21, -0.31, 0.42, 0.2, M, 0.05)
        L.R(-0.18, -0.29, 0.36, 0.16, T, 0.04)
        L.R(-0.13, -0.26, 0.26, 0.045, K, 0.02)
        for i in range(4):
            L.R(-0.38 + i * 0.2, 0.06, 0.14, 0.1, K, 0.025)
        L.C(-0.3, -0.1, 0.018, ROJO)
        L.R(0.24, -0.11, 0.1, 0.035, M, 0.015)
    elif sid == "gb":
        L.R(-0.3, -0.48, 0.6, 0.96, (230, 230, 222), 0.05)
        L.C(0.19, 0.37, 0.11, (230, 230, 222))
        L.R(-0.24, -0.42, 0.48, 0.38, (96, 98, 116), 0.03)
        L.R(-0.24, -0.42, 0.48, 0.38, (96, 98, 116), 0.03)
        L.R(-0.155, -0.37, 0.31, 0.28, (150, 176, 82), 0.012)
        L.C(-0.205, -0.3, 0.016, ROJO)
        L.cruz(-0.14, 0.1, 0.15, 0.05, K)
        L.C(0.1, 0.14, 0.052, MAGENTA)
        L.C(0.21, 0.08, 0.052, MAGENTA)
        L.R(-0.1, 0.27, 0.075, 0.026, M, 0.013)
        L.R(0.02, 0.27, 0.075, 0.026, M, 0.013)
        for i in range(5):
            L.linea(0.1 + i * 0.04, 0.42, 0.16 + i * 0.04, 0.34, 0.016, M)
    elif sid == "gbc":
        L.R(-0.29, -0.47, 0.58, 0.94, B, 0.11)
        L.C(0.18, 0.36, 0.12, B)
        L.pantalla(-0.23, -0.4, 0.46, 0.36, margen=0.05, rad=0.05, color=(70, 132, 214))
        L.C(-0.2, -0.33, 0.014, ROJO)
        L.cruz(-0.14, 0.1, 0.14, 0.048, K)
        L.C(0.1, 0.13, 0.048, K2)
        L.C(0.2, 0.07, 0.048, K2)
        L.R(-0.1, 0.27, 0.075, 0.026, M, 0.013)
        L.R(0.02, 0.27, 0.075, 0.026, M, 0.013)
        for x, y in ((0.12, 0.38), (0.16, 0.34), (0.2, 0.38), (0.16, 0.42)):
            L.C(x, y, 0.014, M)
    elif sid == "gba":
        L.R(-0.47, -0.28, 0.27, 0.12, T, 0.06)
        L.R(0.2, -0.28, 0.27, 0.12, T, 0.06)
        L.R(-0.5, -0.24, 1.0, 0.48, B, 0.22)
        L.pantalla(-0.27, -0.19, 0.54, 0.36, margen=0.05, rad=0.04)
        L.cruz(-0.38, -0.02, 0.14, 0.046, K)
        L.C(0.33, 0.04, 0.046, K2)
        L.C(0.42, -0.05, 0.046, K2)
        L.R(-0.43, 0.12, 0.06, 0.022, M, 0.011)
        L.R(-0.34, 0.12, 0.06, 0.022, M, 0.011)
        L.C(0.3, 0.16, 0.012, VERDE)
    elif sid in ("nds", "3ds"):
        ancho = 0.4 if sid == "3ds" else 0.36
        L.R(-ancho, -0.48, 2 * ancho, 0.44, B, 0.06)
        if sid == "3ds":
            L.pantalla(-0.31, -0.43, 0.62, 0.34, margen=0.025)
        else:
            L.pantalla(-0.23, -0.43, 0.46, 0.34, margen=0.025)
        L.R(-ancho, -0.05, 2 * ancho, 0.07, M, 0.03)
        L.R(-0.36, 0.0, 0.72, 0.47, B, 0.06)
        L.pantalla(-0.19, 0.05, 0.38, 0.29, margen=0.025)
        if sid == "3ds":
            L.stick(-0.27, 0.12, 0.05)
            L.cruz(-0.27, 0.3, 0.09, 0.03, K)
        else:
            L.cruz(-0.27, 0.17, 0.1, 0.034, K)
        L.botones4(0.27, 0.17, 0.05, 0.022, K2)
        L.C(0.27, 0.36, 0.012, AZUL)
    elif sid in ("switch", "switch2"):
        # Switch 2: mandos oscuros (los acentos de color van junto a las palancas)
        izq, der = (JC_AZUL, JC_ROJO) if sid == "switch" else ((52, 55, 62), (52, 55, 62))
        for x, col in ((-0.5, izq), (0.33, der)):
            L.R(x, -0.27, 0.17, 0.54, col, 0.085)
        L.R(-0.42, -0.27, 0.09, 0.54, izq)
        L.R(0.33, -0.27, 0.09, 0.54, der)
        if sid == "switch2":
            L.R(-0.355, -0.27, 0.012, 0.54, JC_AZUL)
            L.R(0.343, -0.27, 0.012, 0.54, JC_ROJO)
        L.R(-0.335, -0.27, 0.67, 0.54, K, 0.02)
        L.pantalla(-0.3, -0.235, 0.6, 0.47, margen=0.0, marco=K, rad=0.01, color=(40, 54, 74))
        L.stick(-0.415, -0.12, 0.048)
        L.botones4(-0.415, 0.07, 0.045, 0.02, K)
        L.stick(0.415, 0.09, 0.048)
        L.botones4(0.415, -0.11, 0.045, 0.02, K)
        L.R(-0.39, -0.22, 0.04, 0.014, K, 0.007)
        L.cruz(0.405, -0.21, 0.04, 0.014, K)
    elif sid == "mastersystem":
        L.poly([(-0.5, 0.2), (0.5, 0.2), (0.5, -0.04), (0.32, -0.2), (-0.5, -0.2)], B)
        L.poly([(-0.5, -0.2), (0.32, -0.2), (0.38, -0.15), (-0.5, -0.15)], T)
        L.R(-0.5, 0.04, 1.0, 0.16, K2)
        L.R(-0.5, 0.025, 1.0, 0.022, ROJO)
        L.R(-0.42, -0.12, 0.5, 0.05, K, 0.012)
        L.R(0.3, 0.09, 0.08, 0.06, ROJO, 0.012)
        L.R(0.17, 0.09, 0.08, 0.06, M, 0.012)
        for i in range(5):
            L.R(-0.44 + i * 0.05, 0.09, 0.025, 0.08, K, 0.01)
    elif sid in ("megadrive", "segacd"):
        y0 = 0.0 if sid == "megadrive" else 0.1
        if sid == "segacd":
            L.R(-0.47, -0.44, 0.94, 0.38, T, 0.05)
            L.R(-0.47, -0.44, 0.94, 0.06, B, 0.05)
            L.C(-0.08, -0.25, 0.15, M)
            L.C(-0.08, -0.25, 0.13, B)
            L.C(-0.08, -0.25, 0.04, M)
            L.R(0.18, -0.3, 0.2, 0.04, K, 0.015)
            L.C(0.34, -0.14, 0.025, ROJO)
            L.R(-0.5, -0.06, 1.0, 0.36, B, 0.1)
            L.R(-0.3, 0.02, 0.36, 0.05, K, 0.02)
            L.R(0.24, 0.08, 0.16, 0.04, M, 0.02)
            L.C(0.43, 0.2, 0.018, ROJO)
            L.R(-0.44, 0.17, 0.12, 0.07, K, 0.02)
            L.R(-0.28, 0.17, 0.12, 0.07, K, 0.02)
        else:
            L.R(-0.5, -0.04 + y0, 1.0, 0.28, B, 0.1)
            L.C(-0.06, -0.06, 0.28, T)
            L.C(-0.06, -0.06, 0.21, K2)
            L.C(-0.06, -0.06, 0.175, B)
            L.R(-0.2, -0.3, 0.28, 0.055, K, 0.02)
            L.R(-0.44, 0.13, 0.12, 0.07, K, 0.02)
            L.R(-0.28, 0.13, 0.12, 0.07, K, 0.02)
            L.R(0.24, 0.02, 0.07, 0.05, M, 0.012)
            L.R(0.33, 0.02, 0.07, 0.05, M, 0.012)
            L.R(0.24, 0.13, 0.16, 0.035, K2, 0.017)
            L.C(0.43, 0.16, 0.018, ROJO)
    elif sid == "gamegear":
        L.R(-0.5, -0.27, 1.0, 0.54, B, 0.24)
        L.pantalla(-0.24, -0.2, 0.48, 0.38, margen=0.055, rad=0.05)
        L.cruz(-0.36, 0.0, 0.14, 0.046, K)
        L.C(0.3, 0.06, 0.05, K2)
        L.C(0.41, -0.03, 0.05, K2)
        L.C(0.37, -0.16, 0.022, AZUL)
        for x, y in ((0.3, 0.18), (0.35, 0.18), (0.4, 0.18), (0.325, 0.22), (0.375, 0.22)):
            L.C(x, y, 0.012, M)
    elif sid == "sega32x":
        L.R(-0.5, 0.05, 1.0, 0.27, B, 0.09)
        L.R(-0.12, -0.12, 0.24, 0.22, M)
        L.E(-0.35, -0.42, 0.7, 0.36, B)
        L.E(-0.3, -0.4, 0.6, 0.2, T)
        L.R(-0.17, -0.26, 0.34, 0.045, K, 0.02)
        L.R(-0.44, 0.15, 0.12, 0.07, K, 0.02)
        L.R(-0.28, 0.15, 0.12, 0.07, K, 0.02)
        L.C(0.42, 0.18, 0.018, ROJO)
    elif sid == "dreamcast":
        L.R(-0.42, -0.36, 0.84, 0.72, B, 0.12)
        L.C(0.0, -0.06, 0.28, M)
        L.C(0.0, -0.06, 0.26, T)
        L.C(0.0, -0.06, 0.06, M)
        L.C(-0.31, -0.27, 0.035, M)
        L.C(0.31, -0.27, 0.035, M)
        L.C(0.31, -0.17, 0.016, NARANJA)
        for i in range(4):
            L.R(-0.34 + i * 0.175, 0.24, 0.13, 0.075, K2, 0.025)
    elif sid == "psx":
        L.R(-0.5, -0.3, 1.0, 0.6, (232, 232, 236), 0.06)
        L.C(0.1, -0.04, 0.24, M)
        L.C(0.1, -0.04, 0.225, T)
        L.C(0.1, -0.04, 0.045, M)
        L.C(-0.36, -0.18, 0.05, M)
        L.C(-0.36, -0.04, 0.05, M)
        L.C(-0.36, 0.1, 0.05, M)
        L.C(-0.25, -0.18, 0.016, VERDE)
        L.R(-0.42, 0.21, 0.14, 0.06, K2, 0.02)
        L.R(-0.24, 0.21, 0.14, 0.06, K2, 0.02)
    elif sid == "ps2":
        L.R(-0.51, -0.23, 1.02, 0.46, M, 0.025)
        L.R(-0.5, -0.22, 1.0, 0.44, (52, 56, 70), 0.02)
        for i in range(4):
            L.R(-0.45, -0.16 + i * 0.075, 0.58, 0.035, K, 0.015)
        L.R(0.18, -0.16, 0.28, 0.05, K, 0.015)
        L.C(0.24, 0.07, 0.03, AZUL)
        L.C(0.36, 0.07, 0.03, VERDE)
        L.R(-0.45, 0.14, 0.11, 0.05, K, 0.015)
        L.R(-0.3, 0.14, 0.11, 0.05, K, 0.015)
    elif sid == "ps3":  # PS3 «slim»: negra brillante, ranura del disco y franja plateada
        L.R(-0.51, -0.25, 1.02, 0.5, M, 0.08)
        L.R(-0.5, -0.24, 1.0, 0.48, K, 0.075)
        L.R(-0.5, -0.24, 1.0, 0.08, K2, 0.06)
        L.R(-0.4, -0.08, 0.62, 0.03, M, 0.015)
        L.R(-0.5, 0.12, 1.0, 0.025, M)
        L.C(0.36, -0.06, 0.03, VERDE)
        L.C(0.36, 0.04, 0.02, M)
    elif sid == "psp":
        L.R(-0.51, -0.21, 1.02, 0.42, M, 0.21)
        L.R(-0.5, -0.2, 1.0, 0.4, (52, 56, 70), 0.2)
        L.pantalla(-0.27, -0.155, 0.54, 0.31, margen=0.012, marco=K, rad=0.015)
        L.cruz(-0.38, -0.03, 0.12, 0.04, M)
        L.C(-0.38, 0.12, 0.03, M)
        L.botones4(0.38, -0.02, 0.05, 0.025, M)
    elif sid == "pcengine":
        L.poly([(-0.36, -0.36), (0.36, -0.36), (0.3, -0.42), (-0.3, -0.42)], T)
        L.R(-0.36, -0.36, 0.72, 0.72, B, 0.05)
        L.R(-0.27, -0.29, 0.54, 0.07, K, 0.02)
        for i in range(4):
            L.R(-0.27, -0.12 + i * 0.075, 0.54, 0.035, M, 0.017)
        L.R(-0.2, 0.25, 0.4, 0.05, K2, 0.02)
        L.C(0.27, 0.27, 0.016, ROJO)
    elif sid == "atari2600":
        L.poly([(-0.5, -0.03), (0.5, -0.03), (0.44, -0.17), (-0.44, -0.17)], K2)
        for i in range(5):
            L.linea(-0.4 + i * 0.03, -0.15, -0.42 + i * 0.03, -0.05, 0.012, K)
            L.linea(0.28 + i * 0.03, -0.15, 0.3 + i * 0.03, -0.05, 0.012, K)
        L.R(-0.16, -0.28, 0.32, 0.14, K, 0.02)
        L.R(-0.12, -0.25, 0.24, 0.035, K2, 0.012)
        L.R(-0.5, -0.03, 1.0, 0.23, MADERA, 0.02)
        for y in (0.02, 0.07, 0.12, 0.16):
            L.linea(-0.48, y, 0.48, y + 0.012, 0.01, MADERA2)
        for x in (-0.38, -0.26, 0.2, 0.32):
            L.R(x, 0.03, 0.06, 0.12, K, 0.015)
            L.R(x + 0.015, 0.06, 0.03, 0.04, M, 0.008)
    elif sid == "atari7800":
        L.poly([(-0.5, 0.2), (0.5, 0.2), (0.5, 0.0), (0.38, -0.18), (-0.38, -0.18), (-0.5, 0.0)], B)
        L.poly([(-0.38, -0.18), (0.38, -0.18), (0.44, -0.09), (-0.44, -0.09)], T)
        L.R(-0.5, 0.03, 1.0, 0.06, K2)
        L.R(-0.2, -0.155, 0.4, 0.05, K, 0.015)
        L.C(-0.3, -0.04, 0.035, M)
        L.C(0.3, -0.04, 0.035, M)
        L.C(0.42, 0.14, 0.016, ROJO)
    elif sid == "lynx":
        L.R(-0.5, -0.25, 1.0, 0.5, B, 0.12)
        L.R(-0.5, -0.25, 0.14, 0.5, T, 0.12)
        L.R(0.36, -0.25, 0.14, 0.5, T, 0.12)
        L.pantalla(-0.21, -0.19, 0.42, 0.36, margen=0.04)
        L.cruz(-0.33, 0.0, 0.13, 0.044, K)
        L.C(0.3, 0.07, 0.045, K2)
        L.C(0.4, -0.03, 0.045, K2)
    elif sid == "ngp":
        L.R(-0.5, -0.28, 1.0, 0.56, B, 0.26)
        L.pantalla(-0.17, -0.2, 0.4, 0.36, margen=0.045, rad=0.04)
        L.stick(-0.33, 0.0, 0.09)
        L.C(0.34, 0.08, 0.042, K2)
        L.C(0.43, -0.01, 0.042, K2)
        L.C(0.36, -0.17, 0.014, VERDE)
    elif sid == "wonderswan":
        L.R(-0.5, -0.24, 1.0, 0.48, B, 0.1)
        L.pantalla(-0.21, -0.18, 0.46, 0.34, margen=0.04)
        L.botones4(-0.36, -0.06, 0.05, 0.024, K2)
        L.botones4(-0.36, 0.12, 0.04, 0.018, M)
        L.C(0.34, 0.08, 0.04, K2)
        L.C(0.42, 0.0, 0.04, K2)
    elif sid in ("msx", "msx2"):  # ordenador con el teclado integrado y ranura de cartuchos
        L.poly([(-0.5, 0.24), (0.5, 0.24), (0.44, -0.16), (-0.44, -0.16)], B if sid == "msx" else T)
        L.R(-0.5, 0.2, 1.0, 0.06, K2)
        L.R(0.1, -0.21, 0.3, 0.06, K2, 0.015)
        for fila in range(3):
            for col in range(10):
                L.R(-0.385 + col * 0.077 + fila * 0.02, -0.08 + fila * 0.075, 0.062, 0.058, K, 0.012)
        L.R(-0.2, 0.15, 0.4, 0.04, K, 0.012)
    elif sid in ("arcade", "mame"):
        L.R(-0.33, -0.5, 0.66, 1.0, K2, 0.03)
        L.R(-0.29, -0.46, 0.58, 0.12, AMARILLO, 0.02)
        L.R(-0.22, -0.43, 0.44, 0.03, (255, 236, 160), 0.01)
        L.pantalla(-0.28, -0.3, 0.56, 0.38, margen=0.035, marco=K, rad=0.02)
        L.poly([(-0.33, 0.1), (0.33, 0.1), (0.38, 0.23), (-0.38, 0.23)], T)
        L.R(-0.17, 0.09, 0.02, 0.07, K)
        L.C(-0.16, 0.09, 0.04, ROJO)
        L.C(0.04, 0.16, 0.026, AZUL)
        L.C(0.13, 0.15, 0.026, VERDE)
        L.C(0.22, 0.16, 0.026, AMARILLO)
        L.R(-0.11, 0.3, 0.22, 0.15, K, 0.015)
        L.R(-0.07, 0.33, 0.035, 0.08, ROJO, 0.01)
        L.R(0.035, 0.33, 0.035, 0.08, ROJO, 0.01)
    elif sid == "steam":  # PC: monitor con un triángulo de «jugar» y un mando delante
        L.R(-0.07, 0.12, 0.14, 0.12, M)
        L.R(-0.24, 0.22, 0.48, 0.05, T, 0.02)
        L.pantalla(-0.48, -0.42, 0.96, 0.58, margen=0.04, rad=0.04)
        L.poly([(-0.08, -0.25), (-0.08, 0.0), (0.14, -0.125)], B)
        L.R(0.08, 0.14, 0.42, 0.18, B, 0.09)
        L.C(0.13, 0.27, 0.08, B)
        L.C(0.45, 0.27, 0.08, B)
        L.cruz(0.17, 0.22, 0.08, 0.028, K)
        L.C(0.38, 0.19, 0.022, AZUL)
        L.C(0.43, 0.24, 0.022, ROJO)
    else:  # mando genérico
        L.R(-0.42, -0.18, 0.84, 0.32, B, 0.16)
        L.C(-0.26, 0.12, 0.17, B)
        L.C(0.26, 0.12, 0.17, B)
        L.cruz(-0.25, -0.02, 0.15, 0.05, K)
        L.botones4(0.25, -0.02, 0.06, 0.03, K2)


def icono(sid, u):
    """(ilustración, sombra) de la consola en un cuadro de lado ≈1.15·u píxeles."""
    k = (sid, int(u))
    if k in _cache:
        return _cache[k]
    tam = max(8, int(u * 1.15))
    grande = pygame.Surface((tam * SUPER, tam * SUPER), pygame.SRCALPHA)
    _dibujar(_Lienzo(grande, tam * SUPER / 2, tam * SUPER / 2, u * SUPER), sid)
    ic = pygame.transform.smoothscale(grande, (tam, tam))
    # sombra: misma forma en negro translúcido y desenfocada (reducir y ampliar)
    sombra = ic.copy()
    sombra.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MULT)
    sombra.fill((255, 255, 255, 110), special_flags=pygame.BLEND_RGBA_MULT)
    pequeña = pygame.transform.smoothscale(sombra, (max(1, tam // 8), max(1, tam // 8)))
    sombra = pygame.transform.smoothscale(pequeña, (tam, tam))
    _cache[k] = (ic, sombra)
    return ic, sombra
