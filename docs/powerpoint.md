# 在 Mac 上把绘舟接到 PowerPoint

绘舟提供本机 Office.js 任务窗格。每个文稿有独立的会话。先检查文稿和当前页，再发出绘图指令。首次连接需要能加载 Microsoft 托管的 Office.js。绘舟的控制服务只监听本机回环地址。

## 安装和启动

先按[安装步骤](../README.md)把绘舟安装到 Python 环境。准备一对由此 Mac 信任的本机开发证书与私钥。证书须覆盖 localhost。下列路径是示例，请换成本机路径。绘舟不会自动修改钥匙串或分发证书。

```sh
figferry office setup --cert "$HOME/certs/localhost.crt" --key "$HOME/certs/localhost.key" --install
figferry office host
```

服务使用端口 17646。保持这条命令运行，或按需用自己的启动管理器运行。若已有后台服务，直接检查状态即可。证书由符号链接引用，换证或移动文件时需一并检查。清单和控制凭据在用户目录下的 `.figferry/office`。不要共享这里的文件或窗格网址。

macOS 如果阻止应用写入 PowerPoint 的容器，可保留生成的本地清单，在终端执行以下命令。已有不同版本时先复核其内容，不要覆盖。

```sh
dest="$HOME/Library/Containers/com.microsoft.Powerpoint/Data/Documents/wef"
mkdir -p "$dest"
cp -n "$HOME/.figferry/office/FigFerry.xml" "$dest/FigFerry.xml"
```

保存其他文稿并重新打开 PowerPoint。在「开始 → 加载项 → 开发人员加载项」中点「绘舟 · FigFerry」。也可在第二个终端生成专用示例，打开后会请求加载已安装的绘舟窗格。

```sh
mkdir -p output
figferry office starter -o output/start.pptx
figferry office status
figferry office inspect
```

在有多份文稿时，用 `--session` 指定 status 返回的会话。看到 `officejs-context-sync` 以及目标文稿、页号和对象后再写入。仅有服务在运行时，panes 仍可能为空。暂停接收或关闭窗格都可以停止接收新指令。关窗后旧会话最多保留约 16 秒。

## 升级和重新连接

升级 Python 包并重启本机服务。用现有的证书和密钥路径，把安装命令中的 `--install` 改成 `--upgrade`，只更新相同加载项 ID、相同配对信息的清单。不要上传清单或服务密钥。若 Mac 拒绝访问容器，在终端中复核两份清单的发布者和加载项 ID，手动替换已配对的同名文件。

若打开文稿时显示「新的 Office 相关加载项」或清单不可用，先关闭出错的窗格，再从「开始 → 加载项 → 开发人员加载项」重新选择绘舟，核对当前页后保存。这一步也能重新载入已更新的界面。新版窗格右上角可切换中文和 English，安全信息列出作者及访问范围。Office 自己的窗口标题和警告随宿主语言设置。

## 用客户端控制当前页

```sh
figferry bundle clients-live --workspace output --powerpoint
```

只向可信任的客户端导入需要的片段。默认配置仅处理文件。启用 `--powerpoint` 后，该客户端还可以访问本机已打开绘舟窗格的文稿。工作区限制文件读写路径，实时文稿另由会话标识选定。调用前确认允许把所选页面上的文字交给宿主模型。

| MCP 工具 | 操作 |
|---|---|
| `powerpoint_status` | 查看活动窗格、文稿名称、页号和版本能力 |
| `powerpoint_inspect` | 指定 session，读回当前页和 revision。按需分页读取顶层对象 |
| `powerpoint_edit` | 使用同一 session、revision、shape_id 和 text，改写单行标签，读回内容与微软雅黑字体 |
| `powerpoint_move` | 提供 session、revision、shape_id 和以点为单位的 x、y，移动顶层对象并读回位置 |
| `powerpoint_receive` | 注册当前智能体，等待 0 到 40 秒，领取一条来自窗格的指令。等待期间不占写权限 |
| `powerpoint_reply` | 用 request_id、text 回复本会话已领取的指令 |
| `powerpoint_insert` | 传单页 `scene` 直接插入可编辑对象，或传 `path` 使用现有单页 PPTX。插在选中页之后，切到新页并核对对象数 |
| `powerpoint_snapshot` | 省略 `output` 时只检查当前页，可用 `include_image=true` 内联预览。单独要求导出时再传 `output` 并指定 `preview` 或 `export` |

启用实时工具的客户端列出工具或发起调用后，窗格会显示「已连接 WorkBuddy」等带有智能体名称的状态。多端在线时，当前文稿对应的智能体显示在顶部，其他在线智能体列在下方。名称取自启动参数 `--client` 或客户端报告的名称。多个会话可同时接入，发送按钮旁标明唯一收件方。要切换，请先让原智能体释放控制，再让目标智能体读取此页并调用 `powerpoint_receive`。无法确定收件方时发送按钮保持禁用。

[窗格收发说明](../README.md#05-在-powerpoint-中发送指令)包括监听提示、收件状态和过期时间。修改前先调用 `control` 获取写权限，结束时释放。多端共用同一用户状态目录。文稿、页序、当前页与顶层对象的几何和可见标签参与版本检查。组内细节与部分格式变动无法靠这个检查识别。切换、重连、写入或交接后请重新读取。写入超时时先检查当前页和总页数，避免重复插入。

命令行也可以使用 `figferry office insert --scene examples/uav.json --session "$SESSION" --revision "$REVISION"`，其中两个值来自刚才的检查。场景在内存中转成一页原生对象，不产生中间 PPTX。

新建 PPTX 固定使用 16∶9 宽屏（960 × 540 磅）。绘舟在插入、移动和改字前会核对当前文稿的比例。其他比例的文稿仍可查看，绘舟会停止写入，保留原文稿及其尺寸。需要实时绘制时，请打开 16∶9 宽屏文稿。实时修改需在 PowerPoint 中保存。单页导出只保存当前页。

```sh
figferry office starter --source output/figure.pptx -o output/review.pptx
figferry font output/figure.pptx -o output/yahei.pptx
```

普通文件不会自动附带任务窗格。只有 starter 命令会写入自动打开请求，文稿内只记录加载项标识和版本，不放配对凭据。已有其他加载项的文稿可直接从功能区打开绘舟。

## 验收范围

Mac 上的 PowerPoint 16.115.3 已验证两份独立文稿的会话路由、单行改字、拒绝过期版本、单页原生插入、读回、PNG 和 PPTX 导出。导出功能需要 PowerPointApi 1.8。组内文字、表格、复杂路径可在文件阶段构建，再整页插入。当前实时改字仅适合顶层简单文本，遇到富文本请改工作副本。

可参考 Microsoft 的 [Mac 旁加载说明](https://learn.microsoft.com/office/dev/add-ins/testing/sideload-an-office-add-in-on-mac) 与[自动显示任务窗格说明](https://learn.microsoft.com/office/dev/add-ins/develop/automatically-open-a-task-pane-with-a-document)。
