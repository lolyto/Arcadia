#!/bin/bash
# Instala Arcadia en Debian 13 (instalaciÃ³n mÃ­nima, sin escritorio). Ejecutar como root.
# Convierte el equipo en una consola: arranca directo en la interfaz de juegos.
set -e
# Usuario: el indicado, o el de una instalaciÃ³n anterior (al actualizar), o Â«player1Â».
ANTERIOR=$(sed -n 's/.*--autologin \([^ ]*\).*/\1/p' /etc/systemd/system/getty@tty1.service.d/arcadia.conf 2>/dev/null | head -1)
USUARIO="${ARCADIA_USUARIO:-${ANTERIOR:-player1}}"
ORIGEN="$(cd "$(dirname "$0")" && pwd)"
DESTINO=/opt/arcadia

if [ "$(id -u)" -ne 0 ]; then
    echo "Ejecuta este instalador como root."; exit 1
fi

paso() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }

paso "Instalando paquetes"
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends \
    xserver-xorg xinit xauth x11-xserver-utils libpam-systemd dbus-user-session \
    libgl1-mesa-dri mesa-vulkan-drivers \
    retroarch python3 python3-pygame \
    pipewire pipewire-pulse pipewire-alsa wireplumber alsa-utils \
    fonts-noto-core fonts-dejavu-core \
    network-manager avahi-daemon libnss-mdns python3-evdev bluez matchbox-window-manager \
    wget unzip ca-certificates sudo
# Opcionales (pueden no existir segÃºn los repositorios configurados)
# Arcadia Navegador: motor WebKitGTK; python3-xlib (puntero con el mando) y python3-tk (teclado)
apt-get install -y --no-install-recommends python3-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.1 python3-xlib python3-tk xinput \
    && echo "  + navegador (WebKitGTK)" || echo "  - navegador (WebKitGTK no disponible)"
# Video y audio en el navegador (YouTube, etc.): H.264/AAC (libav), VP9/AV1 y salida de sonido a PipeWire
apt-get install -y --no-install-recommends gstreamer1.0-libav gstreamer1.0-plugins-good gstreamer1.0-plugins-bad \
    gstreamer1.0-pipewire gstreamer1.0-pulseaudio gstreamer1.0-alsa gstreamer1.0-gl gstreamer1.0-tools \
    && echo "  + códecs de video del navegador" || echo "  - códecs de video del navegador (no disponibles)"
for p in firmware-misc-nonfree firmware-intel-sound firmware-iwlwifi intel-media-va-driver; do
    apt-get install -y --no-install-recommends "$p" >/dev/null 2>&1 && echo "  + $p" || echo "  - $p (omitido)"
done

paso "Usuario '$USUARIO'"
if ! id "$USUARIO" >/dev/null 2>&1; then
    useradd -m -s /bin/bash -c "Arcadia" "$USUARIO"
fi
# systemd-journal: el panel web incluye los registros de los servicios en «Descargar registros»
for g in audio video input render plugdev bluetooth systemd-journal; do
    if getent group "$g" >/dev/null; then usermod -aG "$g" "$USUARIO"; fi
done
HOME_U=$(getent passwd "$USUARIO" | cut -d: -f6)
como() { runuser -u "$USUARIO" -- env HOME="$HOME_U" "$@"; }

paso "Copiando Arcadia a $DESTINO"
# La versión instalada se conserva en /opt/arcadia.anterior: si la nueva no logra arrancar,
# arcadia-revertir vuelve a ella sola (ver bin/arcadia-sesion).
if [ -d "$DESTINO" ] && [ "$(realpath "$ORIGEN")" != "$(realpath "$DESTINO")" ]; then
    rm -rf "$DESTINO.anterior"
    mv "$DESTINO" "$DESTINO.anterior"
