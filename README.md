# Arcadia

Convierte un PC (un Intel NUC, una consola portátil como la Lenovo Legion Go S…) con **Debian 13
mínimo** en una consola de juegos: enciende y entra directo en una interfaz de estilo consola
moderna, manejable con mando, teclado o pantalla táctil.

- Interfaz propia (Python + pygame) con juegos recientes, biblioteca por consola, favoritos,
  carátulas, perfiles, tema oscuro/claro y sonidos.
- Emulación con **RetroArch** y núcleos libretro (también **MAME**), más **Ryubing** (Switch),
  **Fritchii** (Switch 2), **RPCS3** (PS3) y **Steam**.
- **Se actualiza sola desde GitHub** ([lolyto/Arcadia](https://github.com/lolyto/Arcadia)) desde
  Ajustes → Actualizar Arcadia.
- **Panel web** protegido con PIN para subir juegos, BIOS y carátulas desde el PC o el celular.

Solo usa copias de juegos, BIOS y claves que tengas legalmente.

## Capturas
| | |
|---|---|
| ![Inicio](docs/capturas/inicio.jpg) | ![Biblioteca](docs/capturas/biblioteca.jpg) |
| Inicio: juegos recientes y accesos | Biblioteca: todos los juegos, con carátulas |
| ![Biblioteca de Dreamcast](docs/capturas/biblioteca-dreamcast.jpg) | ![Ajustes](docs/capturas/ajustes.jpg) |
| Biblioteca por consola (L / R) | Ajustes |

---

## 1. Instalar Debian
1. Instala Debian 13 con el instalador *netinst*.
2. En «Selección de programas» deja marcados **solo** «servidor SSH» y «utilidades estándar del sistema»
   (sin entorno de escritorio).
3. Conecta el equipo por cable de red (o configura el Wi-Fi durante la instalación).

## 2. Instalar Arcadia
En el equipo, como root (`su -`), con internet:
```bash
wget -qO- https://raw.githubusercontent.com/lolyto/Arcadia/main/instalar.sh | bash
reboot
```
Descarga la última versión publicada en
[Releases](https://github.com/lolyto/Arcadia/releases/latest) y la instala.

Otras formas:
- **Desde el PC con el código** (versión en desarrollo, sin publicar): en Windows, desde esta carpeta,
  `powershell -ExecutionPolicy Bypass -File .\servir.ps1`; en el equipo, como root,
  `wget -qO- http://IP-DEL-PC:8010/instalar.sh | bash` y `reboot`.
- **Sin red:** descarga `arcadia.tar.gz` de Releases, cópialo con un USB, descomprímelo
  (`tar xzf arcadia.tar.gz`) y ejecuta `bash arcadia/install.sh` como root.
El usuario de la consola es `player1` (inicia sesión solo en la pantalla).

## 3. Agregar juegos
- Abre `http://IP-DEL-EQUIPO:8080` (o `http://NOMBRE.local:8080`) y escribe el **PIN** que aparece en
  la pantalla de la consola. Elige la consola y arrastra los archivos.
- O cópialos por SSH/WinSCP a `/home/player1/roms/<consola>/`.
- Carátulas: se buscan solas en internet; también puedes subir una imagen `.png`/`.jpg` con el mismo
  nombre que el juego (botón «Carátula» del panel o `roms/<consola>/media/`). En Arcade y MAME se
  buscan por el nombre completo del juego (listas de libretro-database), y la biblioteca lo muestra.
- BIOS en `/home/player1/bios/` (el panel indica cuáles faltan).

---

## Funciones

### Interfaz
- **Inicio**: fila de juegos jugados recientemente (y los recién agregados), perfiles arriba e iconos
  abajo: Biblioteca, Favoritos, Steam, Navegador, Capturas, Panel web, Ajustes y Apagar.
  Orden de la fila: el último jugado va primero; los juegos que se agregan entran en el 2.º lugar en
  el orden en que llegan (el último agregado queda 2.º y los demás se corren); al jugar uno, pasa al
  primer lugar y el resto se corre un lugar sin cambiar su orden. Cada perfil tiene su propia fila.
- **Barra superior**: hora (24 h o 12 h), Wi-Fi, Bluetooth y batería (en equipos que la tienen).
- **Biblioteca** con pestañas por consola (L / R), orden por nombre o por jugados recientemente (Y),
  **búsqueda** (− / Select, con el teclado en pantalla; sin importar mayúsculas ni tildes) y **salto por
  letra** con los gatillos ZL / ZR.
- **Favoritos** (X) y **opciones de cada juego** (+): iniciar, continuar partida guardada, favorito,
  formato de pantalla, pantallas de 3DS, trucos, modo de energía y **Borrar juego** (borra la ROM con
  sus pistas y su carátula, previa confirmación; las partidas guardadas se conservan). Desde la
  Biblioteca también **Información** (consola, archivo, tamaño, emulador, fecha en que se agregó,
  veces jugado, tiempo total, última partida…).
- **Carátulas** cuadradas: la imagen de cada juego llena todo su recuadro.
- **Léeme** (Ajustes → Léeme): esta misma guía de funciones y controles, en la consola.
- **Perfiles de usuario** (hasta 8) con nombre, icono (muchos personajes) y color; cada perfil tiene
  sus favoritos, su historial y sus estadísticas de tiempo jugado.
- **Pantalla táctil y ratón** en toda la interfaz: tocar, mantener y deslizar.
- **Teclado en pantalla** (también funciona un teclado físico).
- **Menú rápido** manteniendo + (Start) 1,5 s, **en cualquier momento** (también encima de un juego o
  del navegador, que se pausan): volumen, brillo, modo de energía (equipos con batería), Wi-Fi,
  Bluetooth, reposo y suspender.
- **Capturas de pantalla** con Select + RB; galería en la consola (icono «Capturas») y en el panel web.
- Tema oscuro o claro, sonidos de la interfaz (se pueden apagar) y transiciones animadas.
- Ahorra CPU y batería: sin usarla, la interfaz baja de 60 a 30 y luego a 15 cuadros por segundo.

### Juegos y emuladores
- **RetroArch** con núcleos libretro descargados del buildbot oficial (`arcadia-nucleos`).
- Consolas: NES / Famicom, Super Nintendo, Nintendo 64, Game Boy, Game Boy Color, Game Boy Advance,
  Nintendo DS, Master System, Mega Drive / Genesis, Game Gear, Mega-CD, 32X, Dreamcast, PlayStation,
  PSP, PC Engine / TurboGrafx-16, Atari 2600, Atari 7800, Atari Lynx, Neo Geo Pocket, WonderSwan,
  MSX, MSX2, Arcade (FinalBurn Neo) y Arcade (MAME, núcleo MAME actual: ROMs en `roms/mame` del
  romset de MAME de la misma versión que el núcleo; las BIOS .zip van en la misma carpeta). Los discos
  **.chd** de un juego van en una carpeta con el nombre de su .zip: `roms/mame/kinst.zip` →
  `roms/mame/kinst/*.chd` (con el nombre original del .chd); desde el panel, botón «CHD» del juego.
- **Experimentales** (exigentes para equipos modestos): PlayStation 2 (PCSX2), Nintendo 3DS (Citra),
  **Nintendo Switch** (Ryubing), **Nintendo Switch 2** (Fritchii) y **PlayStation 3** (RPCS3: se
  instala desde Ajustes → RPCS3; juegos `.iso` o en carpeta en `roms/ps3`; el firmware `PS3UPDAT.PUP`
  se sube en BIOS y se instala solo).
- **Guardar partida**: mantener Select 2 s durante el juego; se conservan las 3 últimas y se continúa
  desde + → «Continuar partida guardada».
- **Trucos** (+ → Trucos) desde la base de datos de libretro.
- **Imagen**: formato Normal, Estirada (16:9) o Pantalla completa (general y por juego), filtros (Automático, Televisor CRT,
  Pantalla LCD, sin filtro) y resolución 3D (nativa, 2x, 3x) para N64, Dreamcast, PSP y PS2.
- 3DS: elegir cómo se ven las dos pantallas (general y por juego).
- Mandos: el que usaste para elegir el juego es el jugador 1 (los demás jugadores quedan libres para
  el siguiente mando que conectes); perfiles propios para DualShock 4, DualSense y el mando de la
  Legion Go S; la palanca funciona como cruceta en consolas sin palanca (cuenta desde el 30 % de su
  recorrido). Los mandos compatibles con chip Zikway (p. ej. el GameSir T4 Nova Lite) se usan siempre
  en modo Xbox, aunque arranquen como mando de Switch.
- PS3 (RPCS3): pantalla completa, mando configurado solo (salvo que lo cambies en RPCS3), firmware
  instalado sin ventanas; Select + Start vuelve a Arcadia. Por SSH: `arcadia-rpcs3` (instalar o
  actualizar) y `arcadia-rpcs3 firmware`.
- Juegos multidisco y en CD: `.cue`, `.gdi`, `.chd`, `.m3u`… (al borrar un juego se borran también sus
  pistas).
- Switch y Switch 2: claves y firmware se suben desde el panel (también un zip de claves); Ryubing y
  Fritchii se instalan y actualizan desde Ajustes (Ryubing: canal estable o canary, con vuelta a la
  versión anterior); carátulas de Switch desde un catálogo local (`arcadia-switch-caratulas`).
  Ambos arrancan con la consola en español latinoamericano, el mando ya configurado, modo portátil
  o dock según la pantalla, y al menos en Equilibrado (el modo general, o el elegido para el juego).
  Switch 2 corre a media resolución (540p en la pantalla de la consola, 720p en la tele); en
  Ocarina of Time y Mario Kart World, a 60 fps si el juego se abre en Máximo rendimiento y a 30 fps
  en los demás modos.
- **Ocarina of Time de Switch 2 nativo con Hookshot** (port por recompilación, sin emulador): si el
  juego está armado en `~/.local/share/arcadia/hookshot/juego`, Arcadia lo abre con Hookshot en
  pantalla completa (Select + Start vuelve a Arcadia; su menú propio tiene calidad, fps e idioma).
  En + → «Resolución» se elige 720p, 900p, 1080p u Original (menos resolución, más fluidez) y en
  + → «Abrir con» se puede volver a Fritchii. Necesita el `.nup` exacto (actualización v131072).
  Ajustes → Hookshot busca la última versión **estable** (las «rc» no), la instala y vuelve a armar el
  juego en segundo plano (varias horas; conserva partidas, opciones e idioma; mientras dura no se
  suspende sola). Por SSH: `arcadia-hookshot` (`estado`, `armar`).

### Steam
- Icono «Steam»: **Steam en modo juego**, como en SteamOS (Steam dentro de gamescope, a pantalla
  completa): menú rápido de Steam con límite de fps y escalado FSR. Para volver a Arcadia: Apagar →
  «Cambiar a escritorio», o Select + Start 2 s. Sin gamescope instalado, se abre la interfaz de Steam
  para mando (`steam -gamepadui`) dentro de Arcadia.
- Los **juegos instalados en Steam aparecen en la biblioteca de Arcadia** con su carátula; se abren
  **directo**, sin pasar por la interfaz de Steam (Steam corre oculto en segundo plano), y al
  cerrarlos se vuelve a Arcadia. Arcadia activa Steam Input para mandos Xbox y genéricos (como en el
  modo juego) para que el mando le llegue a juegos que solo leen XInput (Skyrim). Si en algún juego el mando no responde así (p. ej. Skyrim, que
  necesita Steam Input), en sus opciones (+) elige «Abrir con: Interfaz de Steam»: se abre en el modo
  juego de Steam (más lento; su interfaz se ve unos segundos mientras arranca).- Legion Go S: los **botones Legion** funcionan en Steam (izquierdo = botón Steam, derecho = menú de
  acceso rápido «…»).
- Instalar Steam: `sudo arcadia-steam-instalar` (por SSH). Superposición de rendimiento del menú
  rápido de Steam (fps, CPU, GPU): `sudo arcadia-mangoapp-instalar`.

### Arcadia Navegador
- Navegador propio (WebKit) con interfaz grande para el mando: pestañas, favoritos, página de inicio
  y buscar o escribir una dirección desde Arcadia.
- **Bloqueador de anuncios** integrado (EasyList, EasyPrivacy, EasyList Spanish).
- Videos (YouTube y otros), puntero con la palanca izquierda, teclado en pantalla.
- **Descargas** con progreso; desde Arcadia → Navegador → Descargas se mueven a la carpeta de una
  consola (con búsqueda de carátula) o a BIOS.

### Sistema
- **Wi-Fi y Bluetooth** desde Ajustes (buscar, conectar, emparejar mandos, olvidar).
- **Reposo** (desde el menú rápido: pausa el juego y apaga la pantalla; cualquier botón despierta) y
  **suspender**; reposo o suspensión automáticos tras un tiempo sin uso. El tiempo en reposo no cuenta
  como jugado.
- Equipos con batería (Legion Go S): **modo de energía** (Ahorro, Equilibrado, Máximo; general o por
  juego), **luces RGB de las palancas**, brillo y teclas de volumen. En la Legion Go S el modo fija
  también los vatios del procesador (8 / 15 / 25 W) con el perfil de Lenovo (kernel de backports) y
  ryzenadj.
- **Modo televisión** (equipos con pantalla propia): al conectar una tele por HDMI la imagen y el
  sonido pasan a ella en 1080p o 720p; Switch y Switch 2 pasan a modo dock.
- Volumen, brillo, Wi-Fi y Bluetooth se recuerdan al reiniciar.
- **Actualizar Arcadia** desde Ajustes → Actualizar Arcadia → «Buscar actualización en GitHub»
  ([lolyto/Arcadia](https://github.com/lolyto/Arcadia): la última versión publicada en Releases con
  `arcadia.tar.gz`, o si no hay, el código de la rama principal), o subiendo `arcadia.tar.gz` al panel
  web: la consola pide confirmación, se instala y se reinicia. Funciona aunque se agote el límite de
  consultas de GitHub (60 por hora sin cuenta). Si la versión nueva no logra arrancar (la interfaz se
  cierra 3 veces seguidas), **vuelve sola a la versión anterior** y lo avisa.
  - Publicar una versión: en GitHub → Releases → «Draft a new release», etiqueta `v<versión>`
    (la de `arcadia/version.py`) y adjuntar `dist/arcadia.tar.gz` (lo crea `build.ps1`).
- **Actualizaciones de Debian** desde Ajustes.
- Las ROMs pueden estar en un disco aparte montado en `~/roms`.

### Panel web (`http://IP-DEL-EQUIPO:8080`)
- Protegido con **PIN de 6 cifras**: aparece en la pantalla de la consola cuando alguien abre el
  panel, y siempre en el icono «Panel web» y en Ajustes → Panel web y PIN (donde también se cambia;
  cambiarlo cierra la sesión de todos los navegadores). Cada navegador queda recordado tras escribirlo.
  Tras 5 intentos fallidos hay que esperar 1 minuto.
- Subir juegos (con barra de progreso), carátulas y BIOS (el firmware de Switch y el de PS3 se
  instalan solos al subirlos); ver, seleccionar y borrar juegos (también los de PS3 en carpeta).
- MAME: botón **«CHD»** en cada juego para subir sus discos .chd a su carpeta (`roms/mame/<juego>/`);
  la lista muestra cuántos tiene. Un .chd con el mismo nombre que el .zip también se puede soltar en
  la zona de subida. Al borrar el juego se borran también sus .chd.
- Buscar carátulas en internet.
- **Gestor de archivos** de la carpeta personal: subir, descargar, renombrar, mover, crear carpetas y
  borrar.
- **Capturas de pantalla**: verlas, descargarlas y borrarlas.
- **Respaldo de partidas**: descargar un zip con todas las partidas (RetroArch, Switch, Switch 2) y los
  datos de Arcadia; restaurarlo aquí o en otra consola (antes se guarda una copia automática). La
  interfaz recoge al momento los favoritos e historial restaurados.
- **Actualizar Arcadia** y **descargar los registros** (zip para diagnosticar problemas).

---

## Controles
| Acción | Mando | Teclado |
|---|---|---|
| Mover | Cruceta / palanca | Flechas |
| Aceptar / Iniciar | A | Enter |
| Volver | B | Esc |
| Favorito | X | F |
| Ordenar (biblioteca) | Y | S |
| Buscar (biblioteca) | − (Select) | / o − |
| Letra anterior / siguiente (biblioteca) | ZL / ZR | , / . |
| Cambiar consola (biblioteca) | L / R | Q / E, RePág / AvPág |
| Opciones del juego | + (Start) | Tab |
| Menú rápido | Mantener + 1,5 s | — |
| Ir al inicio | Home | H |
| Reposo | Menú rápido → Reposo | — |
| Captura de pantalla | Select + RB | — |
| **Dentro del juego: volver a Arcadia** | **Select + Start** | Esc |
| Dentro del juego: guardar partida | Mantener Select 2 s | — |
| Dentro del juego: menú de RetroArch | Home | F1 |
| Cerrar Steam | Mantener Select + Start 2 s | — |

## Mantenimiento (por SSH)
- Actualizar emuladores: `sudo -u player1 arcadia-nucleos`
- Registros: `~player1/.cache/arcadia/` (`arcadia.log`, `retroarch.log`, `xorg.log`…) y
  `/var/log/arcadia-*.log`; o «Descargar registros» en el panel web.
- PIN del panel: `cat ~player1/.local/share/arcadia/panel.json`. Los programas pueden usar el panel
  enviando la cabecera `X-Arcadia-PIN`.
- Mandos Bluetooth también con `bluetoothctl` → `scan on`, `pair XX:..`, `trust XX:..`, `connect XX:..`
- Desinstalar: `cp /opt/arcadia/uninstall.sh /tmp/ && bash /tmp/uninstall.sh` (conserva juegos y partidas)
