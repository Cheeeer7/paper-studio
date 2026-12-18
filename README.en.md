<div align="center">

<img src="docs/assets/icon.svg" width="62" alt="Paper Studio">

# Paper Studio

**Read beyond translation.**

A local-first, AI-assisted research workspace built for understanding scientific papers.

[Windows download](https://github.com/Cheeeer7/paper-studio/releases/latest) · [Interactive lesson](https://cheeeer7.github.io/paper-studio/) · [Build from source](CONTRIBUTING.md) · [中文](README.md)

</div>

**Can a glacier appear to thin without losing ice?** In the [interactive lesson](https://cheeeer7.github.io/paper-studio/), move the sampling offset from −4 m to zero. At a fixed 30° slope, the apparent change goes from −2.31 m to zero. Open the derivation to see why.

[![Bilingual article with an explanation and a live slope experiment](docs/assets/reader.png)](https://cheeeer7.github.io/paper-studio/)

Read English and Chinese side by side. Follow a claim back to a figure, examine one step in a derivation, or compare two papers without losing your place. The desktop interface and most teaching notes are in Chinese.

## What the desktop app adds

- **Reading.** Navigate an argument from its main question down to individual sentences. Explore concepts, assumptions, syntax and formula steps in context.
- **Experiments.** Inspect short Python examples, adjust parameters and plot the result in an isolated Windows kernel. The public demo uses local JavaScript and makes no AI calls.
- **Collections.** Group originals, attachments and published editions under one record. Preview Zotero or Tencent ima imports before copying available items. Keep notes, color tags and reading positions locally.

<details><summary>Watch the reader in use</summary>

![Short walkthrough](docs/assets/demo.gif)

![Argument map](docs/assets/map.png)

</details>

## Getting started

1. Try the [lesson](https://cheeeer7.github.io/paper-studio/) without an account, or open the downloaded demo HTML offline. It is a teaching model, not a published field result.
2. For Windows x64, install the [Microsoft Visual C++ v14 x64 runtime](https://aka.ms/vc14/vc_redist.x64.exe) first. Download the installer and `SHA256SUMS.txt` from [Releases](https://github.com/Cheeeer7/paper-studio/releases). The EXE is **unsigned**. A checksum verifies file integrity, not publisher identity. Use a local NTFS folder. WebView2 is bundled; optional PyTorch support needs a separately obtained Intel OpenMP runtime. See [installation notes](installer/README.md).
3. Launch Paper Studio and import an ordinary document to keep it local, or choose cataloging, full reading, or full reading plus slides. Argument maps are optional.
4. To use AI, configure a provider in Settings or sign in to Codex locally. Cataloging, reading, questions, searches and artwork may use network services and incur charges. Full reading can send text and page images. Verify scientific claims against the original paper.

Local storage is not encryption. Mark restricted papers before importing. Do not expose the loopback server to the public Internet. The online sample neither connects to your library nor includes desktop credentials.

## Development

```powershell
git clone https://github.com/Cheeeer7/paper-studio.git
cd paper-studio
pwsh -NoProfile -File tools/bootstrap.ps1
.\paperstudio-cli.exe --version
```

[Contributing](CONTRIBUTING.md) · [CLI, API, MCP and extensions](DEVELOPER.md) · [Authoring contract](CONTRACT.md) · [Changes](CHANGELOG.md) · [Roadmap](ROADMAP.md) · [Security](SECURITY.md)

## Credits and license

Created by cheer, with AI-assisted design, engineering and testing using OpenAI Codex.

Copyright (C) 2026 cheer · [AGPL-3.0-only](LICENSE) · [Cite this software](CITATION.cff)

Independent software; no endorsement by OpenAI, Microsoft or other upstream projects is implied. Third-party works retain their own terms. See [notices](THIRD-PARTY-NOTICES.txt), [SBOM](SBOM.spdx.json) and [source availability](legal/REDISTRIBUTION.md). The software license does not transfer ownership of papers, private notes or research data.
