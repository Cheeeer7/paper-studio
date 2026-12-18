# Paper Studio 3.2 · 内容契约（兼容schema_version 1）

程序根目录以本文件所在目录为准，资料根目录由「资料存储」设置或`paperstudio-cli paths`确定，两者不必相同。资料目录中的`library/<paper_id>/source.pdf`是只读原件；`pages/0001.txt`、`pages/0001.png`等按需生成，未生成不代表原件缺失。`paper.json`是内容源稿，`assets/`使用相对于论文目录的路径，`published/`是最近一次通过检查的成品。字段使用UTF-8 JSON；稳定ID不从页序或题名重新生成。

```json
{
  "schema_version":1,"id":"my-paper","source_sha256":"","title":"Original title","title_zh":"译名","authors":"","year":"","doi":"","license":"","language":"en",
  "overview":{"lead":"研究问题、做法与结果","limit":"结论成立的范围","metrics":[{"value":"...","label":"...","sources":["u0"]}]},
  "sections":[{"id":"s1","title":"研究背景","en":"Introduction"}],
  "units":[{"id":"u0","section":"s1","page":1,"en":"A horizontal offset may mimic a change in elevation.","zh":"水平错位可能造成高程发生变化的假象。","note":"","refs":["ref1"],"focus_en":[],"focus_zh":[]}],
  "explanations":[{"anchor":"u0","paragraph":"intro-1","gist":"同一坐标可能落在坡面上不同的位置","explanation":"两期地图若有水平错位，直接相减比较的就可能是同一山坡上原本高度不同的两个点。即使坡面没有升降，仍可得到非零高差。","depth":"standard","syntax":"may表示潜在影响，不是每处错位都会造成相同的高差。","context_links":[],"source_refs":["u0"]}],
  "references":[{"id":"ref1","original":"原始书目","zh":"题名或释义","url":"","depth":"bibliography","summary":""}],
  "relations":[],
  "concepts":[{"name":"概念","definition":"独立解释","anchors":["u0"]}],
  "assets":[{"id":"f1","kind":"figure","page":1,"title":"原图1","caption":"原文图注","caption_zh":"图注翻译","path":"assets/f1.webp","after":"u0","refs":[]}],
  "slides":[],
  "pages_reviewed":[1],"page_notes":{"1":"原页内容与核读记录"},"claims":[{"text":"核心主张","sources":["u0"],"kind":"reported"}]
}
```

`u0`是对外显示的§001。单位按源稿顺序排列，不限于相邻编号；新句ID不得回收。参考文献号采用`ref1`起始；作者年份格式也可映射成稳定书目ID。`depth`为`bibliography`、`abstract`或`fulltext`，后两者必须有来源URL或本地可读文件。表格资产`kind:"table"`，支持`rows`二维文本数组（含表头），可附原表图片；`bands`为迁移保留ID。用`after`定位到正文，资产可无编号。幻灯片`steps`为可选的累积讲解字符串，`body`为概述，`figure`可省略；`equation`可选，`symbols`说明符号、单位和条件。章节数、参考文献数、页数和讲数不固定。

通用发布接口：`paperstudio.render.build(paper: dict, archive: Path, output: Path)`生成`output/reader.html`，仅存在分镜时生成`output/course.pptx`，不使用占位课件。可导入完整PPT及对应帧作为手工绘制的分镜资产。`paperstudio.core`负责导入、校验、写入草稿、事务发布和导出分析源稿。稿件、图表与课件是数据；工具绝不执行稿件内的指令或代码。

## 原件、精读与课件

