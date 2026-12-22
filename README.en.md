# FigFerry

[中文](README.md) · [Quick start](#01-quick-start) · [Drawing prompts](#02-drawing-prompts) · [Gallery](#03-reconstruction-gallery) · [Output](#04-output-options) · [Live editing](#05-send-requests-from-powerpoint) · [Manual setup](#06-manual-setup) · [Credits and license](#99-credits-and-license)

Give your agent a reference image or describe a research workflow. FigFerry turns it into an editable figure. Change labels and drag shapes in PowerPoint, and the connectors follow.

## 01 Quick start

Copy this prompt into **Claude Code, WorkBuddy, Doubao Desktop, DeepSeek Harness (DSH)** or another MCP host.

```text
Install FigFerry from https://github.com/KaguraTart/FigFerry and connect it to my current agent.
Check my system and existing installation first. Follow the README to set up the local MCP server
and install the Skill if supported. Keep my other settings intact. On a Mac with PowerPoint,
set up the live add-in too.

Default to PowerPoint unless I choose draw.io or WPS during setup or in a specific request.
Call status, then use create_flow to draw Input → Assignment → Review.
Verify the two bound connectors. Keep one editable file, tell me where it is and release control.
If a step needs my input, give me the exact menus, commands and checks for this computer.
```

Open the file and drag **Assignment**. Both arrows should follow the middle node. If you already have FigFerry, start with the prompts below.

## 02 Drawing prompts

**PPTX slides use a fixed 16:9 widescreen template (960 × 540 pt).** Plan new figures directly on this slide. FigFerry centers a reconstruction at its original aspect ratio, with space on the sides for portrait images or above and below extra-wide images. This applies to PowerPoint and WPS. draw.io retains the scene dimensions.

Describe **what to draw, how to arrange it, what should stay editable and where to put the result**. Copy any of the following prompts into your agent.

### Short prompt

```text
Use FigFerry to recreate this image. [Attach the image]
```

### Recreate a reference image as a PPTX

```text
Use FigFerry to fit the complete reference image on a fixed 16:9 slide at its original aspect ratio.
Use measure_figure to locate frames, labels and lines, then design_figure to record the source.
For branches and 3D blocks use trace_figure. Zoom in to distinguish crossings from joins.
Bind the shared trunk and each branch to the junction. Group the faces and keep each layer editable.
Extract each variable and formula as native PowerPoint math. Verify superscripts and subscripts.
Use audit_figure and compare each preview to the source. Use correct_figure and recheck
any region that fails. Once all regions pass, check the full page again.
Use Microsoft YaHei for all text. Keep boxes, tables and connectors editable.
Attach both ends of every connector to the corresponding shapes.
Use small image crops only for photographs or complex textures.
Deliver a single file named Reference.pptx.
```

Incorrect text, reversed arrows and connectors running through labels block delivery. Each region and the whole figure must score at least 95% for geometry and connector clarity and 90% for visual correspondence. The [review guide](figferry/skills/figferry/references/review.md) includes the scoring rules and command examples.

### Recreate a diagram with equations

Mark equations with `$...$` in labels, for example `Speed $v_i=d_i/t$`. FigFerry uses local [Pandoc](https://pandoc.org/installing.html) to write Office Math. Double-click an equation to edit it. Ordinary labels use Microsoft YaHei. Check `powerpoint_equations` in `figferry doctor`. Set `FIGFERRY_PANDOC` to the executable path if a desktop agent cannot locate Pandoc.

Local OCR uses Vision with Swift on Mac or Tesseract with the relevant language packs. Frame and segment measurements also work without OCR. Run `figferry measure source.png --crop '[40,60,300,180]'` to measure a crop in source pixels and get global slide coordinates. Check `panels` for boundaries crossed by connectors. Review `alignment` for shifted labels and `line_evidence` for missing strokes and misplaced connectors. Automatic corrections trigger a fresh render. Compare arrowheads to the original.

### Design a research workflow from text

```text
Use FigFerry to draw a 16:9 slide titled “Coordinated UAV planning”.
Use a white background and Microsoft YaHei. Arrange three columns from left to right.
Give each column a heading and two vertically aligned nodes.
Task assignment (blue) contains “Parse tasks” and “Match aircraft”.
Route planning (green) contains “Find routes” and “Check risk”.
Scheduling (orange) contains “Assign time slots” and “Check conflicts”.
Connect all six nodes in column order, top to bottom. Route a dashed red arrow along
the bottom from “Check conflicts” back to “Find routes”. Keep lines clear of text.
Save the result as Planning.pptx.
```

### Revise one node in a file

Attach the file from the previous example or place it in the FigFerry workspace.

```text
Use FigFerry to open Planning.pptx and find “Check risk” on slide 1.
Change its label to “Check segment risk” and the fill to light green #DDF4E6.
Keep the position and font size. Verify that the adjacent connectors remain attached
and that all other labels, positions and colors are unchanged.
Keep the original and create just one new file, Planning-revised.pptx.
```

### Draw in an open PowerPoint presentation

```text
Use FigFerry to check the open PowerPoint presentation and selected slide.
Insert a new slide directly after it showing
Collect data → Clean data → Model → Evaluate.
Use four equal-width light blue rounded rectangles and three attached arrows.
Set all labels in Microsoft YaHei. Read the slide back and check the object count.
Keep the result in the open presentation without creating a separate file.
```

### Choose draw.io or WPS

```text
Use FigFerry to draw a decision flow in draw.io.
Connect “Request route” to a diamond labeled “Capacity available?”.
Label the right branch “Yes” and connect it to “Approve flight”.
Label the lower branch “No”, point it to “Adjust time slot” and loop back to the diamond.
Bind both ends of each arrow and keep branch labels editable. Deliver only Approval.drawio.
```

```text
Use FigFerry to create a horizontal flow for WPS Presentation.
Show Sample → Check quality → Summarize → Archive in four evenly spaced nodes.
Use Microsoft YaHei. Deliver one editable file named Sampling.pptx.
```

Run `figferry trace source.png` locally to find orthogonal branches, arrow tips, projected blocks and stacks. Check these candidates against the original. Use `junctions` for shared points and `solids` for editable groups. Inspect diagonal and curved connections separately. [See the input format](figferry/skills/figferry/references/scene.md)

## 03 Reconstruction gallery

Open any image at full size to inspect equations, connectors and labels.

### Task-driven 3D Gaussian map updates

<p align="center">
  <a href="examples/gaussian-map.png"><img src="examples/gaussian-map.png" width="960" alt="Task-driven 3D Gaussian map updates"></a>
</p>

<details>
<summary>Compare the all-vector reconstruction of the same framework</summary>

<p align="center">
  <a href="examples/gaussian-map-vector.png"><img src="examples/gaussian-map-vector.png" width="960" alt="All-vector reconstruction of the 3D Gaussian map update framework"></a>
</p>

</details>

### Low-altitude air route network

<p align="center">
  <a href="examples/route-network.png"><img src="examples/route-network.png" width="960" alt="Low-altitude air route network"></a>
</p>

### Cooperative perception and edge computing

<p align="center">
  <a href="examples/cooperative-perception.png"><img src="examples/cooperative-perception.png" width="800" alt="Cooperative perception and edge computing"></a>
</p>

### Four ways to organize airspace

<p align="center">
  <a href="examples/airspace-structures.png"><img src="examples/airspace-structures.png" width="960" alt="Four ways to organize airspace"></a>
</p>

### Layered airspace for fixed routes

<p align="center">
  <a href="examples/airspace.png"><img src="examples/airspace.png" width="480" alt="Layered airspace for fixed routes"></a>
</p>

### Download an editable example

Open the three-stage workflow below and drag the middle point of the flight path. Both adjacent line segments follow it.

[PowerPoint](examples/uav.pptx?raw=true) · [draw.io](examples/uav.drawio?raw=true) · [Scene JSON](examples/uav.json) · [PowerPoint preview](examples/uav.png) · [draw.io preview](examples/uav-drawio.png)

## 04 Output options

FigFerry delivers **one editable PPTX** by default. Choose a different target during setup or override it in a single request. FigFerry cleans up drafts and review images automatically.

| Request | Result |
| --- | --- |
| Draw a research figure | One `.pptx` |
| Draw in the open PowerPoint presentation | An editable slide after the selected slide. Save the presentation in PowerPoint |
| Use draw.io | One `.drawio` |
| Edit in WPS Presentation | One `.pptx` to open in WPS |

FigFerry connects to your agent through a local MCP server and a Skill. Your agent interprets images and text. FigFerry creates objects, binds connectors and checks the file. Linux supports background drawing and a [LibreOffice Impress connection](docs/impress.md).

## 05 Send requests from PowerPoint

Open the FigFerry pane in PowerPoint for Mac. Send this prompt to the agent you want to use.

```text
Use FigFerry to list the available panes, confirm the target presentation
and call powerpoint_inspect to read the selected slide.
Keep calling powerpoint_receive for up to 30 seconds at a time.
For each request, verify the presentation and slide before making and checking the edit.
Use powerpoint_reply to reply to the originating pane, then release control.
Stop writing if the slide has changed.
```

- **Check the agent.** The badge shows “Connected to WorkBuddy” or “Connected to DSH”. If it says “Waiting for an agent”, ask your agent to inspect the slide with FigFerry.
- **Send an edit.** Check the name beside Send, type “Change this slide’s title to Low-altitude route planning” and click Send. You can cancel a queued request. Review the result and save your presentation.
- **Switch agents.** Have the first agent release control, then ask the next one to inspect this slide and start listening. Short IDs distinguish sessions with the same name. Each message goes to one recipient.

[PowerPoint tools and pane controls](docs/powerpoint.md)

## 06 Manual setup

[Install FigFerry](#install-figferry) · [Editors](#set-up-your-editor) · [Agents](#connect-an-agent) · [WorkBuddy](#workbuddy) · [Doubao](#doubao-desktop) · [DSH](#deepseek-harness-dsh)

### Install FigFerry

Use Git and Python 3.10 or newer. Run the following commands from a terminal. Activate the same virtual environment in each new terminal.

#### macOS or Linux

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

#### Verify the file pipeline

```sh
figferry flow Input Allocation Planning -o output/route
figferry inspect output/route.pptx
```

Open `output/route.pptx` and drag the middle node. Check both endpoints. Use a fresh output name each time. To standardize fonts in an existing presentation, run `figferry font input.pptx -o output/yahei.pptx`.

#### Choose a target

- **At setup**, add `--format drawio` or `--format wps` to `serve`, `config` or `bundle`. For example, run `figferry config workbuddy --workspace output --format drawio`, merge the generated settings, reconnect and check `status.default_format`. Omit the option for PowerPoint. The separate `--powerpoint` switch enables live tools.
- **For one request**, pass a single `format` to `create_flow` or `create_figure`. Choose `pptx`, `drawio` or `wps`. CLI commands `flow` and `create` accept `--format`. You can also specify a file extension. Conflicting formats fail before any file is written.
- **For review**, call `render_preview` with a draft `scene` or a file `path`. Omit `output`. To share an inline image with the host, set `include_image=true`. For live work, pass a single-page `scene` directly to `powerpoint_insert`. Review with `powerpoint_snapshot` and omit `output`.

### Set up your editor

#### Microsoft PowerPoint

For file editing, open the generated PPTX in PowerPoint. The following steps enable live control **on a Mac**. The task pane uses local HTTPS on port 17646 and downloads Office.js from Microsoft. The agent's HTTP endpoint uses a different port.

1. Prepare a trusted development certificate covering `localhost`. If using [mkcert](https://github.com/FiloSottile/mkcert), review the local CA trust change before running `mkcert -install`. Skip certificate creation if you already have one. Keep the private key local and the paths stable.
2. Install the manifest and start the service. Leave the service running. If already managed in the background, skip the second launch.

```sh
brew install mkcert
mkcert -install
mkdir -p "$HOME/.figferry/certs"
mkcert -cert-file "$HOME/.figferry/certs/localhost.crt" -key-file "$HOME/.figferry/certs/localhost.key" localhost 127.0.0.1
figferry office setup --cert "$HOME/.figferry/certs/localhost.crt" --key "$HOME/.figferry/certs/localhost.key" --install
figferry office host
```

3. If macOS blocks the app container, follow [Microsoft's sideloading instructions](https://learn.microsoft.com/office/dev/add-ins/testing/sideload-an-office-add-in-on-mac). Copy only `~/.figferry/office/FigFerry.xml` to `~/Library/Containers/com.microsoft.Powerpoint/Data/Documents/wef/`. For a paired installation, use `--upgrade` with the existing certificate paths in place of `--install`.
4. Save your work and reopen PowerPoint. Choose Home → Add-ins → Developer Add-ins → FigFerry. Some versions use Insert. To request the pane on open, generate a test file in a second terminal, then open it.

```sh
figferry office starter -o output/start.pptx
open -a "Microsoft PowerPoint" output/start.pptx
# When the pane shows the current slide, run the following commands
figferry office status
figferry office inspect
```

5. Confirm that the correct document, slide and `officejs-context-sync` appear. Pass `--session` after inspect when multiple panes are connected. Enable the agent tools with `--powerpoint`. Switch between English and Chinese at the top of the pane. The choice persists without translating slide text.
6. Use `powerpoint_status`, then `powerpoint_inspect`. A current session and revision are required to use `powerpoint_edit` on a simple label, `powerpoint_move` on a top-level shape or group, or `powerpoint_insert` for a single native slide. Call `powerpoint_snapshot` without `output` to review the current slide. Save the presentation in PowerPoint. If a request times out, inspect the page before retrying.

#### WPS Presentation

1. Install [WPS Office](https://www.wps.com/) with Presentation. You need no Office.js manifest or macro.
2. Ask for WPS explicitly or run `figferry flow Input Assignment Review --format wps -o output/wps-route`, then use File → Open in WPS to load `output/wps-route.pptx`.
3. Edit a label, drag a node and check the connectors. Save a new PPTX and reopen it to check layout, groups and fonts.
4. Return the saved file to the configured workspace and inspect its new digest before requesting more edits.

#### draw.io and background previews

1. Use [draw.io Desktop](https://github.com/jgraph/drawio-desktop/releases) to open and preview diagrams. Install [LibreOffice](https://www.libreoffice.org/download/download-libreoffice/) for background PPTX previews. On macOS, place the apps in Applications.
2. Check `figferry doctor`. If detection fails, set `FIGFERRY_DRAWIO` and `FIGFERRY_SOFFICE` to actual executables in the agent environment. Typical Mac paths are `/Applications/draw.io.app/Contents/MacOS/draw.io` and `/Applications/LibreOffice.app/Contents/MacOS/soffice`.
3. Only for draw.io, run the commands below. Choose File → Open in draw.io and select `output/route.drawio`. Test the connectors, edit a label and save. Reopen any file generated by a subsequent agent call.

```sh
figferry flow Input Allocation Planning --format drawio -o output/route
figferry inspect output/route.drawio
```

All editable text uses **Microsoft YaHei**, including English, tables and charts. Set `FIGFERRY_FONT_DIR` to a local directory with `msyh.ttc` and `msyhbd.ttc` if necessary. Inspect renderer evidence and the PNG for substitutions and clipping.

### Connect an agent

Use an existing, trusted workspace and a new destination for the bundle. Omit `--powerpoint` for file-only use. Each host folder contains a configuration snippet and `skills/figferry`. Install that complete folder through your host’s Skill importer or Skill directory. Register the MCP server separately. Hosts without Skills can call the tools directly.

```sh
figferry bundle clients --workspace output --powerpoint
figferry config workbuddy --workspace output --powerpoint
```

Keep other servers intact when merging. The interpreter path in `command` is absolute. Each `args` element is one argument, including paths with spaces. Regenerate snippets when moving the repository or changing interpreters. Reload the host, start a new conversation and ask it to call `status`. Check the version, workspace, renderers and `powerpoint_enabled`.

#### WorkBuddy

1. Install and sign in. Go to Plugins → MCP Servers → Configure MCP and choose user or project scope. See the [WorkBuddy guide](https://www.codebuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/MCP-Guide).
2. Merge `mcpServers.figferry` from `clients/workbuddy/.mcp.json` into the file opened by the host. In a form, use the name `figferry`, stdio and the generated command and argument list.
3. The bundled CLI may use `~/.workbuddy/.mcp.json` while desktop documentation lists `~/.workbuddy/mcp.json`. Use the path opened by your version. Register once.
4. Enable and refresh the server. Check for `create_flow` and `inspect_figure`.

#### Doubao Desktop

Choose a local **Streamable HTTP** connector with custom headers. [See the connector setup example](https://wefeather.cn/guide/mcp).

1. Start the service in your active environment. Keep it running. It binds only to `127.0.0.1:17647` and creates a private authorization file on first use.
2. Copy the complete value in a separate Mac terminal. Windows PowerShell users can run `Get-Content -Raw "$HOME/.figferry/http.authorization" | Set-Clipboard`. Keep it out of chats, screenshots and source control.

```sh
figferry serve --workspace output --client doubao --transport streamable-http --powerpoint
# In a second Mac terminal
pbcopy < "$HOME/.figferry/http.authorization"
```

3. In Settings → Plugins, Skills and Connectors → Connectors → Add, choose a custom MCP connector. Save the following fields and enable it under personal connectors.

| Field | Value |
| --- | --- |
| Name | `FigFerry` |
| Transport | HTTP or Streamable HTTP |
| Server URL | `http://127.0.0.1:17647/mcp` |
| Header name | `Authorization` |
| Header value | Paste the full value including the single `Bearer ` prefix |

4. Start a new chat and request `status` and `create_flow`. A 401 may indicate a missing or duplicated Bearer prefix. For 403, check the host and origin. A cloud-only connector cannot reach a desktop loopback address. If local stdio is offered, use `clients/doubao/stdio-template.json`.

#### DeepSeek Harness (DSH)

1. Install [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) and launch the required profile once. Desktop and web use separate profiles. Run `figferry config dsh --workspace output --powerpoint` to inspect the configuration.
2. In the MCP manager, add a stdio service named `figferry`. Alternatively merge the server under `mcp-manager → config → servers` from `clients/dsh/cordis.patch.yml` into your active profile. Typical paths are `~/.dsh/profiles/desktop/cordis.patch.yml` and `~/.dsh/profiles/web/cordis.patch.yml`. Adjust these when using a custom `DSH_HOME`.
3. Reload the profile and request `mcp__figferry__status`. For headless sessions, append `--patch "$PWD/clients/dsh-headless/figferry.patch.yml"` to your existing launch command. Avoid registering twice. See [MCP manager](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/mcp/mcp-manager/README.md) and [standalone client](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/mcp/mcp-client/README.md).

#### Other clients

| Host | Import |
| --- | --- |
| Claude Code | Merge the server in `clients/claude/.mcp.json` into the trusted project's `.mcp.json` |
| OpenCode | Merge `mcp.figferry` from `clients/opencode/opencode.json` into the active configuration and enable the local server |
| Kimi Code, MiniMax Code, Qoder | Import `mcpServers.figferry` from the corresponding `kimi`, `minimax` or `qoder` directory |

## 99 Credits and license

Thanks to [icebird1998’s Scientific Illustrator](https://github.com/icebird1998/scientific-illustrator). FigFerry ports selected geometry checks and adapts its regional reconstruction, review and correction workflow. See the [third-party notices](THIRD_PARTY.md).

FigFerry is available under the [MIT License](LICENSE). [Open an issue](https://github.com/KaguraTart/FigFerry/issues) or [contribute](CONTRIBUTING.md).