fi
rm -rf "$DESTINO"
mkdir -p "$DESTINO"
# el paquete completo (con install.sh y system/), para poder reinstalarlo al volver atrás
cp -r "$ORIGEN/arcadia" "$ORIGEN/bin" "$ORIGEN/data" "$ORIGEN/system" "$DESTINO/"
cp "$ORIGEN/install.sh" "$ORIGEN/README.md" "$ORIGEN/CHANGES.md" "$ORIGEN/uninstall.sh" "$DESTINO/" 2>/dev/null || true
chmod 755 "$DESTINO"/bin/*
sed "s|@HOME@|$HOME_U|g" "$ORIGEN/data/retroarch-arcadia.cfg" > "$DESTINO/data/retroarch-arcadia.cfg"
for b in arcadia arcadia-web arcadia-sesion arcadia-nucleos arcadia-migrar-wifi arcadia-switch arcadia-fritchii arcadia-switch-caratulas \
         arcadia-con-wm arcadia-steam arcadia-steam-instalar arcadia-brillo arcadia-navegador arcadia-pantallas \
         arcadia-ryzenadj-instalar arcadia-steam-juego arcadia-mangoapp-instalar arcadia-rpcs3 arcadia-hookshot; do
    ln -sf "$DESTINO/bin/$b" "/usr/local/bin/$b"
done
# Lo que Steam en modo juego (-steamos3) espera de SteamOS («Cambiar a escritorio» vuelve a Arcadia)
for b in steamos-session-select steamos-update; do
    [ -e "/usr/bin/$b" ] || ln -sf "$DESTINO/bin/$b" "/usr/local/bin/$b"
done
# gamescope con prioridad alta para su composición (como en SteamOS)
if [ -x /usr/games/gamescope ] && [ -x /usr/sbin/setcap ]; then
    /usr/sbin/setcap 'CAP_SYS_NICE=eip' /usr/games/gamescope 2>/dev/null || true
fi

paso "Carpetas de juegos"
como mkdir -p "$HOME_U/roms" "$HOME_U/bios/dc" "$HOME_U/bios/pcsx2/bios" "$HOME_U/saves" "$HOME_U/states" "$HOME_U/capturas" \
    "$HOME_U/.config/retroarch/cores" "$HOME_U/.cache/arcadia" "$HOME_U/.local/share/arcadia"
for s in $(PYTHONPATH="$DESTINO" python3 -c 'from arcadia.sistemas import SISTEMAS; print(" ".join(s.id for s in SISTEMAS))'); do
    como mkdir -p "$HOME_U/roms/$s/media"
done

paso "Inicio automÃ¡tico en la interfaz"
mkdir -p /etc/systemd/system/getty@tty1.service.d
cat > /etc/systemd/system/getty@tty1.service.d/arcadia.conf <<EOF
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin $USUARIO --noclear %I \$TERM
EOF
PERFIL="$HOME_U/.bash_profile"
touch "$PERFIL"
sed -i '/# >>> arcadia >>>/,/# <<< arcadia <<</d' "$PERFIL"
grep -q '\.profile' "$PERFIL" || sed -i '1i [ -f ~/.profile ] && . ~/.profile' "$PERFIL"
cat >> "$PERFIL" <<'EOF'
# >>> arcadia >>>
if [ -z "$DISPLAY" ] && [ "$(tty)" = /dev/tty1 ]; then
    # Al arrancar, la tarjeta grÃ¡fica puede no estar lista aÃºn: esperar y reintentar.
    intento=0
    while [ $intento -lt 6 ]; do
        intento=$((intento + 1))
        udevadm settle --timeout=10 2>/dev/null
        for i in $(seq 20); do
            [ -r /dev/dri/card0 ] && [ -w /dev/dri/card0 ] && break
            sleep 0.5
        done
        inicio=$(date +%s)
        rm -f "$HOME/.cache/arcadia/salir"
        startx /usr/local/bin/arcadia-sesion -- -nocursor vt1 -keeptty > "$HOME/.cache/arcadia/xorg.log" 2>&1
        # Steam en modo juego: la interfaz se cerró para dejarle la pantalla a gamescope; al salir de
        # Steam se vuelve a abrir Arcadia
        if [ -e "$HOME/.cache/arcadia/modo-juego" ]; then
            juego=$(head -c 32 "$HOME/.cache/arcadia/modo-juego" | tr -cd '0-9')
            rm -f "$HOME/.cache/arcadia/modo-juego"
            /usr/local/bin/arcadia-steam-juego $juego
            intento=0
            continue
        fi
        [ -e "$HOME/.cache/arcadia/salir" ] && break
        [ $(( $(date +%s) - inicio )) -gt 15 ] && break
        sleep 2
    done
    clear
    echo "Saliste de Arcadia. Escribe 'exit' para volver a abrirla."
fi
# <<< arcadia <<<
EOF
chown "$USUARIO": "$PERFIL"

paso "Permisos para apagar y reiniciar desde la interfaz"
cat > /etc/sudoers.d/arcadia <<EOF
$USUARIO ALL=(root) NOPASSWD: /usr/bin/systemctl poweroff, /usr/bin/systemctl reboot, /usr/bin/systemctl suspend, /usr/bin/nmcli, /usr/local/bin/arcadia-brillo
EOF
chmod 440 /etc/sudoers.d/arcadia
visudo -cf /etc/sudoers.d/arcadia >/dev/null || { rm -f /etc/sudoers.d/arcadia; echo "  (sudoers invÃ¡lido, omitido)"; }

paso "Sin portales de escritorio"
# xdg-desktop-portal espera 25 s por cada servicio de escritorio que no hay (GTK/GNOME) y retrasa
# la apertura de los emuladores, Steam y el navegador. Una consola no los necesita.
systemctl --global mask xdg-desktop-portal.service xdg-desktop-portal-gtk.service >/dev/null 2>&1 || true

paso "Panel web (puerto 8080)"
sed -e "s|@USUARIO@|$USUARIO|g" -e "s|@HOME@|$HOME_U|g" "$ORIGEN/system/arcadia-web.service" \
    > /etc/systemd/system/arcadia-web.service
paso "Red (NetworkManager)"
mkdir -p /etc/NetworkManager/conf.d
cp "$ORIGEN/system/NetworkManager-arcadia.conf" /etc/NetworkManager/conf.d/arcadia.conf
systemctl reload NetworkManager 2>/dev/null || true

paso "Botones del mando (reposo con Home)"
sed -e "s|@USUARIO@|$USUARIO|g" "$ORIGEN/system/arcadia-botones.service" \
    > /etc/systemd/system/arcadia-botones.service
# retirado en 1.12.6: arcadia-despertar (1.12.3-1.12.5) cambiaba quÃ© despierta al equipo
if [ -e /etc/systemd/system/arcadia-despertar.service ] || [ -e /etc/udev/rules.d/99-arcadia-despertar.rules ]; then
    systemctl disable arcadia-despertar.service >/dev/null 2>&1 || true
    rm -f /etc/systemd/system/arcadia-despertar.service /etc/udev/rules.d/99-arcadia-despertar.rules
    udevadm control --reload 2>/dev/null || true
fi
paso "Vuelta atrás automática si una actualización no arranca"
for u in arcadia-revertir.path arcadia-revertir.service; do
    sed -e "s|@USUARIO@|$USUARIO|g" -e "s|@HOME@|$HOME_U|g" "$ORIGEN/system/$u" > "/etc/systemd/system/$u"
done
como mkdir -p "$HOME_U/.cache/arcadia/actualizacion"

paso "Mandos: integrados para Steam (hidraw) y compatibles Zikway en modo Xbox"
cp "$ORIGEN/system/70-arcadia-mandos.rules" /etc/udev/rules.d/70-arcadia-mandos.rules
udevadm control --reload 2>/dev/null || true
udevadm trigger --subsystem-match=hidraw 2>/dev/null || true
systemctl daemon-reload
systemctl enable arcadia-web.service arcadia-botones.service arcadia-revertir.path >/dev/null
systemctl restart arcadia-web.service arcadia-botones.service arcadia-revertir.path
systemctl enable --now avahi-daemon >/dev/null 2>&1 || true
systemctl enable --now bluetooth >/dev/null 2>&1 || true

if [ -f /etc/default/grub ] && grep -q '^GRUB_TIMEOUT=5$' /etc/default/grub; then
    paso "Arranque mÃ¡s rÃ¡pido (menÃº de GRUB: 1 segundo)"
    sed -i 's/^GRUB_TIMEOUT=5$/GRUB_TIMEOUT=1/' /etc/default/grub
    update-grub >/dev/null 2>&1 || true
fi

# GPU integrada AMD con poca memoria propia (Legion Go S: 512 MiB): Linux le presta como maximo la
# mitad de la RAM y Switch 2 (Fritchii) se cerraba por falta de memoria de video. Se sube al 75 %.
VRAM_MB=0
for f in /sys/class/drm/card*/device/mem_info_vram_total; do
    [ -f "$f" ] && grep -q 0x1002 "$(dirname "$f")/vendor" 2>/dev/null && VRAM_MB=$(( $(cat "$f") / 1048576 ))
