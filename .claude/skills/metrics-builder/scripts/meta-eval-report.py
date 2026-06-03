#!/usr/bin/env python3
"""meta-eval-report.py — Build calibration report from judge runs.

Reads:
  - gold dataset: intended_level per case (ground truth for calibration)
  - judge runs:   judge_score per case per (prompt_version, metric)

Computes per (prompt_version, metric):
  - Spearman correlation (judge_score vs intended_level)
  - Cell accuracy: % exact-level match
  - Tolerance accuracy: % within ±0.25
  - Confusion matrix: intended_level × judge_score

Outputs:
  - calibration-matrix.html  (per-metric side-by-side WIP vs v1.1)
  - per-metric markdown diagnostics
  - summary.json              (machine-readable)
"""
from __future__ import annotations

import argparse
import html
import json
import statistics
from collections import defaultdict
from pathlib import Path


LEVELS = [0.0, 0.25, 0.5, 0.75, 1.0]
METRICS = ["completeness", "faithfulness", "relevance"]
VERSIONS = ["v1.1", "WIP"]


def spearman(xs: list[float], ys: list[float]) -> float:
    """Spearman rank-order correlation. Pure-python (no scipy dep)."""
    n = len(xs)
    if n < 2:
        return float("nan")

    def ranks(vals: list[float]) -> list[float]:
        sorted_pairs = sorted(enumerate(vals), key=lambda p: p[1])
        r = [0.0] * n
        i = 0
        while i < n:
            j = i
            while j + 1 < n and sorted_pairs[j + 1][1] == sorted_pairs[i][1]:
                j += 1
            avg_rank = (i + j) / 2.0 + 1
            for k in range(i, j + 1):
                r[sorted_pairs[k][0]] = avg_rank
            i = j + 1
        return r

    rx, ry = ranks(xs), ranks(ys)
    mx = statistics.fmean(rx)
    my = statistics.fmean(ry)
    num = sum((rx[i] - mx) * (ry[i] - my) for i in range(n))
    dx = sum((rx[i] - mx) ** 2 for i in range(n)) ** 0.5
    dy = sum((ry[i] - my) ** 2 for i in range(n)) ** 0.5
    if dx == 0 or dy == 0:
        return float("nan")
    return num / (dx * dy)