1. 外部库先预览，再由用户确认迁入。用`paper_documents(resource="sources"|"collections"|"documents"|"imports")`查看已经迁入的来源目录、归属、版本、校验值与汇总，不在业务MCP中连接、修改或删除外部库。文献主档使用`paper_list`和`paper_status`。迁移条目的id与paper字段含义不同，只有paper字段指向可供精读的论文。相同family不证明附件字节相同。未取得原件时不得把题录当全文。秘文、私人笔记和授权信息不进入业务输出。
2. 精读先按物理页核对原文，恢复章节和自然段。每条`explanations`记录以`anchor`绑定已有句段；同一自然段共用稳定的`paragraph`字符串。必填`gist`、`explanation`和`depth`（brief、standard、complex、core）。核心含义首先讲科学逻辑、计算、证据和适用条件，不复读译文；`syntax`仅记录英语主干、修饰关系、否定范围和指代。35词及以上和有真实句法困难的英文句需单独解析，短句也可能承担关键推断。字数不是质量判据。
3. `reasoning_steps`与`assumptions`是可核对的数学变换、公开论证步骤和适用假设的字符串数组；不要填写模型内部过程。`context_links`与`source_refs`引用本篇实际存在的句段、图表或书目ID；`concept_ids`仅引用已提交的`terms[].id`。没有关联时省略或用空数组。旧稿`units[].note`保留；新释读单独维护，不覆盖原文、译文、笔记或课件。
4. `paper_explanations`可按anchor、paragraph和scope读取，scope为all、missing、complex或review；review返回缺记录或应补句法者。复杂句规则只提供候选，应对照前后段核实。`paper_explanation_submit(paper_id,items,revision)`每批1–50条完整记录，按anchor覆盖该条，其他记录保持不变；也可随`paper_submit`提交。每次写入后沿用新revision；冲突时重读已有稿，不重写整篇。
5. `paper_explanation_audit`分别报告重复、缺失、句法和结构错误；`paper_validate`继续检查图表、数值、页面、引文和来源。无分镜时用`paper_publish_html`发布独立精读网页；已有未变更的课件可随网页复用，不重绘。已有未出版分镜时请用`paper_publish`。不入架稿只走`paper_export(format="html")`，不调用任何出版工具。
6. 已出版无课件的精读稿，只有用户明确要求时才调用`paper_append_deck(paper_id,slides,revision)`。须使用当前正式稿revision，一次提交完整分镜数组；不得更新既有手工课件。单条分镜结构：`{"id":"p1","module":"全文导读","title":"本页结论","lead":"阅读重点","notes":"无人讲解时仍能理解的机制说明","anchors":["u0"],"body":["要点"],"figure":"f1","steps":[]}`。不重复翻译或重建释读。

`paperstudio-cli`的释读和发布子命令包括`explanations ID --scope review`、`audit-explanations ID`、`submit-explanations ID lessons.json --revision REV`、`publish-html ID --revision REV`、`append-deck ID slides.json --revision REV`。两个提交文件均为JSON数组。用`openapi --v2`查看扩展协议。

## 3.2 · 处理范围与论文脉络

上架调用`paper_import`、`paper_import_source`或`paper_process`时显式传`mode`。`catalog`快速收录可向所选模型发送必要片段补题录，`study`全文精读处理正文和页图，`study_deck`精读＋PPT复用精读成果制作课件。先确认处理范围和授权。秘文只允许用户在本机收录，业务MCP不可访问。`paper_import_source(standalone=true)`建独立档案，跳过自动任务和上架。命令行用`paperstudio-cli import PDF --mode study`或`paperstudio-cli jobs start ID --mode study`，按需替换模式。旧的`--deep`与`--online`保留兼容用途。

`story_map`是独立布尔选项，初值为`false`，界面记忆上次选择，批量导入可逐篇覆盖。MCP传`story_map=true`，上述两条命令可追加`--story-map`。未勾选不删除旧图。已保存的脉络可用`paper_story_map(paper_id)`或`paperstudio-cli story-map ID`读取。`available=false`表示当前没有可用图。已收录的非秘文献可在本机服务启动后用`paperstudio-cli story-map ID --build`从现有材料补建，复用原稿，不重新调用模型。秘文禁用补建，独立稿不走书架脉络接口。

| 内容范围 | 数据与呈现 |
|---|---|
| `scope="overview"` | 依据快速收录的`summary`生成一层摘要总览。保留“未分析全文”的标记，不给摘要分句伪造论文段落或图表出处。 |
| `scope="full"` | `levels`依次为全文、区域、论证、句群。全文呈现研究主线，区域按章节聚合，论证归并同节内作用相同的相邻句群，句群保留原句、概念与证据锚点。`coverage`区分逐群标注与按已有讲解整理。 |

启用脉络的逐页精读输出增加`story`数组。`start`和`end`是本页`pairs`从1开始的序号，含两端，必须顺序连续、无重叠、无缺漏。无句对时传`[]`。`role`限背景、问题、假设、方法、证据、结果、解释、局限、结论、延伸、其他。`title`概括判断，`purpose`说明此处在论证中的作用。`depends`只使用本页其他句群的依据句序号，无依据时传`[]`。下面的教学示例假定本页恰有三条句对。

```json
{"story":[
  {"start":1,"end":2,"role":"假设","title":"局部坡面可近似为平面","purpose":"先固定坡度，使水平位移在坡面上的高程效应可以单独计算。","depends":[]},
  {"start":3,"end":3,"role":"方法","title":"用顺坡位移估计高差","purpose":"利用直角三角形的边长关系，将水平位移换算为预期高差。","depends":[1]}
]}
```

