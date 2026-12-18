<div align="center">

<img src="docs/assets/icon.svg" width="62" alt="Paper Studio">

# Paper Studio

**Read beyond translation.**

[下载 Windows 版](https://github.com/Cheeeer7/paper-studio/releases/latest)　·　[在线精读示例](https://cheeeer7.github.io/paper-studio/)　·　[使用手册](使用说明.md)　·　[English](README.en.md)

</div>

**一条消融带，可能只是两张高程图没有对齐。** 在[《冰川真的变薄了吗？》](https://cheeeer7.github.io/paper-studio/)里，试着把水平偏移从−4米调到0。坡角没变，表观高差却从−2.31米回到0。点开公式，可以看到这个数是怎样算出来的。

[![真实双语阅读器：左侧目录，中间中英句对，右侧随文释读与可调坡面实验](docs/assets/reader.png)](https://cheeeer7.github.io/paper-studio/)

Paper Studio是一款本地优先的科研阅读工作台。选中一句原文，在侧栏理解作者的科学判断，再按需展开句法、术语和推导。遇到读不懂的一步，可以只追问那一步，不用离开正文重新查找位置。

## 从一句话读到整篇论文

- **读懂推理。** 双语句段共用定位。展开释读或概念，回看相关公式与图表；并排比较两篇论文，分别保存位置。
- **沿着证据阅读。** 缩放论文脉络图，从问题、方法、结果进入具体句群。概念树区分词义、前置概念和来源。
- **动手验证。** 桌面版可在隔离环境运行小型Python实验、调整参数并查看图像。网页示例使用浏览器本地计算，不运行Python或连接模型。
- **保留研究记录。** 整理原件、附件、颜色标签、摘录和笔记。Zotero与腾讯ima迁移先预览，能否取得原件取决于来源权限。

<details><summary>看一段操作演示</summary>

![从句子打开推导并调整坡度](docs/assets/demo.gif)

</details>

<details><summary>查看研究脉络图</summary>

![原创建模短文的脉络图](docs/assets/map.png)

</details>

## 开始使用

1. **先试读。** 打开[在线示例](https://cheeeer7.github.io/paper-studio/)或下载Release里的单文件Demo。示例是原创教学短文与理想化模型，不是实测研究。无需登录或API Key。
2. **安装。** Windows x64，推荐本机NTFS磁盘。提前准备[微软Visual C++ v14 x64运行库](https://aka.ms/vc14/vc_redist.x64.exe)。从[Releases](https://github.com/Cheeeer7/paper-studio/releases)获取安装程序和`SHA256SUMS.txt`，核对摘要后运行。安装包**未签名**；哈希只校验内容，不证明发布者身份。WebView2离线安装器已随包提供。若需PyTorch，另按[安装说明](installer/README.md)启用Intel OpenMP。
3. **打开工作台。** 从开始菜单启动，选择「导入资料」。仅保存文件请选普通资料；「快速收录」整理题录，「全文精读」生成双语研读稿，「精读＋PPT」再制作课件。脉络图可选。
4. **按需配置AI。** 设置→AI服务，或使用本机Codex登录。已有研读稿可离线阅读。收录、精读、问读、外部检索和绘图可能联网和计费；精读可能发送全文及页图。模型输出请回到原文和数据核对。

> **隐私边界**　资料保存在本机，不等于自动加密。敏感文献在导入前选「秘文」。请勿把本机回环服务暴露到公网。工作台和在线示例均不需要上传你的私人书架；在线示例不包含桌面服务或个人配置。

## 开发与复现

```powershell
git clone https://github.com/Cheeeer7/paper-studio.git
cd paper-studio
pwsh -NoProfile -File tools/bootstrap.ps1
.\paperstudio-cli.exe --version
```

依赖、测试和干净构建见[贡献指南](CONTRIBUTING.md)。[开发接口](DEVELOPER.md)包括CLI、本机API、MCP与扩展；[讲解数据契约](CONTRACT.md)说明从原文到讲解、术语、推导和课件的关系。另见[更新日志](CHANGELOG.md)、[路线图](ROADMAP.md)与[安全说明](SECURITY.md)。

## 作者与许可

Created by cheer, with AI-assisted design, engineering and testing using OpenAI Codex.

Copyright (C) 2026 cheer · [AGPL-3.0-only](LICENSE) · [引用本软件](CITATION.cff)

独立项目，不代表OpenAI、微软或其他上游项目。第三方组件保留各自许可，详见[致谢及许可](THIRD-PARTY-NOTICES.txt)、[SPDX清单](SBOM.spdx.json)与[对应源码说明](legal/REDISTRIBUTION.md)。软件许可不改变你所阅读论文、个人笔记及原始研究数据的权属。
