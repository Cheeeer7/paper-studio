# Paper Studio 3.6.1 · Windows开发指南

桌面入口是安装目录中的PaperStudio.exe；命令行入口为同目录的paperstudio-cli.exe。如果没有勾选添加到PATH，请在安装目录的PowerShell中用 .\paperstudio-cli.exe。CLI使用随程序分发的Python，不要求系统Python或Node。所有数据命令以UTF-8输出，成功返回0；检查失败或执行错误返回非0，错误信息写入标准错误。参数含空格时请用引号。

## 3.6.1公开构建

参考[贡献指南](CONTRIBUTING.md)。版本号取自项目元数据。文献、位置和任务均由本机资料库管理；面向桌面的学习统计、模型密钥、临时会话、运行诊断没有对外开发者读取权限。不要将内部工作台端点作为可公开部署的云API。WebView2仅是桌面外壳，GitHub Pages只提供独立教学样例。

## 全局服务、进度和用量

文本服务以当前激活配置为准。自定义服务使用内置Codex单轮进程和临时回环传输，复用HTTPS域名检查与Responses解析，不修改用户Codex配置，不自动重复发送。聊天的model和reasoning.effort仅覆盖当前请求；密钥、地址与版本仍由服务端校验。`/api/jobs`仅在桌面请求`preview:true`时给出可公开的摘要与活动计数，开发者接口不附带预览。`/api/usage`需要工作台设置请求头。`token_events`仅记录非秘任务的计量字段与不可逆摘要，绿墙分析在本地完成。迁移保留旧用量基数，不推算历史日期。发布稿只在内存中适配聊天选择器。

## 3.4的精读封面

`jobs.Worker.finalize`只在成功创建新的双语出版稿后请求一次封面，随后与课件和索引独立执行。`jacket_draw.brief`只取当前原件摘要、研读主线和少量图注。内置Codex通过临时只读会话绘图，矢量输出严格过滤图元后光栅化，不执行模型代码。独立Images服务只接受一次请求的内联图片，不跟随返回链接。`jackets`以原件SHA-256关联图册，按篇互斥，同时至多绘制两张。生成状态与成品分开写入；中断不自动重发。手动操作要求工作台能力及当前封面版本。副本仅允许图册和按摘要命名的WebP，不包含进度、模型密钥或缩略图缓存。

## 3.3的阅读交互

`paper_colors`按论文ID和1至9的色位存储状态及变更时间。切换在SQLite写事务中读取并提交。多选状态按全部移除或补齐缺项处理。加密副本按色位合并，移除状态一并保留，时间相同时移除优先。独立稿、秘文和未授权共享来源沿用原同步边界。颜色不会出现在只读开发接口的文件夹列表或问读上下文中。

`appearance.js`在桌面应用的IndexedDB保存缩放后的图片及取景参数。受控子页面只接收颜色。`PaperLens`支持普通图像和PDF.js按可见区域重绘。已托管的3.2稿件打开时在内存中更新查看器，原有分析、课件和存档内容不变。

## 3.2的阅读与教学接口

`import`和`jobs start`可添加`--story-map`，对应MCP的`story_map`布尔参数，默认关闭。快速收录限摘要，精读稿可保留分层句组。`paperstudio-cli story-map paper-id --build`通过运行中的工作台使用现有稿件构建地图。去掉`--build`只读取已生成内容。

| CLI子命令 | v2只读路径 | 可见内容 |
|---|---|---|
| `concept-graph paper-id sense-id` | `/concept-graph?paper=paper-id&sense=sense-id` | 指定词义、来源和直接关系 |
| `story-map paper-id` | `/story-map?paper=paper-id` | 现有脉络及范围 |
| `folders`、`topics` | `/folders`、`/topics` | 允许公开的文件夹名、非秘资料的主题缓存 |
| `teaching-rules`、`experiments` | `/teaching-rules`、`/experiments` | 规则版本与实验能力，不含个人规则或执行权限 |
| `storage-audit` | `/storage-audit` | 非秘资料空间统计 |

