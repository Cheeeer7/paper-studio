# Paper Studio 3.6.1｜安装、升级与重建

## 在另一台电脑上安装

从[项目发行页](https://github.com/Cheeeer7/paper-studio/releases/tag/v3.6.1)下载`PaperStudio-3.6.1-Setup-x64.exe`和`SHA256SUMS.txt`。安装程序未附发布者代码签名。用`Get-FileHash -Algorithm SHA256`核对文件完整性，摘要不能代替签名。选择可写的本机NTFS空目录，双击安装程序，按需勾选桌面快捷方式和用户PATH。安装完成后从开始菜单或根目录下的`PaperStudio.exe`启动。命令行入口为`paperstudio-cli.exe`。

**离线前置条件**：请先在Windows x64目标电脑安装或修复[微软Visual C++ v14 x64运行库](https://aka.ms/vc14/vc_redist.x64.exe)。可在联网设备下载微软官方安装程序，再复制到离线电脑。Paper Studio不分发该运行库；安装时校验本机System32内的四个签名组件，按科研包要求生成八个仅限本安装的兼容副本。不会改动共享系统文件。系统运行库升级后，原地升级即可刷新本地副本。

完整EXE可离线安装。普通安装和普通静默安装会检测系统WebView2 Runtime。缺少时，安装器校验并运行随包附带的微软签名离线安装器。若系统策略阻止安装，优先检查安装权限和系统提示。`/S /PORTABLE`只解包，不安装系统组件。此时若电脑缺少运行时，可在系统允许时运行解包目录中的`.science\WebView2.exe`。无须另装Chrome或打开Edge浏览器。工作台使用本机回环地址`127.0.0.1:8765`，请为本机程序保留该端口。

| 功能 | 交付内容及条件 |
|---|---|
| 阅读与检索 | 自带CPython 3.11.16、PDF.js、docx-preview、CodeMirror 6、Markdown与KaTeX、压缩组件及本地检索依赖。已收录资料可离线打开，常规使用无需安装Node.js、npm、uv或PowerShell 7。 |
| 随文实验与知识库计算 | 自带IPython、Jupyter内核、遥感与统计绘图库。CPU版PyTorch和依赖它的Transformers功能需另行启用Intel OpenMP。程序目录需在本机NTFS卷，系统需允许AppContainer。隔离不可用时停止执行，仍可阅读。无需CUDA，未附带深度学习权重。 |
| Office文档 | 无需Office即可预览标准DOCX、生成DOCX和可编辑PPTX。旧版二进制DOC临时转换及Word原生版面核对需要桌面版Word。PowerPoint原生放映检查需要桌面版PowerPoint。缺少PowerPoint时仅做本地程序核验。 |
| 模型与联网 | 内置Codex CLI，未携带个人账户、服务密钥、论文或对话。云端模型、网页和联网文献检索需要网络。按用途选择兼容服务，或使用本机Codex登录。E5权重及其专用推理环境另配，不影响本地关键词检索。 |

## 仅在需要PyTorch时启用Intel OpenMP

自行从[PyPI发布页](https://pypi.org/project/intel-openmp/2025.3.1/#files)获取`intel_openmp-2025.3.1-py2.py3-none-win_amd64.whl`。退出工作台后，从**已安装的程序目录**运行以下命令。第一行检查文件，不安装；实际启用时，工具会显示组件自带的许可内容，由你决定是否同意，默认取消。不会联网，不会调用外部包管理器，也不会自动接受第三方条款。

```powershell
.\.venv\Scripts\python.exe -B -X utf8 installer\enable_torch.py --wheel $wheel --check
.\.venv\Scripts\python.exe -B -X utf8 installer\enable_torch.py --wheel $wheel
```

将`$wheel`设为所下载文件的完整路径。工具先核对完整包与两个DLL的SHA-256，仅在确认后才写入应用的`.science/pkgs/torch/lib`，并离线验证CPU张量运算。你自己补装的文件会在卸载后保留。不要把已补装的程序目录当成官方安装包转发。

## 更新后的数据

先保存内容，暂停或完成研读任务，退出工作台。选择原安装目录进行原地升级。安装器在原资料盘的`workspace/backups`内备份数据库，并将旧程序保留在安装目录旁的`.PaperStudio-rollback-*`目录；切换时检查失败将恢复旧程序。资料盘离线时请先重新连接，不要新建空库代替。资料库标识独立于程序路径；卸载重装后保留设置，可在「设置 → 资料存储」查看当前路径。建议另行备份完整资料库；数据库快照不是PDF、研读HTML和课件的副本。

颜色标记随资料库备份，符合副本范围的论文也可同步标签。主题和图片保存在本机WebView2配置内，不在论文包内分发。个人背景不会上传到模型。重置本机WebView2数据会同时移除外观设置。

## 多格式阅读与侧边浏览器

日常资料打开后自动收录。作为论文加入的PDF需明确选择快速收录、全文精读或精读＋PPT；教材、手册等可作为普通资料打开。DOCX、Markdown、TXT和代码按普通资料阅读。源码和Notebook打开时不自动执行，HTML按受限静态正文显示，脚本、嵌入页面和外部资源不会随正文运行。已保存的Notebook输出只展示支持的文本和PNG。文本类文件与DOCX的当前预览上限均为32MiB，复杂Word分页以原生Word为准。普通PPTX、XLSX提供文本或表格预览，完整课件放映使用工作台的制课结果。

从「更多→侧边浏览器」打开公开HTTPS网页，可新建最多6个标签，切换左右停靠、调宽、查找、收起或交给系统浏览器。外部网页使用独立的WebView2用户数据目录，禁用宿主对象和网页消息桥。引用网页内容时先选中文字，再核对选区和问题并确认发送。普通浏览器访问本机工作台时，外部网页改由新标签打开。

## 静默安装、更新与卸载

使用自己的绝对路径，将`$path`设为应用专属目录。静默模式不启动桌面，不显示错误弹窗；请检查进程退出码。

```powershell
$path = Join-Path $env:LOCALAPPDATA 'Programs\Paper Studio'
$setup = '.\PaperStudio-3.6.1-Setup-x64.exe'
# 首次安装；已有安装时改为 /S /UPGRADE，勿重复执行首次安装命令。
$p = Start-Process $setup -ArgumentList ('/S /DIR="' + $path + '" /DESKTOP /ADDPATH') -WindowStyle Hidden -Wait -PassThru
$p.ExitCode
& (Join-Path $path 'paperstudio-cli.exe') --version
```

`/DESKTOP`和`/ADDPATH`分别启用桌面快捷方式和当前用户PATH；默认注册开始菜单及卸载项。`/PORTABLE`只解包，不写卸载项、不安装WebView2，仍需本机Visual C++组件。退出码：0成功、1其他异常、3安装包损坏、4目录/前置条件/文件冲突、5权限不足。安装目录必须是本地绝对路径，最长104个字符，不能使用盘符根目录、路径联接或非空目录（已明确选择原地升级除外）。

卸载前保存并退出工作台，在Windows「已安装的应用」选择Paper Studio，或运行安装目录的`Uninstall.exe`。命令行卸载可用`/S`。卸载器不删除论文、笔记、用户修改的文件、账户凭据或系统共享运行库。

## 从公开源码重建 / Build from source

Windows x64、PowerShell 7、.NET Framework 4.x x64、Node.js 24（含npm）、uv **0.12.5**。完整验收还需要微软Visual C++ x64、WebView2及能够使用AppContainer的桌面环境。请选择路径较短的NTFS工作目录，建议至少12 GB可用空间。首次恢复依赖需联网。不要在安装包解出的目录执行开发脚本。

Use a clean Windows x64 checkout on NTFS. Install PowerShell 7, .NET Framework 4.x, Node.js 24 with npm and **uv 0.12.5**. Install Microsoft Visual C++ v14 x64 and WebView2 first for desktop tests. Run the following from the checkout root. The first command builds a development copy; the second also builds and verifies Setup. Neither command registers a global MCP service or imports a paper.

```powershell
pwsh -NoProfile -File tools/bootstrap.ps1
pwsh -NoProfile -File tools/bootstrap.ps1 -Release
```

- 普通开发构建还原CPython 3.11.16（20260814）、`uv.lock`依赖、Codex CLI、WebView2 SDK及resvg原生扩展。若只需运行开发版，使用根部的`PaperStudio.exe`。开发版不自动安装离线科研内核；测试完整功能请使用隔离安装目录。
- 原仓库包含经核验的前端资源，默认不重写。更新时可加`-RebuildWeb`，从三个npm锁文件重建阅读、公式及图谱组件，复核差异后再发布。若要额外运行浏览器UI回归，将`PLAYWRIGHT_PATH`设为测试机已安装的Playwright模块路径；脚本只使用合成样本。
- `-Release`从锁定来源还原93个科研wheel及微软离线运行时，校验原始文件，再排除不随应用分发的VC和Intel运行库、规范化RECORD。使用固定清单打包，校验对应源码索引、SBOM与许可文本，隔离测试后才写入`dist/PaperStudio-3.6.1-Setup-x64.exe`与配套`.sha256`。`PAPERSTUDIO_BUILD_CACHE`可选指向由`installer/build.py`的`stage_science`使用同一版本清单生成的公开科研组件ZIP；任何摘要不匹配都会阻断构建。无需任何私人缓存或论文。依赖摘要固定不代表不同编译时间生成的PE文件逐字节相同。
- 发布时同时提供对应的应用源码、上游源码包和许可证文件，详见[再分发说明](../legal/REDISTRIBUTION.md)。如需变更依赖，不得绕过摘要检查，须重新审核组件来源及其许可。
