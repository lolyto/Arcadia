"""Consolas soportadas, rutas y núcleos de RetroArch."""
import os

HOME = os.path.expanduser("~")
ROMS = os.path.join(HOME, "roms")
BIOS = os.path.join(HOME, "bios")
DATOS = os.path.join(HOME, ".local", "share", "arcadia")
CACHE = os.path.join(HOME, ".cache", "arcadia")
RA_DIR = os.path.join(HOME, ".config", "retroarch")
NUCLEOS_DIRS = [
    os.path.join(RA_DIR, "cores"),
    "/usr/lib/x86_64-linux-gnu/libretro",
    "/usr/lib/libretro",
]
RA_CFG_EXTRA = "/opt/arcadia/data/retroarch-arcadia.cfg"
PUERTO_WEB = 8080

IMAGENES = (".png", ".jpg", ".jpeg", ".webp")


class Sistema:
    def __init__(self, id, nombre, fabricante, anio, color, nucleo, exts, bios=(), experimental=False,
                 programa=None):
        self.experimental = experimental  # puede ir muy lento en equipos modestos
        self.programa = programa          # emulador aparte de RetroArch (p. ej. "ryujinx")
        self.id = id
        self.nombre = nombre
        self.fabricante = fabricante
        self.anio = anio
        self.color = color
        self.nucleo = nucleo
        self.exts = tuple("." + e for e in exts)
        self.bios = bios  # (archivo, descripción, obligatoria)

    @property
    def carpeta(self):
        return os.path.join(ROMS, self.id)

    @property
    def carpeta_media(self):
        return os.path.join(self.carpeta, "media")

    def ruta_nucleo(self):
        if self.programa:
            ryu = os.path.join(DATOS, "ryubing", "app", "Ryujinx")  # actualizado desde Ajustes → Ryubing
            p = {"ryujinx": ryu if os.path.isfile(ryu) else "/opt/ryujinx/Ryujinx",
                 "fritchii": os.path.join(DATOS, "fritchii", "app", "usr", "bin", "lichii"),
                 "rpcs3": os.path.join(DATOS, "rpcs3", "app", "AppRun")}.get(self.programa)
            return p if p and os.path.isfile(p) else None
        nombre = self.nucleo + "_libretro.so"
        for d in NUCLEOS_DIRS:
            p = os.path.join(d, nombre)
            if os.path.isfile(p):
                return p
        return None


