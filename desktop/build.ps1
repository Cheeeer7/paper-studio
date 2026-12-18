#requires -Version 7.0
param([switch]$DesktopOnly)
$ErrorActionPreference='Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
  $pkg='packages/webview2.nupkg'
  $pin='1C0DACAC84B70109B3FD42F90C53A0BA942ABC3A87590D7A4E0CCD86E4A06CF4'
  $csc="$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
  if(!(Test-Path -LiteralPath $csc)) {throw '.NET Framework 4.x x64 compiler missing'}
  New-Item -ItemType Directory -Force packages,bin | Out-Null
  if (!(Test-Path -LiteralPath $pkg)) {
    $staged=$pkg+'.partial'
    Invoke-WebRequest 'https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.4370.26/microsoft.web.webview2.1.0.4370.26.nupkg' -OutFile $staged -TimeoutSec 180 -MaximumRetryCount 2
    if((Get-FileHash -LiteralPath $staged).Hash -ne $pin){throw 'WebView2 SDK checksum mismatch'}
    Move-Item -LiteralPath $staged -Destination $pkg
  }
  if((Get-FileHash -LiteralPath $pkg).Hash -ne $pin){throw 'WebView2 SDK checksum mismatch'}
  $z=[IO.Compression.ZipFile]::OpenRead((Resolve-Path $pkg))
  try {
    foreach($name in @('lib/net462/Microsoft.Web.WebView2.Core.dll','lib/net462/Microsoft.Web.WebView2.WinForms.dll','runtimes/win-x64/native/WebView2Loader.dll','NOTICE.txt','LICENSE.txt')){
      $e=$z.GetEntry($name)
      $to=Join-Path (Resolve-Path bin) $e.Name
      if((Test-Path -LiteralPath $to) -and ($e.Length -eq (Get-Item -LiteralPath $to).Length)){
        $stream=$e.Open()
        try {if((Get-FileHash -InputStream $stream).Hash -eq (Get-FileHash -LiteralPath $to).Hash){continue}} finally {$stream.Dispose()}
      }
      [IO.Compression.ZipFileExtensions]::ExtractToFile($e,$to,$true)
    }
  } finally {$z.Dispose()}
  $options=@('/nologo','/optimize+','/target:winexe','/platform:x64','/codepage:65001','/win32manifest:app.manifest','/win32icon:studio.ico','/r:System.Web.Extensions.dll','/r:bin\Microsoft.Web.WebView2.Core.dll','/r:bin\Microsoft.Web.WebView2.WinForms.dll')
  $options+='/out:bin\PaperStudio.next.exe'
  & $csc @options Version.cs Program.cs Form1.cs
  if($LASTEXITCODE){ throw 'Desktop build failed' }
  $previous=Join-Path $PSScriptRoot ("bin\PaperStudio."+ [guid]::NewGuid().ToString("N") +".old")
  if(Test-Path -LiteralPath 'bin\PaperStudio.exe'){Move-Item -LiteralPath 'bin\PaperStudio.exe' -Destination $previous}
  try { Move-Item -LiteralPath 'bin\PaperStudio.next.exe' -Destination 'bin\PaperStudio.exe' }
  catch {if(Test-Path -LiteralPath $previous){Move-Item -LiteralPath $previous -Destination 'bin\PaperStudio.exe'};throw}
  if(Test-Path -LiteralPath $previous){Remove-Item -LiteralPath $previous -ErrorAction SilentlyContinue}
  if($DesktopOnly){return}
  & $csc /nologo /optimize+ /target:exe /platform:x64 /codepage:65001 /win32icon:studio.ico /out:..\paperstudio-cli.exe Version.cs Cli.cs
  if($LASTEXITCODE){throw 'CLI build failed'}
  & $csc /nologo /optimize+ /target:winexe /platform:x64 /codepage:65001 /win32icon:studio.ico /out:..\PaperStudio.exe Version.cs Launcher.cs
  if($LASTEXITCODE){ throw 'Launcher build failed' }
}finally{Pop-Location}