done
if [ "$VRAM_MB" -gt 0 ] && [ "$VRAM_MB" -le 2048 ]; then
    paso "Memoria de video para la GPU integrada (75 % de la RAM)"
    PAGINAS=$(awk '/^MemTotal:/ {printf "%d", $2 * 3 / 4 / 4}' /proc/meminfo)
    CONF="options ttm pages_limit=$PAGINAS"
    if [ "$(cat /etc/modprobe.d/arcadia-gpu.conf 2>/dev/null)" != "$CONF" ]; then
        echo "$CONF" > /etc/modprobe.d/arcadia-gpu.conf
        update-initramfs -u -k all >/dev/null 2>&1 || true
    fi
fi

# Legion Go S: el kernel de Debian 13 (6.12) no trae el control de potencia de Lenovo
# (lenovo-wmi-gamezone, desde 6.17) y la consola queda con pocos vatios. Se instala el de backports.
if grep -qi "Legion Go" /sys/class/dmi/id/product_family 2>/dev/null; then
    paso "Legion Go S: kernel con control de potencia (backports) y ryzenadj"
    if ! grep -rqs trixie-backports /etc/apt/sources.list /etc/apt/sources.list.d/; then
        printf 'Types: deb\nURIs: http://deb.debian.org/debian\nSuites: trixie-backports\nComponents: main contrib non-free non-free-firmware\nSigned-By: /usr/share/keyrings/debian-archive-keyring.gpg\n' \
            > /etc/apt/sources.list.d/arcadia-backports.sources
        apt-get update -qq || true
    fi
    if ! ls /lib/modules/*/kernel/drivers/platform/x86/lenovo/lenovo-wmi-gamezone.ko* >/dev/null 2>&1; then
        DEBIAN_FRONTEND=noninteractive apt-get install -y -q -t trixie-backports linux-image-amd64 >/dev/null \
            || echo "  No se pudo instalar el kernel de backports."
    fi
    /usr/local/bin/arcadia-ryzenadj-instalar || echo "  No se pudo instalar ryzenadj."
fi

paso "Descargando emuladores (nÃºcleos libretro)"
if [ "${ARCADIA_SIN_NUCLEOS:-0}" = 1 ]; then
    echo "  omitido (ARCADIA_SIN_NUCLEOS=1)"
elif ! como /usr/local/bin/arcadia-nucleos; then
    echo "  Algunos nÃºcleos no se descargaron. Reintenta luego con: sudo -u $USUARIO arcadia-nucleos"
fi
# perfiles de mandos propios (tambiÃ©n cuando se omiten los nÃºcleos)
como /opt/arcadia/bin/arcadia-perfiles-mandos

MIGRAR_WIFI=0
if grep -qE '^[[:space:]]*wpa-ssid' /etc/network/interfaces 2>/dev/null; then
    MIGRAR_WIFI=1
fi

IP=$(hostname -I 2>/dev/null | awk '{print $1}')
printf '\n\033[1;32mArcadia %s instalada.\033[0m\n' "$(PYTHONPATH=$DESTINO python3 -c 'from arcadia.version import VERSION; print(VERSION)')"
echo "  Â· Sube tus juegos desde el navegador:  http://${IP:-<ip-del-equipo>}:8080"
echo "  Â· O cÃ³pialos a $HOME_U/roms/<consola>/"
echo "  Â· TambiÃ©n como http://$(hostname).local:8080"
echo "  Â· Reinicia para entrar en la interfaz:  reboot"
if [ "$MIGRAR_WIFI" = 1 ]; then
    echo
    echo "El Wi-Fi se pasarÃ¡ a NetworkManager para poder cambiar de red desde Arcadia."
    echo "La conexiÃ³n puede cortarse unos segundos (si falla, se restaura sola)."
    echo "Registro: /var/log/arcadia-migrar-wifi.log"
    setsid nohup /usr/local/bin/arcadia-migrar-wifi >/dev/null 2>&1 < /dev/null &
fi