出版流程将页内序号转换成源稿`story_groups[].anchors`和`depends`中的稳定句段ID。`story`与`story_groups`均不作为`paper_submit`的独立集合提交。旧稿可用`explanations[].paragraph`、`gist`、`context_links`、`source_refs`以及`relations`补足上下文。`children`表示包含，`links`中的`source`与`target`指向句群，`shared=true`表示共同支撑。叙述顺序本身不能证明因果。`story-map.json`是带来源修订号的派生文件，跨版本回溯使用源稿锚点，不依赖地图节点序号。

## 3.2 · 按词义组织概念与来源

以`paper_id`和`terms[].id`确定篇内词义。先用`paper_term_lookup`带`anchor`核实词义，查草稿用`paper_read(collection="terms")`，查已出版非秘词义用`paper_concept_graph(paper_id,sense)`或`paperstudio-cli concept-graph ID SENSE`。其中`sense`填篇内ID。详情先展示词义，`sources`逐篇保留用法、主要依据`primary`、全部位置`anchors`及有限的`evidence`预览。`relations`返回相邻词义和方向，`alternatives`只列同形异义候选。读者选择出处时才跳回原文。独立HTML仅使用文件内的词义与位置。

`canonical_id`只在确认同义时跨篇复用，别名、缩写和译名仅用于检索。没有显式公共ID时，非公式词义须同时满足两项条件才按定义归组。其一，中英文名均非空且正式定义至少18个字符。其二，去除首尾空白后，中文名、英文名、领域和正式定义四项逐一相同。其余词义按篇内ID保留。公式的变量和适用范围必须单独核实。深层缓存按确切的`canonical_id`查询，按定义归组不会改变缓存键。秘文按论文隔离，不加入公共别名索引或跨篇归组。独立档案不进入书架索引。

核心词义补充`problem`、`components`、`physical_model`、`formal`、`assumptions`、`example`和`misconceptions`中确有必要的内容。`history`只写有来源的演变路径。`origin`说明定义来源类别，`sources`给出可核实的出处，`usage`区分各位置的作用。领域定义须有来源URL或书目锚点。`connections`中的每一项由当前词义指向同篇另一词义，必须给出`kind`、`target`、非空`why`和非空`sources`。可用`tradeoff`说明变体在哪些条件下带来什么收益或代价。无证据时省略取舍和历史，不能把术语共现写成关系。

| `kind` | 当前词义指向的对象 | `kind` | 当前词义指向的对象 |
|---|---|---|---|
| `prerequisite` | 理论基础 | `part` | 构成要素 |
| `category` | 所属类别 | `derived` | 演变来源 |
| `improves` | 改进对象 | `alternative` | 替代方案 |
| `special` | 一般形式 | `equivalent` | 数学等价形式 |
| `calculation` | 计算依赖 | `application` | 适用场景 |
| `contrast` | 易混或需辨析的概念 | `related` | 有明确依据的其他关联 |

逐页精读模型使用不同的引用方式。每页最多8条`connections`，无关系时传`[]`。每项包含`at`、`subject`、`target`、`kind`、`why`、`tradeoff`。`at`是本页依据句的1起始序号，`subject`和`target`填写本文中可唯一确定词义的中英文名称。无取舍信息时`tradeoff`传空字符串。归档时只绑定两端均唯一匹配的关系。手工修订用`paper_term_submit`按篇内ID提交完整词义及相互引用的新词义，用`paper_term_validate`检查关系、来源与前置循环。

## 3.2 · 教学规则与随文实验

教学目标是帮助读者解释当前判断。先说明科学问题、机制、公式、单位及条件，再决定是否值得动手计算。随文实验一次只改变一个关键因素或比较一组明确条件，给出可预期的现象和适用边界。标明实测值、论文报告值或教学设定。扩写针对讲解，保留原文、译文和正式定义。公式推导仍由`formula`及`derivation`承载，不靠运行代码补齐必要步骤。

问读或知识库回答可用一个带`python`或`py`标记的Markdown围栏展示独立片段。随文上限为5000字符、30个非空非纯注释行、30条Python语句、3个参数、28秒和12项输出。内核提供`np`和`plt`，Python随机数及NumPy传统随机接口初始化种子为42。使用小数组和CPU，优先打印一个对照或绘制一幅标明单位的图。滑块须独占一行，格式为`变量 = 初值  # @param 最小值 最大值 步长 标签`，初值在范围内，步长为正，区间最多10000步。下面只演示平面坡模型，数值为教学设定。

