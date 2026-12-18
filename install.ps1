#requires -Version 7.0
<#
.SYNOPSIS
  Install Paper Studio in the local directory where this package was extracted.
.DESCRIPTION
  Defaults to engine + Codex MCP + user skill. -SkipCodexRegistration installs
  only the engine. A custom CODEX_HOME controls the Codex configuration, not
  the user skill directory; supply -SkillRoot to isolate the latter as well.
#>
[CmdletBinding(DefaultParameterSetName='Register')]
param(
    [switch]$DesktopShortcut,
    [Parameter(ParameterSetName='EngineOnly')][switch]$SkipCodexRegistration,
    [Parameter(ParameterSetName='Register')][ValidateNotNullOrEmpty()][string]$SkillRoot,
    [Parameter(ParameterSetName='Register')][ValidateNotNullOrEmpty()][string]$CodexBin
)
$ErrorActionPreference = 'Stop'
if (-not $IsWindows) { throw 'Paper Studio requires Windows and PowerShell 7 (pwsh.exe).' }
$root = (Get-Item -LiteralPath $PSScriptRoot).FullName
if (Test-Path -LiteralPath (Join-Path $root '.installed')) { throw 'Do not run the developer installer in a packaged installation. Use the signed dependencies bundled by Setup.' }
if (-not (Test-Path -LiteralPath (Join-Path $root 'PaperStudio.exe'))) { throw 'New source checkout: run pwsh -NoProfile -File tools/bootstrap.ps1 first. This command is only for optional MCP/skill registration afterwards.' }
$venv = Join-Path $root '.venv'
$python = Join-Path $venv 'Scripts\python.exe'
$server = Join-Path $root 'run_mcp.py'
$source = Join-Path $root 'skills\paper-studio'
$library = Join-Path $root 'library'
$shelf = Join-Path $root '论文书架.html'
$vendor = Join-Path $root 'desktop\cli\node_modules\@openai\codex-win32-x64\vendor\x86_64-pc-windows-msvc'
$bundled = Join-Path $vendor 'bin\codex.exe'

function Test-SamePath([string]$a, [string]$b) {
    if (-not [IO.Path]::IsPathFullyQualified($a) -or -not [IO.Path]::IsPathFullyQualified($b)) { return $false }
    return [StringComparer]::OrdinalIgnoreCase.Equals([IO.Path]::GetFullPath($a), [IO.Path]::GetFullPath($b))
}

function Find-Codex {
    if ($CodexBin) {
        $item = Get-Item -LiteralPath $CodexBin
        if ($item.PSIsContainer -or $item.Extension -ine '.exe') { throw "-CodexBin must point to a Codex CLI .exe: $CodexBin" }
        return $item.FullName
    }
    return $bundled
}

function Invoke-Codex([string[]]$Arguments) {
    $info = [Diagnostics.ProcessStartInfo]::new()
    $info.FileName = $codex[0]
    $info.UseShellExecute = $false
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $info.StandardOutputEncoding = $info.StandardErrorEncoding = [Text.UTF8Encoding]::new($false)
    foreach ($arg in (@($codex | Select-Object -Skip 1) + $Arguments)) { $info.ArgumentList.Add($arg) }
    $proc = [Diagnostics.Process]::Start($info)
    try {
        $stdout = $proc.StandardOutput.ReadToEndAsync()
        $stderr = $proc.StandardError.ReadToEndAsync()
        $proc.WaitForExit()
        $out = $stdout.GetAwaiter().GetResult()
        $err = $stderr.GetAwaiter().GetResult()
        if ($proc.ExitCode -ne 0) { throw "Codex mcp $($Arguments[1]) failed (exit $($proc.ExitCode)). Check the selected CLI and CODEX_HOME. The user's configuration was not reset." }
        return $out
    } finally { $proc.Dispose() }
}

