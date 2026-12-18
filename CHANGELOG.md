# Changelog · 更新日志

## 3.6.1 · 2026-12-18

First public source release, authored by **cheer** with AI assistance. The first public tag is not an import of private development history.

- Publishes the desktop, reader, research pipeline, local interfaces, authoring skills, build scripts, licenses and synthetic tests under their respective terms.
- Includes an original bilingual glacier DEM lesson with an adjustable experiment, formula steps, argument map and offline HTML.
- Adds an About pane with links, local licensing texts and project attribution. Removes a developer-specific upstream default. Direct credentials use a separate store so old keys are not silently sent to a different host.
- Keeps the 3.6 reading state, local recovery and edition-bound review decisions. Fixes competing layout restoration during language switching and a race in a scheduler test.
- Makes Windows builds independent of a private library. Visual C++ v14 x64 is a separate prerequisite. Intel OpenMP is a separate opt-in dependency for PyTorch, not a requirement for ordinary reading or plotting.

安装包未签名。原有资料库不会随软件发布。使用旧版本的用户请先备份，升级不会修改已导出的独立HTML。