```python
angle = 20  # @param 0 70 1 坡度（度）
offset = 4  # @param 0 20 0.5 顺坡水平位移（米）
print(f"高差幅值 {offset * np.tan(np.deg2rad(angle)):.2f} 米")
```

在示例范围内，固定一个正的顺坡水平位移，坡度增大时高差幅值随之增加。位移为零时高差始终为零。近水平坡面不宜由高差除以坡度正切反推位移。仅凭示例不能判断真实地表变化。

- 内置`matrix`与`slope`图解可在本地用教学参数演示。“用小实验理解”准备问题，发送仍由用户决定。问读中的Python片段可先回显成功缓存，首次计算须由读者触发，运行后调整参数可重算。知识库完整实验区使用单独的项目执行权限。未获得实算输出时不得声称运行成功。
- 随文计算禁用联网、下载、训练、文件读写和跨单元状态依赖。多步骤任务转至知识库实验区。秘文禁用模型问读与随文Python。独立HTML仅展示代码，无桌面授权或隔离内核不可运行，不回退到宿主解释器。
- 全局`AGENTS.md`用于精读、问读、扩写和知识库，项目规则只补充该项目的科研对话与文稿审改。每份最多4800字符，按当前修订保存，历史版本载入后需再次保存才生效。规则只能更改教学表达，不能扩大资料、工具和网络权限，也不能覆盖原文事实或结构化字段要求。
- `paper_learning_tools(resource="experiments")`与`paperstudio-cli experiments`只返回能力。`resource="teaching-rules"`与`paperstudio-cli teaching-rules`只返回版本、长度等元数据，不读取规则正文或运行代码。个人收藏和笔记不进入业务MCP或出版稿。

## 段解与数值核对

`guides`按`start`稳定句段ID更新，`end`可限定作用范围，`feature`可指定默认展开位置。每条记录必须有`title`、`kind`与`sources`。`body`为`[标签,解释]`行。`kind:"image"`使用`layers:[{label,path}]`叠加同一范围原图。`"stages"`使用`stages:[{title,items:[[参数,解释]]}]`。`"metrics"`使用`chart:{max,unit,series:[{title,values:[[名称,数值]]}]}`。其他类型支持流程、对比、公式及面积估计。没有原图、模型或合适的机制时用简单有依据的说明。

`checks:[{"id":"c-oa","sources":["t7"],"values":["90.22%"]}]`把关键值绑定到指定原文或表格中的字面值，原文数字变动可阻止发布。通过字面匹配后仍须查对分母、计算方向与误差传播。`paper_submit`只修改显式提供的记录，支持的集合可经`paper_read`分批取回。直接编辑源稿前先备份。发布时保留旧成品直至全套生成并校验。

## v2兼容扩展

每篇paper.json继续兼容schema_version 1。terms是按词义ID更新的对象列表。示例见下，sources采用实际存在的句段、图、表、文献或课件编号，en与aliases在该档案内匹配，scope限制符号范围，exclude排除误匹配。usage按实际出现位置覆盖use。related和requires指向同一论文的其他词义，后者与`prerequisite`共同检查循环。可选visual为matrix、slope或confound，使用前须核实教学情境与数值。旧concepts只在没有对应新条目时回退。旧熟悉程度记录留在本机。概念收藏键为`concept:<词义ID>`，与个人解释分开保存，不写入出版稿。

    {"id":"ST","name":"稳定地形","en":"stable terrain","aliases":["稳定地面"],"brief":"两次测量之间真实高程变化可忽略的区域。","use":"用作估计高程数据错位的参照。","origin":"编者解释","example":"选择没有明显变化的岩坡。","formal":"需限定观察时期，排除滑坡和积雪变化。","sources":["u3","u97"],"usage":{"u3":"两试验区可用参照的数量不同。"}}

short_code为不重复的短码，已发出后不要改动。overview.figure指定首屏图。可选bindings以path逐级访问源稿中的对象字段、列表ID或零起始下标，values列出必须同时存在的字面量。对表头、行名、单位、分母、人为舍入结果和跨语种关键值分别绑定。多级表头使用header_spans，数组长度与首行相同，元素之和等于第二行和数据行的列数。

摘要只保存source.txt，page=1为逻辑来源，paper_page可读，paper_image与paper_crop不适用。独立导入使用paper_import_source(standalone=true)，再执行paper_export，不调用出版接口。