SISTEMAS = [
    Sistema("nes", "NES / Famicom", "Nintendo", 1983, (192, 57, 43), "nestopia",
            ["nes", "fds", "unf", "unif", "zip", "7z"],
            [("disksys.rom", "Famicom Disk System (solo para .fds)", False)]),
    Sistema("snes", "Super Nintendo", "Nintendo", 1990, (125, 60, 152), "snes9x",
            ["sfc", "smc", "swc", "fig", "bs", "zip", "7z"]),
    Sistema("n64", "Nintendo 64", "Nintendo", 1996, (39, 174, 96), "mupen64plus_next",
            ["n64", "v64", "z64", "zip", "7z"]),
    Sistema("gb", "Game Boy", "Nintendo", 1989, (128, 140, 58), "gambatte",
            ["gb", "zip", "7z"]),
    Sistema("gbc", "Game Boy Color", "Nintendo", 1998, (22, 160, 133), "gambatte",
            ["gbc", "zip", "7z"]),
    Sistema("gba", "Game Boy Advance", "Nintendo", 2001, (57, 73, 171), "mgba",
            ["gba", "zip", "7z"],
            [("gba_bios.bin", "BIOS de GBA (opcional)", False)]),
    Sistema("nds", "Nintendo DS", "Nintendo", 2004, (96, 125, 139), "melonds",
            ["nds", "zip"],
            [("bios7.bin", "BIOS ARM7 (opcional)", False),
             ("bios9.bin", "BIOS ARM9 (opcional)", False),
             ("firmware.bin", "Firmware (opcional)", False)]),
    Sistema("3ds", "Nintendo 3DS", "Nintendo", 2011, (200, 30, 50), "citra",
            ["3ds", "cci", "cxi", "cia", "3dsx", "app", "elf"],
            experimental=True),
    Sistema("switch", "Nintendo Switch", "Nintendo", 2017, (230, 0, 18), "ryujinx",
            ["nsp", "xci", "nro", "nso", "nca"],
            [("switch/prod.keys", "Claves de tu propia Switch (obligatorias)", True),
             ("switch/title.keys", "Claves de títulos (opcional)", False),
             ("switch/firmware.zip", "Firmware de tu Switch, en .zip con cualquier nombre "
                                     "(opcional; se instala solo al subirlo)", False)],
            experimental=True, programa="ryujinx"),
    # Fritchii: se instala y actualiza desde Ajustes; usa las mismas claves que Switch
    Sistema("switch2", "Nintendo Switch 2", "Nintendo", 2025, (60, 64, 72), "fritchii",
            ["nsp", "xci", "nup", "nro", "nso", "nca"],
            [("switch/prod.keys", "Claves de tu propia consola (las mismas que en Switch)", True)],
            experimental=True, programa="fritchii"),
    Sistema("mastersystem", "Master System", "Sega", 1986, (41, 128, 185), "genesis_plus_gx",
            ["sms", "zip", "7z"]),
    Sistema("megadrive", "Mega Drive / Genesis", "Sega", 1988, (44, 62, 80), "genesis_plus_gx",
            ["md", "gen", "smd", "bin", "zip", "7z"]),
    Sistema("gamegear", "Game Gear", "Sega", 1990, (52, 73, 94), "genesis_plus_gx",
            ["gg", "zip", "7z"]),
    Sistema("segacd", "Mega-CD / Sega CD", "Sega", 1991, (90, 90, 110), "genesis_plus_gx",
            ["cue", "chd", "iso", "m3u"],
            [("bios_CD_U.bin", "BIOS Sega CD (América)", True),
             ("bios_CD_E.bin", "BIOS Mega-CD (Europa)", True),
             ("bios_CD_J.bin", "BIOS Mega-CD (Japón)", True)]),
    Sistema("sega32x", "Sega 32X", "Sega", 1994, (170, 60, 60), "picodrive",
            ["32x", "zip", "7z"]),
    Sistema("dreamcast", "Dreamcast", "Sega", 1998, (230, 126, 34), "flycast",
            ["cdi", "gdi", "chd", "m3u"],
            [("dc/dc_boot.bin", "BIOS Dreamcast", True),
             ("dc/dc_flash.bin", "Flash Dreamcast", True)]),
    Sistema("psx", "PlayStation", "Sony", 1994, (120, 120, 130), "pcsx_rearmed",
            ["cue", "chd", "pbp", "m3u"],
            [("scph5501.bin", "BIOS PS1 América (opcional, mejora compatibilidad)", False),
             ("scph5502.bin", "BIOS PS1 Europa (opcional)", False),
             ("scph5500.bin", "BIOS PS1 Japón (opcional)", False)]),
    Sistema("ps2", "PlayStation 2", "Sony", 2000, (35, 45, 110), "pcsx2",
            ["iso", "chd", "cso", "cue", "gz", "m3u"],
            # «pcsx2/bios/» = cualquier BIOS de PS2 dentro de esa carpeta
            [("pcsx2/bios/", "BIOS de PS2 (cualquier región, p. ej. scph39001.bin)", True)],
            experimental=True),
    # RPCS3: se instala y actualiza desde Ajustes → RPCS3. Juegos en .iso o en carpeta
    # (<juego>/PS3_GAME/USRDIR/EBOOT.BIN); el firmware se instala solo al subirlo o al abrir un juego
    Sistema("ps3", "PlayStation 3", "Sony", 2006, (25, 25, 35), "rpcs3", ["iso"],
            [("ps3/PS3UPDAT.PUP", "Firmware de PS3 (PS3UPDAT.PUP de la web de PlayStation; se instala solo)",
              True)],
            experimental=True, programa="rpcs3"),
    Sistema("psp", "PSP", "Sony", 2004, (30, 30, 30), "ppsspp",
            ["iso", "cso", "pbp", "chd"]),
    Sistema("pcengine", "PC Engine / TurboGrafx-16", "NEC", 1987, (211, 84, 0), "mednafen_pce_fast",
            ["pce", "cue", "chd", "zip"],
            [("syscard3.pce", "System Card 3 (solo para juegos en CD)", False)]),
    Sistema("atari2600", "Atari 2600", "Atari", 1977, (160, 82, 45), "stella",
            ["a26", "bin", "zip"]),
    Sistema("atari7800", "Atari 7800", "Atari", 1986, (139, 69, 19), "prosystem",
            ["a78", "zip"],
            [("7800 BIOS (U).rom", "BIOS 7800 (opcional)", False)]),
    Sistema("lynx", "Atari Lynx", "Atari", 1989, (200, 150, 30), "handy",
            ["lnx", "zip"],
            [("lynxboot.img", "BIOS Lynx", True)]),
    Sistema("ngp", "Neo Geo Pocket", "SNK", 1998, (0, 110, 160), "mednafen_ngp",
            ["ngp", "ngc", "zip"]),
    Sistema("wonderswan", "WonderSwan", "Bandai", 1999, (100, 100, 160), "mednafen_wswan",
            ["ws", "wsc", "zip"]),
    # blueMSX necesita en ~/bios las carpetas «Machines» y «Databases» de blueMSX
    Sistema("msx", "MSX", "Microsoft / ASCII", 1983, (70, 70, 80), "bluemsx",
            ["rom", "mx1", "dsk", "cas", "m3u", "zip"],
            [("Machines/", "Carpeta Machines de blueMSX", True),
             ("Databases/", "Carpeta Databases de blueMSX", True)]),
    Sistema("msx2", "MSX2", "Microsoft / ASCII", 1985, (110, 60, 140), "bluemsx",
            ["rom", "mx2", "dsk", "cas", "m3u", "zip"],
            [("Machines/", "Carpeta Machines de blueMSX", True),
             ("Databases/", "Carpeta Databases de blueMSX", True)]),
    Sistema("arcade", "Arcade (FinalBurn Neo)", "Varios", 1980, (200, 40, 90), "fbneo",
            ["zip", "7z"],
            [("neogeo.zip", "BIOS Neo Geo (va en roms/arcade o en bios)", False)]),
    # MAME actual (romset de MAME de la misma versión que el núcleo); las BIOS van como .zip en la carpeta
    Sistema("mame", "Arcade (MAME)", "Varios", 1980, (60, 40, 110), "mame",
            ["zip", "7z"]),
]

