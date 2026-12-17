$ErrorActionPreference = 'Stop'
if (Get-Process Subnautica2* -ErrorAction SilentlyContinue) { throw 'Close Subnautica 2 first, then run this again.' }
$downloads = (New-Object -ComObject Shell.Application).NameSpace('shell:Downloads').Self.Path
$zip = Get-ChildItem "$downloads\TadpoleRadio-v*.zip" | Sort-Object LastWriteTime | Select-Object -Last 1
if (-not $zip) { throw 'No TadpoleRadio zip found in Downloads.' }
Write-Host "Installing $($zip.Name)..."
$temp = "$env:TEMP\TadpoleRadioUpdate"
Remove-Item $temp -Recurse -Force -ErrorAction SilentlyContinue
Expand-Archive $zip.FullName $temp -Force
& "$temp\Install.ps1"
