# FigFerry

[中文](README.md) · [Manual setup](#manual-setup) · [MIT](LICENSE)

Reconstruct, revise and create scientific figures with your preferred AI agent. Edit text, move shapes and adjust connectors in PowerPoint or draw.io.

## Ask your agent to install FigFerry

Copy the whole prompt into **WorkBuddy, Doubao Desktop, DeepSeek Harness (DSH)** or another MCP host. No placeholders to fill in.

```text
Please install FigFerry on this computer and connect it to the agent I am using.
Get the project from https://github.com/KaguraTart/FigFerry.
Use PowerPoint unless I select draw.io or WPS during setup or in a specific request.

Identify my operating system, current client and installed drawing applications.
Use the repository README to choose a compatible setup. Complete the steps you
can run locally. Reuse an existing installation, configure MCP and install the
Skill if supported. Keep my other settings intact. On a Mac with PowerPoint,
check and configure the live add-in as well.

Call FigFerry status, then use create_flow to draw Input, Assignment and Review.
Keep one editable file only, normally a PPTX. Verify the two bound connectors.
Leave no previews, scripts or scene files. Report the path and release control. If you cannot operate this computer or a step
needs my input, give me the exact menus, field values or commands for my setup
and explain how to verify the result.
```

Agents with local command access can perform the installation. Chat-only clients can guide you through the steps for your computer.

## Reconstruction example

<p align="center">
  <a href="examples/airspace.png"><img src="examples/airspace.png" width="480" alt="Layered airspace for fixed routes with vertical corridors, takeoff and landing sites, and a geofenced area"></a>
</p>

<p align="center">Airspace layout for fixed routes · <a href="examples/airspace.png">View full size</a></p>

## Draw with FigFerry

**One request produces one result.** PowerPoint is the default. A specific request overrides the target selected at setup. Drafts and review images are temporary.

| Request | Result |
| --- | --- |
| Draw a research workflow | One editable `.pptx` |
| Draw in this open PowerPoint presentation | One editable slide inserted after the selected slide. Save the presentation yourself. No separate files |
| Use draw.io | One `.drawio` |
| Use WPS Presentation | One compatible `.pptx` |

FigFerry 0.1.0a4 includes a local MCP server, a Skill and a command-line tool. Your host provides language and vision capabilities. FigFerry builds editable objects, connects shapes, checks saved files and renders previews. It needs no separate model key.

- **Reconstruct a figure.** Give a vision-enabled host the original reference. Measure its aspect ratio and region boundaries. Build editable shapes and labels, inspect each region and compare rendered previews. Use small, documented crops for photographic or textured details.
- **Revise a figure.** Call `inspect_figure` for page and object IDs and the SHA-256 digest. Use `edit_figure` to change text, colors or positions, then inspect the new file. Move groups by their top-level ID.
- **Create from a description.** Use `create_flow` for short chains. For branches, feedback paths, tables or charts, read `diagram_schema` and submit a scene through `create_figure`. Supply real data for quantitative plots.

### Try the three-stage workflow

Open the workflow and drag the middle dot on the flight path to see both adjacent lines follow. You can also ask the agent to recreate it from the scene JSON.

[PowerPoint](examples/uav.pptx?raw=true) · [draw.io](examples/uav.drawio?raw=true) · [Scene JSON](examples/uav.json) · [PowerPoint preview](examples/uav.png) · [draw.io preview](examples/uav-drawio.png)

To generate a fresh test figure, send your agent this request.

> Call FigFerry status. Report the workspace and font. Use create_flow for Input, Assignment and Review. Choose a unique filename, verify two bound connectors, keep a single file and release control.

## Choose a workflow

| Goal | Install | Result |
| --- | --- | --- |
| Create or revise a presentation | Python and FigFerry | A new PPTX, editable in PowerPoint or WPS Presentation |
| Work on the current slide | Mac PowerPoint and the local add-in | Inspect, move, relabel, insert and export through Office.js |
| Create a diagram | Python and FigFerry | An editable draw.io file, opened separately in the editor |
| Preview a file | LibreOffice for PPTX, draw.io Desktop for diagrams | A temporary review image and renderer details |
| Connect an agent | A compatible MCP host | stdio by default, authenticated local Streamable HTTP as an option |

File edits create separate copies. Changes do not propagate between applications. Live support for WPS and draw.io is unavailable. Linux supports file generation and an [experimental Impress connection](docs/impress.md).

## Send a request from the PowerPoint pane

1. “PowerPoint connected” refers to the local pane connection. An agent with live access appears by name when it lists or calls tools. In your chosen agent, use the following prompt. The same workflow is available under “How do I connect an agent?” in the pane.

> List FigFerry panes, confirm the target presentation and call powerpoint_inspect. Keep calling powerpoint_receive for up to 30 seconds at a time. After receiving a request, check its session, document and slide. Inspect again before editing. Verify the change, reply with powerpoint_reply using the received id, and release control. Stop writing if the page changed.

2. Check the recipient beside Send, type your instruction and click Send. With multiple agents online, the pane identifies the session working on this presentation. Short suffixes distinguish duplicate names. To switch, release control in the first agent and have the next one inspect this slide and listen. Sending stays disabled until there is a single identified listener for the request.
3. A queued message can be cancelled. Received means a client collected it. Answered means it submitted a reply. Check the actual slide and save your work. Pausing stops new drawing commands. Stop ongoing tasks in the host. If the agent stops polling, use Copy request to move the text to your chat.
4. A request contains your text, filename, slide ID and pane session ID. One request is retained per pane in local service memory. Queued requests expire after five minutes. Received requests and replies expire after ten minutes. Restarting the service clears the inbox. Hosts may store their own conversation history.

### Share control between agents

Each stdio host launches a separate process. HTTP clients connect to a running local service. Clients using the same state directory can read concurrently. A single writer holds control for up to 120 idle seconds. Check `control`, use `acquire` as needed and `release` when done. Use `takeover` only at the user's explicit request. Active writes finish first. Inspect again after a handoff.

## Manual setup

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
figferry office status
figferry office inspect
```

5. Confirm that the correct document, slide and `officejs-context-sync` appear. Pass `--session` after inspect when multiple panes are connected. Enable the agent tools with `--powerpoint`. Switch between English and Chinese at the top of the pane. The choice persists without translating slide text.
6. Use `powerpoint_status`, then `powerpoint_inspect`. A current session and revision are required to use `powerpoint_edit` on a simple label, `powerpoint_move` on a top-level shape or group, or `powerpoint_insert` for a single native slide. Use `powerpoint_snapshot` to export the current slide. Save the presentation in PowerPoint. If a request times out, inspect the page before retrying.

#### WPS Presentation

1. Install [WPS Office](https://www.wps.com/) with Presentation. You need no Office.js manifest or macro.
2. Ask for WPS explicitly or run `figferry flow Input Assignment Review --format wps -o output/route`, then use File → Open in WPS to load `output/route.pptx`.
3. Edit a label, drag a node and check the connectors. Save a new PPTX and reopen it to check layout, groups and fonts. Compatibility depends on your WPS version. Live control and a full WPS round trip have not been verified.
4. Return the saved file to the configured workspace and inspect its new digest before requesting more edits.

#### draw.io and background previews

1. Install [draw.io Desktop](https://github.com/jgraph/drawio-desktop/releases) and [LibreOffice](https://www.libreoffice.org/download/download-libreoffice/). On macOS, place the apps in Applications.
2. Check `figferry doctor`. If detection fails, set `FIGFERRY_DRAWIO` and `FIGFERRY_SOFFICE` to actual executables in the agent environment. Typical Mac paths are `/Applications/draw.io.app/Contents/MacOS/draw.io` and `/Applications/LibreOffice.app/Contents/MacOS/soffice`.
3. Only for draw.io, run the commands below. Choose File → Open in draw.io and select `output/route.drawio`. Test the connectors, edit a label and save. Reopen any file generated by a subsequent agent call.

```sh
figferry flow Input Allocation Planning --format drawio -o output/route
figferry inspect output/route.drawio
```

All editable text uses **Microsoft YaHei**, including English, tables and charts. Fonts are not bundled. Set `FIGFERRY_FONT_DIR` to a licensed local directory with `msyh.ttc` and `msyhbd.ttc` if necessary. Inspect renderer evidence and the PNG for substitutions and clipping.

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
4. Enable and refresh the server. Check for `create_flow` and `inspect_figure`. The bundled CLI has passed connection and drawing tests. Desktop chat still needs verification.

#### Doubao Desktop

Use local Streamable HTTP if the client supports custom headers. Menu names vary. This [third-party setup example](https://wefeather.cn/guide/mcp) illustrates the connector UI. The local MCP protocol has been tested separately from the desktop chat.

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

4. Start a new chat and request `status` and `create_flow`. A 401 may indicate a missing or duplicated Bearer prefix. For 403, check the host and origin. A cloud-only connector cannot reach a desktop loopback address. If local stdio is offered, use `clients/doubao/stdio-template.json`. Keep the service private and authenticated.

#### DeepSeek Harness (DSH)

1. Install [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) and launch the required profile once. Desktop and web use separate profiles. Run `figferry config dsh --workspace output --powerpoint` to inspect the configuration.
2. In the MCP manager, add a stdio service named `figferry`. Alternatively merge the server under `mcp-manager → config → servers` from `clients/dsh/cordis.patch.yml` into your active profile. Typical paths are `~/.dsh/profiles/desktop/cordis.patch.yml` and `~/.dsh/profiles/web/cordis.patch.yml`. Adjust these when using a custom `DSH_HOME`.
3. Reload the profile and request `mcp__figferry__status`. For headless sessions, append `--patch "$PWD/clients/dsh-headless/figferry.patch.yml"` to your existing launch command. Avoid registering twice. See [MCP manager](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/mcp/mcp-manager/README.md) and [standalone client](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/mcp/mcp-client/README.md).

#### Other clients

| Host | Import |
| --- | --- |
| Claude Code | Merge the server in `clients/claude/.mcp.json` into the trusted project's `.mcp.json` |
| OpenCode | Merge `mcp.figferry` from `clients/opencode/opencode.json` into the active configuration and enable the local server |
| Kimi Code, MiniMax Code, Qoder | Import `mcpServers.figferry` from the corresponding `kimi`, `minimax` or `qoder` directory. Templates await host verification |
