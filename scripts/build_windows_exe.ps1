$ErrorActionPreference = "Stop"

$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
$Frontend = Join-Path $Root "frontend"
$BuildVenv = Join-Path $Root ".venv-build-win"
$PythonExe = Join-Path $BuildVenv "Scripts\python.exe"
$BundledPythonInstaller = Join-Path $Root "installers\python-3.12-amd64.exe"
$AppName = "房价整理工作台"
$PackageName = "房价整理工作台-Windows-免安装"
$PackageRoot = Join-Path $Root "dist\$PackageName"
$ZipPath = Join-Path $Root "dist\$PackageName.zip"

$TotalSteps = 6
$script:StepIndex = 0

function Start-BuildStep($Description) {
    $script:StepIndex += 1
    Write-Host ""
    Write-Host "============================================================"
    Write-Host "[$script:StepIndex/$TotalSteps] $Description"
    Write-Host "Time: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
    Write-Host "============================================================"
}

function Run-Step($Description, $Command) {
    Start-BuildStep $Description
    & $Command
    if ($LASTEXITCODE -ne 0) {
        throw "$Description failed"
    }
}

Set-Location $Root

Start-BuildStep "Check Python"
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    if (Test-Path $BundledPythonInstaller) {
        Write-Host "Python not found. Installing bundled Python for current user..."
        & $BundledPythonInstaller /quiet InstallAllUsers=0 PrependPath=1 Include_launcher=1 Include_pip=1 Include_tcltk=1
        if ($LASTEXITCODE -ne 0) {
            throw "Install bundled Python for current user failed"
        }
        $UserPython = Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"
        if (Test-Path $UserPython) {
            $env:Path = "$(Split-Path $UserPython);$env:Path"
        }
    } else {
        throw "Builder machine needs Python 3.10+ installed, or installers\python-3.12-amd64.exe must be included."
    }
} else {
    Write-Host "Python command found."
}

$PythonCommand = Get-Command python -ErrorAction SilentlyContinue
if (-not $PythonCommand) {
    throw "Python installation did not finish correctly."
}

$VersionCheck = python -c "import sys; print(sys.version); raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
if ($LASTEXITCODE -ne 0) {
    throw "Builder machine needs Python 3.10+ installed."
}

$FrontendDist = Join-Path $Frontend "dist\index.html"
if (Test-Path $FrontendDist) {
    Start-BuildStep "Use bundled frontend build"
    Write-Host "Found frontend\dist. Node.js is not needed."
} else {
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
        throw "Builder machine needs Node.js/npm because frontend\dist is missing."
    }

    Run-Step "Build frontend" {
        Set-Location $Frontend
        if (-not (Test-Path "node_modules")) {
            npm install
            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        }
        npm run build
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        Set-Location $Root
    }
}

if (-not (Test-Path $PythonExe)) {
    Run-Step "Create build virtual environment" {
        python -m venv $BuildVenv
    }
} else {
    Start-BuildStep "Reuse build virtual environment"
    Write-Host "Found existing .venv-build-win."
}

Run-Step "Install Python package dependencies" {
    & $PythonExe -m pip install --upgrade pip setuptools wheel
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & $PythonExe -m pip install -e ".[gui]" pyinstaller
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

$PyinstallerArgs = @(
    "--noconfirm",
    "--clean",
    "--onedir",
    "--windowed",
    "--name", $AppName,
    "--add-data", "frontend\dist;frontend\dist",
    "--add-data", "assets;assets",
    "--collect-all", "webview",
    "src\house_price_tool\frozen_main.py"
)

Run-Step "Build Windows app with PyInstaller" {
    & $PythonExe -m PyInstaller @PyinstallerArgs
}

Start-BuildStep "Create final portable zip"
if (Test-Path $PackageRoot) {
    Remove-Item $PackageRoot -Recurse -Force
}
New-Item -ItemType Directory -Path $PackageRoot | Out-Null

Copy-Item (Join-Path $Root "dist\$AppName\*") $PackageRoot -Recurse
New-Item -ItemType Directory -Path (Join-Path $PackageRoot "outputs") -Force | Out-Null
Copy-Item (Join-Path $Root "README-Windows-免安装.md") $PackageRoot

if (Test-Path $ZipPath) {
    Remove-Item $ZipPath -Force
}
Compress-Archive -Path $PackageRoot -DestinationPath $ZipPath -Force

Write-Host ""
Write-Host "============================================================"
Write-Host "DONE"
Write-Host "Final zip:"
Write-Host $ZipPath
Write-Host "Send this zip to the Windows user. They only need to unzip it and double-click $AppName.exe."
Write-Host "============================================================"
