#!/bin/bash
# Desinstala Arcadia. Conserva el usuario, los juegos, BIOS y partidas guardadas.
set -e
USUARIO="${ARCADIA_USUARIO:-player1}"
[ "$(id -u)" -eq 0 ] || { echo "Ejecuta como root."; exit 1; }
HOME_U=$(getent passwd "$USUARIO" | cut -d: -f6)

systemctl disable --now arcadia-web.service arcadia-botones.service arcadia-despertar.service arcadia-revertir.path 2>/dev/null || true
rm -f /etc/systemd/system/arcadia-revertir.path /etc/systemd/system/arcadia-revertir.service
rm -rf /opt/arcadia.anterior
rm -f /etc/systemd/system/arcadia-web.service /etc/systemd/system/arcadia-botones.service \
      /etc/systemd/system/arcadia-despertar.service /etc/udev/rules.d/99-arcadia-despertar.rules \
      /etc/udev/rules.d/70-arcadia-mandos.rules
rm -f /etc/systemd/system/getty@tty1.service.d/arcadia.conf
rm -f /etc/sudoers.d/arcadia
if [ -f /etc/default/grub.d/arcadia-ryzenadj.cfg ]; then  # ryzenadj y el kernel de backports se quedan
    rm -f /etc/default/grub.d/arcadia-ryzenadj.cfg
    update-grub >/dev/null 2>&1 || true
fi
if [ -f /etc/modprobe.d/arcadia-gpu.conf ]; then
    rm -f /etc/modprobe.d/arcadia-gpu.conf
    update-initramfs -u >/dev/null 2>&1 || true
fi
systemctl --global unmask xdg-desktop-portal.service xdg-desktop-portal-gtk.service >/dev/null 2>&1 || true
rm -rf /var/lib/arcadia
systemctl daemon-reload
for b in arcadia arcadia-web arcadia-sesion arcadia-nucleos arcadia-migrar-wifi arcadia-switch arcadia-fritchii arcadia-switch-caratulas arcadia-con-wm \
         arcadia-steam arcadia-steam-instalar arcadia-brillo arcadia-navegador arcadia-pantallas arcadia-ryzenadj-instalar \
         arcadia-steam-juego arcadia-mangoapp-instalar arcadia-rpcs3; do rm -f "/usr/local/bin/$b"; done
for b in steamos-session-select steamos-update; do
    [ "$(readlink "/usr/local/bin/$b")" = "/opt/arcadia/bin/$b" ] && rm -f "/usr/local/bin/$b"
done
rm -rf /opt/arcadia
[ -n "$HOME_U" ] && [ -f "$HOME_U/.bash_profile" ] && sed -i '/# >>> arcadia >>>/,/# <<< arcadia <<</d' "$HOME_U/.bash_profile"
echo "Arcadia desinstalada. Tus juegos siguen en $HOME_U/roms"
