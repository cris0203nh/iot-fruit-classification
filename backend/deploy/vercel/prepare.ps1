param(
    [string]$Destination = "D:\proyectos\agroscan-api-vercel"
)

$ErrorActionPreference = "Stop"

$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..")).Path

New-Item -ItemType Directory -Force $Destination | Out-Null

$files = git -C $root ls-files -- backend/app vision

foreach ($file in $files) {
    if ($file -notmatch '\.py$') {
        continue
    }

    $relative = $file -replace '^backend/', ''
    $target = Join-Path $Destination $relative

    New-Item -ItemType Directory -Force (Split-Path $target) | Out-Null

    Copy-Item (Join-Path $root $file) $target -Force
}

Copy-Item "$root\backend\app\services\onnx_vision.py" "$Destination\app\services\onnx_vision.py" -Force

New-Item -ItemType Directory -Force "$Destination\cloud_models\vision" | Out-Null

Copy-Item "$root\backend\cloud_models\vision\yoloe-26n-seg.onnx" "$Destination\cloud_models\vision\" -Force

Copy-Item "$root\backend\cloud_models\ag055_v2" "$Destination\cloud_models\" -Recurse -Force

foreach ($file in @("main.py", "requirements.txt", ".python-version", ".vercelignore")) {
    Copy-Item (Join-Path $PSScriptRoot $file) (Join-Path $Destination $file) -Force
}

Write-Host "BACKEND CLOUD PREPARADO CORRECTAMENTE"
