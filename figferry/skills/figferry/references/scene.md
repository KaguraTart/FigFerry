# Scene input

PowerPoint and WPS use a fixed 960 × 540 pt slide (16:9). Use this canvas for new layouts. When tracing a source, keep its logical width, height, measurements and review boxes. Export automatically fits and centers the artwork on the slide. Do not scale or pad it a second time. Use the physical point coordinates returned by inspection for edits to existing slides. draw.io retains the logical dimensions.

For editable PowerPoint math, use inline TeX in the text of an ordinary shape, including a text box. In JSON, write `"text": "Rate $v_i=\\frac{d_i}{t}$"` and use exactly the same string in `review.texts`. This requires local Pandoc. A single label may mix text and several equations. A formula in a table needs its own shape. Inspect the returned `equations` to check that each expression survived as Office Math. Use PowerPoint's equation editor for subsequent changes. The draw.io backend retains the text notation.

Coordinates are points. The origin is the top left. IDs are unique within a page. Edge references are page-local. Use a separate text object for chart captions or edge labels.

For a reconstruction, keep the complete scene returned by correction. Its `baseline` maps each page ID to the original review. You can also supply that mapping with the first draft. Later passes check the source, region bounds, labels, arrow endpoints, raster notes and target frames against this record. Add newly observed details without replacing existing entries. For a new transcription, start a fresh design from the reference.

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

Use an unrotated rect, round, diamond, ellipse, text, table, image or a top-level group ID as a connector target. Bind a grouped component by the group ID. The PowerPoint backend adds an invisible rectangular member for native connection sites. This lets connectors follow the whole group when it moves. Keep tables and charts at the top level.

To separate branches on a group or solid, pair a side with an optional fraction. For example, `"start":"right","start_at":0.25` places the source a quarter of the way down its right edge. Use `end_at` with `end` for the target. The fraction runs from left to right on horizontal sides and top to bottom on vertical sides. Use a value strictly between 0 and 1. Omit the fraction to use the midpoint.

Preserve order from back to front. Edges go above nodes unless under names a top-level object. Set start and end to top, left, right or bottom. Choose one route option per edge. bend requests an elbow, turn makes a horizontal then vertical route, and via takes an absolute [x, y] point for a four-segment return path. The latter needs distinct endpoint x and y values. Set reverse to place the arrow on the source. head_size accepts sm, med or lg in PowerPoint.

For a complex return path, set `waypoints` to the ordered list of absolute interior corners in points. Omit the two terminal sites. This mode is exclusive with bend, turn and via. It also works for aligned terminals. PowerPoint uses bound native segments joined at movable transparent ports. draw.io uses one edge with waypoints. Keep the whole edge including its arrow in the source inventory. Use the corrected scene when the router finds clearer channels.

Use `"gap_at":["return"]` on one edge when an independent edge named `return` passes through its measured route. The interrupted edge consists of bound native segments with a small open interval. This requires nearly perpendicular straight or waypoint legs, with space around tips and nearby lines. Use a junction for a fork. After moving objects, review the crossings again. Native anchors stay in place until the scene is rebuilt.

An unrotated top-level image can keep its measured outer frame while excluding a nearby label or arrow from its crop. Set `"image_insets":[4,2,0,0]` for a crop starting 4 pt from the left and 2 pt from the top, flush with the right and bottom. Insets are nonnegative and must leave visible contents. The image and frame move as a group. Connect edges to its original ID.

Framed crops also accept fractional ports. For example, `"start":"bottom","start_at":0.25` binds a branch a quarter of the way across the bottom of the measured frame. When restoring a crop, correction can replace a redundant waypoint along its edge with a port at the measured exit. It leaves explicitly assigned fractions in place.

A shape accepts opacity between zero and one for its fill and rotation in degrees. For native tables, header_color controls the header lettering and grid_color sets the cell borders.

When an arrow in the original inventory starts upstream of a fork, keep its logical endpoints. For example, use `"arrows":{"e":["A","B"]},"links":{"root":["A","j1"],"branch":["j1","j2"]},"via_links":{"e":["root","branch"]}` in the review. Bind the final arrow `e` from `j2` to `B` and include both plain links as edges. The reviewer checks every named link in order and requires intermediate nodes to be actual junctions. Multiple arrows may share the same trunk. Omit `via_links` for directly bound arrows.

Trace measurements use the centre of the visible stroke. Preserve `width` on connectors and `line_width` on frames and solids when these match the original. Stacks accept an optional `layer_fills` list with one colour per rear sheet, ordered from nearest to farthest. The front uses `fill`.

For a shared fork, set `junctions` on the page to e.g. `{"fork":[240,125]}`. Connect at least three distinct neighbours to that ID. The trunk can use `{"id":"feed","source":"block","target":"fork","arrow":false}`. Keep `"links":{"feed":["block","fork"]}` in the review. Use separate directed edges for each downstream arrow and record them in `review.arrows`. A bend or a crossing without a junction does not need an ID.

Set page `solids` to e.g. `[{"id":"block","front":[80,90,60,70],"offset":[9,-6],"text":"A"}]`. Each front uses absolute x, y, width and height. Signed offsets point from front to back. A prism has a cap and a side with optional `cap_fill` and `side_fill`. For offset sheets use `"kind":"stack","layers":3`. The layer count includes the front. Connect to `block` and record the face label and its box under `block.front`. Expanded native parts share the group ID. Corrections return these parts in `nodes`, so keep them and do not add the same shorthand again.

When the inventory describes the whole group, use its ID in `review.bounds` for the union of the component frames and in `review.texts` for all nonempty labels in drawing order, separated by newlines. The reviewer independently checks any named children. Correct component geometry or labels directly when a group fails.

Use a path node for a decorative polyline or polygon. Set points to [x, y] pairs in the local unit square. A fill closes the path. Stroke-only paths stay open. Use dashed for a dashed outline. Use native edges for logical connections that should follow a node. A round node accepts radius between 0 and 0.5 as a fraction of its shorter side.

A table uses cells, a rectangular array of string rows with a header. A bar chart uses values, a map from category to nonnegative numeric value. draw.io receives editable grouped shapes. Use image only for an individual workspace-relative PNG/JPEG crop with a reason. All input is local.

Inspect the source revision before patching. Text, fill, text color and position can be combined. Use x or y in points for top-level shapes and groups. Move groups as a unit. For example

```json
[{"page":"method","id":"b","text":"New plan","fill":"#DAF4EE"}]
```
