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
$BrandScriptPath = Join-Path $ProjectRoot 'build_brand_assets.py'
$IconVerifierPath = Join-Path $ProjectRoot 'verify_exe_icon.py'
$PackageVerifierPath = Join-Path $ProjectRoot 'verify_exe_package.py'
$IconEmbedderPath = Join-Path $ProjectRoot 'embed_exe_icon.py'
$BrandRoot = Join-Path $BuildRoot 'brand'
$IconPath = Join-Path $BrandRoot 'abyss_icon.ico'
$RuntimeIconPath = Join-Path $BrandRoot 'abyss_runtime_icon.png'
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

    Write-Host '[1/7] Creating an isolated build environment...' -ForegroundColor Cyan
    New-Item -ItemType Directory -Path $BuildRoot -Force | Out-Null
    $VenvArgs = $PythonPrefix + @('-m', 'venv', $VenvRoot)
    & $PythonCommand @VenvArgs
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $VenvPython)) {
        throw 'Could not create the temporary Python build environment.'
    }

    Write-Host '[2/7] Installing PyInstaller...' -ForegroundColor Cyan
    & $VenvPython -m pip install --upgrade pip pyinstaller pillow pefile
    if ($LASTEXITCODE -ne 0) {
        throw 'PyInstaller could not be installed. Check your internet connection, then try again. The full error is in ABYSS-Build.log.'
    }

    Write-Host '[3/7] Building ABYSS.exe with bundled runtime libraries...' -ForegroundColor Cyan
    if (-not (Test-Path -LiteralPath $BrandScriptPath -PathType Leaf)) {
        throw "The ABYSS icon generator is missing: $BrandScriptPath"
    }
    New-Item -ItemType Directory -Path $BrandRoot -Force | Out-Null
    & $VenvPython $BrandScriptPath --output-dir $BrandRoot
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $IconPath -PathType Leaf) -or -not (Test-Path -LiteralPath $RuntimeIconPath -PathType Leaf)) {
        throw 'The ABYSS brand asset generator failed.'
    }

    # Include the Microsoft runtime DLLs that python311.dll and native extensions may need.
    $PythonBase = (& $VenvPython -c "import sys; print(sys.base_prefix)").Trim()
    $RuntimeSearchRoots = @($PythonBase, (Join-Path $env:WINDIR 'System32'))
    $RuntimeDllNames = @('vcruntime140.dll', 'vcruntime140_1.dll', 'msvcp140.dll', 'msvcp140_1.dll', 'msvcp140_2.dll')
    $RuntimeDlls = @()
    foreach ($DllName in $RuntimeDllNames) {
        $FoundDll = $null
        foreach ($SearchRoot in $RuntimeSearchRoots) {
            $Candidate = Join-Path $SearchRoot $DllName
            if (Test-Path -LiteralPath $Candidate -PathType Leaf) {
                $FoundDll = (Resolve-Path -LiteralPath $Candidate).Path
                break
            }
        }
        if ($FoundDll) {
            $RuntimeDlls += $FoundDll
            Write-Host "Bundling runtime library: $DllName"
        } elseif ($DllName -eq 'vcruntime140.dll') {
            throw 'The required Microsoft Visual C++ runtime (vcruntime140.dll) was not found.'
        }
    }

    New-Item -ItemType Directory -Path $DistRoot -Force | Out-Null
    $PyInstallerArgs = @(
        '--noconfirm',
        '--clean',
        '--onefile',
        '--windowed',
        '--noupx',
        '--name', 'ABYSS',
        '--icon', $IconPath,
        '--add-data', "$IconPath;.",
        '--add-data', "$RuntimeIconPath;.",
        '--distpath', $DistRoot,
        '--workpath', $WorkRoot,
        '--specpath', $SpecRoot
    )
    foreach ($RuntimeDll in $RuntimeDlls) {
        $PyInstallerArgs += @('--add-binary', "$RuntimeDll;.")
    }
    $PyInstallerArgs += (Join-Path $ProjectRoot 'abyss_client.pyw')
    & $VenvPython -m PyInstaller @PyInstallerArgs
    if ($LASTEXITCODE -ne 0) {
        throw 'PyInstaller reported a build error. The full error is in ABYSS-Build.log.'
    }

    $ExePath = Join-Path $DistRoot 'ABYSS.exe'
    if (-not (Test-Path $ExePath -PathType Leaf)) {
        throw 'The build command finished, but dist\ABYSS.exe was not created.'
    }

    Write-Host '[4/7] Embedding the ABYSS artwork as the EXE main icon...' -ForegroundColor Cyan
    & $VenvPython $IconEmbedderPath --exe $ExePath --icon $IconPath
    if ($LASTEXITCODE -ne 0) { throw 'Windows could not embed the generated ABYSS artwork into the EXE.' }

    Write-Host '[5/7] Verifying the complete one-file Python/Tk package...' -ForegroundColor Cyan
    & $VenvPython $PackageVerifierPath --exe $ExePath
    if ($LASTEXITCODE -ne 0) { throw 'The ABYSS EXE is missing required runtime or application files.' }

    Write-Host '[6/7] Running the frozen EXE startup test...' -ForegroundColor Cyan
    & $ExePath --abyss-runtime-smoke-test
    if ($LASTEXITCODE -ne 0) {
        throw "The packaged ABYSS runtime failed its startup test (exit code $LASTEXITCODE). No release should be made."
    }

    Write-Host '[7/7] Verifying the icon embedded in ABYSS.exe...' -ForegroundColor Cyan
    & $VenvPython $IconVerifierPath --exe $ExePath --icon $IconPath
    if ($LASTEXITCODE -ne 0) {
        throw 'The generated ABYSS icon was not correctly embedded in the EXE.'
    }

    $ExeSizeMB = [math]::Round((Get-Item $ExePath).Length / 1MB, 1)
    Write-Host 'Build, runtime package, startup, and icon verification complete.' -ForegroundColor Green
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
