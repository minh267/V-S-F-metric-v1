#!/usr/bin/env python3
"""Build one HTML report for final single-turn and multi-turn metric judges."""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SCRIPT_PATH = ROOT / ".claude/skills/metrics-builder/scripts/run-metric-builder-multi-judge.py"
OUT_DIR = ROOT / "pnl-mcp-eval/meta-eval/metric-builder-v2"
RESULT_DIR = OUT_DIR / "multi-model-judge-metric-results"
OUTPUT_PATH = OUT_DIR / "multi-model-final-all-metrics-judges.html"
SUMMARY_PATH = OUT_DIR / "multi-model-final-all-metrics-summary.json"
MANIFEST_PATH = OUT_DIR / "final-metric-judges-manifest.json"


def load_renderer():
    spec = importlib.util.spec_from_file_location("metric_judge", SCRIPT_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load {SCRIPT_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_manifest() -> dict:
    if not MANIFEST_PATH.exists():
        raise SystemExit(f"Missing final manifest: {MANIFEST_PATH.relative_to(ROOT)}")
    return read_json(MANIFEST_PATH)


def result_spec_value(spec: object, key: str) -> str:
    if isinstance(spec, str):
        return spec if key == "result_file" else ""
    if isinstance(spec, dict):
        value = spec.get(key)
        return str(value) if value else ""
    return ""


def metric_version_info(metric: str) -> dict[str, str]:
    status_path = ROOT / "pnl-mcp-eval/rubrics/metrics-md" / metric / "status.json"
    if status_path.exists():
        status = read_json(status_path)
        official = str(status.get("active_official") or "")
        match = re.search(r"-v(\d+(?:\.\d+)*)$", official)
        version = f"v{match.group(1)}" if match else official.rsplit("/", 1)[-1]
        return {
            "version": version,
            "candidate_status": str(status.get("candidate_status") or ""),
            "next_version": str(status.get("next_version") or ""),
        }
    metric_path = ROOT / "pnl-mcp-eval/rubrics/metrics-md" / metric / "metric.md"
    if metric_path.exists():
        text = metric_path.read_text(encoding="utf-8")
        match = re.search(r"^version:\s*(.+)$", text, re.M)
        if match:
            return {"version": match.group(1).strip(), "candidate_status": "", "next_version": ""}
    return {"version": "", "candidate_status": "", "next_version": ""}


def collect_results(manifest: dict) -> tuple[list[dict], list[str], list[str], dict[str, dict]]:
    judgments: list[dict] = []
    modes: list[str] = []
    metrics: list[str] = []
    sources: dict[str, dict] = {}
    missing: list[str] = []
    for mode, metric_files in (manifest.get("results") or {}).items():
        modes.append(mode)
        for metric, spec in metric_files.items():
            filename = result_spec_value(spec, "result_file")
            if not filename:
                missing.append(f"{mode}/{metric}: missing result_file in manifest")
                continue
            path = RESULT_DIR / mode / filename
            if not path.exists():
                missing.append(str(path.relative_to(ROOT)))
                continue
            data = read_json(path)
            metrics.append(metric)
            sources[metric] = {
                "mode": mode,
                "result_file": str(path.relative_to(ROOT)),
                "cases_file": result_spec_value(spec, "cases_file"),
                "run_id": data.get("run_id"),
                "models": data.get("models", []),
                **metric_version_info(metric),
            }
            for row in data.get("judgments", []):
                item = dict(row)
                item["mode"] = mode
                item["_source_file"] = str(path.relative_to(ROOT))
                judgments.append(item)
    if missing:
        raise SystemExit("Missing final result files:\n" + "\n".join(missing))
    return judgments, modes, metrics, sources


def case_index(renderer, manifest: dict) -> dict[str, dict]:
    cases: dict[str, dict] = {}
    for mode in ("single", "multi"):
        for case in renderer.load_cases(mode):
            item = dict(case)
            item["_mode"] = mode
            cases[case["case_id"]] = item
    for mode, metric_files in (manifest.get("results") or {}).items():
        for spec in metric_files.values():
            cases_file = result_spec_value(spec, "cases_file")
            if not cases_file:
                continue
            path = OUT_DIR / cases_file
            if not path.exists():
                continue
            for case in read_json(path).get("cases", []):
                item = dict(case)
                item["_mode"] = mode
                cases[case["case_id"]] = item
    return cases


def agreement_summary(rows: list[dict], models: list[str]) -> tuple[str, list[dict]]:
    parts = []
    data = []
    for model in models:
        model_rows = [row for row in rows if row["model_key"] == model]
        ok = sum(1 for row in model_rows if row.get("agreement"))
        pct = (ok / len(model_rows) * 100) if model_rows else 0
        parts.append(f"{model}: {ok}/{len(model_rows)} ({pct:.0f}%)")
        data.append({"model": model, "agreed": ok, "total": len(model_rows), "pct": pct})
    return " | ".join(parts), data


def metric_summary(rows: list[dict], models: list[str], sources: dict[str, dict]) -> list[dict]:
    result = []
    for metric in sorted({row["metric"] for row in rows}):
        metric_rows = [row for row in rows if row["metric"] == metric]
        per_model = []
        for model in models:
            model_rows = [row for row in metric_rows if row["model_key"] == model]
            if not model_rows:
                continue
            ok = sum(1 for row in model_rows if row.get("agreement"))
            per_model.append({"model": model, "agreed": ok, "total": len(model_rows), "pct": ok / len(model_rows) * 100})
        min_pct = min((item["pct"] for item in per_model), default=0)
        result.append({
            "metric": metric,
            "mode": sources.get(metric, {}).get("mode"),
            "min_pct": min_pct,
            "pass_85": min_pct >= 85,
            "source": sources.get(metric, {}),
            "models": per_model,
        })
    return result


def build_html() -> None:
    renderer = load_renderer()
    manifest = load_manifest()
    judgments, modes, metrics, sources = collect_results(manifest)
    cases = case_index(renderer, manifest)
    models = [m for m in ["opus", "haiku", "gpt-5.5", "gpt-5.4", "gpt-5.4-mini"] if any(r["model_key"] == m for r in judgments)]
    by_case: dict[str, list[dict]] = {}
    for row in judgments:
        by_case.setdefault(row["case_id"], []).append(row)

    rows_html = []
    for case_id, model_rows in sorted(by_case.items(), key=lambda x: (x[1][0]["mode"], x[1][0]["metric"], x[0])):
        case = cases.get(case_id)
        if not case:
            continue
        mode = model_rows[0]["mode"]
        metric = model_rows[0]["metric"]
        model_rows = sorted(model_rows, key=lambda x: models.index(x["model_key"]))
        consensus, consensus_count = renderer.summarize_consensus(model_rows)
        reason = "".join(
            f"<details><summary>{renderer.esc(row['model_label'])}: {renderer.esc(row['judge_score'])}</summary>"
            f"{renderer.render_structured_reasoning(row)}</details>"
            for row in model_rows
        )
        source = sources.get(metric, {})
        source_line = f"<span>source: {renderer.esc(source.get('result_file', ''))}</span>" if source else ""
        rows_html.append(
            f"""
            <tr data-mode="{renderer.esc(mode)}" data-metric="{renderer.esc(metric)}" data-score="{renderer.esc(renderer.score_key(renderer.intended_score(case)))}">
              <td class="case-id"><b>{renderer.esc(case_id)}</b><span>{renderer.esc(mode)} / {renderer.esc(metric)}</span>{source_line}</td>
              <td><b>{renderer.esc(renderer.score_key(renderer.intended_score(case)))}</b></td>
              <td><b>{renderer.esc(consensus)}</b><span>{consensus_count}/{len(model_rows)} models</span></td>
              <td class="qa-cell">{renderer.render_case_body(case, mode)}</td>
              <td class="reasoning">{reason}</td>
            </tr>
            """
        )

    rubric_panels = renderer.render_metric_rubric_panels(metrics)
    for metric, source in sources.items():
        rubric_panels = rubric_panels.replace(
            f'data-rubric="{renderer.esc(metric)}"',
            f'data-rubric="{renderer.esc(metric)}" data-rubric-mode="{renderer.esc(source.get("mode", ""))}"',
        )
    totals = "".join(
        f"<div class='model-total' data-model-total='{renderer.esc(model)}'><b>{renderer.esc(renderer.JUDGE_MODELS[model]['label'])}</b><span>0/0</span></div>"
        for model in models
    )
    stats = [
        {"mode": row["mode"], "metric": row["metric"], "model": row["model_key"], "agreement": bool(row["agreement"])}
        for row in judgments
    ]
    metric_tabs = "".join(f"<button data-metric-tab='{renderer.esc(metric)}'>{renderer.esc(metric)}</button>" for metric in metrics)
    score_tabs = "".join(f"<button data-score='{renderer.score_key(score)}'>{renderer.score_key(score)}</button>" for score in renderer.SCORES)
    metric_summary_data = metric_summary(judgments, models, sources)
    source_cards = "".join(
        f"<div class='source-card {'ok' if item['pass_85'] else 'bad'}' "
        f"title='min agreement {item['min_pct']:.1f}% · {renderer.esc(item['source'].get('result_file', ''))}'>"
        f"<b>{renderer.esc(item['metric'])}</b>"
        f"<span>{renderer.esc(item.get('mode') or '')} · {renderer.esc(item['source'].get('version') or 'unknown version')}</span></div>"
        for item in metric_summary_data
    )
    css = """
*{box-sizing:border-box}body{margin:0;background:#f6f7fb;color:#111827;font-family:Inter,ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}main{padding:24px;max-width:1900px;margin:auto}h1{margin:0 0 8px;font-size:28px}.muted{color:#64748b}.tabs,.scores,.totals,.sources{display:flex;gap:10px;flex-wrap:wrap;margin:18px 0}.source-card{border:1px solid #d8e0ef;background:white;border-radius:12px;padding:9px 12px;min-width:170px}.source-card.ok{border-color:#bbf7d0;background:#f0fdf4}.source-card.bad{border-color:#fecaca;background:#fef2f2}.source-card b{display:block;font-size:13px}.source-card span{display:block;color:#64748b;font-size:12px;margin-top:3px;white-space:nowrap}button{border:1px solid #d8e0ef;background:white;border-radius:10px;padding:10px 14px;font-weight:800;cursor:pointer}button.active{background:#111827;color:white;border-color:#111827}.totals div{display:flex;gap:12px;align-items:center;border:1px solid #d8e0ef;background:white;border-radius:12px;padding:10px 14px}.totals span,td span{display:block;margin-top:3px;color:#64748b;font-size:12px}.metric-rubric{display:none;background:white;border:1px solid #d8e0ef;border-radius:16px;padding:18px;margin:14px 0 18px;box-shadow:0 8px 22px rgba(15,23,42,.05)}.metric-rubric.active{display:block}.rubric-title span{display:block;color:#64748b;font-size:11px;font-weight:850;letter-spacing:.08em;text-transform:uppercase}.rubric-title h2{margin:2px 0 14px;font-size:22px}.rubric-grid{display:grid;grid-template-columns:1fr 1.2fr 1.4fr;gap:12px;align-items:start}.rubric-card{border:1px solid #e5eaf3;border-radius:12px;background:#fff;padding:12px 14px}.rubric-card h3{margin:0 0 8px;font-size:13px;text-transform:uppercase;letter-spacing:.06em;color:#475569}.rubric-card p,.rubric-card li{font-size:13px;line-height:1.5;color:#263244}.rubric-card p{margin:0 0 7px}.rubric-card ul{margin:0 0 8px 18px;padding:0}.rubric-card code{background:#f1f5f9;color:#334155;border:1px solid #e2e8f0;border-radius:4px;padding:1px 4px;font-weight:750}.rubric-scale ul{list-style:none;margin:0;padding:0}.score-rule{display:grid;grid-template-columns:48px 1fr;gap:10px;align-items:start;padding:8px 0;border-bottom:1px solid #eef2f6}.score-rule:last-child{border-bottom:0}.score-rule>span{display:inline-flex;align-items:center;justify-content:center;min-height:26px;border-radius:8px;background:#eef2ff;color:#3730a3;font-size:12px;font-weight:900}.panel{background:white;border:1px solid #d8e0ef;border-radius:16px;overflow:auto;box-shadow:0 10px 28px rgba(15,23,42,.06)}table{border-collapse:collapse;width:100%;min-width:1500px}th,td{border-bottom:1px solid #e5eaf3;vertical-align:top;padding:12px;text-align:left}th{font-size:12px;text-transform:uppercase;letter-spacing:.08em;color:#64748b;background:#f8fafc}.case-id{min-width:190px}.qa-cell{min-width:500px;max-width:700px}.qa p{margin:0 0 6px;line-height:1.42;font-size:14px}.label{display:inline-flex;align-items:center;justify-content:center;width:24px;height:24px;border-radius:7px;background:#eef2ff;color:#3730a3;font-weight:900;margin:8px 0 4px}.turn{border:1px solid #e5eaf3;border-radius:10px;padding:8px 10px;margin-bottom:8px;background:#fcfcfd}.turn b{display:block;margin-bottom:4px;color:#475569;font-size:10px;letter-spacing:.08em}.turn.user{background:#f8fafc;color:#1e40af;border-color:#c7d2fe}.turn.assistant{background:#fff;color:#111827;border-color:#e5eaf3}.widget-inline{margin-top:8px;border:1px solid #bbf7d0;background:#f0fdf4;border-radius:9px;padding:8px 10px;color:#14532d}.widget-inline b{display:block;margin:0 0 4px;color:#166534;font-size:10px;text-transform:uppercase;letter-spacing:.08em}.widget-mock{margin-top:8px;border:1px solid #d7dee8;border-radius:12px;background:#fff;box-shadow:0 8px 20px rgba(15,23,42,.06);overflow:hidden}.widget-top{display:flex;justify-content:space-between;align-items:center;padding:8px 10px;background:#f8fafc;border-bottom:1px solid #e5eaf3}.widget-top>span{font-size:10px;font-weight:900;letter-spacing:.08em;text-transform:uppercase;color:#64748b}.widget-status{font-size:11px;font-weight:800;color:#166534;background:#dcfce7;border:1px solid #bbf7d0;border-radius:999px;padding:2px 7px}.widget-title{padding:10px 10px 6px;font-size:15px;font-weight:850;color:#0f172a}.widget-chips{display:flex;gap:6px;flex-wrap:wrap;padding:0 10px 8px}.widget-chips span{font-size:11px;font-weight:700;color:#334155;background:#f1f5f9;border:1px solid #e2e8f0;border-radius:999px;padding:3px 7px}.widget-rows{list-style:none;margin:0 10px 10px;padding:0;border:1px solid #eef2f6;border-radius:9px;overflow:hidden}.widget-rows li{display:flex;justify-content:space-between;gap:12px;padding:7px 9px;border-bottom:1px solid #eef2f6;font-size:13px;color:#334155;background:#fff}.widget-rows li:last-child{border-bottom:0}.widget-cta{margin:0 10px 10px;width:calc(100% - 20px);border:0;background:#111827;color:#fff;border-radius:9px;padding:8px 10px;font-size:13px;font-weight:850}.reasoning{min-width:500px;max-width:720px}details{border:1px solid #e5eaf3;border-radius:9px;padding:8px 10px;margin-bottom:8px;background:#fff}summary{font-size:14px;font-weight:800;line-height:1.25;cursor:pointer}.score-line{font-size:12.5px;font-weight:600;color:#475569;margin:8px 0 10px;line-height:1.45}.reason-list{list-style:none;margin:0;padding:0}.reason-list li{display:grid;grid-template-columns:18px 1fr;gap:6px;margin:4px 0;font-size:13.5px;line-height:1.42;color:#111827}.reason-icon{font-size:13px;font-weight:900;text-align:center;line-height:1.45}.pass .reason-icon{color:#16a34a}.minor .reason-icon{color:#ca8a04}.major .reason-icon{color:#dc2626}.reasoning-head{display:flex;align-items:center;justify-content:space-between;gap:10px}.show-all{padding:5px 9px;border-radius:8px;font-size:11px;letter-spacing:0;text-transform:none}@media(max-width:1200px){.rubric-grid{grid-template-columns:1fr}}
"""
    html = f"""<!doctype html><html><head><meta charset="utf-8"><title>Final metric judges</title><style>{css}</style></head><body><main>
<h1>Final metric judges: single-turn + multi-turn</h1>
<div class="muted">Generated from <code>final-metric-judges-manifest.json</code>. Chỉ các artifact trong manifest được coi là final; các file khác trong folder là experiment/probe/snapshot cũ.</div>
<div class="totals">{totals}</div>
<div class="sources">{source_cards}</div>
<div class="tabs"><button data-mode="__all">All modes</button>{''.join(f'<button data-mode="{mode}">{mode}</button>' for mode in modes)}</div>
<div class="tabs"><button data-metric-tab="__all">All metrics</button>{metric_tabs}</div>
{rubric_panels}
<div class="scores">{score_tabs}</div>
<div class="panel"><table><thead><tr><th>Case</th><th>Intended</th><th>Consensus</th><th>Q&A</th><th><div class="reasoning-head"><span>Reasoning</span><button class="show-all" id="toggleReasoning" type="button">Show All</button></div></th></tr></thead><tbody>{''.join(rows_html)}</tbody></table></div>
<script>
let mode="__all",metric="__all",score="0",reasoningOpen=false;
const stats={json.dumps(stats, ensure_ascii=False)};
function matches(row){{return (mode==="__all"||row.dataset.mode===mode)&&(metric==="__all"||row.dataset.metric===metric)&&row.dataset.score===score;}}
function statMatches(x){{return (mode==="__all"||x.mode===mode)&&(metric==="__all"||x.metric===metric);}}
function syncTotals(){{document.querySelectorAll('[data-model-total]').forEach(el=>{{const model=el.dataset.modelTotal;const rows=stats.filter(x=>x.model===model&&statMatches(x));const ok=rows.filter(x=>x.agreement).length;const pct=rows.length?Math.round(ok*1000/rows.length)/10:0;el.querySelector('span').textContent=`${{ok}}/${{rows.length}} · ${{pct}}%`;}});}}
function syncReasoning(){{document.querySelectorAll('tbody tr').forEach(r=>{{if(matches(r))r.querySelectorAll('details').forEach(d=>d.open=reasoningOpen);}});document.getElementById('toggleReasoning').textContent=reasoningOpen?'Hide All':'Show All';}}
function rubricMatches(panel){{if(metric!=="__all")return panel.dataset.rubric===metric;if(mode==="__all")return false;return panel.dataset.rubricMode===mode;}}
function apply(){{document.querySelectorAll('[data-mode]').forEach(b=>b.classList.toggle('active',b.dataset.mode===mode));document.querySelectorAll('[data-metric-tab]').forEach(b=>b.classList.toggle('active',b.dataset.metricTab===metric));document.querySelectorAll('[data-rubric]').forEach(p=>p.classList.toggle('active',rubricMatches(p)));document.querySelectorAll('[data-score]').forEach(b=>b.classList.toggle('active',b.dataset.score===score));document.querySelectorAll('tbody tr').forEach(r=>r.style.display=matches(r)?'':'none');syncTotals();syncReasoning();}}
document.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>{{mode=b.dataset.mode;apply();}});
document.querySelectorAll('[data-metric-tab]').forEach(b=>b.onclick=()=>{{metric=b.dataset.metricTab;apply();}});
document.querySelectorAll('[data-score]').forEach(b=>b.onclick=()=>{{score=b.dataset.score;apply();}});
document.getElementById('toggleReasoning').onclick=()=>{{reasoningOpen=!reasoningOpen;syncReasoning();}};
apply();
</script></main></body></html>"""
    OUTPUT_PATH.write_text(html, encoding="utf-8")
    summary_text, model_summary = agreement_summary(judgments, models)
    SUMMARY_PATH.write_text(json.dumps({
        "manifest": str(MANIFEST_PATH.relative_to(ROOT)),
        "output": str(OUTPUT_PATH.relative_to(ROOT)),
        "models": model_summary,
        "metrics": metric_summary_data,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT_PATH.relative_to(ROOT)}")
    print(f"Wrote {SUMMARY_PATH.relative_to(ROOT)}")
    print(summary_text)


if __name__ == "__main__":
    build_html()
