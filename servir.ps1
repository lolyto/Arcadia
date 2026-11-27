# Empaqueta Arcadia y lo sirve por HTTP en la red local para instalarlo en el NUC.
#   En el NUC (como root):  wget -qO- http://<IP-de-este-PC>:8010/instalar.sh | bash
param([int]$Puerto = 8010)

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
& (Join-Path $root 'build.ps1')
$dist = [IO.Path]::GetFullPath((Join-Path $root 'dist'))

$listener = New-Object Net.Sockets.TcpListener([Net.IPAddress]::Any, $Puerto)
try {
    $listener.Start()
} catch {
    Write-Host "El puerto $Puerto ya está en uso: probablemente el servidor ya está abierto en otra ventana." -ForegroundColor Yellow
    Write-Host "Ese servidor ya entrega el paquete recién generado; no hace falta abrir otro."
    exit 1
}
$ips = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } |
    ForEach-Object { $_.IPAddress }
Write-Host ""
Write-Host "Sirviendo Arcadia en el puerto $Puerto. En el NUC, como root, ejecuta (con la IP de este PC en tu red):" -ForegroundColor Cyan
foreach ($a in $ips) { Write-Host "    wget -qO- http://${a}:$Puerto/instalar.sh | bash" -ForegroundColor Yellow }
Write-Host "Si Windows pregunta por el firewall, permite el acceso en redes privadas."
Write-Host "Pulsa Ctrl+C aquí para detener el servidor."
try {
    while ($true) {
        $client = $listener.AcceptTcpClient()
        try {
            $stream = $client.GetStream()
            $reader = New-Object IO.StreamReader($stream)
            $line = $reader.ReadLine()
            $reqHost = $null
            while ($true) {
                $h = $reader.ReadLine()
                if ($h -eq $null -or $h -eq '') { break }
                if ($h -match '^Host:\s*([A-Za-z0-9.\-]+(:\d+)?)\s*$') { $reqHost = $Matches[1] }
            }
            $path = '/'
            if ($line -match '^GET\s+(\S+)') { $path = [Uri]::UnescapeDataString($Matches[1]) }
            $full = [IO.Path]::GetFullPath((Join-Path $dist ($path.TrimStart('/') -replace '/', '\')))
            if ($full.StartsWith($dist) -and (Test-Path $full -PathType Leaf)) {
                $bytes = [IO.File]::ReadAllBytes($full)
                $status = '200 OK'
                # instalar.sh descarga el paquete de la misma dirección con la que se pidió
                if ($path -eq '/instalar.sh' -and $reqHost) {
                    if ($reqHost -notmatch ':\d+$') { $reqHost = "${reqHost}:80" }
                    $txt = [Text.Encoding]::UTF8.GetString($bytes).Replace('${ARCADIA_HOST:-192.168.1.2:8010}', "`${ARCADIA_HOST:-$reqHost}")
                    $bytes = (New-Object Text.UTF8Encoding $false).GetBytes($txt)
                }
            } else {
                $bytes = [Text.Encoding]::UTF8.GetBytes("No encontrado: $path")
                $status = '404 Not Found'
            }
            $hdr = "HTTP/1.0 $status`r`nContent-Type: application/octet-stream`r`nContent-Length: $($bytes.Length)`r`nConnection: close`r`n`r`n"
            $hb = [Text.Encoding]::ASCII.GetBytes($hdr)
            $stream.Write($hb, 0, $hb.Length)
            $stream.Write($bytes, 0, $bytes.Length)
            $stream.Flush()
            Write-Host "$(Get-Date -Format HH:mm:ss)  $status  $path"
        } catch {
            Write-Warning $_
        } finally {
            $client.Close()
        }
    }
} finally {
    $listener.Stop()
}
