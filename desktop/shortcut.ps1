$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$exe = (Get-Item -LiteralPath (Join-Path $root 'PaperStudio.exe')).FullName
$link = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Paper Studio.lnk'
$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
if ((Test-Path -LiteralPath $link) -and $shortcut.TargetPath -ne $exe) { throw 'A different desktop shortcut already exists.' }
$shortcut.TargetPath = $exe
$shortcut.WorkingDirectory = $root
$shortcut.IconLocation = "$exe,0"
$shortcut.Description = 'Paper Studio · 论文研读'
$shortcut.Save()
Get-Item -LiteralPath $link | Select-Object FullName,Length
