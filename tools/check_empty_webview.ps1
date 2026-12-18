#requires -Version 7
param(
 [string]$Root=(Split-Path $PSScriptRoot),
 [switch]$BadMime,
 [string]$Screenshot
)
$ErrorActionPreference='Stop'
$rootDir=(Resolve-Path -LiteralPath $Root).Path
$python=Join-Path $rootDir '.venv\Scripts\python.exe'
$bin=Join-Path $rootDir 'desktop\bin'
$base=[IO.Path]::GetFullPath([IO.Path]::GetTempPath())
$temp=Join-Path $base ('studio-webview-'+[guid]::NewGuid().ToString('N'))
$dir=New-Item -ItemType Directory -Path $temp
$state=Join-Path $temp 'state'
$instance=Join-Path $state 'instance'
$pycode=@'
import sys, socket, mimetypes, pathlib, os
if sys.argv[2]=='bad':
    mimetypes.init()
    mimetypes.add_type('text/plain','.js')
from paperstudio import core, webapp
tmp=pathlib.Path(sys.argv[1])
assert core.DATA==tmp/'EmptyData'
assert not core.LIB.exists()
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
assert port!=8765
(tmp/'port').write_text(str(port),encoding='ascii')
webapp.serve(core.ROOT,tmp/'state',port)
'@
try{
    $compiler="$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
    $exe=Join-Path $temp 'EmptyWebView.exe'
    $cargs=@('/nologo','/target:exe','/platform:x64','/codepage:65001','/r:System.Web.Extensions.dll',"/out:$exe")
    foreach($name in 'Microsoft.Web.WebView2.WinForms.dll','Microsoft.Web.WebView2.Core.dll','WebView2Loader.dll'){
        $from=Join-Path $bin $name
        Copy-Item -LiteralPath $from -Destination $temp
        if($name -like 'Microsoft.*'){$cargs+="/r:$from"}
    }
    & $compiler @cargs (Join-Path $PSScriptRoot 'EmptyWebView.cs')
    if ($LASTEXITCODE) {throw 'WebView2 test compiler failed'}
    $psi=[Diagnostics.ProcessStartInfo]::new($python)
    $psi.WorkingDirectory=$rootDir
    $psi.CreateNoWindow=$true
    $psi.UseShellExecute=$false
    $psi.Environment['LOCALAPPDATA']=Join-Path $temp 'AppData'
    $psi.Environment['PAPERSTUDIO_DATA_DIR']=Join-Path $temp 'EmptyData'
    $psi.Environment['CODEX_HOME']=Join-Path $temp 'Codex'
    foreach($arg in @('-B','-X','utf8','-c',$pycode,$temp,$(if($BadMime){'bad'}else{'default'}))){$psi.ArgumentList.Add($arg)}
    $svc=[Diagnostics.Process]::Start($psi)
    for($i=0;$i -lt 180 -and !(Test-Path -LiteralPath $instance);$i++){
        if($svc.HasExited){throw "Test service failed: $($svc.ExitCode)"}
        Start-Sleep -Milliseconds 100
    }
    if(!(Test-Path -LiteralPath $instance)){throw 'Service start timeout'}
    $port=[IO.File]::ReadAllText((Join-Path $temp 'port'))
    $addr="http://127.0.0.1:$port"
    $resp=Invoke-WebRequest -NoProxy -Uri "$addr/static/desk.js"
    Write-Output "desk.js: $($resp.StatusCode) $($resp.Headers['Content-Type']) nosniff=$($resp.Headers['X-Content-Type-Options'])"
    $psi=[Diagnostics.ProcessStartInfo]::new($exe)
    $psi.WorkingDirectory=$temp
    $psi.CreateNoWindow=$true
    $psi.UseShellExecute=$false
    $psi.RedirectStandardOutput=$true
    $psi.RedirectStandardError=$true
    $psi.StandardOutputEncoding=[Text.Encoding]::UTF8
    $psi.StandardErrorEncoding=[Text.Encoding]::UTF8
    $psi.ArgumentList.Add("$addr/desk")
    $psi.ArgumentList.Add((Join-Path $temp 'webview'))
    if($Screenshot){$psi.ArgumentList.Add([IO.Path]::GetFullPath($Screenshot))}
    $test=[Diagnostics.Process]::Start($psi)
    $testOut=$test.StandardOutput.ReadToEndAsync()
    $testErr=$test.StandardError.ReadToEndAsync()
    if(!$test.WaitForExit(50000)){$test.Kill($true);throw 'WebView2 test timeout'}
    Write-Output $testOut.Result
    if($testErr.Result){Write-Output $testErr.Result}
    if($test.ExitCode){throw "Empty WebView2 failed, code $($test.ExitCode)"}
}finally{
    if($svc -and !$svc.HasExited){
        if(Test-Path -LiteralPath $instance){
            $id=[IO.File]::ReadAllText($instance)
            if($id -match '^[0-9a-f]{32}$'){New-Item -ItemType File -Path (Join-Path $state "stop-$id")|Out-Null}
        }
        if(!$svc.WaitForExit(6000)){$svc.Kill($true)}
    }
    if($dir.FullName -eq $temp -and [IO.Path]::GetDirectoryName($temp) -eq $base.TrimEnd('\') -and $dir.Name -match '^studio-webview-[0-9a-f]{32}$'){
        for($n=0;$n -lt 30 -and (Test-Path -LiteralPath $temp);$n++){
            try{Remove-Item -LiteralPath $temp -Recurse -Force}catch{Start-Sleep -Milliseconds 150}
        }
    }
}
