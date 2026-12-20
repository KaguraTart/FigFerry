# 接入与验收

## 配置

安装后运行 `figferry bundle clients --workspace output`。`output` 是已存在的受信任工作区，`clients` 必须是新目录。只需一个客户端时可用 `figferry config dsh --workspace output` 输出配置。宿主启动独立 stdio 进程，服务不主动扫描或接管客户端。

| 宿主 | 目录 | 如何使用生成内容 | 已检查范围 |
|---|---|---|---|
| DeepSeek Harness | dsh | 将 cordis.patch.yml 中的 servers 条目合入已有 mcp-manager | 本机官方客户端组件列出 8 个工具 |
| Claude Code | claude | 合并 .mcp.json 中的 mcpServers | 隔离用户配置下连接成功 |
| WorkBuddy | workbuddy | 导入 mcpServers，项目级配置按客户端提示确认 | 随应用提供的命令行组件在隔离用户配置下连接成功 |
| OpenCode | opencode | 将 mcp.figferry 合入 opencode.json | 隔离配置下连接成功 |
| Kimi Code | kimi | 按本机配置格式合并 mcpServers | 模板 |
| Qoder | qoder | 按本机配置格式合并 mcpServers | 模板 |
| MiniMax Code | minimax | 按本机配置格式合并 mcpServers | 模板 |
| 豆包桌面版 | doubao | 仅在宿主提供本地 stdio 入口时使用 command 和 args | 实验模板，原生导入待核验 |

模板不会写入真实客户端配置。模板包含本机路径，换机器后请重新生成。模型读图、从自然语言开始绘图、修改、保存及视觉复核仍需在四个主要宿主中分别验收。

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
| 交接 | 两个独立 stdio 会话验证拒绝并发写入、接管、再检查与另存 | 两个不同品牌客户端完成真实任务交接 |
| 实时窗口 | Ubuntu 22.04 的 [Impress 实验](impress.md)在 Xvfb 可见窗口完成单对象改字、读回及过期写入拦截 | Linux 物理桌面、PowerPoint 的 Office.js、Windows COM 与 draw.io 实时连接 |

`FIGFERRY_SOFFICE`、`FIGFERRY_DRAWIO` 和 `FIGFERRY_PDFTOPPM` 可以指向所用程序的绝对路径。安装 `.[preview]` 可在没有 pdftoppm 时使用 PDFium。draw.io 渲染须有可运行的桌面环境。`fontconfig_match` 只描述系统默认字体匹配。`pdf_fonts` 来自 pdffonts 对实际 PDF 的检查。Mac 示例的 PPTX 预览只检测到 MicrosoftYaHei 和 MicrosoftYaHei-Bold。draw.io 的默认导出使用了苹方，故公开预览使用 draw.io 导出的原生 SVG 并用 resvg 单独加载常规、粗体两份微软雅黑字体。此路径下编辑器自身仍可能显示不同字形。

可通过 `FIGFERRY_FONT_DIR` 指向含 `msyh.ttc` 和 `msyhbd.ttc` 的本机字体目录。MCP 的 `render_preview` 默认只返回本地路径和报告。允许把图像交给宿主时设置 `include_image=true`，3 MB 以内的 PNG 会随工具结果返回。

## 复现验收

安装后在仓库根目录运行下列脚本。每次使用新的输出目录。第一条要求同时具备两个渲染器，第二条适用于只有 LibreOffice 的无桌面主机。

```sh
python scripts/smoke_mcp.py work/handover
python scripts/smoke_mcp.py work/headless --format pptx
```

脚本启动两个真实的 stdio 进程。第一个提交原创三栏图，第二个先验证拒绝并发写入，再接管、重新读图并将「任务指派」替换为「任务匹配」。脚本要求 66 个对象中只改一个，并逐字节比较 MCP 返回的图像与磁盘上的 1920 × 1080 PNG。macOS 运行通过了双格式路径，Ubuntu 22.04 通过了无桌面 PPTX 路径。视觉核对独立完成。

先运行仓库首页的生成命令，依次检查两种文件中的 `uav/assignment`。另存一个改字版本，重新读回两个版本，验证其余节点及连接不变。再用 `figferry flow` 创建三节点流程，移动 `flow/step2`，重新打开并对照箭头。用 PNG 复刻时，宿主只能看到图片，另行核对标签、位置和反馈方向。记录失败原因和未验证项目。

使用自有或确认可处理的输入。MCP 将文件操作限在工作区内。第三方桌面渲染器与宿主模型有各自的网络行为和文件访问权限，处理保密材料前请核对环境。
