# ABYSS CLIENT - Windows EXE builder
# Compatible with Windows PowerShell 5.1 and PowerShell 7.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$LogPath = Join-Path $ProjectRoot 'ABYSS-Build.log'
$BuildRoot = Join-Path $env:TEMP ("ABYSS-Build-" + [guid]::NewGuid().ToString('N'))
$VenvRoot = Join-Path $BuildRoot 'venv'
$VenvPython = Join-Path $VenvRoot 'Scripts\python.exe'
$DistRoot = Join-Path $ProjectRoot 'dist'
$SourceIconPath = Join-Path $ProjectRoot 'abyss_icon.png'
$IconPath = Join-Path $BuildRoot 'abyss_icon.ico'
$LogoPath = Join-Path $ProjectRoot 'abyss_logo.png'
$HeroPath = Join-Path $ProjectRoot 'abyss_hero.png'
$WorkRoot = Join-Path $BuildRoot 'work'
$SpecRoot = Join-Path $BuildRoot 'spec'
$BuildSucceeded = $false

try {
    Start-Transcript -Path $LogPath -Force | Out-Null
    Write-Host ''
    Write-Host ' ABYSS CLIENT - WINDOWS EXE BUILDER' -ForegroundColor Cyan
    Write-Host ' ----------------------------------' -ForegroundColor DarkCyan
    Write-Host "Project folder: $ProjectRoot"
    Write-Host "Build log:      $LogPath"

    if ($env:OS -ne 'Windows_NT') {
        throw 'This builder must be run on Windows.'
    }

    # Prefer the Python 3.11 launcher, then fall back to python.exe on PATH.
    $PythonCommand = $null
    $PythonPrefix = @()
    $PyLauncher = Get-Command 'py.exe' -ErrorAction SilentlyContinue
    if ($PyLauncher) {
        & $PyLauncher.Source -3.11 --version *> $null
        if ($LASTEXITCODE -eq 0) {
            $PythonCommand = $PyLauncher.Source
            $PythonPrefix = @('-3.11')
        }
    }

    if (-not $PythonCommand) {
        $Python = Get-Command 'python.exe' -ErrorAction SilentlyContinue
        if (-not $Python) { $Python = Get-Command 'python' -ErrorAction SilentlyContinue }
        if (-not $Python) {
            throw 'Python was not found. Install 64-bit Python 3.11 from python.org, enable Add Python to PATH, then run this script again.'
        }
        $PythonCommand = $Python.Source
        $VersionOutput = & $PythonCommand --version 2>&1 | Out-String
        if ($VersionOutput -notmatch 'Python\s+(\d+)\.(\d+)') {
            throw "Could not read the Python version. Command output: $VersionOutput"
        }
        $Major = [int]$Matches[1]
        $Minor = [int]$Matches[2]
        if (($Major -lt 3) -or (($Major -eq 3) -and ($Minor -lt 10))) {
            throw "Python 3.10 or newer is required. Found: $VersionOutput"
        }
    }

    $VersionArgs = $PythonPrefix + @('--version')
    $DetectedVersion = & $PythonCommand @VersionArgs 2>&1 | Out-String
    Write-Host "Using $($DetectedVersion.Trim())"

    Write-Host '[1/4] Creating an isolated build environment...' -ForegroundColor Cyan
    New-Item -ItemType Directory -Path $BuildRoot -Force | Out-Null
    $VenvArgs = $PythonPrefix + @('-m', 'venv', $VenvRoot)
    & $PythonCommand @VenvArgs
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $VenvPython)) {
        throw 'Could not create the temporary Python build environment.'
    }

    Write-Host '[2/4] Installing PyInstaller...' -ForegroundColor Cyan
    & $VenvPython -m pip install --upgrade pip pyinstaller pillow
    if ($LASTEXITCODE -ne 0) {
        throw 'PyInstaller could not be installed. Check your internet connection, then try again. The full error is in ABYSS-Build.log.'
    }

    Write-Host '[3/4] Building ABYSS.exe...' -ForegroundColor Cyan
    foreach ($Asset in @($SourceIconPath, $LogoPath, $HeroPath)) {
        if (-not (Test-Path -LiteralPath $Asset -PathType Leaf)) { throw "Required app branding asset is missing: $Asset" }
    }
    & $VenvPython -c 'from PIL import Image; import sys; Image.open(sys.argv[1]).convert("RGBA").save(sys.argv[2], format="ICO", sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])' $SourceIconPath $IconPath
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $IconPath -PathType Leaf)) {
        throw 'Could not generate the Windows icon from abyss_icon.png.'
    }
    New-Item -ItemType Directory -Path $DistRoot -Force | Out-Null
    & $VenvPython -m PyInstaller `
        --noconfirm `
        --clean `
        --onefile `
        --windowed `
        --name ABYSS `
        --icon $IconPath `
        --add-data "$IconPath;." `
        --add-data "$LogoPath;." `
        --add-data "$HeroPath;." `
        --distpath $DistRoot `
        --workpath $WorkRoot `
        --specpath $SpecRoot `
        (Join-Path $ProjectRoot 'abyss_client.pyw')
    if ($LASTEXITCODE -ne 0) {
        throw 'PyInstaller reported a build error. The full error is in ABYSS-Build.log.'
    }

    $ExePath = Join-Path $DistRoot 'ABYSS.exe'
    if (-not (Test-Path $ExePath -PathType Leaf)) {
        throw 'The build command finished, but dist\ABYSS.exe was not created.'
    }

    $ExeSizeMB = [math]::Round((Get-Item $ExePath).Length / 1MB, 1)
    Write-Host '[4/4] Build complete.' -ForegroundColor Green
    Write-Host ''
    Write-Host "EXE created: $ExePath" -ForegroundColor Green
    Write-Host "File size:   $ExeSizeMB MB"
    Write-Host 'Your app data, settings, profiles, and mod backups stay in %LOCALAPPDATA%\AbyssClient.'
    $BuildSucceeded = $true
}
catch {
    Write-Host ''
    Write-Host "BUILD FAILED: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Diagnostic log: $LogPath" -ForegroundColor Yellow
}
finally {
    if (Test-Path $BuildRoot) {
        Remove-Item -LiteralPath $BuildRoot -Recurse -Force -ErrorAction SilentlyContinue
    }
    try { Stop-Transcript | Out-Null } catch {}
}

Write-Host ''
if ($BuildSucceeded) {
    Write-Host 'Press Enter to close this window.' -ForegroundColor Green
} else {
    Write-Host 'The window will stay open so you can read the error. Send me the error text or ABYSS-Build.log.' -ForegroundColor Yellow
}
[void](Read-Host)
