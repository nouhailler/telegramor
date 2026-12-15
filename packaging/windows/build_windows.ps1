# Construit dist\Telegramor-<version>-windows-x64.zip (dossier autonome, sans installation).
# Utilisation, depuis la racine du dépôt, dans PowerShell avec Python 3.11+ :
#   py -m pip install -r packaging\windows\requirements-windows.txt
#   powershell -ExecutionPolicy Bypass -File packaging\windows\build_windows.ps1
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..\..")

$version = (Select-String -Path app\main_window.py -Pattern '^APP_VERSION = "(.*)"').Matches[0].Groups[1].Value
if ($version -notmatch '^\d+\.\d+\.\d+$') { $version = "$version.0" }

python packaging\windows\make_icon.py
if ($LASTEXITCODE -ne 0) { throw "icône" }
python -m PyInstaller --noconfirm --clean --distpath build\windows\dist --workpath build\windows\work `
    packaging\windows\telegramor.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller" }

$app = "build\windows\dist\Telegramor"
Copy-Item README.md "$app\LISEZMOI.md"
Copy-Item packaging\windows\LISEZMOI-WINDOWS.txt "$app\LISEZMOI-WINDOWS.txt"

New-Item -ItemType Directory -Force dist | Out-Null
$zip = "dist\Telegramor-$version-windows-x64.zip"
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path $app -DestinationPath $zip
$hash = (Get-FileHash $zip -Algorithm SHA256).Hash.ToLower()
"$hash  $(Split-Path $zip -Leaf)" | Out-File -Encoding ascii "$zip.sha256"
Write-Host "Construit : $zip ($([math]::Round((Get-Item $zip).Length / 1MB, 1)) Mo), SHA-256 $hash"