def load_gold(gold_path: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    with gold_path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            cid = obj.get("case_id")
            if cid:
                out[cid] = obj
    return out


def load_judge(run_path: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    with run_path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            cid = obj.get("case_id")
            if cid:
                out[cid] = obj
    return out


def nearest_level(score: float) -> float:
    return min(LEVELS, key=lambda lv: abs(lv - score))


def escape(value: object) -> str:
    return html.escape(str(value), quote=True)


def compact_json(value: object) -> str:
    return json.dumps(value or {}, ensure_ascii=False, indent=2)


def score_badge(score: object, intended: object | None = None) -> str:
    if score is None:
        return '<span class="badge missing">missing</span>'
    try:
        score_f = float(score)
        intended_f = None if intended is None else float(intended)
    except (TypeError, ValueError):
        return f'<span class="badge">{escape(score)}</span>'

    cls = "ok"
    label = f"{score_f:g}"
    if intended_f is not None:
        delta = score_f - intended_f
        if abs(delta) > 0.25:
            cls = "bad"
        elif delta != 0:
            cls = "warn"
        label = f"{score_f:g} ({delta:+.2f})"
    return f'<span class="badge {cls}">{escape(label)}</span>'


def build_metric_summary(
    metric: str, version: str, gold: dict, judge: dict
) -> dict:
    paired = []
    for cid, gobj in gold.items():
        if gobj.get("metric") != metric:
            continue
        jobj = judge.get(cid)
        if not jobj:
            continue
        intended = gobj.get("intended_level")
        score = jobj.get("judge_score")
        if intended is None or score is None:
            continue
        paired.append(
            {
                "case_id": cid,
                "intended": float(intended),
                "score": float(score),
                "trigger_path": (gobj.get("trigger_path") or "?")[0],
            }
        )

    n = len(paired)
    if n == 0:
        return {"metric": metric, "version": version, "n": 0}

    intended = [p["intended"] for p in paired]
    scored = [p["score"] for p in paired]

    rho = spearman(intended, scored)
    exact = sum(1 for p in paired if p["score"] == p["intended"]) / n
    near = sum(1 for p in paired if abs(p["score"] - p["intended"]) <= 0.25) / n
    bucket_match = sum(1 for p in paired if nearest_level(p["score"]) == p["intended"]) / n
    mae = sum(abs(p["score"] - p["intended"]) for p in paired) / n

    # Confusion matrix: intended_level (row) × judge_score bucket (col)
    cm: dict[tuple[float, float], int] = defaultdict(int)
    for p in paired:
        cm[(p["intended"], nearest_level(p["score"]))] += 1

    return {
        "metric": metric,
        "version": version,
        "n": n,
        "spearman": rho,
        "exact_match": exact,
        "tolerance_25": near,
        "bucket_match": bucket_match,
        "mae": mae,
        "confusion": {f"{k[0]}->{k[1]}": v for k, v in sorted(cm.items())},
        "paired": paired,
    }


def render_case_explorer(gold: dict[str, dict], judges: dict[tuple[str, str], dict[str, dict]]) -> str:
    metric_blocks: list[str] = []
    for metric in METRICS:
        cases = [case for case in gold.values() if case.get("metric") == metric]
        cases.sort(
            key=lambda case: (
                float(case.get("intended_level", 0)),
                str(case.get("trigger_path", "")),
                str(case.get("case_id", "")),
            )
        )

        case_cards: list[str] = []
        for case in cases:
            cid = case.get("case_id", "")
            intended = case.get("intended_level")
            query = case.get("query", "")
            response = case.get("response", {})
            response_text = response.get("text") if isinstance(response, dict) else response

            judge_rows: list[str] = []
            for version in VERSIONS:
                jobj = judges.get((metric, version), {}).get(cid)
                if not jobj:
                    judge_rows.append(
                        f"<tr><td>{escape(version)}</td><td>{score_badge(None)}</td>"
                        "<td class=muted>no judge output</td><td class=muted>n/a</td></tr>"
                    )
                    continue
                judge_rows.append(
                    "<tr>"
                    f"<td>{escape(version)}</td>"
                    f"<td>{score_badge(jobj.get('judge_score'), intended)}</td>"
                    f"<td>{escape(jobj.get('reasoning', ''))}</td>"
                    f"<td>{escape(jobj.get('model', ''))}</td>"
                    "</tr>"
                )

            case_cards.append(
                f"""
<details class=case>
  <summary>
    <strong>{escape(cid)}</strong>
    <span class=meta>level={escape(intended)} · path={escape(case.get('trigger_path', '?'))} · seed={escape(case.get('seed_pnl', ''))}/{escape(case.get('seed_case_id', ''))}</span>
  </summary>
  <div class=casegrid>
    <section>
      <h4>Input</h4>
      <p class=query>{escape(query)}</p>
      <h5>Intent parsed</h5>
      <pre>{escape(compact_json(case.get('intent_parsed')))}</pre>
      <h5>Context / tool data</h5>
      <pre>{escape(compact_json(case.get('context')))}</pre>
    </section>
    <section>
      <h4>Output</h4>
      <pre>{escape(response_text or '')}</pre>
      <h5>Generator rationale</h5>
      <p>{escape(case.get('rationale', ''))}</p>
    </section>
  </div>
  <h4>LLM-as-judge by rubric prompt</h4>
  <table class=judge>
    <thead><tr><th>rubric/prompt</th><th>judge score vs intended</th><th>judge reasoning</th><th>judge model</th></tr></thead>
    <tbody>{''.join(judge_rows)}</tbody>
  </table>
</details>
"""
            )

        metric_blocks.append(
            f"""
<section class=metriccases>
  <h3>{escape(metric)} cases</h3>
  <p class=legend>Each case targets this metric at one intended rubric level; other metrics should stay high.</p>
  {''.join(case_cards)}
</section>
"""
        )
    return "\n".join(metric_blocks)


def render_html(
    summaries: list[dict],
    gold: dict[str, dict],
    judges: dict[tuple[str, str], dict[str, dict]],
    out_path: Path,
):
    rows: list[str] = []
    for metric in METRICS:
        for version in VERSIONS:
            s = next(
                (x for x in summaries if x["metric"] == metric and x["version"] == version),
                None,
            )
            if not s or s.get("n", 0) == 0:
                rows.append(
                    f"<tr><td>{metric}</td><td>{version}</td>"
                    "<td colspan=5 class=missing>no data</td></tr>"
                )
                continue
            rows.append(
                f"<tr><td>{metric}</td><td>{version}</td>"
                f"<td>{s['n']}</td>"
                f"<td>{s['spearman']:.3f}</td>"
                f"<td>{s['exact_match']*100:.1f}%</td>"
                f"<td>{s['bucket_match']*100:.1f}%</td>"
                f"<td>{s['tolerance_25']*100:.1f}%</td>"
                f"<td>{s['mae']:.3f}</td></tr>"
            )

    # Heatmap blocks per (metric, version)
    heatmaps: list[str] = []
    for metric in METRICS:
        block = [f"<h3>{metric}</h3><div class=hmrow>"]
        for version in VERSIONS:
            s = next(
                (x for x in summaries if x["metric"] == metric and x["version"] == version),
                None,
            )
            if not s or s.get("n", 0) == 0:
                block.append(f"<div><h4>{version}</h4><p>no data</p></div>")
                continue
            cm = defaultdict(int)
            for p in s["paired"]:
                cm[(p["intended"], nearest_level(p["score"]))] += 1
            cells: list[str] = []
            cells.append("<th></th>" + "".join(f"<th>j={lv}</th>" for lv in LEVELS))
            for il in LEVELS:
                row_cells = [f"<th>i={il}</th>"]
                row_total = sum(cm.get((il, jl), 0) for jl in LEVELS)
                for jl in LEVELS:
                    n = cm.get((il, jl), 0)
                    cls = "diag" if il == jl else ("near" if abs(il - jl) <= 0.25 else "far")
                    if row_total == 0:
                        cls = "empty"
                    row_cells.append(f'<td class="{cls}">{n}</td>')
                cells.append("".join(row_cells))
            tbl = (
                "<table class=heatmap><tr>"
                + "</tr><tr>".join(cells)
                + "</tr></table>"
            )
            block.append(f"<div><h4>{version}</h4>{tbl}</div>")
        block.append("</div>")
        heatmaps.append("".join(block))

    html = f"""<!doctype html>
<html lang=en>
<head>
<meta charset=utf-8>
<title>Calibration Matrix v1-260508</title>
<style>
body {{ font-family: -apple-system, system-ui, sans-serif; padding: 24px; max-width: 1200px; margin: auto; }}
h1 {{ font-size: 1.4em; }}
pre {{ background: #f7f7f7; border: 1px solid #e8e8e8; border-radius: 6px; padding: 10px; white-space: pre-wrap; overflow-wrap: anywhere; font-size: 12px; line-height: 1.45; }}
table {{ border-collapse: collapse; margin-AItom: 20px; }}
table.summary td, table.summary th {{ border: 1px solid #ddd; padding: 6px 10px; text-align: center; font-size: 13px; }}
table.summary thead {{ background: #f4f4f4; }}
table.heatmap td, table.heatmap th {{ border: 1px solid #eee; padding: 4px 8px; text-align: center; font-size: 12px; min-width: 36px; }}
table.judge {{ width: 100%; table-layout: fixed; }}
table.judge td, table.judge th {{ border: 1px solid #ddd; padding: 8px; vertical-align: top; font-size: 12px; text-align: left; }}
.diag {{ background: #c5e1a5; font-weight: 600; }}
.near {{ background: #fff59d; }}
.far  {{ background: #ef9a9a; }}
.empty {{ color: #ccc; }}
.missing {{ color: #999; font-style: italic; }}
.hmrow {{ display: flex; gap: 24px; flex-wrap: wrap; }}
h3 {{ font-size: 1.1em; margin-top: 24px; }}
h4 {{ font-size: 1em; margin-AItom: 8px; }}
h5 {{ margin: 12px 0 6px; }}
.legend {{ font-size: 12px; color: #666; }}
.case {{ border: 1px solid #ddd; border-radius: 8px; margin: 10px 0; padding: 10px 12px; }}
.case summary {{ cursor: pointer; }}
.meta, .muted {{ color: #666; font-size: 12px; }}
.casegrid {{ display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 16px; }}
.query {{ font-weight: 600; }}
.badge {{ display: inline-block; border-radius: 999px; padding: 2px 8px; font-size: 12px; font-weight: 600; background: #eee; }}
.badge.ok {{ background: #dcedc8; color: #33691e; }}
.badge.warn {{ background: #fff3cd; color: #8a5a00; }}
.badge.bad {{ background: #ffcdd2; color: #b71c1c; }}
@media (max-width: 820px) {{ .casegrid {{ grid-template-columns: 1fr; }} }}
</style>
</head>
<body>
<h1>Metric Rubric Calibration — v1-260508</h1>
<p class=legend>
Gold cases: {len(gold)} · Judge model: claude-haiku-4-5 · Compare WIP vs v1.1 official prompts<br>
Cell colors: <span style="background:#c5e1a5;padding:2px 6px">diag (exact)</span>
            <span style="background:#fff59d;padding:2px 6px">near (±0.25)</span>
            <span style="background:#ef9a9a;padding:2px 6px">far (&gt;0.25)</span>
</p>

<h2>Summary</h2>
<table class=summary>
<thead><tr><th>metric</th><th>version</th><th>n</th><th>spearman</th><th>exact</th><th>bucket</th><th>±0.25</th><th>MAE</th></tr></thead>
<tbody>
{''.join(rows)}
</tbody>
</table>

<h2>Confusion heatmaps (intended row × judge col)</h2>
{''.join(heatmaps)}

<h2>Case Explorer — metric input/output + judge scores</h2>
{render_case_explorer(gold, judges)}
</body>
</html>
"""
    out_path.write_text(html, encoding="utf-8")


def render_markdown_diag(summary: dict, out_path: Path):
    s = summary
    if s.get("n", 0) == 0:
        out_path.write_text(
            f"# {s['metric']} / {s['version']} — NO DATA\n", encoding="utf-8"
        )
        return

    lines = [
        f"# Calibration diagnostic — {s['metric']} / {s['version']}",
        "",
        f"- n: {s['n']}",
        f"- spearman: {s['spearman']:.3f}",
        f"- exact match: {s['exact_match']*100:.1f}%",
        f"- bucket match (snap to nearest level): {s['bucket_match']*100:.1f}%",
        f"- ±0.25 tolerance: {s['tolerance_25']*100:.1f}%",
        f"- MAE: {s['mae']:.3f}",
        "",
        "## Mismatches (|delta| > 0.25)",
        "",
    ]
    bads = [p for p in s["paired"] if abs(p["score"] - p["intended"]) > 0.25]
    bads.sort(key=lambda p: abs(p["score"] - p["intended"]), reverse=True)
    if not bads:
        lines.append("_none_")
    else:
        lines.append("| case_id | intended | judge | delta | path |")
        lines.append("|---|---|---|---|---|")
        for p in bads[:30]:
            lines.append(
                f"| {p['case_id']} | {p['intended']} | {p['score']} | "
                f"{p['score'] - p['intended']:+.2f} | {p['trigger_path']} |"
            )
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gold", required=True, type=Path)
    parser.add_argument("--judge-dir", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    gold = load_gold(args.gold)

    summaries: list[dict] = []
    judges: dict[tuple[str, str], dict[str, dict]] = {}
    for metric in METRICS:
        for version in VERSIONS:
            run_file = args.judge_dir / f"{version}-{metric}.jsonl"
            if not run_file.exists():
                summaries.append({"metric": metric, "version": version, "n": 0})
                continue
            judge = load_judge(run_file)
            judges[(metric, version)] = judge
            s = build_metric_summary(metric, version, gold, judge)
            summaries.append(s)
            diag = args.out_dir / f"diag-{version}-{metric}.md"
            render_markdown_diag(s, diag)

    # JSON summary (drop the verbose paired list)
    summary_json = {
        "gold_n": len(gold),
        "metrics": [
            {k: v for k, v in s.items() if k != "paired"} for s in summaries
        ],
    }
    (args.out_dir / "summary.json").write_text(
        json.dumps(summary_json, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    render_html(
        summaries,
        gold=gold,
        judges=judges,
        out_path=args.out_dir / "calibration-matrix.html",
    )

    print(f"Report written to {args.out_dir}", flush=True)
    print(f"  - calibration-matrix.html")
    print(f"  - summary.json")
    for s in summaries:
        if s.get("n"):
            print(
                f"  - diag-{s['version']}-{s['metric']}.md "
                f"(spearman={s['spearman']:.3f}, exact={s['exact_match']*100:.0f}%)"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