function Test-McpRegistered {
    $json = Invoke-Codex @('mcp','list','--json')
    if (-not $json.TrimStart().StartsWith('[')) { throw 'Unexpected output from codex mcp list --json; refusing to alter the configuration.' }
    $entries = @(ConvertFrom-Json -InputObject $json | Where-Object { $_.name -ieq 'paper-studio' })
    if ($entries.Count -eq 0) { return $false }
    $entry = $entries[0]
    $t = $entry.transport
    if ($entries.Count -ne 1 -or $entry.name -cne 'paper-studio' -or $t.type -ne 'stdio' -or
        -not $t.command -or -not (Test-SamePath $t.command $python) -or @($t.args).Count -ne 3 -or
        $t.args[0] -cne '-X' -or $t.args[1] -cne 'utf8' -or -not (Test-SamePath $t.args[2] $server)) {
        throw "Existing paper-studio MCP registration has a different command, arguments, or target. Not replacing it. Expected: $python -X utf8 $server"
    }
    if ($entry.enabled -eq $false) { throw 'The existing paper-studio MCP is disabled. Its setting was not changed.' }
    return $true
}

function Test-SkillRegistered {
    try { $item = Get-Item -LiteralPath $destination -Force }
    catch [System.Management.Automation.ItemNotFoundException] { return $false }
    if ($item.PSIsContainer -and $item.LinkType -in @('Junction','SymbolicLink')) {
        # .Target also works in PowerShell 7.0/7.1, before .NET's ResolveLinkTarget.
        $target = [string]($item.Target | Select-Object -First 1)
        if ($target -and -not [IO.Path]::IsPathFullyQualified($target)) { $target = Join-Path $item.Parent.FullName $target }
        if ($target -and (Test-SamePath $target $source)) { return $true }
    }
    throw "Existing skill is not a link to this installation. Not replacing: $destination (expected target: $source)"
}

