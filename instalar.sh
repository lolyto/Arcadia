#!/bin/bash
# Descarga la última versión publicada de Arcadia en GitHub y la instala.
# En el equipo, como root:
#   wget -qO- https://raw.githubusercontent.com/lolyto/Arcadia/main/instalar.sh | bash
set -e
URL="https://github.com/lolyto/Arcadia/releases/latest/download/arcadia.tar.gz"
cd /tmp
echo "Descargando Arcadia desde GitHub ..."
if ! wget -q --timeout=30 --tries=3 "$URL" -O arcadia.tar.gz; then
    echo "No se pudo descargar $URL"
    echo "Comprueba que el equipo tiene internet (ping github.com)."
    exit 1
fi
rm -rf /tmp/arcadia
tar xzf arcadia.tar.gz
bash /tmp/arcadia/install.sh
echo "Listo. Reinicia el equipo con: reboot"
