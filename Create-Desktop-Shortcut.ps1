$ErrorActionPreference = 'Stop'
$exe = Join-Path $PSScriptRoot 'dist\ABYSS.exe'
if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) {
    throw "dist\ABYSS.exe was not found. Build ABYSS first with Build-ABYSS-EXE.ps1."
}
$desktop = [Environment]::GetFolderPath('Desktop')
$shortcutPath = Join-Path $desktop 'ABYSS CLIENT.lnk'
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $exe
$shortcut.WorkingDirectory = Split-Path -Parent $exe
$shortcut.Description = 'Launch ABYSS CLIENT for Subnautica 2'
$shortcut.IconLocation = "$exe,0"
$shortcut.Save()
Write-Host "Created desktop shortcut: $shortcutPath" -ForegroundColor Green
