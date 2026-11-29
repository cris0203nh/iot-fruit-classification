$ErrorActionPreference = "Stop"

Set-Location $PSScriptRoot

$archivo = "$env:LOCALAPPDATA\AgroScan\device-token.enc"

if (-not (Test-Path $archivo)) {
    throw "Credencial IoT no configurada"
}

$secure = Get-Content $archivo | ConvertTo-SecureString

$env:AGROSCAN_DEVICE_TOKEN = (
    New-Object System.Net.NetworkCredential("", $secure)
).Password

$env:AGROSCAN_SERIAL_PORT = "COM3"

$env:AGROSCAN_API_URL = "https://agroscan-api-2026.vercel.app/api/iot/measurements"

& "$PSScriptRoot\backend\.venv\Scripts\python.exe" "$PSScriptRoot\backend\serial_bridge.py"
