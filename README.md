# FigFerry · 绘舟

**把研究思路画进 PowerPoint 和 draw.io，保留每个节点和每条连线。**

FigFerry is an open-source MCP service and Skill for editable scientific figures. [English quick start](docs/en.md) · [接入与验证](docs/verification.md) · [MIT](LICENSE)

![无人机协同规划的三阶段路线和冲突反馈，使用文件实际渲染](examples/uav.png)

[下载 PowerPoint](examples/uav.pptx?raw=true) · [下载 draw.io](examples/uav.drawio?raw=true) · [场景源码](examples/uav.json) · [对照 draw.io 渲染](examples/uav-drawio.png)

这个示例把任务指派、航迹规划和协同调度放在一页。两个文件都含 54 个节点和 12 条绑定连线，位图数量为零。试试把中间的「航迹规划」改成「航迹校验」，或拖动折线上的一个节点。图中的时间条只作示意。

## 三种用法

- **创作**　给出研究步骤和反馈条件，让智能体构思流程图、技术路线图或系统架构图。简单流程可以直接用命令生成。
- **复刻**　由能看图的智能体识别布局和文字，按区域提交几何对象，再对照实际渲染检查。照片等局部素材需要单独提供裁剪文件和理由。
- **修改**　读取已有文件，按页面和对象标识改文字、底色、字色和位置，另存后检查其他对象。复杂富文本和分组内移动有保护限制。

当前为 **0.1.0a2 开发预览**。核心生成两种独立的可编辑工作副本。模型和读图来自已有智能体，绘舟无需额外的模型密钥。Linux 用户还可在[隔离窗口中试用 Impress 实时改字](docs/impress.md)。

Mac 用户可以通过[绘舟 PowerPoint 加载项](docs/powerpoint.md)查看当前页、改字、插入可编辑页面，直接从 PowerPoint 导出 PNG 和单页 PPTX。已用 DeepSeek Harness、Claude Code、WorkBuddy 和 OpenCode 的命令行入口验证绘图和实时接力。

## 五分钟试用

准备 Python 3.10 或更高版本。在 macOS 或 Linux 上运行以下命令。Windows 使用 `py -m venv .venv` 和 `.venv\Scripts\Activate.ps1` 创建并激活环境。

```sh
git clone https://github.com/KaguraTart/FigFerry.git
cd FigFerry
python3 -m venv .venv
source .venv/bin/activate
python -m pip install ".[preview]"
figferry doctor
figferry create examples/uav.json -o output/uav
figferry edit output/uav.pptx --page uav --id assignment --text 任务匹配 -o output/revised.pptx
figferry inspect output/revised.pptx
```

也可以从空白画布做一张三节点图。绘舟保留原件，重复运行请换一个输出名。

```sh
figferry flow 任务输入 任务分配 航迹规划 -o output/route
figferry edit output/route.drawio --page flow --id step2 --y 130 --fill "#ACEDDD" -o output/moved.drawio
```

导出 PNG 时，PPTX 使用 LibreOffice，draw.io 文件使用 draw.io Desktop。绘舟会尝试用本机的微软雅黑渲染 draw.io 导出的 SVG。富文本等情况改用整页 PDF，检查报告会注明路径和可检测的替代字体。预览依赖独立安装，文件生成不需要打开编辑器。

```sh
figferry preview output/revised.pptx -o output/revised.png
figferry preview output/moved.drawio -o output/moved.png
```

## 在智能体中调用

```sh
figferry bundle clients --workspace output
```

将 `clients` 中对应的配置片段合并到宿主，按宿主要求安装同目录的 `skills/figferry`。模板使用本机绝对路径，应保留在本机。也可以手动设置 stdio 启动命令 `figferry serve --workspace output`，工作区须已存在。详情见[八个客户端与控制权交接](docs/verification.md)。

可以这样向智能体描述一次任务。

> 用绘舟画三阶段技术路线。依次为任务指派、航迹规划、协同调度。若有起降冲突，反馈到航迹规划。使用 16∶9，每个区域都核对连线与文字。保存 PPTX 和 draw.io，导出两张预览并说明未通过的检查。

## 格式与边界

| 内容 | PowerPoint | draw.io |
|---|---|---|
| 文本和常用形状 | 原生文本框、自选图形 | 原生节点 |
| 连线 | 绑定形状连接点 | 绑定源和目标单元格 |
| 折线、填充多边形 | 可编辑自由曲线 | 可编辑自定义形状 |
| 表格、单系列柱状图 | 原生表格和带数据的图表 | 可以拆分和编辑的图元组 |
| 照片与纹理 | 局部嵌入并记录用途 | 局部嵌入并记录用途 |

新建与重建的文字统一指定微软雅黑（Microsoft YaHei）。项目不分发字体。缺字库的系统可能替换显示字体。原生文件的结构检查、PNG 导出和人工或模型视觉复核分别记录。

[场景与示例](figferry/skills/figferry/references/scene.md) · [开发路线](docs/roadmap.md) · [贡献说明](CONTRIBUTING.md) · [第三方说明](THIRD_PARTY.md)
