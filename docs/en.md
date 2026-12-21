# FigFerry

Draw research workflows as editable PowerPoint and draw.io objects. This alpha ships a local stdio MCP server, a reusable Skill and a command-line interface. Your host handles language and vision. Choose a host with image input to reconstruct a reference. Review what the host sends to its model before using unpublished research.

[PowerPoint sample](../examples/uav.pptx?raw=true) · [draw.io sample](../examples/uav.drawio?raw=true) · [Input scene](../examples/uav.json)

## Quick start

Use Python 3.10 or newer in an activated virtual environment at the root of a fresh clone.

```sh
python -m pip install ".[preview]"
figferry doctor
figferry flow Input Allocation Planning -o output/plan
figferry inspect output/plan.pptx
figferry edit output/plan.pptx --page flow --id step2 --text Matching --y 130 -o output/revised.pptx
figferry create examples/uav.json -o output/uav
figferry bundle clients --workspace output
```

Import the generated snippet for your client and install its Skill. Use fresh output names for every run. To connect a different host, have it launch the installed interpreter with `-m figferry serve --workspace <absolute-directory> --client <label>`. Use the same local state directory for all hosts. Acquire control, inspect the target, perform the edit, verify the document and release. Takeover is explicit and waits for active operations to finish.

## Live PowerPoint on Mac

Follow the [local add-in guide](powerpoint.md) to pair a trusted localhost certificate and install the task pane. Run `figferry office host`. Open a deck created by `figferry office starter -o start.pptx` or open the pane from the ribbon. Verify the document with `figferry office inspect`. Enable the five optional MCP tools with `--powerpoint` on serve, bundle or config. These tools can read paired documents outside the file workspace. Save your open presentation in PowerPoint after editing. The snapshot tool exports only the selected slide.

## What to check

For a preview, install LibreOffice for slides or draw.io Desktop for diagrams, then run `figferry preview output/uav.pptx -o output/uav.png`. The PDF path uses Poppler or PDFium. For simple FigFerry diagrams with local YaHei files, the server can render draw.io's SVG export using resvg. This leaves system fonts unchanged. Check the generated PNG for clipped text, wrong routing or omissions. A structural pass alone cannot verify a visual match.

New text requests Microsoft YaHei. Supply it locally where licensed. A missing font can affect rendering. PowerPoint gets native tables and column charts. In draw.io these are editable groups of primitives. Save each file separately. External edits do not automatically propagate between formats.

On Linux, an [experimental Impress adapter](impress.md) can inspect and rename a simple label in an explicitly selected, visible presentation. It leaves saving to the user. The smoke test runs in a separate virtual display.

[Scene reference](../figferry/skills/figferry/references/scene.md) · [Verification and host matrix](verification.md) · [License](../LICENSE)
