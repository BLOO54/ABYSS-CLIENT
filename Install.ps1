$ErrorActionPreference = 'Stop'
$steam = (Get-ItemProperty 'HKCU:\Software\Valve\Steam').SteamPath
$libs = @($steam) + @(Select-String -Path "$steam\steamapps\libraryfolders.vdf" -Pattern '"path"\s+"(.+)"' |
    ForEach-Object { $_.Matches[0].Groups[1].Value.Replace('\\','\') })
$mods = $libs | ForEach-Object { "$_\steamapps\common\Subnautica2\Subnautica2\Binaries\Win64\ue4ss\Mods" } |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $mods) { throw "Couldn't find the game's Mods folder." }

# stop any helper that is already running
Get-CimInstance Win32_Process -Filter "Name like 'py%'" |
    Where-Object { $_.CommandLine -match 'helper\.py' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

Copy-Item "$PSScriptRoot\TadpoleRadio" $mods -Recurse -Force
$home2 = "$env:LOCALAPPDATA\TadpoleRadio"
New-Item -ItemType Directory $home2 -Force | Out-Null
Copy-Item "$PSScriptRoot\SpotifyHelper\*.py" $home2 -Force
py -3.11 -m pip install -q proc-tap==1.1.1 sounddevice numpy scipy pillow winrt-Windows.Storage.Streams pycaw winrt-runtime winrt-Windows.Media.Control winrt-Windows.Foundation winrt-Windows.Foundation.Collections
if ($LASTEXITCODE -ne 0) { throw "Couldn't install the add-ons." }

# remove the old start-with-Windows shortcut; the game starts the helper now
Remove-Item "$([Environment]::GetFolderPath('Startup'))\Tadpole Radio.lnk" -ErrorAction SilentlyContinue
Write-Host 'Done! The radio now starts and stops with Subnautica 2.' -ForegroundColor Green

# desktop button that installs the newest downloaded version
Copy-Item "$PSScriptRoot\Update.ps1" $home2 -Force
$up = (New-Object -ComObject WScript.Shell).CreateShortcut("$([Environment]::GetFolderPath('Desktop'))\Update Tadpole Radio.lnk")
$up.TargetPath = 'powershell.exe'
$up.Arguments = "-NoExit -NoProfile -ExecutionPolicy Bypass -File `"$home2\Update.ps1`""
$up.Save()
