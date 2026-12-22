"""Design → native draft → read-only review → targeted correction → fresh review."""

import hashlib
import tempfile
from pathlib import Path
from subprocess import TimeoutExpired
from zipfile import BadZipFile

from . import (
    channels,
    comparison,
    core,
    crossovers,
    layout,
    projection,
    registration,
    review,
    routing,
    widescreen,
)
from .model import Scene, endpoints

REPAIR_LIMITS = {"fast": 1, "standard": 2, "precision": 5}
MAX_REPAIRS = REPAIR_LIMITS["standard"]
BLOCKERS = {"raster_page", "whole_reference", "unchecked_raster"}


def _quality(pages):
    """Prefer sound structure and correct content before cosmetic gains."""
    errors = [i for p in pages for i in p["findings"] if i["severity"] == "error"]
    semantic = sum(
        i["code"] in {"wrong_text", "missing_node", "wrong_direction", "wrong_endpoints"}
        for i in errors
    )
    stages = [s for p in pages for s in (p["regions"] or [p["whole"]]) if s]
    scores = sum(v for s in stages for v in s["scores"].values() if v is not None)
    return (
        sum(p["passed"] for p in pages),
        -semantic,
        -len(errors),
        sum(s["passed"] for s in stages),
        round(scores, 5),
        -sum(len(p["findings"]) for p in pages),
    )


class ReviewBlocked(ValueError):
    def __init__(self, report):
        self.report = report
        first = next(p for p in report["pages"] if not p["passed"])
        stage = next((r for r in first["regions"] if not r["passed"]), first["whole"])
        problems = [
            f"{i['code']} ({', '.join(i['objects'][:3])})"
            for i in first["findings"]
            if i["id"] in stage["errors"]
        ][:5]
        super().__init__(
            f"Review blocked on {first['page']}/{stage.get('id', 'whole')}: "
            + ", ".join(problems + stage["failed_thresholds"])
            + ". Replace disallowed images with native objects or documented local crops."
        )


def _fix_page(page, findings, canvas, rejected):
    """Only repair deterministic defects. Never infer a fact from the generated draft."""
    by_id = {n.id: n for n in page.nodes}
    edges = {e.id: e for e in page.edges}
    plan = page.review
    changed = []
    reroute = set()
    restored = set()
    for f in findings:
        code, keys = f["code"], f["objects"]
        if code.startswith("connector_"):
            reroute.update(key for key in keys if key in edges)
            if code == "connector_render_mismatch":
                key = keys[0]
                rejected.setdefault((page.id, key), []).append(routing.route(page, edges[key]))
        elif code == "wrong_direction":
            e = edges[keys[0]]
            e.reverse = plan.arrow_sites(e.id)[0] == e.target
            e.arrow = True
            changed.append((code, e.id))
        elif code == "wrong_text" and keys[0] in by_id:
            n = by_id[keys[0]]
            if n.kind not in ("image", "path", "bar", "table"):
                n.text = plan.texts[n.id]
                changed.append((code, n.id))
        elif code == "bounds_mismatch" and keys[0] in by_id:
            n = by_id[keys[0]]
            if projection.restore_bounds(page, n, plan.bounds[n.id], canvas):
                changed.append((code, n.id))
                if n.image_insets:
                    restored.add(n.id)
    changed.extend(registration.align_crop_ports(page, restored))
    for n in page.nodes:
        if fixed := layout.fit(n):
            n.size = fixed.size
            changed.append(("text_overflow", n.id))
    if any(f["code"] in ("text_collision", "text_overflow") for f in findings):
        changed.extend(layout.place_captions(page, canvas))
    if reroute:
        # Compare detours against the ports already assigned to the new frames.
        edges = {e.id: e for e in page.edges}
        nodes = endpoints(page)
        # Visibly separate independently verified routes before moving any long returns.
        separated = crossovers.repair(page, findings, nodes)
        if separated:
            changed.extend(separated)
            reroute.clear()
        local = False
        if plan and plan.reference:
            through_text = {
                f["objects"][0] for f in findings if f["code"] == "connector_through_text"
            }
            for j, e in enumerate(page.edges):
                if e.id not in through_text or not (e.via or e.waypoints):
                    continue
                if fixed := routing.detour(
                    page, e, *canvas, rejected=rejected.get((page.id, e.id), ()), local_only=True
                ):
                    page.edges[j] = fixed
                    local = True
        # Render local improvements before attempting a page-wide reroute.
        if local:
            reroute.clear()
        for _ in range(2):
            if not reroute:
                break
            for j, e in enumerate(page.edges):
                if e.id not in reroute:
                    continue
                if (page.id, e.id) in rejected and (e.via or e.bend or e.turn):
                    page.edges[j] = channels.stabilize(page, e, nodes)
                elif fixed := routing.detour(
                    page, e, *canvas, rejected=rejected.get((page.id, e.id), ())
                ):
                    page.edges[j] = fixed
            paths = {e.id: routing.route(page, e, nodes) for e in page.edges}
            reroute = {
                key
                for issue in review.connections(page, nodes, paths)
                for key in issue["objects"]
                if key in edges
            }
            if not reroute:
                break
        joint = channels.solve(page, canvas, reroute)
        for j, e in enumerate(page.edges):
            candidate = joint.get(e.id, e)
            if candidate != edges[e.id]:
                page.edges[j] = (
                    candidate
                    if edges[e.id].via and candidate.via
                    else channels.stabilize(page, candidate, nodes)
                )
                changed.append(("reroute", e.id))
    return [{"page": page.id, "operation": op, "object": key} for op, key in changed]