foreach ($required in @('pyproject.toml','uv.lock','run_mcp.py','paperstudio\shelf.py','skills\paper-studio\SKILL.md','PaperStudio.exe','desktop\bin\PaperStudio.exe','paperstudio\jobs.py','static\jobs.css','static\jobs.js','static\typeset.css','static\typeset.vendor.js','static\typeset.js','desktop\cli\LICENSE.txt','desktop\cli\NOTICE.txt')) {
    if (-not (Test-Path -LiteralPath (Join-Path $root $required) -PathType Leaf)) { throw "Incomplete package: missing $required in $root" }
}
if (-not [Environment]::Is64BitOperatingSystem) { throw 'This package needs Windows x64.' }
$cliRelease = Get-Content -LiteralPath (Join-Path $vendor 'codex-package.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if ($cliRelease.target -ne 'x86_64-pc-windows-msvc' -or $cliRelease.version -ne '0.177.4' -or $cliRelease.entrypoint -ne 'bin/codex.exe') { throw 'Incorrect Codex CLI release.' }
$pinned = @{
    'bin\codex.exe' = 'a7e945068d6eee4c2f6ffbaf0e7532fb1f2fbee787f87c967c0303d81a19b03b'
    'codex-resources\codex-command-runner.exe' = 'b5933ab6a17e6226f36ad45631aa387ae6951d0935a2ab1eeb94f05d23b08a8b'
    'codex-resources\codex-windows-sandbox-setup.exe' = 'f136a2e50461c972a9fd5547aa9a29e5387db9657a4f7088acec691ff3c6a123'
}
foreach ($entry in $pinned.GetEnumerator()) {
    if ((Get-FileHash -LiteralPath (Join-Path $vendor $entry.Key) -Algorithm SHA256).Hash -ne $entry.Value) { throw "Codex binary mismatch: $($entry.Key)" }
}
$cliVersion = & $bundled --version
if ($LASTEXITCODE -ne 0 -or $cliVersion -ne "codex-cli $($cliRelease.version)") { throw 'Bundled Codex CLI could not start.' }
Write-Output "Native CLI ready: $cliVersion"
$uv = Get-Command uv.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $uv) { throw 'uv.exe not found on PATH. Install uv, open a new PowerShell 7 terminal and retry.' }
if (-not $SkipCodexRegistration) {
    $codex = @(Find-Codex)
    if (-not $SkillRoot) { $SkillRoot = Join-Path $HOME '.agents\skills' }
    $SkillRoot = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($SkillRoot)
    $destination = Join-Path $SkillRoot 'paper-studio'
    if ((Test-SamePath $destination $source) -or $destination.StartsWith($source + '\',[StringComparison]::OrdinalIgnoreCase)) {
        throw '-SkillRoot must be outside the bundled skill directory.'
    }
    $null = Test-SkillRegistered
    $null = Test-McpRegistered
}

if (Test-Path -LiteralPath $venv) {
    if ((Get-Item -LiteralPath $venv -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Existing venv is a reparse point; refusing to synchronize into another directory: $venv" }
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { throw "Existing $venv is not a usable Windows venv; not replacing it." }
    & $python -I -c 'import sys; sys.exit(0 if sys.version_info[:2] == (3, 11) and sys.prefix != sys.base_prefix else 1)'
    if ($LASTEXITCODE -ne 0) { throw "Existing environment is not a working Python 3.11 venv: $venv. Not replacing it." }
}
# An inherited UV_PROJECT_ENVIRONMENT must not redirect this install into another project.
$previousEnv = [Environment]::GetEnvironmentVariable('UV_PROJECT_ENVIRONMENT','Process')
try {
    $env:UV_PROJECT_ENVIRONMENT = $venv
    & $uv.Source sync --frozen --no-install-project --python 3.11 --project $root
    if ($LASTEXITCODE -ne 0) { throw "uv sync failed (exit $LASTEXITCODE). Check the lockfile, Python 3.11 availability/download policy and uv's error above." }
} finally { [Environment]::SetEnvironmentVariable('UV_PROJECT_ENVIRONMENT',$previousEnv,'Process') }

[void][IO.Directory]::CreateDirectory($library)
Push-Location -LiteralPath $root
try {
    & $python -X utf8 -c 'import sys, jinja2, pymupdf, PIL, pptx, mcp, filelock, lxml; from paperstudio.shelf import rebuild; assert sys.version_info[:2] == (3, 11)'
    if ($LASTEXITCODE -ne 0) { throw "Engine verification failed for $python (exit $LASTEXITCODE)." }
    if (-not (Test-Path -LiteralPath $shelf -PathType Leaf)) {
        & $python -X utf8 -c 'from paperstudio.shelf import rebuild; rebuild()'
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $shelf -PathType Leaf)) { throw "Could not initialize the shelf: $shelf" }
    }
} finally { Pop-Location }
Write-Output "Engine ready: $python"
Write-Output "Library: $library | Shelf: $shelf"
if ($DesktopShortcut) { & (Join-Path $root 'desktop\shortcut.ps1') }
if ([type]::GetTypeFromProgID('PowerPoint.Application',$false)) {
    Write-Output 'PowerPoint COM registration found (PowerPoint was not launched).'
} else { Write-Warning 'PowerPoint COM registration not found. Install desktop PowerPoint before using features that require it.' }
if ($SkipCodexRegistration) { Write-Output 'Engine-only mode: no Codex MCP or user skill registration attempted.'; return }

$mcpReady = Test-McpRegistered
if (-not (Test-SkillRegistered)) {
    [void][IO.Directory]::CreateDirectory($SkillRoot)
    New-Item -ItemType Junction -Path $destination -Target $source | Out-Null
    if (-not (Test-SkillRegistered)) { throw "Could not verify the skill junction: $destination" }
}
if (-not $mcpReady) {
    $null = Invoke-Codex @('mcp','add','paper-studio','--',$python,'-X','utf8',$server)
    if (-not (Test-McpRegistered)) { throw 'Codex reported success, but the paper-studio registration could not be verified.' }
}
Write-Output "Codex MCP and skill ready: $destination. Reopen Codex or start a new session."
