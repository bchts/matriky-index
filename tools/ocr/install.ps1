# Instalace čtení knih doladěnými modely na Windows: prostředí Pythonu s krakenem a TužkouOCR, startovní model
# a kontrola. Spouštět v PowerShellu z kořene klonu matriky-index:
#   powershell -ExecutionPolicy Bypass -File tools\ocr\install.ps1
# Pracovní kořen je %USERPROFILE%\matriky-ocr (jinak proměnná OCR_PRACE); prostředí je v <kořen>\venv.
$ErrorActionPreference = "Stop"
$Koren = if ($env:OCR_PRACE) { $env:OCR_PRACE } else { Join-Path $env:USERPROFILE "matriky-ocr" }
$ModelUrl = "https://zenodo.org/records/21788405/files/small.safetensors?download=1"
$Skripty = $PSScriptRoot

$Py = $null
if (Get-Command py -ErrorAction SilentlyContinue) {
    & py -3.12 -c "import sys" 2>$null
    if ($LASTEXITCODE -eq 0) { $Py = @("py", "-3.12") }
}
if (-not $Py -and (Get-Command python -ErrorAction SilentlyContinue)) {
    & python -c "import sys; sys.exit(0 if sys.version_info[:2] == (3, 12) else 1)" 2>$null
    if ($LASTEXITCODE -eq 0) { $Py = @("python") }
}
if (-not $Py) {
    Write-Host "Chybí Python 3.12. Nainstalujte ho a spusťte skript znovu:"
    Write-Host "  winget install Python.Python.3.12"
    Write-Host "  (nebo instalátor z https://www.python.org/downloads/ se zaškrtnutým 'Add python.exe to PATH')"
    exit 1
}

New-Item -ItemType Directory -Force (Join-Path $Koren "modely") | Out-Null
$Venv = Join-Path $Koren "venv"
$VPy = Join-Path $Venv "Scripts\python.exe"
if (-not (Test-Path $VPy)) {
    $exe = $Py[0]; $rest = @($Py | Select-Object -Skip 1)
    & $exe @rest -m venv $Venv
    if ($LASTEXITCODE -ne 0) { throw "venv se nepodařilo vytvořit" }
}
& $VPy -m pip install --upgrade pip
& $VPy -m pip install -r (Join-Path $Skripty "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "instalace balíků selhala" }

$Model = Join-Path $Koren "modely\start.safetensors"
if (-not (Test-Path $Model)) {
    Invoke-WebRequest -Uri $ModelUrl -OutFile $Model
}

$VsWhere = Join-Path ${env:ProgramFiles(x86)} "Microsoft Visual Studio\Installer\vswhere.exe"
$Prekladac = $false
if (Test-Path $VsWhere) {
    $cesta = & $VsWhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    $Prekladac = [bool]$cesta
}
if (-not $Prekladac) {
    Write-Host "Chybí překladač C++ (potřeba jen pro trénink, čtení půjde i bez něj). Instalace (několik GB):"
    Write-Host '  winget install Microsoft.VisualStudio.2022.BuildTools --override "--quiet --wait --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"'
}

$env:OCR_PRACE = $Koren
& $VPy (Join-Path $Skripty "ocr.py") over
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host ""
Write-Host "Hotovo. Příkazy spouštějte takto:  $VPy tools\ocr\ocr.py --help"