def _draw_and_review(scene, path, folder, sources, region, capture=None):
    core.backend(path).render(scene, path, folder)
    data = core.inspect(path)
    core.verify(scene, data)
    pages = []
    for number, p in enumerate(scene.pages, 1):
        src = comparison.reference(folder, sources[p.id]) if p.id in sources else None
        image = None
        render_info = {}
        if capture and capture[0] == number:
            _, png, render = capture
            meta = render(path, png, number)
            image = comparison.read_image(png)
            render_info = {"preview": meta, "preview_sha256": core.digest(png)}
        elif src is not None:
            from .preview import preview

            with tempfile.TemporaryDirectory(dir=path.parent) as td:
                png = Path(td) / "page.png"
                try:
                    meta = preview(path, png, number)
                    image = comparison.read_image(png)
                    render_info = {"renderer": meta["renderer"], "preview_sha256": core.digest(png)}
                except (OSError, RuntimeError, TimeoutExpired) as exc:
                    render_info = {"preview_error": str(exc)[:300]}
        if src is not None and image is not None and path.suffix.lower() == ".pptx":
            image = widescreen.Placement.fit(scene.width, scene.height).artwork(image)
        readback = [i for i in data["issues"] if i["object"].split("/", 1)[0] == p.id]
        result = review.review_page(
            p,
            (scene.width, scene.height),
            readback,
            src,
            image,
            region,
            folder=folder,
            preview_error=render_info.get("preview_error"),
        )
        if src is not None and image is not None and not result["passed"]:
            result["alignment"] = registration.suggest(
                p, (scene.width, scene.height), src, image, region
            )
            result["line_evidence"] = registration.line_evidence(
                p, (scene.width, scene.height), src, image, region
            )
        pages.append({**result, **render_info})
    return data, pages


def _regression(previous, pages, changes):
    for old, new in zip(previous, pages):
        rerouted = any(
            c["operation"] in ("reroute", "separate_crossing", "align_crop_port")
            and c["page"] == old["page"]
            for c in changes
        )
        if rerouted and not new["passed"]:
            before = old.get("diagnostic_reference")
            after = new.get("diagnostic_reference")
            if before is not None and after is not None and after + 0.005 < before:
                return True
        aligned = any(
            c["operation"] in ("align_label", "align_route", "align_panel")
            and c["page"] == old["page"]
            for c in changes
        )
        if aligned:
            before = [r["scores"]["reference"] for r in old["regions"]]
            after = [r["scores"]["reference"] for r in new["regions"]]
            if (
                sum(after) <= sum(before)
                or any(a > b + 0.005 for a, b in zip(before, after))
                or len(new["findings"]) > len(old["findings"])
            ):
                return True
        for a, b in zip(old["regions"], new["regions"]):
            if a["passed"] and not b["passed"]:
                return True
        if old["passed"] and not new["passed"]:
            return True
    return False