# .zip de BIOS / placas de arcade que van junto a las ROMs pero no son juegos
BIOS_ARCADE = {
    "neogeo", "qsound", "qsound_hle", "pgm", "cpzn1", "cpzn2", "taitofx1", "tps", "coh1000a", "coh1000c",
    "coh1000t", "coh1001l", "coh1002e", "coh1002m", "coh3002c", "decocass", "skns", "stvbios", "naomi",
    "naomi2", "awbios", "hod2bios", "f355bios", "f355dlx", "airlbios", "isgsm", "megaplay", "megatech",
    "nss", "playch10", "konamigx", "konamigv", "sys246", "sys256", "sys573", "ar_bios", "cvs", "bubsys",
    "midssio", "nmk004", "ym2608", "ym2413", "segasp", "galgbios", "hng64", "chihiro", "triforce",
    "aleck64", "acpsx", "atarisy1", "crysbios", "sfcbox", "shtzone", "konamigq", "macsbios", "pcfboard",
    "seattle", "skimaxx", "vmax3", "kof2000n", "iq_132", "fdc37c93x", "pci_ide", "ati_vga", "s3_virge",
}

class _SistemaSteam(Sistema):
    """Juegos instalados en Steam. No tiene carpeta de ROMs: los juegos se leen de las bibliotecas
    de Steam y sus carátulas descargadas se guardan en ~/.local/share/arcadia/steam."""

    @property
    def carpeta(self):
        return os.path.join(DATOS, "steam")

    @property
    def carpeta_media(self):
        return self.carpeta

    def ruta_nucleo(self):
        return None


STEAM = _SistemaSteam("steam", "Steam", "Valve", 2003, (42, 92, 160), None, [], programa="steam")

# SISTEMAS = consolas con ROMs (panel web, núcleos, BIOS); TODOS = lo que muestra la interfaz
TODOS = SISTEMAS + [STEAM]
POR_ID = {s.id: s for s in TODOS}
NUCLEOS = sorted({s.nucleo for s in SISTEMAS if not s.programa})  # núcleos libretro a descargar
