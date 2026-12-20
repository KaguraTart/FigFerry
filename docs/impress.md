# 在 Linux 上试用 Impress 实时改字

**实验范围**　一次只改当前页中一个有唯一名称、单一文本片段的顶层对象。必须能读到可见窗口，并且当前文稿与启动配置指定的本机文件相符。修改加入撤销历史，保留在内存里，文件没有自动保存。

## 运行隔离实验

Ubuntu 22.04 的实测环境使用 LibreOffice Impress 7.3、系统 Python 的 python3-uno、Xvfb、xauth 和 ImageMagick。先在安装了绘舟的 Python 环境中进入仓库根目录。目录名必须是新的。

```sh
bash scripts/smoke-impress.sh work/uno-demo
```

脚本在独立虚拟显示和全新配置目录里打开自己生成的演示文稿。它保存当前页对象清单和两张窗口截图，检查 66 个对象中只有 `assignment` 的「任务指派」改成「任务匹配」，并拒绝使用旧版本再次写入。脚本退出时关闭测试进程。虚拟桌面上的可见窗口与日常使用的物理桌面分别验收。

## 连接自己打开的测试窗口

只在自己信任的本地环境中开放 UNO。不要用共享的个人资料目录测试。使用独立的配置目录、本机管道和测试副本，不向网络提供监听端口。示例在同一个终端内运行。

```sh
figferry create examples/uav.json --format pptx -o output/window
profile=$(mktemp -d)
pipe=figferry_$$
soffice "-env:UserInstallation=file://$profile" "--accept=pipe,name=$pipe;urp;StarOffice.ComponentContext" --impress --norestore "$PWD/output/window.pptx" &
```

等待窗口显示，检查当前页。将下方 `REVISION` 换成检查返回的 revision。若系统的 UNO 不在默认解释器中，通过 `FIGFERRY_UNO_PYTHON` 指定可导入 uno 的 Python 程序。

```sh
figferry impress --pipe "$pipe" --document output/window.pptx
figferry impress --pipe "$pipe" --document output/window.pptx --revision REVISION --id assignment --text 任务匹配
```

MCP 使用相同的 `--workspace output` 并额外传入 `--impress-pipe` 与 `--impress-document window.pptx`。后者是工作区内的路径。服务器只在显式配置后增加 `inspect_impress` 和 `edit_impress`。窗口不可见、切换文档、版本失效、名称重复或文本格式复杂时停止写入。若中断后无法确认结果，请先查看实际窗口再决定是否撤销。关闭测试窗口后也应退出该独立的 LibreOffice 实例。

实现参考 [LibreOffice 启动参数](https://help.libreoffice.org/latest/en-US/text/shared/guide/start_parameters.html)、[窗口可见性](https://api.libreoffice.org/docs/idl/ref/interfacecom_1_1sun_1_1star_1_1awt_1_1XWindow2.html) 和 [当前绘图页](https://api.libreoffice.org/docs/idl/ref/interfacecom_1_1sun_1_1star_1_1drawing_1_1XDrawView.html)。