MCP对应`paper_concept_graph`、`paper_story_map`和`paper_learning_tools`。主题使用词义、标题摘要和关键词、方法与数据集、参考文献的分通道TF-IDF及加权近邻图。初始权重分别为0.55、0.25、0.15和0.05，按双方有效通道重新归一。Louvain的社区只作为查找线索。非秘文献相似性不构成概念等价的证据。

随文实验以一个完整的Python围栏代码块展示。每个可调参数单独占一行。`# @param`之后依次写最小值、最大值、步长和标签，最多三项。内核预载NumPy与Matplotlib。下面的代码观察斜率变化，输出直线末端值与图像。

```python
k = 2  # @param 1 5 1 斜率
x = np.arange(5)
print(k * x[-1])
plt.plot(x, k * x);
```

文档阅读与问答使用本地受控接口。实验结果仅在对应上下文、代码和程序版本匹配时复用，保留最近96份成功结果。用户可单独保存当前实验的静态HTML。安装目录、资料库、系统凭据和教学偏好应分别管理。已整理的资源由`full_html`重建，读取优化后PDF时应分别核对来源指纹和存储指纹。

## 本地命令行

以下命令中的paper-id指list返回的id。import和jobs需先启动本机服务。新任务的目标为catalog（快速收录）、study（全文精读）或study_deck（精读＋PPT）。

~~~powershell
paperstudio-cli --version
paperstudio-cli --help
paperstudio-cli service start
paperstudio-cli service status
paperstudio-cli paths
paperstudio-cli list
paperstudio-cli import "D:\Research\paper.pdf" --id paper-id --mode catalog
paperstudio-cli jobs start paper-id --mode study
paperstudio-cli concepts --q DEM --offset 0 --limit 48
paperstudio-cli projects
paperstudio-cli models
paperstudio-cli models --provider PROFILE_ID
paperstudio-cli status paper-id
paperstudio-cli page paper-id 1
paperstudio-cli search "坡向" --limit 10
paperstudio-cli terms "DEM" --limit 5
paperstudio-cli validate paper-id
paperstudio-cli submit paper-id "D:\Research\delta.json" --revision <当前revision>
paperstudio-cli publish paper-id --revision <当前revision>
paperstudio-cli export paper-id html "D:\Research\paper-id.html"
paperstudio-cli export paper-id pptx "D:\Research\paper-id.pptx"
paperstudio-cli providers
paperstudio-cli openapi
~~~

submit遵循同目录CONTRACT.md的增量数据契约，写入前检查revision。导出会拒绝覆盖已有文件。请勿将个人Key作为命令行参数。providers仅返回配置元数据；设置页保存的是问读服务，不改Codex的登录和模型。ask与set-key保留为旧版Windows本机问读入口。停止服务请运行paperstudio-cli service stop，切换资料目录后可用paperstudio-cli service restart。

### 研读任务

~~~powershell
paperstudio-cli codex version
paperstudio-cli codex status
paperstudio-cli jobs
paperstudio-cli jobs start paper-id another-id
paperstudio-cli jobs start paper-id --online
paperstudio-cli jobs pause paper-id
paperstudio-cli jobs resume paper-id
paperstudio-cli jobs result paper-id
~~~

任务命令需先运行此安装实例的服务。首次使用在线研读可运行paperstudio-cli codex login，按官方登录流程操作。不带--online时只复用已出版分析；--online会按页将材料发送到本机已登录的Codex服务，可能计费。请勿对秘文使用。不同论文可并发，暂停后从已完成的页继续。取消和移除记录请在桌面操作。研读稿和出版稿独立，不会自动替换手工PPT或译稿。

## 本机扩展API v1

