# Cambios

## 1.36.2 — 2026-12-20
- **3DS en español.** Los juegos de 3DS eligen su idioma según el de la consola, y Citra venía en inglés.
  Ahora Arcadia pone `citra_language = "Spanish"` en cada lanzamiento: los juegos que traen español
  (por ejemplo los USA «En,Fr,Es» como Majora's Mask 3D) salen en español.

## 1.36.1 — 2026-12-20
- **3DS: aviso claro para los .cia.** El núcleo de Citra no arranca paquetes de instalación (.cia) y
  fallaba con «Failed to obtain loader», así que Arcadia mostraba el aviso genérico «¿Falta la BIOS…?».
  Ahora dice que los .cia no se pueden abrir y que hay que convertirlos a .3ds/.cci descifrado.

## 1.36.0 — 2026-12-08
- **Actualizador de Hookshot** (a pedido), como los de RPCS3 y Fritchii: Ajustes → «Hookshot (Ocarina of
  Time de Switch 2)» busca la última versión **estable** en GitHub (releases/latest; las 2.3.0-rc no
  cuentan), baja el AppImage, comprueba su sha256 y lo extrae en `hookshot/versiones/<versión>` (`app` pasa a
  ser un enlace; se conserva la anterior). Luego vuelve a armar el juego en segundo plano con
  `--update`, como el botón Update de Hookshot: conserva partidas, `hookshot_options.ini`,
  `hookshot_env.txt` e idioma, y no necesita el .nup. Antes copia las partidas a
  `hookshot/partidas-respaldo`.
- Mientras se arma: Ajustes → Hookshot muestra el tiempo y el último paso del registro
  (`hookshot/armado.log`); Ocarina of Time no se abre con Hookshot (avisa; en + se puede elegir Fritchii) y
  la consola no se suspende ni entra en reposo por inactividad.
- Si el juego no está armado y está el .nup, «Armar el juego» lo arma desde cero (español latino).
- Por SSH: `arcadia-hookshot` (instalar/actualizar), `arcadia-hookshot estado`, `arcadia-hookshot armar`.

## 1.35.1 — 2026-11-29
- **Steam directo: el mando no llegaba al juego** (Skyrim). Causa: en modo escritorio Steam deja sin
  Steam Input a los mandos genéricos (el de la Legion Go S lo es) y a los Xbox, y les aplica una
  configuración vacía (`controller_base/empty.vdf`); en el modo juego venían activados (por eso ahí sí
  funcionaba). Arcadia ahora activa Steam Input para mandos Xbox y genéricos
  (`SteamController_XBoxSupport` / `SteamController_GenericGamepadSupport` en `localconfig.vdf`) antes de
  abrir Steam, con Steam cerrado. Comprobado en la Legion: con la opción de mandos genéricos, la máscara de mandos de
  Steam pasa de 1000 a 1004 (Steam Input activo para el mando integrado).
- **Steam directo: el juego quedaba sin foco.** Aunque va con `-silent`, Steam abre su ventana y el
  gestor de ventanas (matchbox) le da el foco: el juego se ve delante pero las teclas y el mando van a
  Steam, y Skyrim los ignora. Durante el primer minuto y medio de juego, si el foco lo tiene Steam (o
  nadie), Arcadia se lo pasa a la ventana del juego. Comprobado en la Legion con Skyrim: los mandos
  virtuales de Steam (28de:11ff) llegan a Proton y el foco queda en «Skyrim Special Edition».

## 1.35.0 — 2026-11-29
- **Panel web: discos .chd de MAME** (a pedido). Cada juego de MAME tiene un botón «CHD» que sube los
  .chd elegidos a la carpeta del juego (`roms/mame/<nombre del zip>/`), donde los busca MAME. La lista
  muestra cuántos discos tiene cada juego (y los suma al tamaño). Un .chd con el mismo nombre que el
  .zip (kinst.chd → kinst.zip) también se puede soltar en la zona de subida; si no corresponde a
  ningún juego, el panel explica dónde va. Borrar el juego borra también sus .chd.

## 1.34.1 — 2026-11-29
- Steam: **Skyrim también se abre directo** por defecto (en 1.34.0 venía con «Interfaz de Steam» y por
  eso seguía abriéndose como antes). Todos los juegos de Steam abren directo; si el mando no responde
  en alguno, se cambia en sus opciones (+ → «Abrir con: Interfaz de Steam»).

## 1.34.0 — 2026-11-29
- **Juegos de Steam: vuelven a abrirse directo** (a pedido), como antes de 1.30.1: Steam oculto
  (`-silent`) dentro de la sesión de Arcadia, sin cerrar la interfaz ni pasar por gamescope ni por la
  interfaz de Steam; bastante más rápido.
- Nueva opción por juego (+ → «Abrir con»): **Directo (rápido)** o **Interfaz de Steam** (el modo
  juego de 1.30.7), para juegos en los que el mando no responde en modo directo porque necesitan
  Steam Input. Skyrim (LE y Special Edition) viene con «Interfaz de Steam» por defecto; el resto, directo.
- Modo directo: un paso de Steam de menos de 20 s ya no se toma como el juego (antes cerraba Steam y
  el juego no llegaba a abrirse); mismo arreglo que tenía el modo juego desde 1.30.3.

## 1.33.8 — 2026-11-28
- **Fila de Inicio con orden fijo** (a pedido): el último jugado va primero; los juegos agregados
  entran en el 2.º lugar en orden de llegada (el último agregado queda 2.º); al jugar uno pasa al
  primer lugar y los demás se corren un lugar sin cambiar su orden. Antes, al jugar uno de los
  nuevos, los otros nuevos se iban al final de la fila. El orden se guarda por perfil en
  `datos.json` («fila»); la primera vez se arma con el orden anterior. Un juego que desaparece un
  rato (disco desconectado) vuelve a su lugar, no como nuevo.
- La fecha de llegada de un juego ahora tiene en cuenta cuándo se copió (ctime), aunque la copia
  conserve la fecha original del archivo (WinSCP).

## 1.33.7 — 2026-11-27
- README con capturas de la interfaz (Inicio, Biblioteca, Biblioteca por consola, Ajustes), en
  `docs/capturas/` del repositorio.

## 1.33.6 — 2026-11-27
- **Instalación desde GitHub:** nuevo `instalar.sh` en el repositorio; en un Debian recién instalado
  basta `wget -qO- https://raw.githubusercontent.com/lolyto/Arcadia/main/instalar.sh | bash` como
  root (baja la última versión de Releases). README al día; `servir.ps1` queda para versiones sin
  publicar.

## 1.33.5 — 2026-11-27
- **Mantener Home 2 s ya no entra en reposo** (a pedido). El reposo sigue en el menú rápido
  (mantener + 1,5 s) y como reposo automático; cualquier botón sigue despertando.
- README (Léeme) al día: MAME, PS3, actualizar desde GitHub, mandos Zikway en modo Xbox, palanca como
  cruceta al 30 %, reposo desde el menú rápido.

## 1.33.4 — 2026-11-27
- **GameSir T4 Nova Lite** (y otros mandos con chip Zikway): a veces arrancaba en modo Switch
  («Zikway Pro Controller», 057e:2009) en vez de modo PC: botones con la distribución de Nintendo y la
  palanca con retraso. El controlador `nintendo` de Linux le responde como una Switch y lo dejaba así;
  una regla de udev se lo quita y el mando vuelve solo al modo Xbox 360 (3537:1040, xpad). Probado en la
  NUC (a mano; la regla, en el próximo arranque).

## 1.33.3 — 2026-11-27
- Actualizar desde GitHub: si la API de GitHub responde con el límite agotado (60 consultas por hora
  sin cuenta, compartidas por todos los equipos de la casa), la última versión se saca de la página de
  releases (`/releases/latest` → `/releases/tag/v…`) y se descarga de `/releases/download/…`.

## 1.33.2 — 2026-11-27
- Versión de prueba de la actualización desde GitHub (Ajustes → Actualizar Arcadia → Buscar
  actualización en GitHub). Sin otros cambios.

## 1.33.1 — 2026-11-27
- Consolas donde la palanca izquierda hace de cruceta (arcade, MAME, NES, SNES…): la palanca cuenta a
  partir del 30 % de su recorrido (antes 50 %, el de RetroArch). Se sentía con retraso frente a la
  cruceta, p. ej. en 1943 con un GameSir T4 Nova Lite en la NUC.

## 1.33.0 — 2026-11-27
- **Ajustes → Actualizar Arcadia → Buscar actualización en GitHub** (github.com/lolyto/Arcadia):
  - si hay una versión publicada (Releases) con `arcadia.tar.gz`, se descarga esa (sha256 comprobado);
  - si no, se mira `arcadia/version.py` de la rama principal y se descarga el código, armando el paquete.
  - Si es más nueva que la instalada, se instala con el mismo camino del panel web y la consola se reinicia.

## 1.32.1 — 2026-11-27
- RPCS3: la instalación fallaba («No such file … AppRun»). Su AppImage se extrae en `AppDir` y
  `squashfs-root` es solo un enlace; ahora se usa la carpeta real (y se borran enlaces sueltos de un
  intento anterior).
- Select + Start cierra RPCS3: su proceso se llama `AppRun.wrapped`.

## 1.32.0 — 2026-11-27
- Nueva consola **PlayStation 3** (experimental) con **RPCS3**, programa aparte de RetroArch.
  - Se instala y actualiza desde **Ajustes → RPCS3** (o `arcadia-rpcs3` por SSH), sin root: última
    compilación de GitHub (RPCS3/rpcs3-binaries-linux), sha256 comprobado, AppImage extraído en
    `~/.local/share/arcadia/rpcs3`; se conserva la versión anterior.
  - Juegos en `roms/ps3`: `.iso` o carpeta (`<juego>/PS3_GAME/USRDIR/EBOOT.BIN`, o `USRDIR/EBOOT.BIN`
    de un juego de PSN extraído). El panel web borra también los juegos en carpeta.
  - Firmware: `PS3UPDAT.PUP` (web de PlayStation) en la sección BIOS del panel; se instala solo, sin
    ventanas (`rpcs3 --headless --installfw`), al subirlo, al instalar RPCS3 o al abrir el primer juego.
  - Mando: RPCS3 usa el teclado por defecto; Arcadia le escribe los mandos (SDL, jugador 1 el mando con
    el que se eligió el juego) salvo que se configuren a mano en RPCS3.
  - Pantalla completa sin la ventana de RPCS3 (`--no-gui --fullscreen`); Select + Start vuelve a Arcadia.
  - Carátulas de libretro-thumbnails (Sony - PlayStation 3), ícono propio y al menos Equilibrado en el
    modo de energía.

## 1.31.0 — 2026-11-27
- Formato de pantalla: nueva opción **Pantalla completa** (general en Ajustes y por juego con +).
  Estirada (16:9) dejaba franjas en la pantalla 16:10 de la Legion Go S; Pantalla completa ocupa toda
  la pantalla. En PS2 activa también los parches panorámicos, y en Switch estira la imagen.

## 1.30.9 — 2026-11-27
- **Carátulas para Arcade (FinalBurn Neo) y Arcade (MAME)**. Las ROMs usan el nombre corto del set
  (`sf2.zip`); Arcadia baja las listas de nombres de libretro-database (MAME.dat y FBNeo) y busca la
  imagen por el nombre completo en libretro-thumbnails (repositorios MAME y FBNeo: flyer, pantalla de
  título o captura). Las listas se guardan en `arcade-nombres.json` y se renuevan cada 90 días.
- Arcade y MAME: la biblioteca muestra el **nombre completo** del juego («Street Fighter II: The World
  Warrior») en vez del nombre del archivo.
- Con un solo mando, el **jugador 1 y el jugador 2 se movían a la vez** (RetroArch le daba al jugador 2
  el mismo mando, según retroarch.cfg). Ahora los jugadores sin mando reciben un índice libre: el
  siguiente mando que se conecte es el jugador 2.

## 1.30.8 — 2026-11-27
- Nueva consola **Arcade (MAME)**: núcleo `mame` de libretro (MAME actual), ROMs en `roms/mame`.
- Arcade y MAME: los .zip de BIOS / placas (neogeo, qsound, pgm, naomi, stvbios…) ya no salen como
  juegos en la biblioteca.

## 1.30.7 — 2026-11-25
- Juegos de Steam desde la biblioteca de Arcadia: en **modo juego con la interfaz de Steam** (gamescope,
  `steam -gamepadui steam://rungameid/<id>`). Con Steam oculto (`-silent`, en gamescope o en la sesión de
  Arcadia) Steam nunca activaba la configuración del juego (solo la de escritorio, 413080) y el mando no
  le llegaba (Skyrim); con su interfaz sí (comprobado en controller.txt). Steam se ve unos segundos
  mientras arranca. Desactivar Steam Input para el juego tampoco lo arreglaba.

## 1.30.6 — 2026-11-25
- Juegos de Steam desde la biblioteca de Arcadia: **vuelven a abrirse directo dentro de la sesión de
  Arcadia** (Steam oculto, como antes de 1.30.1). En gamescope sin la interfaz de Steam visible, Steam
  no detectaba que el juego estaba delante y el mando no le llegaba (Skyrim). El icono «Steam» sigue
  con el modo juego de verdad (gamescope). El arreglo de 1.30.3 (paso de instalación de Steam que no
  cuenta como el juego) también vale aquí.

## 1.30.5 — 2026-11-25
- Modo directo (juego de Steam desde Arcadia): pantalla negra al pasar del lanzador al juego. Steam
  mandaba el juego a una segunda pantalla X (:1, STEAM_MULTIPLE_XWAYLANDS) que en ese modo no existe;
  ahora solo hay una.

## 1.30.4 — 2026-11-25
- Juegos de Steam desde la biblioteca de Arcadia: **directo al juego**, sin pasar por la interfaz de
  Steam. Steam corre en segundo plano (`-silent`) dentro de gamescope (sin `-e`, la ventana a la vista
  es la del juego). El icono «Steam» sigue abriendo el modo juego completo.

## 1.30.3 — 2026-11-25
- Modo juego de Steam sin `-steamdeck`: en la Legion Go S el mando no respondía en la interfaz de Steam
  (Steam esperaba el mando de la Deck), y los juegos abiertos desde Arcadia quedaban detenidos en el
  aviso de «Procesando shaders de Vulkan», que necesita una pulsación.
- Juegos de Steam desde Arcadia: el paso previo de instalación de Steam (`reaper … Install=1`,
  iscriptevaluator) ya no cuenta como el juego; antes, al terminar ese paso, Arcadia creía que el juego
  se había cerrado y cerraba Steam (Skyrim no llegaba a abrirse). Además, algo de menos de 20 s no
  cierra Steam, y se espera al juego sin límite (shaders largos).

## 1.30.2 — 2026-11-25
- `arcadia-mangoapp-instalar` (root): compila mangoapp (MangoHud, última versión, sin NVML) en
  /usr/local/bin. Con él, la pestaña de rendimiento del menú rápido de Steam en modo juego muestra
  fps, CPU, GPU y temperatura (arcadia-steam-juego ya lo usaba si existía). Instalado en la Legion (v0.8.4).

## 1.30.1 — 2026-11-24
- Los **juegos de Steam de la biblioteca de Arcadia también se abren en modo juego** (gamescope): Steam
  abre el juego directamente y, al cerrarlo, se vuelve a Arcadia (`arcadia/modo_juego.py` cuenta el
  tiempo jugado y cierra Steam; la partida se registra al volver). Energía por juego como antes.
- gamescope con CAP_SYS_NICE (prioridad alta, como en SteamOS).

## 1.30.0 — 2026-11-24
- **Steam en modo juego de verdad** (como SteamOS): con gamescope instalado, «Steam» cierra la sesión
  gráfica de Arcadia y abre Steam dentro de gamescope (`bin/arcadia-steam-juego`, lo arranca el
  .bash_profile; código de salida 43). Menú rápido de Steam con límite de fps, escalado FSR/NIS y
  pantalla completa siempre. «Cambiar a escritorio» (o Select + Start 2 s) vuelve a Arcadia.
  Sin gamescope, Steam se abre como antes. `arcadia-steam-instalar` instala gamescope (backports) y MangoHud.

## 1.29.1 — 2026-11-24
- Opciones del juego (+) con Hookshot: «Resolución» 720p / 900p / 1080p / Original (2048x1152).
  Escribe output_res= en hookshot_options.ini; se aplica al abrir el juego.

## 1.29.0 — 2026-11-24
- Ocarina of Time de Switch 2 con **Hookshot** (port nativo por recompilación, notquiteog/Hookshot
  v2.2.0): `arcadia/hookshot.py`. Si el juego está armado en ~/.local/share/arcadia/hookshot/juego,
  se abre con Hookshot en pantalla completa (primera vez con el preset mínimo para gráficas
  integradas); Select + Start y el menú rápido lo reconocen (proceso «hookshot»). Opción del juego
  «Abrir con: Hookshot / Fritchii».

## 1.28.0 — 2026-11-23
- Ajustes → «Léeme» (última opción): todo lo que trae y hace Arcadia (funciones y controles), tomado
  del README instalado. Cruceta / dedo para desplazar, izquierda / derecha por páginas, L / R por apartados.
- README al día: Borrar juego, Información solo en la Biblioteca, carátulas que llenan el recuadro.

## 1.27.8 — 2026-11-23
- Opciones del juego (+): se quita «Quitar de recientes».
- «Información» del juego solo aparece en las opciones abiertas desde la Biblioteca (no en Inicio).

## 1.27.7 — 2026-11-23
- Carátulas: la imagen entera se estira al tamaño exacto del mosaico (sin recortes ni bandas
  desenfocadas), aunque se deforme.

## 1.27.6 — 2026-11-23
- Carátulas: se vuelve al dibujo de la 1.27.3 (estirar hasta 12 %, recortar hasta 10 % y bandas
  desenfocadas). El de la 1.27.5 no gustó.

## 1.27.5 — 2026-11-23
- Carátulas: mosaico perfectamente cuadrado con la caja entera (sin recortar ni deformar), centrada
  sobre un fondo liso del color de la consola, con una sombra suave. Las casi cuadradas (GBA, PSX,
  Dreamcast, Switch…) llenan todo el mosaico. Se quitan el recorte y el fondo desenfocado.

## 1.27.4 — 2026-11-23
- Opciones del juego (+) → «Borrar juego…»: borra la ROM (con sus pistas .bin / discos del .m3u) y
  su carátula, previa confirmación. Las partidas guardadas no se tocan. No aparece en juegos de Steam.

## 1.27.3 — 2026-11-23
- Carátulas muy alargadas (NES, SNES, N64, Mega Drive, PS2, PSP, Steam, Switch 2): se recortan como
  mucho un 10 % (después de estirarlas hasta un 12 %); lo que falta para llenar el cuadrado se
  rellena a los lados con la misma imagen desenfocada. Las casi cuadradas siguen llenando el mosaico.

## 1.27.2 — 2026-11-23
- Carátulas: se recorta menos. Antes de recortar se estiran hasta un 12 % (casi no se nota), así
  se ve más de cada caja (p. ej. el título completo de Ghouls'n Ghosts).

## 1.27.1 — 2026-11-23
- Carátulas: todas llenan el recuadro completo. Las cajas verticales u horizontales se recortan sin
  deformarse (recorte centrado), en vez de verse enteras y más chicas sobre un fondo borroso.

## 1.27.0 — 2026-11-23
- Switch y Switch 2 ya no van en Máximo rendimiento por defecto: usan el modo general de Ajustes
  (Equilibrado de fábrica), y como mínimo Equilibrado aunque el general sea Ahorro.
- Switch 2 (Fritchii): Ocarina of Time y Mario Kart World corren a **60 fps** si el juego se abre en
  Máximo rendimiento, y a 30 fps en Equilibrado y Ahorro. Cambiar el modo desde el menú rápido con
  el juego abierto cambia los vatios al momento, pero los fps solo al volver a abrir el juego.

## 1.26.1 — 2026-11-23
- Documentación: Switch 2 corre a media resolución, 540p en la pantalla de la consola y 720p en la
  tele (en 1.25.9 decía 720p en ambos casos). Sin cambios de funcionamiento.

## 1.26.0 — 2026-11-23
- Legion Go S: más vatios. Con el kernel de Debian 13 la consola quedaba con un límite de potencia
  muy bajo (GPU a 200–600 MHz y CPU a ~1,7 GHz en juegos exigentes). Ahora:
  - se instala el kernel de backports (7.x), que trae el control de potencia de Lenovo
    (`lenovo-wmi-gamezone`); el modo de energía de Arcadia pone el perfil de la consola
    (Ahorro → bajo consumo, Equilibrado, Máximo → rendimiento);
  - **ryzenadj** (`arcadia-ryzenadj-instalar`) fija los vatios: Ahorro 8 W, Equilibrado 15 W,
    Máximo 25 W (picos de 30 W), y se reponen cada 15 s por si el firmware vuelve a los suyos.
    Necesita el parámetro de arranque `iomem=relaxed`, que se agrega solo.

## 1.25.9 — 2026-11-23
- Switch 2 (Fritchii) se cerraba al cargar una partida: la GPU se quedaba sin memoria de video
  (pidió 6964 MiB con un límite de 5440). En GPUs integradas AMD con poca memoria propia (Legion
  Go S) Linux ahora le presta hasta el 75 % de la RAM en vez de la mitad
  (`/etc/modprobe.d/arcadia-gpu.conf`).
- Switch 2 (Fritchii): resolución fija en 720p y 30 fps en Ocarina of Time y Mario Kart World.

## 1.25.8 — 2026-11-23
- Switch 2 (Fritchii): la consola queda en **español latinoamericano** (región América), como en
  Ryubing: los juegos que traen ese idioma se ven en español.
- Switch 2 (Fritchii), rendimiento: en la pantalla de la consola el juego no pasaba a modo portátil
  (Fritchii restauraba el modo dock desde su `frizti.ini` y dibujaba a 2560×1440). Ahora Arcadia anota
  también ahí sus ajustes, y en portátil se dibuja a 1080p.
- Switch y Switch 2 usan **Máximo rendimiento** salvo que el juego tenga elegido otro modo de energía
  (+ → Modo de energía).

## 1.25.7 — 2026-11-23
- Switch 2 (Fritchii): los mandos no funcionaban porque el jugador 1 quedaba asignado al teclado.
  Ahora, antes de cada juego (y al abrir Fritchii desde Ajustes), Arcadia configura como Pro
  Controller el mando con el que se eligió el juego: botones en la posición de Nintendo (A a la
  derecha), gatillos, cruceta, palancas y Home. Si configuras el mando a mano en Fritchii, se respeta.

## 1.25.6 — 2026-11-23
- Menú rápido: «Energía» en equipos con batería (Legion Go S). Izquierda/derecha (o A) cambia entre
  Ahorro de batería, Equilibrado y Máximo rendimiento; se aplica al momento, también encima de un
  juego, y queda como modo general de Ajustes.

## 1.25.5 — 2026-11-23
- Barra superior: el icono de la batería vuelve a su largo original y es más grueso (de arriba a
  abajo); el porcentaje no cambia.

## 1.25.4 — 2026-11-23
- Barra superior: el icono de la batería es aún más ancho (mismo alto; el porcentaje no cambia).

## 1.25.3 — 2026-11-23
- Barra superior: el icono de la batería solo es más ancho; alto y porcentaje vuelven a su tamaño.

## 1.25.2 — 2026-11-23
- Barra superior: el icono de la batería es un poco más grande y ancho, y el porcentaje más grande.

## 1.25.1 — 2026-11-23
- Se quitan los logros de RetroAchievements (Ajustes → Logros).

## 1.25.0 — 2026-11-23
- Panel web con PIN de 6 cifras: al abrirlo desde otro equipo se pide el PIN que aparece en la
  pantalla de la consola (también en «Panel web» y en Ajustes → Panel web y PIN, donde se cambia).
  Cada navegador queda recordado; cambiar el PIN cierra todas las sesiones. Tras 5 intentos
  fallidos hay que esperar 1 minuto. Los programas pueden mandar la cabecera X-Arcadia-PIN.
- Vuelta atrás automática: la versión instalada se conserva en /opt/arcadia.anterior. Si tras una
  actualización la interfaz se cierra 3 veces seguidas al arrancar, la consola reinstala sola la
  versión anterior, se reinicia y lo avisa (funciona a partir de la próxima actualización).
- Restaurar un respaldo desde el panel con la interfaz abierta ya no pierde los favoritos, el
  historial ni los perfiles restaurados: la interfaz los recoge al momento.
- Biblioteca: búsqueda con − (Select) y el teclado en pantalla (sin importar mayúsculas ni tildes;
  B la quita) y salto a la letra anterior / siguiente con ZL / ZR.
- La interfaz gasta menos: sin usarla baja de 60 a 30 cuadros por segundo a los 5 s y a 15 al minuto.
- Logros de RetroAchievements (Ajustes → Logros): iniciar sesión con la cuenta de
  retroachievements.org; los juegos de RetroArch muestran y desbloquean logros. Modo difícil
  opcional. Solo se guarda la sesión, no la contraseña.
- Opciones del juego → Información: consola, archivo, tamaño, emulador, fecha en que se agregó,
  veces jugado, tiempo total, última partida, partidas guardadas y carátula.
- Panel web → «Descargar registros»: zip con los registros de Arcadia y de sus servicios.
- README con todas las funciones de Arcadia.

## 1.24.3 — 2026-11-23
- Legion Go S: los botones Legion funcionan en Steam. En Debian no llegan como botones del mando
  (solo por la interfaz del fabricante), así que arcadia-botones los lee mientras Steam está abierto
  y se los pasa con un mando virtual: Legion izquierdo = botón Steam (menú de Steam) y Legion
  derecho = Steam + A (menú de acceso rápido «…»). El botón de abajo a la izquierda ya era el
  botón Vista (Select).

## 1.24.2 — 2026-11-23
- Steam en la Legion Go S: Steam puede leer el mando integrado directamente (regla udev para su
  interfaz hidraw, antes solo de root). Así reconoce los botones Legion (botón Steam y «…» de
  acceso rápido), las palancas traseras y el giroscopio, en vez de verlo como un mando genérico.

## 1.24.1 — 2026-11-22
- Modo televisión: la pantalla virtual se ajusta al tamaño de la tele (antes quedaba en 1920x1200 y
  la imagen se cortaba), la interfaz ya no vuelve a poner 1920x1200 al adaptarse (SDL deja de tocar
  la resolución), la pantalla táctil se vuelve a activar al volver a la consola, y el touchpad del
  mando sigue funcionando en la tele.

## 1.24.0 — 2026-11-22
- Modo televisión, como la Switch (consolas con pantalla propia, como la Legion Go S): al conectar
  una tele por HDMI (o USB-C) se apaga la pantalla de la consola y la imagen pasa a la tele en
  1080p; al desconectarla vuelve a la consola. Ajustes → «Modo televisión (HDMI)»: 1080p, 720p
  (más fluido en juegos pesados) o Apagado. Si la tele no acepta la resolución elegida se usa la
  otra. El sonido pasa a la tele y vuelve a los altavoces, la pantalla táctil se desactiva mientras
  está en la tele y la interfaz se adapta al momento con un aviso.
- Switch y Switch 2 (Ryubing y Fritchii): en la tele, modo dock; en la pantalla de la consola,
  modo portátil, como la consola real.

## 1.23.0 — 2026-11-22
- Menú rápido en cualquier momento (mantener + 1,5 s): también encima de un juego (RetroArch,
  Ryubing, Fritchii) y del navegador. El juego se pausa mientras está abierto y vuelve al cerrarlo
  (B o +). Aparece pegado a la derecha, con volumen, brillo, Wi-Fi, Bluetooth y suspender. Con
  Steam no aparece: tiene su propio sistema.
- Dentro de Arcadia se abre también sobre diálogos y pantallas de espera, y queda encima de todo.

## 1.22.1 — 2026-11-22
- Descargas: se respeta el nombre del archivo del servidor o de la dirección (antes WebKit cambiaba
  «.iso» por «.iso9660»). La pregunta al salir con descargas en curso es grande y oscura, fácil de
  usar con el puntero. En Arcadia → Navegador → Descargas, las que quedaron a medias se ven como
  «Incompleta».

## 1.22.0 — 2026-11-22
- Navegador: videos (YouTube y otros). Se instalan los códecs de GStreamer (H.264/AAC, VP9, AV1,
  Opus) y la salida de sonido a PipeWire; se activan Media Source, WebGL y la aceleración gráfica.
- Navegador: el puntero con la palanca izquierda ya no va a tirones. Cada 2 s se volvían a revisar
  todos los dispositivos de entrada (~0,8 s en la Legion Go S, con el puntero congelado); ahora se
  revisan solo los nuevos. El control del mando corre a 240 vueltas por segundo a ritmo fijo.
- Navegador: botón ⬇ de descargas con porcentaje en la barra, lista con progreso, velocidad, tiempo
  restante, cancelar y las terminadas (se recuerdan). Al terminar una se avisa 12 s y el botón queda
  en verde hasta que se mira. Salir con descargas en curso pide confirmación (antes se cortaban).
- Teclado en pantalla del navegador: los caracteres que la distribución latinoamericana no tiene en
  una tecla (€, etc.) se preparan al abrir el navegador; antes se asignaban al escribir y la primera
  pulsación podía perderse. Probados los 125 caracteres en la barra de dirección y en páginas.
- Direcciones con puerto o de la red de casa (192.168.1.5:8080, localhost:8080, equipo.local) se
  abren con http://; antes se forzaba https:// y no cargaban.

## 1.21.1 — 2026-11-22
- Actualizaciones de Debian: cada paquete aparece una sola vez en la lista (antes se repetían los de 32 y 64 bits).

## 1.21.0 — 2026-11-22
- Respaldo de partidas en el panel web («Partidas guardadas»): descarga un zip con la memoria de los
  cartuchos, estados guardados, partidas de Switch (Ryubing) y Switch 2 (Fritchii) y los datos de
  Arcadia (favoritos, historial, perfiles). «Restaurar» lo carga en esta consola o en otra; antes
  guarda una copia automática de lo que había (~/respaldos, las 5 últimas).
- Actualizar Arcadia desde el panel web: se sube arcadia.tar.gz, la consola pide confirmación en
  pantalla, lo instala y se reinicia. También en Ajustes → Sistema → Actualizar Arcadia.
- Ajustes → Ryubing: buscar actualización (canal estable o canary), instalar sin root y volver a la
  versión anterior si la nueva falla. Las partidas, claves y firmware se comparten.
- Ajustes → Sistema → Actualizaciones de Debian: busca e instala las actualizaciones del sistema
  y avisa si hace falta reiniciar.
- Se desactivan los portales de escritorio (xdg-desktop-portal): esperaban 25 s por servicios de
  escritorio inexistentes y retrasaban la apertura de emuladores, Steam y el navegador.

## 1.20.3 — 2026-11-22
- Se quitó «Consolas» del menú principal: repetía la Biblioteca, donde LB / RB cambian de consola.

## 1.20.2 — 2026-11-22
- Panel web → BIOS: un zip con las claves de Switch (prod.keys / title.keys, p. ej.
  «ProdKeys.NET-v22.5.0.zip») ahora se abre e instala solo en bios/switch, como el firmware.
  Antes se guardaba tal cual y los emuladores seguían con las claves viejas. Las anteriores
  quedan como prod.keys.anterior.

## 1.20.1 — 2026-11-21
- Carátulas de Switch y Switch 2: catálogo local en SQLite (~/.local/share/arcadia/switch_caratulas.db)
  con el icono oficial de la eShop de cada juego (datos de titledb), reducido a 400 px. El juego se
  reconoce por el id del archivo ([0100…]) o por el nombre. «Buscar carátulas» ya incluye Switch.
- `arcadia-switch-caratulas` baja el catálogo completo (se puede cortar y retomar; `--estado` resume).

## 1.20.0 — 2026-11-21
- Nintendo Switch 2 (experimental) con Fritchii: juegos en roms/switch2, con las mismas claves de
  Switch (BIOS en el panel web). Select + Start cierra el juego.
- Ajustes → Fritchii: instalar, buscar actualización (última versión publicada en GitHub, comprobada
  con sha256) y abrir Fritchii sin juego para asignar los botones del mando. Se guarda la versión
  anterior por si la nueva falla. También por SSH: `arcadia-fritchii [archivo.AppImage]`.
- Los AppImage de Fritchii piden una glibc más nueva que la de Debian 13: Arcadia descarga la de
  Debian sid solo para Fritchii (no toca el sistema).

## 1.19.0 — 2026-11-21
- Trucos para las consolas de RetroArch: + sobre el juego → Trucos. Usa la base de datos de libretro
  (Game Genie, Action Replay, GameShark…), que se descarga una vez desde ahí mismo. Se elige el
  juego por el nombre del archivo (o a mano de la lista) y se activan los trucos con A; se aplican
  solos al iniciar y se recuerdan por juego.
- Firmware de Switch: en el panel web (BIOS) se sube el .zip con el firmware de tu Switch y Arcadia
  lo instala en Ryubing (y borra el zip). El panel muestra si está instalado y su versión.

## 1.18.5 — 2026-11-21
- Luces de las palancas: «Respiración» queda justo debajo de «Espiral».

## 1.18.4 — 2026-11-21
- Los cuadros de opciones largos también se desplazan deslizando el dedo en la pantalla táctil o
  con la rueda del ratón (antes solo con la cruceta).
- Luces de las palancas vuelve a ser una sola lista con todos los colores (sin submenú).

## 1.18.3 — 2026-11-21
- Luces de las palancas: los 9 colores fijos pasan a un submenú «Color fijo ›»; el menú principal
  (modo de energía, apagadas, arcoíris, espiral, respiración) cabe completo en pantalla.

## 1.18.2 — 2026-11-21
- Los cuadros de opciones con más opciones de las que caben en pantalla se desplazan (antes las
  últimas quedaban fuera: p. ej. «Apagadas» en Luces de las palancas, que ahora además es la segunda).

## 1.18.1 — 2026-11-21
- Inicio: los juegos agregados después de la última partida aparecen justo detrás del último
  jugado (antes quedaban después de todos los recientes).

## 1.18.0 — 2026-11-21
- Gestor de archivos en el panel web (sección «Archivos»): recorrer la carpeta personal, subir
  (también arrastrando), descargar, renombrar, mover, borrar y crear carpetas. No muestra los archivos
  ocultos ni deja salir de la carpeta personal; las carpetas que usa Arcadia (roms, bios, capturas y
  las de cada consola) no se pueden borrar, renombrar ni mover. Lo que llega a roms busca carátula.

## 1.17.0 — 2026-11-20
- Luces RGB de las palancas de la Legion Go S (Ajustes → Luces de las palancas y Brillo de las
  luces): según el modo de energía (rojo = máximo, blanco = equilibrado, verde = ahorro, también por
  juego), arcoíris, espiral, respiración, colores fijos o apagadas. Las aplica arcadia-botones
  (hidraw del mando, protocolo de Handheld Daemon) y se reaplican al volver de la suspensión.
- Los iconos de abajo de la pantalla principal están más juntos.

## 1.16.1 — 2026-11-20
- Nuevo icono «Capturas» en el inicio: galería de capturas de pantalla en la consola (A: ver en
  grande, ◀ ▶ o LB/RB: anterior/siguiente, X: borrar).

## 1.16.0 — 2026-11-20
- Capturas de pantalla con Select + RB (en los juegos, en Steam y en el menú). Se guardan en
  ~/capturas y se ven, descargan y borran en el panel web (sección «Capturas de pantalla»).
- Modo de energía en equipos con batería (Legion Go S): Ahorro de batería, Equilibrado o Máximo
  rendimiento, en Ajustes y también por juego (+ sobre el juego → Energía). Lo aplica arcadia-botones
  (preferencia del procesador, turbo y nivel de la gráfica AMD).
- 16 iconos de perfil nuevos con caras de personajes: caballero, ninja, pirata, mago, vikingo,
  astronauta, zombi, calavera, slime, dragón, cíclope, oso, zorro, panda, búho y pingüino.
- La línea divisoria de la barra inferior es más gruesa.

## 1.15.3 — 2026-11-20
- Con varios mandos conectados, el mando con el que se elige el juego en Arcadia es el jugador 1
  en RetroArch (antes lo era el primero que se conectó: p. ej. el receptor del GameSir con el mando
  apagado, y el mando de PlayStation quedaba como jugador 2).

## 1.15.2 — 2026-11-20
- En las consolas cuyos mandos no tenían palanca (NES, SNES, Game Boy, GBA, DS, Sega, PC Engine,
  Atari, Neo Geo Pocket, WonderSwan, arcade, MSX) la palanca izquierda también mueve como la cruceta.

## 1.15.1 — 2026-11-20
- Mandos de PlayStation (DualShock 4 y DualSense) dentro de los juegos: botones bien asignados.
  Los perfiles de RetroArch eran del controlador antiguo de Linux y cambiaban botones; Arcadia
  trae los suyos y retira los que chocan (bin/arcadia-perfiles-mandos).

## 1.15.0 — 2026-11-20
- Nuevas consolas: MSX y MSX2 (emulador blueMSX). Cartuchos .rom/.mx1/.mx2, discos .dsk, cintas
  .cas, .m3u y .zip. Carátulas automáticas. Necesitan en la carpeta bios las carpetas
  «Machines» y «Databases» de blueMSX.

## 1.14.4 — 2026-11-20
- Al volver del navegador (o de Steam) el mando podía quedar sin responder en el menú (visto con
  un mando de PlayStation por Bluetooth): ahora se reinicia del todo el sistema de mandos.

## 1.14.3 — 2026-11-20
- Carátulas: si thumbnails.libretro.com falla (ahora mismo da error 404 en NES), se descargan del
  repositorio de libretro-thumbnails en GitHub. Si una imagen anunciada no existe, se prueban las
  otras versiones del mismo juego en lugar de rendirse.

## 1.14.2 — 2026-11-20
- Al mover un juego desde Descargas a la carpeta de una consola se busca su carátula
  automáticamente (antes solo al subir juegos por el panel web o cada 30 minutos).

## 1.14.1 — 2026-11-20
- Navegador → Descargas: lista lo descargado (más reciente primero, con tamaño); A para moverlo
  a la carpeta de una consola (aparece en la biblioteca al instante), a BIOS o a la carpeta
  personal; X para borrarlo.

## 1.14.0 — 2026-11-20
- Arcadia Navegador: navegador propio (motor WebKit) en lugar de Firefox, con interfaz grande para
  el mando y la pantalla táctil: pestañas, barra de dirección, atrás/adelante/recargar/inicio,
  ★ para guardar favoritos (los mismos que en Arcadia) y botón «Favoritos».
- Bloqueador de anuncios integrado: listas EasyList, EasyPrivacy y EasyList Spanish (se
  actualizan cada semana), oculta los recuadros de publicidad y bloquea las ventanas emergentes.
  Se activa o desactiva desde la barra del navegador o en Arcadia → Navegador.
- Descargas a la carpeta Downloads, con aviso al terminar.

## 1.13.2 — 2026-11-20
- Navegador: las ventanas nuevas que abren algunas páginas (publicidad) se abren como pestañas
  en segundo plano, en vez de tapar la página sin poder volver. Se cierran con − (cerrar pestaña)
  tras pasar a ellas con R. Sin avisos de «permitir notificaciones».

## 1.13.1 — 2026-11-20
- Navegador: el puntero ahora se ve (una flecha propia, porque la sesión de Arcadia no tiene
  cursor). La palanca derecha también desplaza la página con mandos HID genéricos (p. ej. el
  receptor GameSir cuando cambia de modo).

## 1.13.0 — 2026-11-20
- Nuevo «Navegador» en el menú principal: Firefox a pantalla completa manejado con el mando
  (palanca izquierda = puntero, A = clic, palanca derecha = desplazar, B = atrás, L/R = pestañas)
  y con la pantalla táctil. Teclado en pantalla (Y, o X para escribir dirección o búsqueda).
  Mantener − y + 2 s vuelve a Arcadia.
- En Arcadia: «Buscar o escribir una dirección» (lo que no es una dirección se busca en
  Google), favoritos propios (agregar con el teclado, quitar con X) y «Página de inicio».
- Instala firefox-esr, python3-xlib y python3-tk.

## 1.12.9 — 2026-11-20
- PS2 con «Formato de pantalla: Estirada»: la imagen ocupa toda la pantalla (antes 16:9, con
  bordes arriba y abajo en la pantalla 16:10 de la Legion Go S).

## 1.12.8 — 2026-11-20
- PS2 con mejores gráficos: usa la opción «Resolución 3D» de Ajustes (nativa, 2x o 3x; antes
  siempre nativa) y filtrado anisotrópico 16x para texturas más nítidas a lo lejos. Con
  «Formato de pantalla: Estirada», activa los parches de pantalla panorámica del núcleo.
  En equipos de 2 núcleos (el NUC) sigue en resolución nativa: no da para más.

## 1.12.7 — 2026-11-20
- Juegos de Steam: se abren directamente, sin mostrar la interfaz de Steam. Steam arranca en
  segundo plano (los juegos de Steam lo necesitan para funcionar) y se cierra al salir del juego.
  Solo aparece si hace falta iniciar sesión o actualizarlo.

## 1.12.6 — 2026-11-19
- Se revierten los cambios de suspensión de 1.12.3–1.12.5 (servicio arcadia-despertar y
  «Apaga el mando para suspender»): en el NUC la pantalla se encendía y apagaba. Suspender vuelve
  a funcionar como en 1.12.2 (se despierta con el botón de encendido).

## 1.12.5 — 2026-11-18
- Suspender en equipos sin batería: el receptor del mando GameSir se desconecta y reconecta al
  suspender con el mando encendido, y eso despertaba el equipo a los 2 segundos (esperar a que el
  mando quede quieto, como en 1.12.4, no bastaba). Ahora «Suspender» pide apagar el mando y
  suspende en cuanto se apaga; al volver a encender el mando, el equipo despierta. B cancela.

## 1.12.4 — 2026-11-18
- Suspender en equipos sin batería: antes de suspender, Arcadia espera a que el mando quede
  quieto 2,5 s («Suelta el mando…»). Soltar el botón A o mover una palanca justo al suspender
  despertaba el equipo al instante, ahora que el mando puede despertarlo.

## 1.12.3 — 2026-11-18
- Suspender en equipos sin batería (NUC): el equipo se despertaba solo a los 3 segundos (Wi-Fi,
  red, Bluetooth u otro USB). Nuevo servicio arcadia-despertar: en cada arranque, y al conectar un
  mando, deja que solo el mando (su USB o receptor) y el botón de encendido despierten al equipo.
  En equipos con batería (Legion Go S) no cambia nada.

## 1.12.2 — 2026-11-18
- Partidas guardadas, arreglado: «Continuar partida guardada» abría el juego desde el principio
  y solo quedaba una partida. RetroArch 1.20 no respetaba --entryslot ni sus ranuras automáticas.
  Ahora Arcadia copia cada instantánea a ~/.local/share/arcadia/partidas/ (conserva las 3 últimas
  de cada juego) y para continuar la carga con savestate_auto_load (<juego>.state.auto).
  Las partidas guardadas con 1.12.0/1.12.1 no aparecen: hay que volver a guardar.

## 1.12.1 — 2026-11-18
- Guardar partida: basta con mantener Select 2 segundos (antes 3).

## 1.12.0 — 2026-11-18
- Guardar partida: mantener Select 3 segundos durante un juego (consolas que usan RetroArch)
  guarda una instantánea. Cada una va a una ranura nueva y se conservan las 3 más recientes (al
  guardar la cuarta se borra la más antigua).
- Menú + del juego → «Continuar partida guardada»: elige cuál de las 3 continuar (con fecha y hora).
- Mantener Select ya no abre el menú de RetroArch: ahora se abre con Home.

## 1.11.0 — 2026-11-18
- Lo que se cambia en el menú rápido se mantiene al reiniciar: volumen (también con las teclas),
  silencio, brillo, Wi-Fi y Bluetooth (antes el Bluetooth volvía a encenderse solo y el brillo
  se perdía si el equipo no se apagaba de forma normal). Se guarda en
  ~/.local/share/arcadia/sistema.json y se vuelve a aplicar al abrir la interfaz.
- Los ajustes se escriben en el disco al instante (fsync): no se pierden aunque se apague de golpe.
- 3DS: nueva opción «Pantallas» en Ajustes y en el menú + de cada juego: las dos (arriba y abajo),
  solo la principal, principal grande y táctil pequeña, o una al lado de la otra. Con «Solo la
  principal», L3 alterna entre la principal y la táctil.

## 1.10.0 — 2026-11-18
- Los juegos instalados en Steam aparecen en Arcadia junto a los de las consolas: en la fila
  principal, en Biblioteca (pestaña «Steam») y en Consolas. Cuentan para favoritos, recientes y
  tiempo jugado.
- Al elegir uno se abre Steam directamente en ese juego; al cerrar el juego, Steam se cierra solo
  y vuelves a Arcadia. El tiempo jugado no incluye la carga de Steam.
- Carátulas: se usan las que Steam ya tiene guardadas o se descargan de Steam (junto con la
  búsqueda de carátulas de siempre).
- Mantener Select + Start 2 s vuelve a cerrar Steam con el cliente nuevo de 64 bits (no lo
  detectaba).

## 1.9.1 — 2026-11-18
- Menú rápido: «Modo reposo» pasa a ser «Suspender» (el equipo se suspende; se despierta con
  el botón de encendido). El reposo sigue disponible manteniendo Home 2 s.
- El usuario por defecto es siempre `player1` (instalador, desinstalador, servicio de botones,
  Switch, Steam y README).

## 1.9.0 — 2026-11-18
- Equipos con batería: Ajustes → «Suspender automático» (antes «Reposo automático»). Tras el
  tiempo sin uso el equipo se suspende de verdad en vez de solo apagar la pantalla, que gastaba
  mucha batería. Se despierta con el botón de encendido y el juego sigue donde quedó. En equipos
  sin batería (NUC) sigue siendo el reposo de antes.
- El tiempo suspendido (automático o desde el menú) ya no cuenta como tiempo jugado.
- Opciones de energía: se quitó «Reposo» (queda en el menú rápido y manteniendo Home 2 s).
- Instalador: al actualizar, usa el mismo usuario de la instalación anterior (antes, si no se
  indicaba ARCADIA_USUARIO, volvía a «retro» y la interfaz quedaba sin juegos).

## 1.8.2 — 2026-11-18
- El menú rápido se abre manteniendo + (Start) 1,5 segundos.

## 1.8.1 — 2026-11-18
- El menú rápido se abre manteniendo + (Start) 1 segundo (antes 3).

## 1.8.0 — 2026-11-18
- Menú rápido: mantener + (Start) 3 s, o tocar la hora/iconos de estado, abre un panel que entra
  desde la derecha con volumen y brillo (barras; también se arrastran con el dedo), Wi-Fi y
  Bluetooth (interruptores), modo reposo, hora y batería. El + corto (Opciones) ahora actúa al
  soltarlo. Brillo con `arcadia-brillo` (sudo); en pantallas sin control de brillo no aparece.

## 1.7.1 — 2026-11-18
- Reposo automático (Ajustes → Reposo automático: nunca, 5, 10, 15, 30 o 60 min; 15 por defecto):
  si nadie usa mandos, pantalla táctil, teclado ni ratón, se pausa el juego y se apaga la
  pantalla. Funciona también dentro de los juegos; el temblor de un stick suelto no cuenta.

## 1.7.0 — 2026-11-18
- Iconos de consolas rediseñados (`arcadia/iconos_consola.py`): ilustraciones a color con caras
  en relieve, pantallas con brillo, puertos, botones y LEDs, y sombra difuminada.
- Batería en la barra superior para equipos que la tienen (porcentaje e icono; verde con rayo al
  cargar, rojo con 15 % o menos). Se ignoran las baterías de mandos y auriculares.
- Corrección: el servicio arcadia-botones llamaba a `runuser` sin ruta completa y fallaba
  (afectaba al volumen y a cerrar Steam con Select + Start).

## 1.6.4 — 2026-11-18
- Botones físicos de volumen (Legion Go S, portátiles, teclados multimedia): suben/bajan de a 5 %
  y silencian, también dentro de los juegos y de Steam. Los atiende el servicio arcadia-botones
  (wpctl/PipeWire) y la interfaz muestra un indicador con el nivel.

## 1.6.3 — 2026-11-18
- Panel web: el nombre del equipo (hostname) aparece al centro de la cabecera y en el título
  de la pestaña, para distinguir cada máquina.

## 1.6.2 — 2026-11-18
- RetroArch reconoce el mando integrado de la Lenovo Legion Go S: perfil de autoconfiguración
  propio (`data/autoconfig/udev/Legion Go S.cfg`), que el instalador y `arcadia-nucleos`
  copian a la carpeta de RetroArch.

## 1.6.1 — 2026-11-18
- Switch: Vulkan automáticamente con gráficos AMD/NVIDIA (OpenGL con Intel).
- Migración del Wi-Fi a NetworkManager: ahora baja la interfaz y detiene el wpa_supplicant y
  el cliente DHCP de ifupdown antes de quitarla, y solo da por buena la migración si
  NetworkManager quedó conectado (antes podía quedar a medias y sin red al reiniciar).

## 1.6.0 — 2026-11-18
- Steam en modo juego (interfaz de la Steam Deck, `steam -gamepadui`): nuevo icono «Steam» en el
  inicio. Arcadia se cierra mientras Steam está abierto y vuelve sola al salir de Steam
  (Apagar → Salir de Steam, o mantener Select + Start 2 s). Incluye Remote Play para jugar
  en el NUC juegos que corren en otro PC (decodificación H.264 por hardware vía VA-API).
- `arcadia-steam-instalar` (root): activa contrib/non-free e i386, instala Steam, drivers de
  32 bits y VA-API, y crea `SteamLibrary` en el disco de ROMs.
- Gestor de ventanas mínimo (matchbox) solo mientras corren Steam o Ryubing, para que abran
  a pantalla completa sin bordes.

## 1.5.0 — 2026-11-18
- Soporte de pantalla táctil (y ratón) en toda la interfaz: tocar para elegir/abrir (en los
  juegos, el primer toque selecciona y el segundo inicia), mantener presionado para las opciones
  del juego, deslizar para desplazar filas, rejillas y listas, y tocar las ayudas de la barra
  inferior (Ⓑ Volver, ⊕ Opciones, Ⓧ Favorito…) como si fueran botones. Pestañas, L/R, avatares,
  teclado en pantalla y diálogos (tocar fuera = cerrar) también responden al toque.

## 1.4.0 — 2026-11-18
- Nintendo Switch (experimental) con Ryubing, programa aparte instalado con `arcadia-switch`
  en /opt/ryujinx. Se abre en pantalla completa con OpenGL, en español y con el mando como
  jugador 1 (botones en posición Nintendo). Select + Start cierra el juego y Home 2 s lo pone
  en reposo, igual que en las demás consolas. Las claves (prod.keys de la Switch propia) se
  suben en la sección BIOS del panel web. Formato Normal/Estirada también se aplica.

## 1.3.0 — 2026-11-18
- Nuevas consolas (experimentales, exigentes para equipos modestos): PlayStation 2 (núcleo PCSX2,
  necesita BIOS de PS2 en ~/bios/pcsx2/bios; el panel web las ubica solas) y Nintendo 3DS
  (núcleo Citra, juegos descifrados). Con icono, carátulas y la etiqueta «experimental».

## 1.2.7 — 2026-11-18
- Ajustes → Formato de la hora: 24 horas o 12 horas (AM/PM) para el reloj de la barra superior.

## 1.2.6 — 2026-11-18
- Opciones del juego (botón +): «Pantalla: Normal/Estirada» para elegir el formato de ese juego;
  se recuerda por juego y, si no se elige, se usa el de Ajustes.

## 1.2.5 — 2026-11-18
- Ajustes → Imagen → Formato de pantalla: Normal (proporción original con franjas negras)
  o Estirada (16:9, llena los televisores panorámicos).

## 1.2.4 — 2026-11-18
- Consolas: cada mosaico muestra una silueta propia de la consola (dibujo genérico suavizado,
  sin logos oficiales) manteniendo fabricante, año, nombre y cantidad de juegos.
- Las ROMs pueden vivir en un disco aparte montado en ~/roms (entrada «arcadia-roms» en fstab, con nofail).

## 1.2.3 — 2026-11-17
- Gráficos del sistema suavizados (dibujo 4x reducido y en caché): iconos del menú (rediseñados:
  engranaje, globo, encendido, mando), anillos y marcos de selección (transición suave de color),
  botones A/B/X/+, insignia de favorito, diálogos con sombra, teclado en pantalla, avisos, rueda de carga.
- Corregido el icono Wi-Fi cortado en la barra superior; las listas de redes usan el mismo icono.

## 1.2.2 — 2026-11-17
- Barra superior: icono de Bluetooth (brillante con un dispositivo conectado, atenuado si solo
  está encendido, oculto si está apagado) e icono Wi-Fi en abanico con la intensidad de señal
  (o icono de cable con ethernet). El estado se consulta en segundo plano cada 6 s.

## 1.2.1 — 2026-11-17
- Avatares rediseñados: bordes suavizados (dibujo 4x reducido), degradado, brillo, sombra y
  detalles recortados; 16 iconos (nuevos: cohete, planeta, mando, flor, alien, dado) y 16 colores.
- Salir de un juego (Select + Start) ya no guarda ni carga el estado automáticamente.

## 1.2.0 — 2026-11-17
- Filtros de imagen (shaders GLSL de libretro): Automático, Televisor CRT, Pantalla LCD
  (con color de cada portátil), Líneas de escaneo, Píxeles nítidos, Suavizado HD (xBRZ), Sin filtro.
- Resolución interna 3D (Nativa/2x/3x) para N64, Dreamcast y PSP.
- Ajustes ahora es una pantalla completa con los valores actuales a la derecha.
- Panel web: consolas desplegadas, selección múltiple y «Borrar seleccionados»; al borrar un
  .cue/.gdi/.m3u se borran también sus pistas.
- Red: NetworkManager usa siempre la MAC real y sin ahorro de energía del Wi-Fi.

## 1.1.0 — 2026-11-17
- Perfiles de usuario: nombre, icono y color; cada perfil guarda sus favoritos, sus juegos
  recientes y el tiempo jugado de cada ROM (Ajustes → Perfiles, o subiendo a los avatares).
- Reposo: mantener Home 2 s (también dentro de un juego) pausa todo y apaga la pantalla;
  cualquier botón del mando continúa. Servicio arcadia-botones. El tiempo en reposo no cuenta como jugado.
- Opciones de energía: Reposo y Suspender.
- Ajustes → Wi-Fi (buscar, conectar con teclado en pantalla, olvidar) y Bluetooth
  (buscar, emparejar mandos/auriculares, conectar, olvidar). Migración del Wi-Fi de ifupdown
  a NetworkManager con vuelta atrás automática.
- Carátulas automáticas desde libretro-thumbnails con índice y resultados en SQLite;
  el panel web las busca al subir juegos. Las cajas no cuadradas se muestran enteras.
- Teclado en pantalla y guía «Controles del mando». El equipo responde como <nombre>.local.

## 1.0.1 — 2026-11-17
- Arranque: espera a que la tarjeta gráfica esté lista y reintenta iniciar la interfaz
  (en el NUC Xorg arrancaba antes de que /dev/dri/card0 tuviera permisos).

## 1.0.0 — 2026-11-17
- Primera versión: interfaz estilo consola moderna (fila de juegos recientes, iconos redondos,
  biblioteca con pestañas por consola, favoritos, tema oscuro/claro, sonidos).
- 22 consolas con RetroArch + núcleos libretro descargados del buildbot oficial.
- Panel web en el puerto 8080 para subir ROMs, BIOS y carátulas.
- Inicio automático en tty1, apagar/reiniciar desde la interfaz, continuar partida automáticamente.
