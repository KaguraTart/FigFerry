# 接入与验收

## 配置

安装后运行 `figferry bundle clients --workspace output`。`output` 是已存在的受信任工作区，`clients` 必须是新目录。只需一个客户端时可用 `figferry config dsh --workspace output` 输出配置。宿主启动独立 stdio 进程，服务不主动扫描或接管客户端。

| 宿主 | 目录 | 如何使用生成内容 | 已检查范围 |
|---|---|---|---|
| DeepSeek Harness | dsh | 将 cordis.patch.yml 中的 servers 条目合入已有 mcp-manager | headless 已验证双格式出图、修改、预览和实时改字 |
| Claude Code | claude | 合并 .mcp.json 中的 mcpServers | 命令行已验证双格式出图、修改、预览和实时改字 |
| WorkBuddy | workbuddy | 导入 mcpServers，项目级配置按客户端提示确认 | 应用随附的命令行组件已验证双格式出图、修改、预览和实时改字 |
| OpenCode | opencode | 将 mcp.figferry 合入 opencode.json | 命令行已验证双格式出图、修改、预览和实时改字 |
| Kimi Code | kimi | 按本机配置格式合并 mcpServers | 模板 |
| Qoder | qoder | 按本机配置格式合并 mcpServers | 模板 |
| MiniMax Code | minimax | 按本机配置格式合并 mcpServers | 模板 |
| 豆包桌面版 | doubao | [本机 HTTP、鉴权和 stdio 备选](../README.md#豆包桌面版) | 双会话协议测试通过，项目维护者已验证桌面端出图 |

模板不会写入真实客户端配置。模板包含本机路径，换机器后请重新生成。DeepSeek Harness 的桌面与 Web 配置使用 dsh 目录。headless 可通过 `--patch` 加载 dsh-headless 目录中的独立客户端补丁。生成带实时工具的配置时加 `--powerpoint`。详细安装步骤见[本机 PowerPoint 加载项](powerpoint.md)。

## 0.1.0a4 单文件与实时窗格

- 默认命令和 MCP 只生成一个 PPTX。初始化目标、单次覆盖、后缀冲突、旧版多格式参数、渲染失败和越界输入均有回归测试。WPS 测试仅覆盖生成 PPTX。
- Mac 实测单独运行 PPTX 和 draw.io 的绘图、改字和内联预览流程。每个结果目录各有一个文件。本机 HTTP 两个独立会话检查了写入互斥、断开清理和场景内联预览。
- 在独立的 Mac PowerPoint 测试文稿中，直接传入单页场景。Office.js 读回三个微软雅黑文本图形、两条连接线及 1920 × 1080 内联预览，工作区未生成文件。
- 用两条 stdio 测试会话核对了真实窗格的客户端名称、收件方切换及退出状态。浏览器模拟页另测收发状态、中英文和窄窗布局。此项验证覆盖 MCP 和窗格，未调用外部模型或桌面聊天。

## 0.1.0a3 增量验证

- WorkBuddy 随附的命令行组件在用户配置中识别绘舟，连接状态为 Connected。DSH 的 desktop、web 与 headless 配置入口见[安装指南](../README.md#安装到智能体)。
- 本机 Streamable HTTP 的两条独立会话完成控制权申请、互斥、接管和释放。接管后原会话无法写入。新会话生成两种格式并导出预览。请求头错误返回 401，主机名或来源不符返回 403。
- 使用两张独立参考图生成测试文件。Mac PowerPoint 中分别移动 80 条连接线的两个端点，检查每次线框尺寸改变及复位结果。共 160 次通过。组合的连接位置由内部原生矩形提供。其中五个对象还用 Office.js 移动，逐次导出了 PPTX 与 PNG。检查对象包括组合、椭圆和表格。
- 真实任务窗格把一条只读要求交给本机测试会话。该会话通过 stdio 读取文稿，核对页面及 74 条连接线，随后把结果发回同一窗格。没有调用外部模型。中英文切换、重载保留语言及窄窗布局另用浏览器测试。
- 结果只覆盖测试输入。WPS 回存、各桌面宿主的自然语言对话、跨平台实时绘图仍须各自验收。示例文件与测试材料分开保存。

## 早期版本的四端验收

同一台 Mac 上使用四个真实命令行入口，各自连接独立 stdio 进程。模型使用本机可用的兼容服务。各端先从中文指令生成三个节点、两条连接线和两个可编辑文件，读回 PPTX 摘要，再把中间节点从「分配」改成「联合分配」并另存。核对了四份 PPTX 的节点、连线与字体，四份 1920 × 1080 预览的 SHA-256 一致。

另用一页独立 PowerPoint 示例核验交接。OpenCode、WorkBuddy、DeepSeek Harness 和 Claude Code 按顺序读取同一会话，分别将同一个标签改为「任务分派」「资源分配」「动态分派」「协同分配」。每次先确认上次的文字，再写入、读回微软雅黑并释放控制权。最后独立读回结果，确认无写入持有人。

实测使用应用随附或独立安装的命令行客户端。桌面聊天界面、所有默认模型、四端各自看图复刻和无人值守长时运行仍待验证。用户配置中的默认模型若遇到权限或额度限制，先换用已有可用模型。WorkBuddy 的部分版本可用 `CODEBUDDY_DEFER_TOOL_LOADING=0` 直接向模型列出 MCP 工具。按本次任务允许所需的工具，保留其他权限限制。

## 多客户端怎么用

1. 客户端用 `status` 检查渲染器、工作目录、文字环境和当前持有人。所有宿主进程应共享用户目录下的 `.figferry` 或相同的 `FIGFERRY_HOME`。
2. 用 `control` 的 `acquire` 取得写权限。写操作也会尝试自动申请。其他客户端可查看状态和文件。
3. 只有用户明确要求交接时才调用 `takeover`。执行中的文件操作持有数据库写事务，其他写者超时会收到 `BUSY`。空闲租约为 120 秒。
4. 交接后重新调用 `inspect_figure`，校对路径、页面、对象和 sha256。`edit_figure` 只写新文件。完成或放弃后调用 `release`。

当前按同一用户的状态目录统一控制写入。它不能锁住外部编辑器、其他操作系统用户或不同主机。临时输出与成品使用同一文件系统，输出目录需支持硬链接。

## 实测边界

| 项目 | 已验证 | 后续验收 |
|---|---|---|
| 文件生成 | macOS 和 Ubuntu 22.04 后台生成与读回，局部改字，校对连接引用 | PowerPoint、WPS、draw.io 编辑器内拖动和重开 |
| 预览 | macOS 的 LibreOffice 与 draw.io Desktop 32.8.8 各导出 1920 × 1080 示例。Linux 使用 LibreOffice 7.3 后台渲染 | Linux 测试机的 fontconfig 匹配为 Noto Sans CJK SC，实测 PDF 中为 NotoSansCJKjp，字体一致性未通过 |
| 交接 | 两个独立 stdio 会话验证拒绝并发写入、接管、再检查与另存 | 多端同时发起写入时的界面提示 |
| 实时窗口 | Ubuntu 22.04 的 [Impress 实验](impress.md)在 Xvfb 可见窗口完成单对象改字、读回及过期写入拦截 | Linux 物理桌面、Windows COM 与 draw.io 实时连接 |

`FIGFERRY_SOFFICE`、`FIGFERRY_DRAWIO` 和 `FIGFERRY_PDFTOPPM` 可以指向所用程序的绝对路径。安装 `.[preview]` 可在没有 pdftoppm 时使用 PDFium。draw.io 渲染须有可运行的桌面环境。`fontconfig_match` 只描述系统默认字体匹配。`pdf_fonts` 来自 pdffonts 对实际 PDF 的检查。Mac 示例的 PPTX 预览只检测到 MicrosoftYaHei 和 MicrosoftYaHei-Bold。draw.io 的默认导出使用了苹方，故公开预览使用 draw.io 导出的原生 SVG 并用 resvg 单独加载常规、粗体两份微软雅黑字体。此路径下编辑器自身仍可能显示不同字形。

可通过 `FIGFERRY_FONT_DIR` 指向含 `msyh.ttc` 和 `msyhbd.ttc` 的本机字体目录。MCP 的 `render_preview` 默认仅返回报告，检查用的临时文件自动清理。允许把图像交给宿主时设置 `include_image=true`，3 MB 以内的 PNG 会随工具结果返回。

## 复现验收

安装后在仓库根目录运行下列脚本。每次使用新的输出目录。默认 PPTX 测试只需 LibreOffice。第二条独立测试 draw.io，需要 draw.io Desktop。

```sh
python scripts/smoke_mcp.py work/handover
python scripts/smoke_mcp.py work/diagram --format drawio
```

脚本启动两个真实的 stdio 进程。第一个提交原创三栏图，第二个先验证拒绝并发写入，再接管、重新读图并将「任务指派」替换为「任务匹配」。脚本要求 66 个对象中只改一个，并核对 MCP 返回的内联 PNG 和 1920 × 1080 尺寸。每次仅保留一个修改后的可编辑文件。视觉核对独立完成。

也可单独运行 `figferry create examples/uav.json -o output/uav`，检查 `output/uav.pptx` 中的 `uav/assignment`。另存一个改字版本，重新读回两个版本，验证其余节点及连接不变。再用 `figferry flow` 创建三节点流程，移动 `flow/step2`，重新打开并对照箭头。用 PNG 复刻时，宿主只能看到图片，另行核对标签、位置和反馈方向。记录失败原因和未验证项目。

使用自有或确认可处理的输入。MCP 将文件操作限在工作区内。第三方桌面渲染器与宿主模型有各自的网络行为和文件访问权限，处理保密材料前请核对环境。
