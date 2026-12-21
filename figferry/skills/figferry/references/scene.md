# Scene input

Coordinates are points. The origin is the top left. IDs are unique within a page. Edge references are page-local. Use a separate text object for chart captions or edge labels.

```json
{
  "width": 480, "height": 200,
  "pages": [{
    "id": "method",
    "nodes": [
      {"id": "a", "x": 30, "y": 70, "w": 165, "h": 60, "text": "Task", "fill": "#DFF4EF"},
      {"id": "b", "x": 285, "y": 70, "w": 165, "h": 60, "text": "Plan", "fill": "#EBF1FF"}
    ],
    "edges": [{"id": "link", "source": "a", "target": "b"}]
  }]
}
```

Use rect, round, diamond, ellipse or text for editable targets. Preserve order from back to front. Edges go above nodes. Use start and end ports such as bottom and top for feedback. Keep groups for independent artwork without external attachments.

Use a path node for a decorative polyline or polygon. Set points to [x, y] pairs in the local unit square. A fill closes the path. Stroke-only paths stay open. Use dashed for a dashed outline. Use native edges for logical connections that should follow a node. A round node accepts radius between 0 and 0.5 as a fraction of its shorter side.

A table uses cells, a rectangular array of string rows with a header. A bar chart uses values, a map from category to nonnegative numeric value. draw.io receives editable grouped shapes. Use image only for an individual workspace-relative PNG/JPEG crop with a reason. All input is local.

Inspect the source revision before patching. Text, fill, text color and position can be combined. Use x or y in points for ungrouped shapes. For example

```json
[{"page":"method","id":"b","text":"New plan","fill":"#DAF4EE"}]
```
