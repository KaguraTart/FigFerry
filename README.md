# FigFerry · 绘舟

[English](README.en.md) · [快速开始](#01-快速开始) · [绘图提示词](#02-绘图提示词) · [复刻成果](#03-复刻成果) · [输出方式](#04-输出方式) · [实时绘图](#05-在-powerpoint-中发送指令) · [手动安装](#06-手动安装) · [致谢与开源](#99-致谢与开源)

把参考图或一段研究思路发给智能体，绘舟会画成可编辑的科研图。你可以在 PowerPoint 里直接改字、拖动节点，连接线会跟着移动。

## 01 快速开始

把下面整段复制到 **Codex、Claude Code、WorkBuddy、豆包桌面版、DeepSeek Harness（DSH）** 或其他支持 MCP 的智能体里，无需改写提示词。

```text
请从 https://github.com/KaguraTart/FigFerry 安装绘舟 FigFerry，接入我正在使用的智能体。
先检查系统和已有安装，按 README 配置本机 MCP 和客户端支持的 Skill，保留其他配置。
如果系统是 macOS 且已安装 PowerPoint，请一并配置实时加载项。

默认用 PowerPoint。只有我在初始化或本次任务中指定 draw.io 或 WPS 时才切换。
安装后调用 status，用 create_flow 画出“输入 → 分配 → 复核”，检查两条线是否绑定。
只交付一个可编辑文件，告诉我保存位置并释放控制权。
如果有步骤需要我来做，请给出本机对应的菜单路径、命令和检查方法。
```

打开生成的文件，拖动中间的「分配」节点。两边箭头的端点应随它移动。已装好绘舟可以直接从下一节开始。

## 02 绘图提示词

**PPTX 固定为 16∶9 宽屏（960 × 540 磅）。** 新图直接在宽屏上布局。复刻时，绘舟会把整幅图等比缩放并居中，竖图两侧留白，超宽图上下留白。PowerPoint 和 WPS 的 PPTX 共用这一规则。draw.io 保留场景画布尺寸。

先说清楚**画什么、怎么排、哪些地方要能改、结果放在哪**。下面每段都可以单独复制给智能体。

### 简单粗暴版

```text
figferry复刻这张图[嵌入图片]
```

### 上传一张参考图，复刻成 PPTX

```text
请用绘舟在固定的 16∶9 幻灯片上复刻参考图，保留原图比例和全部内容。
先用 measure_figure 测出框、文字和线段的位置，再用 design_figure 记录各区的原文和箭头方向。
遇到共享分支或立体块时调用 trace_figure，放大核实哪些线相交、哪些线真正连接。
把共享主干和每个分支都绑定到接点。立体块按正面、侧面和顶面分组，叠片逐层可编辑。
提取每个变量和公式，排成可用 PowerPoint 公式编辑器修改的原生公式，逐个核对上下标。
每区用 audit_figure 和预览对照原图，失败时用 correct_figure 修正并复审。
所有区域通过后再核对全图。重点检查反向箭头、连线穿字、漏字和换行。
文字全部使用微软雅黑，框、表格和连接线都能单独编辑。把连接线两端绑定到图形。
只把照片或复杂纹理裁成小图，保留其余部分的可编辑性。
最后只交付一份「参考图复刻.pptx」。
```

复刻时，文字错误、箭头反向或连线穿字都会阻止交付。每个区域和全图的几何布局及连接线清晰度均须达到 95%，与原图的视觉对应度须达到 90%。[查看评分方法、绘图指令和命令行用法](figferry/skills/figferry/references/review.md)。

### 复刻包含公式的图

在文字中用 `$...$` 标出公式，例如 `速度 $v_i=d_i/t$`。绘舟调用本机 [Pandoc](https://pandoc.org/installing.html) 写入 Office Math。双击公式即可编辑，正文使用微软雅黑。运行 `figferry doctor` 可查看 `powerpoint_equations`。若桌面智能体找不到 Pandoc，可用环境变量 `FIGFERRY_PANDOC` 指定可执行文件路径。

测量支持本地 OCR。在 Mac 上优先使用带 Swift 工具链的系统视觉识别，其他平台可安装 Tesseract 和相应语言包。缺少 OCR 时仍可检测图框和线段。局部测量示例为 `figferry measure source.png --crop '[40,60,300,180]'`，输入原图像素，返回全页坐标。用 `panels` 核对被连线穿过的分区边界，用 `alignment` 查找文字偏移，用 `line_evidence` 核对缺失的长线和偏离原图的连线。自动修正会重新渲染，仍需对照原图检查箭头去向。

### 从文字创作一张技术路线图

```text
请用绘舟画一页 16:9 的「无人机协同规划」技术路线图，白底、微软雅黑。
从左到右排三列，每列顶部放标题，下面放两个上下对齐的节点。
任务分配（蓝色）包含“任务解析”和“机型匹配”。
航迹规划（绿色）包含“航路搜索”和“风险校验”。
协同调度（橙色）包含“时窗分配”和“冲突复核”。
按列从上到下依次连接六个节点。
从“冲突复核”沿底部画一条红色虚线箭头返回“航路搜索”。
检查箭头不穿过文字，保存为「协同规划.pptx」。
```

### 只改已有图中的一个节点

上传上一例的文件，或把它放进绘舟工作区。

```text
请用绘舟打开「协同规划.pptx」，在第一页找到“风险校验”。
把它改成“分段风险校验”，填充色改为浅绿色 #DDF4E6，保持原有位置和字号。
只修改这个节点。检查相邻箭头仍然绑定，其他文字、位置和颜色保持原样。
保留原件，只新增一个「协同规划修订版.pptx」。
```

### 直接画进打开的 PowerPoint

```text
请用绘舟确认我当前打开的 PowerPoint 文稿是 16∶9 宽屏，并核对选中页。
在这一页之后插入一页，横向画出“数据采集 → 清洗 → 建模 → 评估”。
用四个等宽的浅蓝色圆角矩形和三条绑定箭头，文字用微软雅黑。
直接把场景插入当前文稿，读回新页并检查对象数量。不要另存文件。
```

### 指定 draw.io 或 WPS

```text
请用绘舟画一张 draw.io 流程图，从“申请航线”连到菱形“容量充足？”。
右侧分支标“是”，连到“批准飞行”。下方分支标“否”，连到“调整时窗”，再返回判断节点。
箭头两端绑定图形，分支标签可编辑。仅交付「航线审批.drawio」。
```

```text
请用绘舟为 WPS 演示画一页横向流程图，内容为“采样 → 质检 → 统计 → 归档”。
四个节点等距排列，全部文字用微软雅黑。只生成一份可编辑的「采样流程.pptx」。
```

使用 `figferry trace source.png` 可在本地查找正交分支、箭头、立体块和叠片。按原图核对候选结果后，用 `junctions` 记录接点，用 `solids` 生成可编辑组合。斜线和曲线需另行核对。[查看对象格式](figferry/skills/figferry/references/scene.md)

## 03 复刻成果

点击图片查看原尺寸，放大核对公式、连线和标注。

### 任务驱动的三维高斯地图更新框架

<p align="center">
  <a href="examples/gaussian-map.png"><img src="examples/gaussian-map.png" width="960" alt="任务驱动的三维高斯地图更新框架"></a>
</p>

<details>
<summary>对照查看同一框架的全矢量复刻版</summary>

<p align="center">
  <a href="examples/gaussian-map-vector.png"><img src="examples/gaussian-map-vector.png" width="960" alt="三维高斯地图更新框架全矢量版"></a>
</p>

</details>

### 低空航路网概念框架

<p align="center">
  <a href="examples/route-network.png"><img src="examples/route-network.png" width="960" alt="低空航路网概念框架"></a>
</p>

### 协同感知与边缘计算

<p align="center">
  <a href="examples/cooperative-perception.png"><img src="examples/cooperative-perception.png" width="800" alt="协同感知与边缘计算"></a>
</p>

### 四种空域组织方式

<p align="center">
  <a href="examples/airspace-structures.png"><img src="examples/airspace-structures.png" width="960" alt="四种空域组织方式"></a>
</p>

### 管道化固定航路空域划分

<p align="center">
  <a href="examples/airspace.png"><img src="examples/airspace.png" width="480" alt="管道化固定航路空域划分"></a>
</p>

### 下载可编辑示例

打开下方的三阶段流程图，拖动「航迹规划」折线中间的圆点，观察相邻两段线如何跟随。

[PowerPoint](examples/uav.pptx?raw=true) · [draw.io](examples/uav.drawio?raw=true) · [场景 JSON](examples/uav.json) · [PowerPoint 预览](examples/uav.png) · [draw.io 预览](examples/uav-drawio.png)

## 04 输出方式

绘舟默认交付 **一个可编辑的 PPTX**。可以在安装时选定常用格式，也可以在某次提示词里临时指定。检查用的草稿和预览会自动清理。

| 你的要求 | 绘舟交付的结果 |
| --- | --- |
| 画一张科研图 | 一个 `.pptx` |
| 画进打开的 PowerPoint | 在选中页之后插入可编辑的新页，由你在原文稿中保存 |
| 用 draw.io 绘图 | 一个 `.drawio` |
| 用 WPS 演示编辑 | 一个 `.pptx`，用 WPS 演示打开 |

绘舟通过本地 MCP 服务和 Skill 接入智能体。智能体负责理解图片和文字，绘舟负责生成对象、绑定连线和检查文件。Linux 支持后台绘图，也可以[连接 LibreOffice Impress](docs/impress.md)。

## 05 在 PowerPoint 中发送指令

在 Mac 版 PowerPoint 打开「绘舟 · FigFerry」窗格，向想用的智能体发送下面这段话。

```text
请用绘舟列出已打开的窗格，核对目标文稿并用 powerpoint_inspect 读取当前页。
接下来连续调用 powerpoint_receive 等待我的修改要求，每次等 30 秒。
收到后先核对文稿和页码，按要求修改并检查结果。
用 powerpoint_reply 把结果回复到原窗格，释放控制权。如果页面已切换，先停止写入。
```

- **查看连接**　顶部显示「已连接 WorkBuddy」或「已连接 DSH」等状态。看到「等待智能体连接」时，先让智能体调用绘舟读取当前页。
- **发送修改**　看到「发送给」旁的名称后，在窗格里输入「把本页标题改为低空航迹规划」并发送。「等待领取」时可以撤回，收到回复后检查页面并保存。
- **切换智能体**　让原智能体释放控制权，再让目标智能体读取当前页并开启收件。同名会话用短编号区分，每条指令只发给一个会话。

[查看实时工具和窗格操作说明](docs/powerpoint.md)

## 06 手动安装

[绘舟环境](#安装绘舟) · [绘图软件](#安装到绘图软件) · [智能体](#安装到智能体) · [WorkBuddy](#workbuddy) · [豆包桌面版](#豆包桌面版) · [DSH](#deepseek-harness-dsh)

### 安装绘舟

需要 Git 和 Python 3.10 或更新版本。以下操作都在仓库根目录进行。安装会生成本机专用启动配置，换机器、移动仓库或换 Python 后请重新生成。

#### macOS 与 Linux

```sh
git clone https://github.com/KaguraTart/FigFerry.git
cd FigFerry
python3 -m venv .venv
source .venv/bin/activate
python -m pip install ".[preview]"
mkdir -p output
figferry doctor
```

#### Windows PowerShell

```powershell
git clone https://github.com/KaguraTart/FigFerry.git
Set-Location FigFerry
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install ".[preview]"
New-Item -ItemType Directory -Force output
figferry doctor
```

#### 先验证本地绘图

```sh
figferry flow 任务输入 任务分配 航迹规划 -o output/route
figferry inspect output/route.pptx
```

打开 `output/route.pptx`，拖动中间节点，核对两条线的端点。每次生成请选新文件名。绘舟只向新路径写入，输入文件保持原样。若需全篇统一已有 PPTX 的字体，可用 `figferry font input.pptx -o output/yahei.pptx`。

#### 指定绘图目标

- **初始化**　`serve`、`config` 和 `bundle` 均可加 `--format drawio` 或 `--format wps`，如 `figferry config workbuddy --workspace output --format drawio`。将生成的配置合入客户端，重连后检查 `status.default_format`。保留默认 PowerPoint 时省略此参数。`--powerpoint` 只负责开启实时工具。
- **单次指定**　`create_flow` 和 `create_figure` 接受一个 `format`，可选 `pptx`、`drawio` 或 `wps`。命令行的 `create` 和 `flow` 使用 `--format`。直接给出扩展名也可选定文件类型。格式冲突或同时请求两个格式时，绘舟会在写入前报错。
- **预览**　用 `render_preview` 传入草稿 `scene` 或成品 `path`，省略 `output`。需要让智能体看图时加 `include_image=true`。实时插页时直接把单页 `scene` 传给 `powerpoint_insert`，无需在目录里生成 PPTX。实时预览用 `powerpoint_snapshot`，同样省略 `output`。

### 安装到绘图软件

#### Microsoft PowerPoint

直接用 Microsoft PowerPoint 打开绘舟生成的 PPTX 即可编辑。下面是 **Mac 实时加载项** 的安装方法。它通过本机 HTTPS 端口 17646 接收绘图指令，首次打开时加载 Microsoft 托管的 Office.js。

1. 准备一对覆盖 `localhost`、受这台 Mac 信任的开发证书和私钥。已有证书可跳到下一步。下方命令使用 Homebrew 和 [mkcert](https://github.com/FiloSottile/mkcert) 创建证书。`mkcert -install` 会把本地开发 CA 加入信任库。
2. 在已激活的环境中安装清单并启动本机服务。证书长期保留在原路径。

```sh
brew install mkcert
mkcert -install
mkdir -p "$HOME/.figferry/certs"
mkcert -cert-file "$HOME/.figferry/certs/localhost.crt" -key-file "$HOME/.figferry/certs/localhost.key" localhost 127.0.0.1
figferry office setup --cert "$HOME/.figferry/certs/localhost.crt" --key "$HOME/.figferry/certs/localhost.key" --install
figferry office host
```

3. 保持服务运行，若已配置后台服务则无需再启动。保存文稿后重新打开 PowerPoint，选择「开始 → 加载项 → 开发人员加载项 → 绘舟 · FigFerry」。不同版本也可能在「插入」下。若 macOS 限制写入容器，见[清单旁加载和升级](docs/powerpoint.md)。
4. 在另一个已激活环境的终端创建并打开测试文稿。等绘舟窗格显示当前页后，执行最后两条命令。多份文稿同时连接时，在 `inspect` 后加 `--session` 和目标会话值。检查结果中应包含目标文稿、当前页和 `officejs-context-sync`。

```sh
figferry office starter -o output/start.pptx
open -a "Microsoft PowerPoint" output/start.pptx
# 窗格显示当前页后执行
figferry office status
figferry office inspect
```

5. 生成智能体配置时添加 `--powerpoint`。窗格顶部的「中文 / English」即时切换并记住偏好，图中文字保持原文。实时修改请在 PowerPoint 中保存。需要单独导出时才指定文件名。普通导出文件不含自动加载请求。

#### WPS 演示

1. 安装 [WPS Office](https://www.wps.com/)，启用演示组件。无需复制 PowerPoint 的 XML 或安装宏。
2. 明确告诉智能体使用 WPS，或执行 `figferry flow 输入 分配 复核 --format wps -o output/wps-route`。在 WPS 演示中选择「文件 → 打开」，选中 `output/wps-route.pptx`。
3. 试改文字、拖动中间节点，检查组合、表格与折线。另存时保留 `.pptx`，重新打开检查。修改前备份已有文稿。若出现错位，先核对微软雅黑和页面尺寸。
4. 在智能体中继续修改时，把保存后的文件放入工作区，重新 inspect 获取新摘要。

#### draw.io 和后台预览

1. 用 [draw.io Desktop](https://github.com/jgraph/drawio-desktop/releases) 打开和预览 `.drawio` 文件。需要在后台预览 PPTX 时，安装 [LibreOffice](https://www.libreoffice.org/download/download-libreoffice/)。macOS 可把应用拖进「应用程序」。
2. 运行 `figferry doctor`。找不到程序时，在启动智能体的环境中把 `FIGFERRY_DRAWIO` 和 `FIGFERRY_SOFFICE` 指向两个实际可执行文件。Mac 常用路径为 `/Applications/draw.io.app/Contents/MacOS/draw.io` 和 `/Applications/LibreOffice.app/Contents/MacOS/soffice`。
3. 仅在选择 draw.io 时执行下方命令。选择「文件 → 打开」加载 `output/route.drawio`，移动节点、双击标签，保存后重新读回。

```sh
figferry flow 任务输入 任务分配 航迹规划 --format drawio -o output/route
figferry inspect output/route.drawio
```

文件中的可编辑文字统一指定 **微软雅黑 Microsoft YaHei**，包括中英文、表格和图表。可将 `FIGFERRY_FONT_DIR` 指向本机的 `msyh.ttc` 和 `msyhbd.ttc` 所在目录。如遇字体替换，先检查预览报告中的实际字体。

### 安装到智能体

先创建工作区，再生成对应的配置。以下命令中的 `clients` 需要是一个新目录。只做文件处理时去掉 `--powerpoint`。每个目录有该宿主的配置和 `skills/figferry`，将 Skill 目录整体复制到客户端的技能目录，或通过它的技能导入入口安装。只支持工具的宿主可直接调用 MCP。安装 Skill 不会自动注册 MCP。

```sh
figferry bundle clients --workspace output --powerpoint
figferry config workbuddy --workspace output --powerpoint
```

配置由当前虚拟环境生成，`command` 是 Python 的绝对路径，`args` 是逐项传入的参数列表。路径含空格时仍保留为一个参数。合并同名字段，保留其他服务器设置。启用后重新加载客户端，新建对话并调用 `status`，检查版本、工作区、渲染器及 `powerpoint_enabled`。

#### WorkBuddy

1. 安装并登录 WorkBuddy，进入「插件 → MCP 服务器 → 配置 MCP」。选择用户级或项目级配置，参考 [WorkBuddy 官方指南](https://www.codebuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/MCP-Guide)。
2. 将 `clients/workbuddy/.mcp.json` 中的 `mcpServers.figferry` 合入客户端当前打开的配置。图形界面逐项填写时，名称用 `figferry`，传输用 stdio，命令和参数照生成的内容填写。隐藏文件在 Mac 访达中可用 Command + Shift + . 显示。
3. 部分命令行版本使用 `~/.workbuddy/.mcp.json`，桌面版文档也列出 `~/.workbuddy/mcp.json`。以客户端「配置 MCP」打开的实际文件为准，避免在两个作用域重复注册。
4. 启用该服务器，刷新工具，确认出现 `create_flow` 和 `inspect_figure`。若只加载到部分工具，重新加载后开新对话。

#### 豆包桌面版

在豆包桌面版中选择支持自定义请求头的 **Streamable HTTP** 连接器。[查看连接器配置示例](https://wefeather.cn/guide/mcp)

1. 安装并登录桌面客户端。在激活环境中启动下方服务，保持终端运行。它只监听 `127.0.0.1:17647`，首次启动生成仅供本机使用的授权值。
2. 另开终端，复制完整授权值。Mac 用下方 `pbcopy`，Windows PowerShell 可用 `Get-Content -Raw "$HOME/.figferry/http.authorization" | Set-Clipboard`。不要粘贴到聊天、截图或公开文档。

```sh
figferry serve --workspace output --client doubao --transport streamable-http --powerpoint
# 另一个 Mac 终端
pbcopy < "$HOME/.figferry/http.authorization"
```

3. 打开「设置 → 插件·技能·连接器 → 连接器 → 添加」，选择自定义 MCP。填好表格中的字段，保存并在个人连接器中开启。

| 字段 | 填写内容 |
| --- | --- |
| 名称 | `FigFerry` |
| 传输 | HTTP 或 Streamable HTTP |
| 服务地址 | `http://127.0.0.1:17647/mcp` |
| 自定义 Header 名 | `Authorization` |
| 自定义 Header 值 | 粘贴刚复制的完整内容，包含一次 `Bearer ` 前缀 |

4. 在新对话中选中该连接器，请它调用 `status` 和 `create_flow`。401 常见于漏填或重复填写 Bearer。403 请检查主机地址和客户端来源限制。若宿主只支持云端地址，无法访问电脑回环端口。支持本机 stdio 的版本也可以使用 `clients/doubao/stdio-template.json`。

#### DeepSeek Harness (DSH)

1. 安装 [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) 并启动一次需要的 profile。桌面与 Web 各自加载配置。执行 `figferry config dsh --workspace output --powerpoint` 可查看桌面模板。
2. 在 MCP 管理面板添加名为 `figferry` 的 stdio 服务，或把 `clients/dsh/cordis.patch.yml` 的 `mcp-manager → config → servers → figferry` 条目合入当前 profile 的同一位置。默认目录示例为 `~/.dsh/profiles/desktop/cordis.patch.yml` 和 `~/.dsh/profiles/web/cordis.patch.yml`。自定义 `DSH_HOME` 时改用对应目录。
3. 重载相应 profile，确认服务器启用，调用 `mcp__figferry__status`。无界面模式使用独立的 `clients/dsh-headless/figferry.patch.yml`，向已有的 headless 启动命令添加 `--patch "$PWD/clients/dsh-headless/figferry.patch.yml"`。避免和内置管理器重复注册。参见 [MCP 管理器](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/mcp/mcp-manager/README.md)和[独立客户端](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/mcp/mcp-client/README.md)。

#### 其他客户端

| 宿主 | 配置操作 |
| --- | --- |
| Claude Code | 把 `clients/claude/.mcp.json` 的服务器项合入项目 `.mcp.json`，打开受信任项目并启用 |
| OpenCode | 把 `clients/opencode/opencode.json` 的 `mcp.figferry` 合入当前 `opencode.json`，启用 local 服务 |
| Kimi Code、MiniMax Code、Qoder | 分别从 `clients/kimi`、`clients/minimax`、`clients/qoder` 取 `mcpServers.figferry`，合入客户端的本地 MCP 配置 |

## 99 致谢与开源

感谢 [icebird1998 的 Scientific Illustrator](https://github.com/icebird1998/scientific-illustrator)。绘舟移植了其部分几何检测算法，并改编了分区复刻、审查与修正流程。[第三方许可](THIRD_PARTY.md)

绘舟采用 [MIT 开源协议](LICENSE)。欢迎提交 [Issue](https://github.com/KaguraTart/FigFerry/issues) 或[参与贡献](CONTRIBUTING.md)。
