# Changelog · 更新日志

## 3.6.1 R6 · Windows x64

- 可选写作摘录或概念关联损坏时，保留有效记录；不再因一条无效标注反复生成整页。复杂句缺少句法时，只补对应字段。部分修补通过后先存草稿，未解决的句子可交由复核模型继续处理。
- 已处于「待核对」的任务，升级后在论文处理列表点击「继续复核」，无需删除任务或重新导入。原件、数值、公式与正文覆盖仍会核验，不能确认的内容不会自动放行。
- 包含R4、R5的阅读样式修复：恢复目录选中标记、标志间距及侧栏底色。短释读随内容收缩，长释读在栏内滚动。

R6 preserves valid annotations and partial repairs, and lets the reviewer fill missing syntax without regenerating complete pages. Resume an existing review from the task list. The app still displays 3.6.1; the source tag is `v3.6.1-r6`.

## 3.6.1 R3 · Windows x64

R3是3.6.1的修订包，程序内仍显示3.6.1。安装时选择原程序目录升级，无需重新精读。原版安装包和标签保留。

- 修复任务面板第二次刷新时的类型错误、带课件的HTML导出和书架进度显示；最近阅读改按最后打开时间排序。
- 支持跨页连续阅读、随文图表与来源定位。改进图片缩放、拖动、侧边网页和主题联动。
- 问读支持连续追问、拖入或粘贴图片、勾选概念。支持手动补录概念，AI建议的概念关系须确认后才加入，可撤销。
- 可命名九种颜色标签。Token绿墙按K/M/B简写，用有缓存明细的输入计算命中率。兼容部分Windows TUN虚拟地址，仍校验HTTPS域名与证书。

This revision fixes task refresh, slide-bearing HTML export and shelf progress. It adds continuous reading, linked figures, image questions, follow-up context, editable concepts and reviewed AI links. The installer remains unsigned. The application version is still 3.6.1; the matching source tag is `v3.6.1-r3`.

## 3.6.1 · 2026-12-18

First public source release, authored by **cheer** with AI assistance. The first public tag is not an import of private development history.

- Publishes the desktop, reader, research pipeline, local interfaces, authoring skills, build scripts, licenses and synthetic tests under their respective terms.
- Includes an original bilingual glacier DEM lesson with an adjustable experiment, formula steps, argument map and offline HTML.
- Adds an About pane with links, local licensing texts and project attribution. Removes a developer-specific upstream default. Direct credentials use a separate store so old keys are not silently sent to a different host.
- Keeps the 3.6 reading state, local recovery and edition-bound review decisions. Fixes competing layout restoration during language switching and a race in a scheduler test.
- Makes Windows builds independent of a private library. Visual C++ v14 x64 is a separate prerequisite. Intel OpenMP is a separate opt-in dependency for PyTorch, not a requirement for ordinary reading or plotting.

安装包未签名。原有资料库不会随软件发布。使用旧版本的用户请先备份，升级不会修改已导出的独立HTML。
