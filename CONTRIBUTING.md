# Contributing · 参与开发

A change should help someone read a paper, understand a claim, or return to evidence. Describe a concrete reading task and how you verified it. English and Chinese contributions are welcome.

## Clean checkout / 干净构建

Use Windows x64 on local NTFS, PowerShell 7, .NET Framework 4.x, Microsoft Edge WebView2, Visual C++ v14 x64, Node.js 24 with npm, and **uv 0.12.5**. Put `TEMP` and `TMP` on a short, writable NTFS path. Use a new directory, never your installed program or library. First restore requires network access to the pinned sources. No personal AI credentials, papers or model weights are required.

```powershell
pwsh -NoProfile -File tools/bootstrap.ps1
npm ci --prefix tools/ci --ignore-scripts --no-audit --no-fund
$env:PLAYWRIGHT_PATH = (Resolve-Path tools/ci/node_modules/playwright).Path
.\.venv\Scripts\python.exe -B tools/public_release.py check --history
pwsh -NoProfile -File tools/ci/test.ps1
```

`check --history` audits committed Git trees; use `check --index` after staging a change. The automated test roots are temporary, with no need to open your real library. For interactive development, set `PAPERSTUDIO_DATA_DIR`, `LOCALAPPDATA` and `CODEX_HOME` in a disposable user profile and stop any other local Paper Studio server first. Do not run experiments on unreviewed code.

**构建安装包**：执行 `pwsh -NoProfile -File tools/bootstrap.ps1 -Release`。桌面验收需要带WebView2和AppContainer的Windows环境。若改变依赖，先核对上游来源、许可证和锁文件，重建相关清单，不能简单跳过失败的哈希。详见[安装说明](installer/README.md)和[再分发说明](legal/REDISTRIBUTION.md)。

## Reading lesson and code index

The public lesson is an original teaching example. Run `.\.venv\Scripts\python.exe -B tools/showcase/build.py`, then `node tools/showcase/check.cjs`. Use `--capture` only to update visuals deliberately. The `docs` directory is public; never put drafts or private screenshots there.

CodeGraph follows `.gitignore`. Keep vendor bundles, native runtime folders, package directories, cache files, data and generated distributions out of its graph. The deliberately tracked third-party browser bundles are built from their own lockfiles. Review changes to them separately, including source and attribution.

## Pull requests

1. Use a focused branch. Keep existing reader editions, notes and public interfaces compatible. Add a regression with synthetic data for a fix, including the failure path where possible.
2. Include test commands and results; for UI changes check the keyboard, a 390px viewport, dark mode and reduced motion. Report skipped tests. Do not run metered requests in CI.
3. Do not post real papers, prompts from your research, screenshots of private shelves, access keys, service profiles or absolute machine paths. Keep self-authored test files small and reproducible.
4. By submitting a contribution you confirm you can license it under AGPL-3.0-only. Identify third-party code and preserve its license. Disclose material AI assistance and review the generated work yourself.

For deployment, create a reviewed `vX.Y.Z` tag matching the project version. The release workflow builds on Windows, checks isolated installation and bundles corresponding source before it can publish. Existing releases are never overwritten automatically. Website publishing uses GitHub Pages from `main` → `/docs`.
