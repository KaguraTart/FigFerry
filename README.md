# FigFerry · 绘舟

[English](README.en.md) · [手动安装](#手动安装) · [MIT](LICENSE)

用你熟悉的 AI 智能体复刻、修改和创作科研图，直接在 PowerPoint 或 draw.io 里改字、拖动图形和调整连线。

## 让智能体帮你安装

把下面整段复制到 **Codex、Claude Code、WorkBuddy、豆包桌面版、DeepSeek Harness（DSH）** 或其他支持 MCP 的智能体里，无需改写提示词。

```text
请在这台电脑上安装绘舟 FigFerry，并接入我正在使用的智能体。
请从 https://github.com/KaguraTart/FigFerry 获取项目。
默认用 PowerPoint。只有我在初始化或本次任务中指定 draw.io 或 WPS 时才切换。

先识别操作系统、当前客户端和已安装的绘图软件，按仓库 README 选择接入方式。
请直接完成能执行的步骤，复用已有安装，配置 MCP 和客户端支持的 Skill，
保留其他配置。若使用 Mac 版 PowerPoint，请检查并配置绘舟实时加载项。

安装后调用绘舟的 status，再用 create_flow 生成“输入、分配、复核”三节点图。
只保留一个成品，默认是 PPTX。检查两条连接线是否绑定，告诉我文件位置并释放控制权。
不要保存预览、脚本、场景 JSON 或其他中间文件。
如果无法操作本机，或某一步需要我完成，请给出适合我的系统和客户端的
具体菜单路径、填写内容或可复制的命令，并说明如何验证。
```

有本机操作权限的智能体可以代为安装。如果客户端只能聊天，可以让它按你的电脑环境给出具体步骤。

## 复刻示例

<p align="center">
  <a href="examples/airspace.png"><img src="examples/airspace.png" width="480" alt="固定航路空域划分图，展示分层航路、垂直通道、起降点和地理围栏"></a>
</p>

<p align="center">管道化固定航路空域划分 · <a href="examples/airspace.png">查看原尺寸图片</a></p>

## 用绘舟画图

**一次只交付一个结果。** 默认生成一份可编辑的 PowerPoint 文件。初始化时可以设定其他目标，本次任务中明确指定的目标优先。检查用的预览和草稿自动清理。

| 你对智能体说 | 交付结果 |
| --- | --- |
| 帮我画一张技术路线图 | 一个 `.pptx` |
| 画进已打开的这份 PowerPoint | 在选中页后插入一页可编辑图形，原文稿由你保存，不另存文件 |
| 用 draw.io 画这张图 | 一个 `.drawio` |
| 用 WPS 演示打开 | 一个兼容 WPS 的 `.pptx` |

绘舟提供本地 MCP 服务、Skill 和命令行工具。智能体理解文字和图片，绘舟生成对象、绑定连接线、检查文件并导出预览。无需为绘舟单独配置模型密钥。

- **复刻**　向支持图片输入的智能体提供原图。先量取比例和各区边界，再分区重建、检查和渲染。仅给照片、复杂纹理等小块位图，并记录原因。
- **修改**　用 `inspect_figure` 获取页面、对象 ID 和 SHA-256，再用 `edit_figure` 修改文字、颜色或位置，另存后核对。组内对象请移动其顶层组合。
- **创作**　短流程用 `create_flow`。分支、回路、表格和复杂图形先查 `diagram_schema`，再提交 `create_figure`。示意图不代表实验数据。

### 动手试试三阶段流程图

打开下面的流程图，拖动“航迹规划”折线中间的圆点，观察相邻两条连线如何跟随。也可以让智能体从场景 JSON 重新生成文件。

[PowerPoint](examples/uav.pptx?raw=true) · [draw.io](examples/uav.drawio?raw=true) · [场景 JSON](examples/uav.json) · [PowerPoint 预览](examples/uav.png) · [draw.io 预览](examples/uav-drawio.png)

想从零画一张测试图，可以把这段话发给智能体。

> 请调用绘舟 status，输出工作区和字体。用 create_flow 生成“输入、分配、复核”三个节点，文件名带当前时间。检查两条连线是否绑定，只保留一个成品。最后释放控制权。

## 选择工作方式

| 目标 | 要安装的组件 | 操作方式 |
| --- | --- | --- |
| 生成或修改 PPTX | Python、绘舟 | 后台生成新文件。PowerPoint 和 WPS 演示均可打开 |
| 在 Mac PowerPoint 里改当前页 | 上述组件、PowerPoint、本机加载项 | Office.js 任务窗格，支持检查、移动、改字、插页和导出 |
| 制作 draw.io 图 | Python、绘舟，查看和导出另装 draw.io Desktop | 后台写入可编辑 `.drawio` 文件，修改后需重新打开新文件 |
| 导出 PPTX 预览 | LibreOffice，或已连接的 PowerPoint | 后台预览用 LibreOffice，当前页快照由 PowerPoint 导出 |
| 连接智能体 | 下面任一支持 MCP 的客户端 | 默认 stdio，另提供需要凭据的本机 Streamable HTTP |

当前版本为 **0.1.0a4 开发预览**。WPS 和 draw.io 暂无绘舟实时插件。Linux 支持后台文件生成，另有[实验性 Impress 实时连接](docs/impress.md)。

## 直接在 PowerPoint 窗格发送修改要求

1. 开启绘舟窗格。「PowerPoint 已连接」表示文稿已接入本机服务。支持实时操作的智能体获取工具列表或调用工具后，窗格会显示名称，例如「已连接 WorkBuddy」。在想使用的智能体中发送下方提示。也可展开「怎样连接智能体？」复制接收提示。

> 请先用绘舟查询窗格，核对目标文稿，调用 powerpoint_inspect 读取当前页。持续调用 powerpoint_receive 等待我的请求，每次最多等 30 秒。收到后核对 session、文稿和当前页，重新 inspect，按要求完成并复核。用 powerpoint_reply 携带收到的 id 回复，最后释放控制权。页面变化时先停止写入并说明。

2. 核对「发送给」旁的智能体名称，输入要求，例如「把标题改为航迹规划」，点击「发送」。多个智能体在线时，窗格优先显示正在操作这份文稿的会话，同名会话以短编号区分。要切换收件方，先让原智能体释放控制，再让目标智能体读取当前页并开启收件。收件方不明确或尚未开启收件时，发送按钮保持禁用。
3. 「等待领取」可以撤回。「已领取」表示客户端取到请求，「已回复」表示客户端提交了回复。请核对修改结果并保存。暂停接收会停止新绘图命令，已领取的任务仍需在宿主中停止。客户端停止轮询后，窗格不能主动唤醒它，可以用「复制指令」手动交接。
4. 提交的信息含指令、会话和页面标识、文稿名。每个窗格同一时间保留一个请求。排队 5 分钟后过期，领取或回复后保留 10 分钟。消息暂存在本机服务内存，服务重启即清除。宿主可以另存对话或把内容发送给模型服务。

### 多个智能体如何交接

stdio 由各客户端分别启动，HTTP 由客户端连接本机服务。多端可同时读取。写入共享同一个用户状态目录，持有人空闲 120 秒后释放。先用 `control` 查询，必要时 `acquire`。交接前 `release`，只在用户明确要求时 `takeover`。正在执行的写入会先完成。接管后重新检查页面和版本。

## 手动安装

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

只需要文件时，安装 Microsoft PowerPoint 后打开生成的 PPTX 即可。下面是 **Mac 实时加载项** 的安装方法。它用本机 HTTPS 端口 17646，与给智能体使用的 HTTP 端口分开。首次打开需要访问 Microsoft 托管的 Office.js。

1. 准备一对覆盖 `localhost`、受这台 Mac 信任的开发证书和私钥。已有证书可跳到下一步。使用 Homebrew 和 [mkcert](https://github.com/FiloSottile/mkcert) 时，先了解 `mkcert -install` 会将本地开发 CA 加入信任库，再按需执行。不要分发私钥。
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
4. 在另一个已激活环境的终端执行下方命令。打开生成的测试文稿也可请求自动显示窗格。看到目标文稿和当前页，且检查返回 `officejs-context-sync` 才算完成实时连接。多份文稿同时连接时，在 inspect 后加 `--session` 和目标会话值。

```sh
figferry office starter -o output/start.pptx
figferry office status
figferry office inspect
```

5. 生成智能体配置时添加 `--powerpoint`。窗格顶部的「中文 / English」即时切换并记住偏好，图中文字保持原文。实时修改请在 PowerPoint 中保存。需要单独导出时才指定文件名。普通导出文件不含自动加载请求。

#### WPS 演示

1. 安装 [WPS Office](https://www.wps.com/)，启用演示组件。无需复制 PowerPoint 的 XML 或安装宏。
2. 明确告诉智能体使用 WPS，或执行 `figferry flow 输入 分配 复核 --format wps -o output/route`。在 WPS 演示中选择「文件 → 打开」，选中例如 `output/route.pptx`。
3. 试改文字、拖动中间节点，检查组合、表格与折线。另存时保留 `.pptx`，重新打开检查。修改前备份已有文稿。若出现错位，先核对微软雅黑和页面尺寸。
4. 在智能体中继续修改时，把保存后的文件放入工作区，重新 inspect 获取新摘要。WPS 的窗口、拖动行为和往返保存效果仍需在目标版本验证。

#### draw.io 和后台预览

1. 安装 [draw.io Desktop](https://github.com/jgraph/drawio-desktop/releases) 与 [LibreOffice](https://www.libreoffice.org/download/download-libreoffice/)。macOS 可把应用拖进「应用程序」。使用网页版手动打开文件时，请先确认材料允许交给网页处理。
2. 运行 `figferry doctor`。找不到程序时，在启动智能体的环境中把 `FIGFERRY_DRAWIO` 和 `FIGFERRY_SOFFICE` 指向两个实际可执行文件。Mac 常用路径为 `/Applications/draw.io.app/Contents/MacOS/draw.io` 和 `/Applications/LibreOffice.app/Contents/MacOS/soffice`。
3. 仅在选择 draw.io 时执行下方命令。选择「文件 → 打开」加载 `output/route.drawio`，移动节点、双击标签，保存后重新读回。

```sh
figferry flow 任务输入 任务分配 航迹规划 --format drawio -o output/route
figferry inspect output/route.drawio
```

文件中的可编辑文字统一指定 **微软雅黑 Microsoft YaHei**，包括中英文、表格和图表。项目不分发字体。可以用 `FIGFERRY_FONT_DIR` 指向本机合法取得的 `msyh.ttc` 和 `msyhbd.ttc` 所在目录。缺字体时不同软件可能替换显示。先检查预览报告里的实际字体，再检查图像本身。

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
4. 启用该服务器，刷新工具，确认出现 `create_flow` 和 `inspect_figure`。若只加载到部分工具，重新加载后开新对话。命令行组件的连通与绘图已验，桌面聊天仍需用户版本验证。

#### 豆包桌面版

优先选本机 **HTTP / Streamable HTTP**。不同版本的自定义连接器入口和请求头支持可能不同。[桌面版配置示例](https://wefeather.cn/guide/mcp)来自第三方。绘舟的接口经过本机协议测试，尚待在豆包聊天中验收。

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

4. 在新对话中选中该连接器，请它调用 `status` 和 `create_flow`。401 常见于漏填或重复填写 Bearer。403 请检查主机地址和客户端来源限制。若宿主只支持云端地址，无法访问电脑回环端口。支持本机 stdio 的版本也可以使用 `clients/doubao/stdio-template.json`。不要为接入而公开端口或移除鉴权。

#### DeepSeek Harness (DSH)

1. 安装 [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) 并启动一次需要的 profile。桌面与 Web 各自加载配置。执行 `figferry config dsh --workspace output --powerpoint` 可查看桌面模板。
2. 在 MCP 管理面板添加名为 `figferry` 的 stdio 服务，或把 `clients/dsh/cordis.patch.yml` 的 `mcp-manager → config → servers → figferry` 条目合入当前 profile 的同一位置。默认目录示例为 `~/.dsh/profiles/desktop/cordis.patch.yml` 和 `~/.dsh/profiles/web/cordis.patch.yml`。自定义 `DSH_HOME` 时改用对应目录。
3. 重载相应 profile，确认服务器启用，调用 `mcp__figferry__status`。无界面模式使用独立的 `clients/dsh-headless/figferry.patch.yml`，向已有的 headless 启动命令添加 `--patch "$PWD/clients/dsh-headless/figferry.patch.yml"`。避免和内置管理器重复注册。参见 [MCP 管理器](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/mcp/mcp-manager/README.md)和[独立客户端](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/mcp/mcp-client/README.md)。

#### 其他客户端

| 宿主 | 配置操作 |
| --- | --- |
| Claude Code | 把 `clients/claude/.mcp.json` 的服务器项合入项目 `.mcp.json`，打开受信任项目并启用 |
| OpenCode | 把 `clients/opencode/opencode.json` 的 `mcp.figferry` 合入当前 `opencode.json`，启用 local 服务 |
| Kimi Code、MiniMax Code、Qoder | 分别从 `clients/kimi`、`clients/minimax`、`clients/qoder` 取 `mcpServers.figferry`，合入客户端的本地 MCP 配置。提供模板，待实机核验 |
