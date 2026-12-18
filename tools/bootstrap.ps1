#requires -Version 7.0
<#
.SYNOPSIS
  Restore a clean Windows x64 checkout without opening a library or registering MCP.
  -Release additionally builds and tests the offline installer. -RebuildWeb
  refreshes all versioned web bundles from their checked-in npm lockfiles.
#>
[CmdletBinding()]
param([switch]$Release, [switch]$RebuildWeb)
$ErrorActionPreference='Stop'
if (-not $IsWindows -or [Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'X64') {
    throw 'Windows x64 is required.'
}
$root=Split-Path -Parent $PSScriptRoot
if (Test-Path -LiteralPath (Join-Path $root '.installed')) { throw 'Use an isolated source checkout, not a packaged installation.' }
$qa=Join-Path $root '.qa'
$venv=Join-Path $root '.venv'
$runtime=Join-Path $qa 'installer-runtime'
$python=Join-Path $runtime 'cpython-3.11.16-windows-x86_64-none\python.exe'
$dev=Join-Path $venv 'Scripts\python.exe'
$npm=(Get-Command npm.cmd -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
$uv=(Get-Command uv.exe -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
function Invoke-Checked {
    param([string]$Exe,[string[]]$Arguments)
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Exe failed ($LASTEXITCODE)." }
}
function Restore-Npm([string]$Folder) {
    Invoke-Checked $npm @('ci','--prefix',$Folder,'--include=optional','--ignore-scripts','--no-audit','--no-fund')
}
$vars=@{
    UV_PROJECT_ENVIRONMENT=$venv; UV_PYTHON_INSTALL_DIR=$runtime; UV_LINK_MODE='copy'
    UV_NO_CONFIG='1'; UV_SYSTEM_CERTS='true'; UV_HTTP_TIMEOUT='300'
    UV_CACHE_DIR=(Join-Path $qa 'uv-cache'); npm_config_cache=(Join-Path $qa 'npm-cache')
    npm_config_registry='https://registry.npmjs.org/'; npm_config_userconfig=(Join-Path $qa 'empty-npmrc')
    PYTHONNOUSERSITE='1'; PYTHONDONTWRITEBYTECODE='1'; PYTHONPATH=$null
    CODEX_HOME=(Join-Path $qa 'isolated-codex'); PAPERSTUDIO_DATA_DIR=(Join-Path $qa 'isolated-library')
    OPENAI_API_KEY=$null; CODEX_API_KEY=$null; CODEX_AUTH_JSON=$null
}
$saved=@{}
Push-Location -LiteralPath $root
try {
    foreach($path in @($qa,$venv,$runtime,'desktop\cli\node_modules','desktop\packages','desktop\bin')){
        if((Test-Path -LiteralPath $path) -and ((Get-Item -LiteralPath $path -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)){
            throw "Build directories may not be redirected: $path"
        }
    }
    [void][IO.Directory]::CreateDirectory($qa)
    foreach($n in $vars.Keys){
        $saved[$n]=[Environment]::GetEnvironmentVariable($n,'Process')
        [Environment]::SetEnvironmentVariable($n,$vars[$n],'Process')
    }
    if ((& $uv --version) -notmatch '^uv 0\.12\.5(?:\s|$)') {
        throw 'Use uv 0.12.5 for the pinned CPython 3.11.16 build (20260814).'
    }
    if ((Get-FileHash -LiteralPath 'uv.lock').Hash -ne '6ae517b3e262714ea5edeffff0557c7630f39b5b823d4bf5adceeee12ecca6d3') {
        throw 'uv.lock changed. Review the dependency lock and pin it before building.'
    }
    Invoke-Checked $uv @('python','install','3.11.16','--install-dir',$runtime,'--no-bin','--no-registry')
    if ((Get-FileHash -LiteralPath $python).Hash -ne '624b66d8178129ac5611f3cf32adf440ea0b7dc6b1bde60c5677d7ebc62e635d') {
        throw 'Unexpected CPython build.'
    }
    Invoke-Checked $uv @('sync','--frozen','--no-install-project','--no-dev','--python',$python)
    Restore-Npm 'desktop/cli'
    if ($RebuildWeb) {
        Restore-Npm 'tools/typeset'
        Restore-Npm 'tools/atlas'
        Invoke-Checked node @('tools/build_typeset.cjs')
        Invoke-Checked node @('tools/atlas/build.cjs')
        Invoke-Checked node @('tools/build_docview.cjs','--restore')
    }
    Invoke-Checked $dev @('-B','-X','utf8','tools/bootstrap_native.py')
    & (Join-Path $root 'desktop/build.ps1')
    Invoke-Checked $dev @('-B','-X','utf8','-c','from paperstudio import __version__,webapp;print("Paper Studio",__version__)')
    if ($Release) {
        if ($env:PAPERSTUDIO_BUILD_CACHE) {
            if (-not (Test-Path -LiteralPath $env:PAPERSTUDIO_BUILD_CACHE -PathType Leaf)) { throw 'Science component cache missing.' }
        } else {
            Invoke-Checked $dev @('-B','-X','utf8','-u','installer/science.py','--stage')
        }
        Invoke-Checked $dev @('-B','-X','utf8','-u','installer/build.py','--verify')
    }
} finally {
    foreach ($n in $saved.Keys) { [Environment]::SetEnvironmentVariable($n,$saved[$n],'Process') }
    Pop-Location
}
