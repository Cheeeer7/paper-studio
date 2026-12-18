# Paper Studio 3.6.1 · 安装与开发环境

**发行版：** 从[Releases](https://github.com/Cheeeer7/paper-studio/releases)获取Windows x64安装包及SHA256SUMS.txt。先在目标机准备微软Visual C++ x64运行库；离线可以预先下载。参阅[安装与维护](installer/README.md)。不要在已安装的程序目录执行源码构建，不安装外部MCP或修改其他客户端配置。

**源码：** 从Git克隆或解压本版Source.zip到独立NTFS目录，依照[贡献指南](CONTRIBUTING.md)运行 `pwsh -NoProfile -File tools/bootstrap.ps1`。不要将个人资料、API Key、登录状态、模型权重或本机缓存复制到仓库。

---

## 旧版精简包说明（不用于3.6.1源码包）

**源码精简ZIP。** 以下步骤只适用于`PaperStudio-Windows-Core.zip`。压缩包提供源码、桌面入口、原生Codex CLI和前端阅读资源，初装通常需联网获取Python依赖。`install.ps1`只准备基础环境，无法单独提供3.5完整离线包的隔离科研内核、智能聚类运行库、微软运行时安装器及Zstandard组件。需要直接使用这些功能时安装完整EXE。先检查ZIP内的`pyproject.toml`和`MANIFEST.json`，不要将旧版ZIP当成本次3.5发行文件。

## 1. 解压到目标，不嵌套两层

使用PowerShell 7。将用户明确给出的绝对路径赋给`$Dest`，ZIP所在路径赋给`$Zip`，不要照搬示例盘符。`install.ps1`、`paper.py`应直接位于`$Dest`。目录已存在且不为空时，不要用`-Force`覆盖：先确认是同一版本的既有安装再执行幂等安装；若是其他项目、旧版本或装有用户数据，停止并告知。不要复制当前电脑的Codex凭据、配置文件或密钥。

```powershell
$Zip = 'D:\Downloads\PaperStudio-Windows-Core.zip'
$Dest = 'D:\研究工具\论文阅读'
if (-not [IO.Path]::IsPathFullyQualified($Dest)) { throw '需要绝对安装路径。' }
if ((Test-Path -LiteralPath $Dest) -and @(Get-ChildItem -LiteralPath $Dest -Force).Count) { throw '目标不为空，请先检查。' }
Expand-Archive -LiteralPath $Zip -DestinationPath $Dest -ErrorAction Stop
```

可先将ZIP的SHA-256与来源方单独提供的值比较。`MANIFEST.json`列出了包内其他文件的长度与SHA-256，用于检查解压完整性；它不是数字签名。

```powershell
$manifest = Get-Content -LiteralPath (Join-Path $Dest 'MANIFEST.json') -Raw -Encoding utf8 | ConvertFrom-Json
foreach ($f in $manifest.files) {
    $item = Get-Item -LiteralPath (Join-Path $Dest $f.path) -ErrorAction Stop
    if ($item.Length -ne $f.bytes -or (Get-FileHash -LiteralPath $item.FullName -Algorithm SHA256).Hash -ne $f.sha256) { throw "文件不符：$($f.path)" }
}
```

## 2. 安装并注册

先确认Windows x64、PowerShell 7、`uv`与WebView2 Runtime可用。使用Python 3.11，优先使用已有解释器，缺少时由uv获取。包内原生CLI可注册MCP，无需额外安装Node.js、npm或Codex。按用户授权和本机软件安装策略处理前置工具，不更改系统执行策略。PowerPoint缺失时分别记录本地PPTX检查结果和未执行的原生放映核验。

```powershell
& (Join-Path $Dest 'install.ps1') -DesktopShortcut
```

新装后应有空的`library`、`论文书架.html`、桌面快捷方式、名为`paper-studio`的用户级stdio MCP和同名Skill。若该名称已指向另一个目录，不要自动解绑、覆盖或删除；应让用户决定保留哪一份。无需桌面图标可去掉`-DesktopShortcut`。明确不注册MCP及Skill时使用`-SkipCodexRegistration`，仍可启动工作台。可用`-CodexBin`指定用于注册的外部CLI，不改变工作台批处理使用的版本。

双击安装目录根部的`PaperStudio.exe`或桌面快捷方式。保留完整目录，单独复制启动器无法运行。阅读已制作的论文、数学排版和检查CLI版本无需登录。问读、收录、精读和科研智能体均可在「设置→AI服务」按用途选择兼容服务。使用Codex原生登录时，由用户在本机执行登录，不能要求其发送密钥、配置文件或登录回调地址。

```powershell
$Cli = Join-Path $Dest 'desktop\cli\node_modules\@openai\codex-win32-x64\vendor\x86_64-pc-windows-msvc\bin\codex.exe'
& $Cli --version
& $Cli login
```

包内原生程序来自官方`@openai/codex@0.177.4`的Windows x64发行版，保留原目录及Windows沙箱助手，不含语音和可选代码模式。发行许可、声明和npm锁文件见`desktop/cli/`。安装时核对三项程序的SHA-256并运行版本检查，不会替换系统CLI。

## 3. 验收后再交付

```powershell
$Python = Join-Path $Dest '.venv\Scripts\python.exe'
& $Python -X utf8 (Join-Path $Dest 'tools\verify_install.py')
& $Python -X utf8 (Join-Path $Dest 'tools\verify_install.py') --powerpoint
```

第一项从独立工作目录启动当前安装的MCP，执行工具发现、读取资源与`paper_list`。在隔离空库中检查，避免读取真实档案。第二项为可选的临时演示文稿和离线网页检查。只有在安装了PowerPoint且实际启动放映时，才能记录原生放映核验通过。新开Codex会话后再检查能否发现`$paper-studio`并实际调用`paper_list`。服务端工具发现和桌面客户端是否完成注册应分别报告。

交代实际安装位置、版本、Skill与MCP是否已注册、可离线使用的功能和未完成的验收。不要为了验证安装而自动分析论文或请求计费模型。上架论文需由用户指定快速收录、全文精读或精读＋PPT。脉络图是独立的可选项。普通附件直接收录，不自动发给模型。课件准则保存在`skills/paper-studio/references/ppt-authoring.md`。

### 桌面版

精简包提供`desktop/bin/PaperStudio.exe`和WebView2 SDK/Loader。`启动桌面阅读.cmd`打开使用本机回环地址的桌面工作台。精简包需另行具备系统WebView2 Runtime。桌面版的公开HTTPS文献链接可在独立的侧边WebView2配置中打开，也可以手动交给系统浏览器。侧边网页不能通过宿主对象或网页消息调用本地研究工具。普通浏览器模式下外部网页使用新标签。

3.2多格式阅读的隔离验收使用普通购物清单和代码片段，已覆盖PDF分页、查找、旋转和缩略图，DOCX预览及笔记，Markdown公式和表格、GB18030文本、代码定位恢复、Notebook已有输出、受限HTML与CSV。另以桌面Word核对旧DOC临时转换，并在独立WebView2中核对公开HTTPS导航、页内查找、两侧停靠及关闭。不要据此推断所有网页均能登录、复杂Word文件能逐页还原，或真实论文和模型已通过测试。

桌面源码基于J7 Surf MIT项目固定提交，改动版保留原作者许可证；Microsoft WebView2 SDK的LICENSE、NOTICE、NuGet归档和SHA-256一并打包。源码重建命令：pwsh -NoProfile -File .\desktop\build.ps1。此命令验证固定SDK归档SHA-256后编译x64程序，不修改系统安全设置。

## 更新、数据与可选模型

以`tools/verify_install.py`实际返回的工具和资源数量为准。用户明确需要E5时，再通过PowerShell 7和uv运行`tools/install_semantic.ps1`。脚本会下载推理依赖、校验权重并运行本地向量索引。日常离线安装无需运行此脚本。

桌面主导航为书架、概念、笔记和知识库。升级前保存编辑、暂停任务、关闭工作台并停止书架服务。通过「设置→资料存储」或`paperstudio-cli paths`核实资料根目录，备份完整资料库，包括隐藏资源、历史版本、实验和文稿。源码版默认使用项目目录，EXE安装版默认在当前用户的本地应用数据目录下独立存储。更换安装路径后请选回原资料根目录，勿覆写唯一副本。
