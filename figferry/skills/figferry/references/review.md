# 分区复刻与验收 / Reviewing a reconstruction

## 从原图建立检查清单

PPTX 的完整预览始终为 16∶9，按原图坐标记录分区。审查只对照等比放置的内容区域，新增的页边留白不计入分数。对照后还要检查整页预览是否完整。

把用户授权的参考图放在工作区可读位置。需要暂存附件时使用临时工作目录，用完只清理本次创建的临时文件。不要把原图放进成品。MCP 用工作区相对路径，命令行用场景文件所在目录的相对路径。

1. 用原图像素标注各区的左、上、宽、高，传给 `design_figure(reference, regions, width)`。返回的 `width`、`height` 和 `intent` 放在场景顶层，`review` 放在对应的页。用 `pixels_to_points` 等比换算坐标。按实际布局分区，覆盖所有对象中心和跨区关系。
2. 独立抄录标签到 `texts`，保留换行、大小写、变量、下标和正负号。表格按行用换行符分隔，列用制表符分隔，柱状图类别按顺序用换行符分隔。核对图中数据与数值。不要拿旧稿、生成脚本或新场景代替原图。
3. 沿每条箭头追到箭尖，在 `arrows` 中按实际的起点、终点记录 ID。即使绘制时用 `reverse`，清单仍按阅读方向记录。检查虚线、回路和跨区边。用 `bounds` 标记关键对象的目标框，统一使用点。
4. 只为无法进一步拆分的局部保留图片。对象 `reason` 说明保留原因，`rasters` 记录裁剪范围和已经分离的元素。每个裁剪都要目视确认。可拆的文字、轴线、符号、图例、对比面板必须分开绘制。

例如原图 1200 × 480 像素，目标宽度 600 磅。以下是可传给审查工具的场景。先提供相应的原图文件。

```json
{
  "intent":"recreate", "width":600, "height":240,
  "pages":[{
    "id":"method",
    "review":{
      "reference":"source.png",
      "regions":[{"id":"input","bounds":[0,0,300,240]},{"id":"output","bounds":[300,0,300,240]}],
      "texts":{"a":"感知","b":"规划"},
      "arrows":{"link":["a","b"]},
      "bounds":{"a":[40,90,160,60],"b":[400,90,160,60]}
    },
    "nodes":[
      {"id":"a","x":40,"y":90,"w":160,"h":60,"text":"感知","fill":"#ECF5FF"},
      {"id":"b","x":400,"y":90,"w":160,"h":60,"text":"规划","fill":"#DDF4EE"}
    ],
    "edges":[{"id":"link","source":"a","target":"b"}]
  }]
}
```

## 批量检查与停止

直接提交完整场景。标准模式默认修正至多 2 轮，快速 1 轮，精细 5 轮。整份场景共享上限。只在单独诊断时才用 `audit_figure` 或 `correct_figure`。后者返回的场景包含已使用轮数 `repair_rounds`，继续提交时保留该字段和 baseline。交付后检查 `pages[].findings`、`regions` 和 `whole`，局部未通过时全图评分可能为空。收到 `needs_review` 后报告问题，不重新提交。

| stop_reason | 含义 / Meaning |
|---|---|
| targets_met | 达标 / Targets met |
| budget_exhausted | 轮数用尽 / Repair budget spent |
| no_changes | 无可执行修正 / No applicable change |
| no_improvement | 保留上版 / No improvement |
| invalid_candidate | 候选稿出错，保留上版 / Candidate failed |
| preview_unavailable | 无法验证视觉效果 / Preview unavailable |
| invalid_raster | 图片不符合裁剪要求 / Disallowed image |
| audit_only | 只读诊断 / Diagnostic only |

## Scoring and evidence

The PPTX preview shows the full 16:9 slide. Reference comparisons use the fitted artwork area, excluding added margins. Verify the whole slide visually as well.

For confirmed independent routes in the source inventory, correction may insert a physical gap when at least one route is dashed or has explicit waypoints. Zoom in and check both bindings, arrow direction and clearance. A missing or crowded crossing produces `connector_gap_unavailable`. If a crop is tighter than its measured bounds, check both the original content position and its outer frame. Keep the source inventory unchanged.

Where the two terminals line up with known sites, a path may contain an `edge` ready to check against the source. Its endpoint IDs refer to `topology.nodes`, `topology.junctions` or a solid group. Verify each candidate independently, including arrow direction and omissions. IDs are local to each trace call. Reconcile IDs across crops before merging.

Inspect `trace_figure` candidates against the source before freezing the inventory. Only confirmed forks belong in `junctions`. Check `topology.crossings` for lines that pass over each other. `tips` marks possible arrowheads at the first or last point of the path. Use smaller crops if `truncated` is true. Tracing focuses on horizontal and vertical strokes and projected rectangular faces. Check diagonal or curved wires manually. When a region fails, `whole` stays empty. A numerical `diagnostic_reference` is a comparison of the full render for troubleshooting only.

For each source crop, keep the original page origin. `measure_figure` returns all boxes in slide points. Use `ink` and `font_size_hint` for lettering. Inspect the image for missed glyphs and scripts before freezing the independent text inventory. Long dashed runs often go beyond a region.

Read `alignment` and `line_evidence` after a failed comparison. `source_gaps` locates long source strokes absent from the preview. `unsupported_legs` gives connector IDs and rendered segments with little source support. Check whether each stroke belongs to a frame or a connector. Follow the arrowheads when revising waypoints. These hints never change the score. After correcting a region, check its neighbors and any cross-region routes.

For PowerPoint, keep math in `$...$` inside shape text. Verify the returned `equations` against the original before export. The temporary LibreOffice preview uses a local math renderer when required. Confirm final line breaks and math spacing in PowerPoint.

Start with `design_figure`. Use source pixels for named regions and points for the scene. Set the root `intent` to `recreate`. Transcribe each page’s `review.texts`, directed `arrows` and landmark `bounds` from the original before drawing. Submit the complete scene once to `create_figure` or `powerpoint_insert`. The engine checks regions together. The scene field `mode` selects fast (1), standard (2, default) or precision (5). Only use separate audits for diagnostics. Preserve `repair_rounds` and the baseline on returned scenes. Report remaining issues and stop on `needs_review`.

| Check | Required evidence |
| --- | --- |
| Geometry ≥ 0.95 | Fraction of nodes clear of measured layout defects. When reference frames are provided, the mean intersection-over-union of those frames must also pass. |
| Connector clarity ≥ 0.95 | Fraction of connectors free of routing or direction findings. Automatic elbows use estimated paths. Inspect the final render for host-specific routing. |
| Reference ≥ 0.90 | Compare the same crop at two resolutions using 65% local contrast overlap and 35% RGB agreement. This is a visual heuristic. The agent must read the source, verify its meaning and review every fresh preview. |
| Delivery | Wrong text, arrow direction and collisions require review even when scores are high. Invalid native files and disallowed screenshots block delivery. |

If rendering fails, inspect the delivered file manually. A structural check cannot certify visual similarity.

## Command line

Prepare a single complete scene in scratch space. Submit it directly. Diagnostic commands can return exit code 2 for unresolved findings. A successful delivery with findings returns zero.

```sh
figferry create draft.json --mode standard -o figure.pptx
```

Run `figferry doctor` for CLI diagnostics. CLI writes acquire and release their own lease. Use a fresh temporary `--preview` path each time, including for failed audits. View the PNG before continuing and keep it out of the delivery directory.

The review procedure adapts [Scientific Illustrator v1.5.4](https://github.com/icebird1998/scientific-illustrator/tree/v1.5.4). See the [original license](NOTICE.md).