def evaluate(scene, path, folder, *, repair=False, region=None, capture=None):
    """Keep drafts private. A requested preview uses the same render as the audit."""
    if region and (repair or len(scene.pages) != 1):
        raise ValueError("A region check requires one page and read-only audit")
    if capture and (repair or not 1 <= capture[0] <= len(scene.pages)):
        raise ValueError("Choose one existing page for read-only preview")
    path = Path(path)
    sources = {p.id: p.review.reference for p in scene.pages if p.review and p.review.reference}
    current = scene
    if scene.baseline:
        # API callers may have edited nested objects since initial validation.
        scene.valid()
    if repair and scene.intent == "recreate":
        # Persist the independent plan across agent turns. Never infer it from drawn objects.
        baseline = {page.id: page.review.model_copy(deep=True) for page in scene.pages}
        current = scene.model_copy(update={"baseline": baseline})
    history = []
    rejected = {}
    limit = REPAIR_LIMITS[scene.mode]
    remaining = max(0, limit - scene.repair_rounds) if repair else 0
    data, pages = _draw_and_review(current, path, folder, sources, region, capture)
    stop = "budget_exhausted" if repair else "audit_only"
    if any(p.get("preview_error") for p in pages):
        remaining = 0
        stop = "preview_unavailable"
    if any(i["code"] in BLOCKERS for p in pages for i in p["findings"]):
        remaining = 0
        stop = "invalid_raster"
    for attempt in range(remaining):
        if all(p["passed"] for p in pages):
            break
        try:
            candidate = current.model_copy(deep=True)
            changes = []
            for p, result in zip(candidate.pages, pages):
                if not result["passed"]:
                    fixed = _fix_page(p, result["findings"], (scene.width, scene.height), rejected)
                    if not fixed and not result["findings"]:
                        canvas = (scene.width, scene.height)
                        if result.get("alignment"):
                            fixed = registration.align(p, canvas, result["alignment"])
                        if result.get("line_evidence"):
                            fixed.extend(
                                registration.align_panels(
                                    p, result["line_evidence"].get("panels", [])
                                )
                            )
                            fixed.extend(
                                registration.align_routes(p, canvas, result["line_evidence"])
                            )
                    changes.extend(fixed)
            if not changes:
                stop = "no_changes"
                break
            entry = {
                "round": scene.repair_rounds + attempt + 1,
                "changes": changes,
                "issues_before": sum(len(p["findings"]) for p in pages),
            }
            history.append(entry)
            checked = Scene.model_validate(candidate.model_dump())
            # Each trial writes a separate native file. A failed trial cannot damage the draft.
            with tempfile.TemporaryDirectory(dir=path.parent) as scratch:
                trial = Path(scratch) / path.name
                new_data, new_pages = _draw_and_review(checked, trial, folder, sources, region)
                if any(p.get("preview_error") for p in new_pages):
                    raise RuntimeError("Candidate preview unavailable")
                if _regression(pages, new_pages, changes) or _quality(new_pages) <= _quality(pages):
                    entry["rolled_back"] = True
                    stop = "no_improvement"
                    break
                trial.replace(path)
            current, data, pages = checked, new_data, new_pages
        except (
            ValueError,
            RuntimeError,
            OSError,
            ArithmeticError,
            TimeoutExpired,
            BadZipFile,
        ) as exc:
            if len(history) == attempt:
                history.append({"round": scene.repair_rounds + attempt + 1, "changes": []})
            history[-1].update(rolled_back=True, error=str(exc)[:400])
            stop = "invalid_candidate"
            break
    ok = all(p["passed"] for p in pages)
    scope = "region" if region else "whole"
    outcome = "reference_checked" if len(sources) == len(scene.pages) else "structure_only"
    quality = {
        "status": outcome if ok else "blocked",
        "mode": scene.mode,
        "max_repairs": limit,
        "rounds_used": scene.repair_rounds + len(history),
        "stop_reason": "targets_met" if ok else stop,
        "retry": False,
        "scope": scope,
        "passed": ok,
        "limits": review.LIMITS,
        "pages": pages,
        "repairs": history,
        "source_pages": list(sources),
        "scene_sha256": hashlib.sha256(current.model_dump_json().encode()).hexdigest(),
    }
    if sources:
        data["visual_review"] = (
            "unavailable"
            if stop == "preview_unavailable"
            else ("render comparison" if ok else "render comparison failed")
        )
    return current, data, quality


def check(scene, folder, fmt="pptx", *, repair=False, region=None, capture=None):
    """Read-only audit, or a corrected in-memory scene."""
    with tempfile.TemporaryDirectory() as tmp:
        path = core.output_path(Path(tmp) / "draft", fmt)
        corrected, _, report = evaluate(
            scene, path, folder, repair=repair, region=region, capture=capture
        )
    if repair:
        if report["rounds_used"]:
            corrected = corrected.model_copy(update={"repair_rounds": report["rounds_used"]})
            report["scene_sha256"] = hashlib.sha256(
                corrected.model_dump_json().encode()
            ).hexdigest()
        report["scene"] = corrected.model_dump(
            mode="json", exclude_none=True, exclude_defaults=True
        )
    return report


def approved(scene, path, folder):
    _, data, quality = evaluate(scene, path, folder, repair=True)
    if any(i["code"] in BLOCKERS for p in quality["pages"] for i in p["findings"]):
        raise ReviewBlocked(quality)
    if not quality["passed"]:
        quality["status"] = "needs_review"
        quality["next"] = "Stop. Report remaining findings and scores with the delivered result."
    quality["complete"] = True
    return {**core.summary(data), "review": quality}