只绑定127.0.0.1:8765。打开「设置 → 开发者」手动启用，复制一次性显示的访问令牌。重新生成会令旧令牌立即失效。令牌仅用于本机扩展，不能使用AI服务商密钥替代。服务仅存令牌摘要，不接受URL传密钥。无跨域授权；建议由本机脚本或桌面扩展访问，不向远程网络映射端口。桌面自身的/api/*内部协议不属于扩展契约。此程序针对可信的单用户电脑，不构成多用户安全隔离。

OpenAPI 3.1描述：GET http://127.0.0.1:8765/api/v1/openapi.json ，无需认证，亦可从设置导出。其余端点使用请求头 Authorization: Bearer <本机访问令牌>。仅GET；返回application/json。

|相对/api/v1的路径|响应及参数|
|---|---|
|/papers|items：所有非秘、非独立档案的元数据|
|/papers/{id}|修订号、页数、核读和出版状态|
|/papers/{id}/pages/{n}|从1开始的物理页原文；以offset续读，next_offset为空表示结束|
|/papers/{id}/analysis|已出版的分析JSON，不包含个人记录|
|/papers/{id}/study|研读稿及本篇压缩摘要|
|/search?q=...|本地关键词，可加paper、kind、limit|
|/terms?q=...|中英文别名和对应词义，可加paper、limit|
|/jobs|非秘任务状态与进度|

查询q为1到240字符；limit默认为20，范围1到50。参数错误400、访问未启用或令牌错误401、不可用资源404、方法不允许405、切换资料库待重启409。切换资料库后请检查授权范围，必要时在设置中撤销令牌。接口不提供修改笔记、触发上游、读取原始对话或密钥的能力。

以下示例从终端安全提示输入令牌，不将令牌写在命令历史或源代码中：

~~~python
import getpass, json, urllib.parse, urllib.request
token = getpass.getpass("Paper Studio本机API令牌: ")
query = urllib.parse.urlencode({"q": "坡向", "limit": 5})
req = urllib.request.Request("http://127.0.0.1:8765/api/v1/search?" + query,
                             headers={"Authorization": "Bearer " + token})
client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
with client.open(req, timeout=20) as response:
    for item in json.load(response)["items"]:
        print(item["paper"], item["anchor"], item["content"])
~~~

## 数据与迁移

从「设置 → 资料存储」指定空目录复制资料，或切换到已有的完整可信资料库。目录切换不是合并；先停止研读、保存修改并关闭其他窗口，复制后保留原件。程序、用户配置和资料库是三个独立范围。原始PDF、逐页文本和出版物在library；个人记录、任务与压缩摘要在workspace/studio.sqlite。启用完整问读对话后才会在workspace/conversations按论文保存可见问答JSON。不要修改数据库内部表；开发扩展请优先使用只读API、正式CLI与MCP。包含原始对话的目录应由本人妥善保护。

## 3.0资料与精读

单篇PDF用import，批量原件迁移在桌面点「导入资料」。附件去重与来源记录分开，文件相同不等于资料来源相同。原始文件先独立存储，不生成整本页图。以下命令将paper-id替换为实际档案ID：

~~~powershell
paperstudio-cli documents --query DEM
paperstudio-cli sources
paperstudio-cli imports
paperstudio-cli collections
paperstudio-cli jobs start paper-id --deep
paperstudio-cli explanations paper-id --scope complex --count 5
paperstudio-cli audit-explanations paper-id
paperstudio-cli submit-explanations paper-id lessons.json --revision REVISION
paperstudio-cli publish-html paper-id --revision REVISION
paperstudio-cli append-deck paper-id slides.json --revision REVISION
paperstudio-cli openapi --v2
~~~

--deep对空稿逐页生成双语句对、研究主线、解释、术语和公式，经校验后单独出版HTML。不适用于已有手工稿；有稿时先审计再按anchor增量更新。失败页可继续；材料来源不确定、识别率低或图像质量不足时请核读原页。--online仍只产出逐页研读稿。独立稿不会通过自动批处理进入公共书架。

### v2读写授权

本机地址http://127.0.0.1:8765/api/v2，公开接口说明GET /openapi.json。设置→开发者分别选择v1只读、v2资料、v2操作，分别生成、轮换或停用；三类令牌互不替代。v2资料只允许GET，v2操作只允许POST。仍须使用Authorization: Bearer，POST同时设置Content-Type: application/json，不跨域。令牌持有者可进行相应的本机自动化操作，不应把操作授权交给普通第三方阅读插件。

|资源|GET|POST的action及其他字段|
|---|---|---|
|sources、collections|已导入来源、归属文件夹|无|
|imports|批次状态|extension传items和name预览题录，start传预览id和selected整数下标，仅可确认题录清单；pause、resume传批次id|
|documents|q、paper、offset、limit过滤迁入资料，独立于v1的papers档案列表|无|
|explanations|paper必填，anchor可选，读取已出版的科学讲解|无|
|extensions|内置和已装扩展的权限、版本和状态|toggle传id及布尔value，不提供任意代码安装|
|sync|已启用的本地适配器与远端保留项|preview、push、pull传path、password、include_shared；cancel无需口令|
|reading-state|paper必填，读取本机与设备进度|position传paper、anchor、offset和当前reader.last的rev；初次为0|
|jobs|非秘任务进度|start、pause、resume传papers数组，start必须另传mode，可能产生模型费用|
|processing|可选处理目标|无|
|concepts|q、paper、offset、limit过滤公开概念，不含个人状态|无|
|projects|仅展示用户主动公开的项目名和成果名|无|
|models|已配置的模型和用途，不返回地址和密钥|discover传已保存配置的id，仅向对应服务取模型列表|

MCP新增paper_processing_options、paper_process、paper_concepts、paper_projects。paper_import及paper_import_source上架时必须明确选择mode；独立稿使用standalone。v1仍为只读。内核执行、Word操作、私人聊天和任意文件访问不开放给开发令牌或MCP。

示例：GET /api/v2/explanations?paper=sample-ridge&anchor=u23；更新扩展状态 POST /api/v2/extensions，正文 {"action":"toggle","id":"syntax","value":true}。密级、独立稿和目标目录约束在后端生效。副本口令只在请求中传递，不存进配置。实际服务器、商业网盘、WebDAV及S3访问均未启用。

### 扩展SDK v1

在「设置 → 扩展」从文件安装。包是UTF-8 JSON，或只含根目录manifest.json的ZIP/PSX。清单上限64KiB，包上限256KiB。仅接受id、name、version、api、kind、permissions、recipe七个字段，api为1，id仅含小写英文字母、数字、句点、短横线或下划线并以字母开头；version采用三段数字。同ID升级必须提高版本并重新确认权限。注册信息只保存在当前用户的安装专用配置目录，默认不跨设备传送。

- examples/reading.json：reader的lines是1到12条文本模板。selection.read提供{selection}和{words}，sentence.read提供{sentence}和{translation}，lesson.syntax提供{syntax}，sidebar.show允许结果在独立侧栏显示。未声明的字段和权限会被拒绝。
- examples/bibliography.json：importer的format为csv或json，fields将title、authors、year、doi映射到原字段，必须有title。file.selected只接收用户选择的文件，import.preview仅给出可勾选的题录清单。一次上限4000条或2MB，以更小者为准，实际提交另受消息长度限制。
- 第三方扩展是受限声明式模板，不提供任意JS、Python、DLL、网络和数据库访问。受信任的宿主Worker执行固定运算，超时后销毁本次实例；原生来源由内置连接器实现。无权限时不会把凭据传给模板。可暂停、卸载或进入安全模式，关闭扩展不改变已出版稿。
- 开发者模式可检查已安装清单；如导入报错，先检查编码、唯一表头、字段映射与版本。同步实现的StorageProvider接口位于paperstudio/replica.py；本文档不授权绕过服务商导出权限。

