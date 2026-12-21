---
name: figferry
description: 使用绘舟 FigFerry 复刻、修改或创作科研图。默认只交付一个可编辑的 PPTX，也可直接绘入打开的 PowerPoint。仅在指定时切换 draw.io 或 WPS。
---

# FigFerry · 绘舟

使用宿主自身的读图、推理和文件能力。先调用 status 确认工作区、文件支持和渲染器。默认只交付一份可编辑的 PowerPoint 文件。文件操作使用工作副本，不能据此声称连接了应用窗口。不要替用户上传私有材料。

## 每次只交付一个结果

- 目标优先级为用户本次明确指定、初始化时选择的 status.default_format、默认 PowerPoint。create_flow 和 create_figure 默认省略 format。只在用户明确要求或初始化已选时使用 drawio 或 wps。drawio 只交付一个 .drawio，PowerPoint 和 wps 只交付一个 .pptx。不可为同一任务重复调用生成工具来补另一种格式。
- 用户指定已打开的 PowerPoint 文稿时，直接在已核对的文稿内绘制，交付可编辑对象，不额外生成文件。实时连接不可用时说明原因，未经用户选择不要改用其他软件或新建工作副本。
- 用户目录内不留草稿、场景 JSON、脚本、截图、PNG、PDF、日志、素材文件夹或多个修订版。已有输入和用户文件必须保留。只有另行明确要求导出时才保存预览或独立副本。

## 选择输入

- 复刻。实际读取原图，记录宽高比、各区边界、文字、图例、箭头端点及阅读顺序。按比例把坐标换算为点。文字、图形、连线、表格与有明确数据的图表用原生对象。只允许有说明的单个不可重建局部，如照片。禁止截取整个面板、标题和整图。无法读图时说明限制。
- 修改。调用 inspect_figure，按 more 翻页，核实页面、对象 ID 和版本摘要。调用 edit_figure 时传 sha256 和新的文件名。可改文字、底色、文字颜色或顶层节点的位置。逐项核对指定修改和未改对象。没有唯一定位时停止。复杂结构调整优先从原有场景构建，最终只写一份修改结果。
- 创作。把研究步骤、证据和反馈条件列清楚。线性流程可以用 create_flow。带分支或回路的任务通过 diagram_schema 查阅场景契约，再用 create_figure。不要补造实验数据。

## 实施和复查

1. 读 references/scene.md。先规划边距、网格、分组和留白，所有可编辑文字使用微软雅黑。
2. 申请 control 的 acquire。如果另一会话持有则停下，仅在用户明确要求时使用 takeover。接管后重新检查目标。
3. 分区在内存中建立场景，调用 render_preview 时传 scene 并省略 output，检查 draft 的结构报告。若允许宿主查看图片，设置 include_image=true 内联检查文字、间距、连线和遮挡。先修正草稿，再一次性输出最终结果。不要在交付目录保存检查材料。
4. 文件模式用 inspect_figure 读回唯一成品。需要核对成品预览时给 render_preview 传 path，省略 output。报告交付位置、字体、检查结果和未验证项。预览不可用或模型无法看图时只报告已完成的结构检查。
5. 无论完成或中止，都释放自己的控制权。

## PowerPoint 实时绘图

用户明确要求实时操作时，先用 powerpoint_status 选文稿，再用 powerpoint_inspect 确认会话、当前页、能力、版本和顶层对象。只有当前页实际返回 officejs-context-sync 才报告已连接。工作副本用文件模式说明。

核对 session 和 revision 后，单行文本可用 powerpoint_edit，绘制新图时直接向 powerpoint_insert 传单页 scene，不传 path，不先调用 create_figure 或 create_flow。新页插在当前页之后并自动选中。写入后重新读取，用 powerpoint_snapshot 省略 output 查看原生预览，允许时传 include_image=true，检查所有文字均为微软雅黑。若输出文稿的比例不同，请先说明缩放。单页另存和当前文稿保存须分别说明。超时或文稿切换时先核对状态。结束时释放控制权。

移动顶层图形或组合用 powerpoint_move，按点传入 x 和 y。移动后复查对象位置、关联连线和预览。新建外接组合连线时，把组合 ID 用作端点。连接线用原生 Edge，装饰折线才使用路径。

## 接收窗格请求

窗格会显示已接入的智能体。用户要求等待窗格消息时，先核对文稿并调用 powerpoint_inspect 绑定当前窗格，再调用 powerpoint_receive。每次最多 40 秒，等待时释放写权限。收到请求后核对 session、document、page，在 powerpoint_inspect 中检查当前页。用户指定任务与页面不一致时不要写入。按现有权限执行，复核后用 powerpoint_reply 把请求的 id 作为 request_id 回复。明确区分已领取、已完成及未保存状态。释放控制权。未收到消息时，按用户委托的时间或次数决定是否继续等待。

## 实验性 Impress 连接

仅在明确配置并要求改当前窗口时使用。调用 inspect_impress 核对窗口可见性、文件、当前页和唯一对象名称。用 edit_impress 传旧 revision 和单行文字，再次读回。仅修改内存，明确提醒用户尚未保存。若连接中断或读取失败先复查，禁止直接重试写入。
