# Copyright (C) 2026 cheer
# SPDX-License-Identifier: AGPL-3.0-only
#requires -Version 7
$ErrorActionPreference='Stop'
$root=Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')
Push-Location -LiteralPath $root
try {
 $python=(Resolve-Path -LiteralPath '.venv/Scripts/python.exe').Path
 $env:PLAYWRIGHT_PATH=(Resolve-Path -LiteralPath 'tools/ci/node_modules/playwright').Path
 $env:PAPERSTUDIO_QA_PYTHON=$python
 $env:PYTHONDONTWRITEBYTECODE='1'
 $env:CODEX_API_KEY=$null; $env:OPENAI_API_KEY=$null; $env:CODEX_AUTH_JSON=$null
 $scratch=Join-Path $root ('.qa/public-check-'+[guid]::NewGuid().ToString('N'))
 [void][IO.Directory]::CreateDirectory($scratch)
 # A runner's account TEMP can be an 8.3 alias. The application canonicalizes
 # the library path, so give it and every fixture the same resolved temp root.
 $env:TEMP=$env:TMP=$env:TMPDIR=(& $python -B -c 'from pathlib import Path;import sys;print(Path(sys.argv[1]).resolve())' $scratch)
 if($LASTEXITCODE -or !(Test-Path -LiteralPath $env:TEMP)){throw 'Cannot resolve isolated test directory'}
 $env:PAPERSTUDIO_DATA_DIR=Join-Path $scratch 'no-library'
 $env:CODEX_HOME=Join-Path $scratch 'no-account'
 $env:LOCALAPPDATA=Join-Path $scratch 'profile'
 foreach($file in Get-ChildItem -LiteralPath 'static' -Filter '*.js' -File){
  if($file.Name -match '(vendor|worker)\.js$'){continue}
  & node --check $file.FullName
  if($LASTEXITCODE){throw "Invalid script: $file"}
 }
 foreach($test in 'check_recovery','check_study36','check_art36','check_entries','check_flow36','check_persistence36','check_mcp','check_jobs','benchmark_retrieval'){
  & $python -B -X utf8 "tools/$test.py"
  if($LASTEXITCODE){throw "Regression: $test"}
 }
 & $python -B -X utf8 tools/showcase/build.py
 if($LASTEXITCODE){throw 'Demo build failed'}
 & node tools/showcase/check.cjs
 if($LASTEXITCODE){throw 'Demo regression'}
 & node tools/check33_ui.cjs
 if($LASTEXITCODE){throw 'Reader, licensing or synthetic PDF regression'}
 & git diff --exit-code -- docs/index.html
 if($LASTEXITCODE){throw 'Demo HTML must be regenerated before publishing'}
} finally { Pop-Location }
