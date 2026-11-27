# Empaqueta Arcadia en dist\arcadia.tar.gz (con finales de línea de Linux)
# y crea dist\instalar.sh para instalarlo desde el NUC.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$dist = Join-Path $root 'dist'
$stage = Join-Path $env:TEMP 'arcadia-build'
$pkg = Join-Path $stage 'arcadia'

if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
New-Item -ItemType Directory -Force $pkg | Out-Null
New-Item -ItemType Directory -Force $dist | Out-Null

foreach ($item in 'arcadia', 'bin', 'data', 'system', 'install.sh', 'uninstall.sh', 'README.md', 'CHANGES.md') {
    Copy-Item -Recurse (Join-Path $root $item) $pkg
}
Get-ChildItem $pkg -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force

# Linux necesita finales de línea LF en los scripts y archivos de texto.
$utf8 = New-Object Text.UTF8Encoding($false)
Get-ChildItem $pkg -Recurse -File | Where-Object { $_.Extension -notin '.png', '.jpg' } | ForEach-Object {
    $text = [IO.File]::ReadAllText($_.FullName)
    if ($text.Contains("`r")) { [IO.File]::WriteAllText($_.FullName, ($text -replace "`r`n", "`n"), $utf8) }
}

$out = Join-Path $dist 'arcadia.tar.gz'
if (Test-Path $out) { Remove-Item $out }
tar -czf $out -C $stage arcadia
if ($LASTEXITCODE -ne 0) { throw 'tar falló' }

$bootstrap = @'
#!/bin/bash
# Descarga e instala Arcadia desde el servidor de Windows.
set -e
HOST="${ARCADIA_HOST:-192.168.1.2:8010}"
cd /tmp
echo "Descargando Arcadia desde http://$HOST ..."
if ! wget -q --timeout=20 --tries=2 "http://$HOST/arcadia.tar.gz" -O arcadia.tar.gz; then
    echo "No se pudo descargar desde http://$HOST"
    echo "Comprueba que servir.ps1 está abierto en Windows y que el firewall permite el puerto."
    exit 1
fi
rm -rf /tmp/arcadia
tar xzf arcadia.tar.gz
bash /tmp/arcadia/install.sh
'@
[IO.File]::WriteAllText((Join-Path $dist 'instalar.sh'), ($bootstrap -replace "`r`n", "`n"), $utf8)
Remove-Item -Recurse -Force $stage
Write-Host "Paquete listo: $out"
