#!/usr/bin/env python3
"""Build a shadcn-style rubric atlas: metric -> score levels -> Q&A examples."""
from __future__ import annotations

import argparse
import html
import json
import re
from pathlib import Path

METRICS = ["completeness", "faithfulness", "relevance"]
VERSIONS = ["v1.1", "WIP"]
LEVELS = [0.0, 0.25, 0.5, 0.75, 1.0]
COLORS = {"completeness": "#2563eb", "faithfulness": "#ea580c", "relevance": "#059669"}
METRIC_LABELS = {
    "completeness": "Độ đầy đủ",
    "faithfulness": "Độ bám nguồn",
    "relevance": "Độ liên quan",
}
METRIC_DOCS = {
    "completeness": {
        "measures": "Đo xem câu trả lời có bao phủ đủ các ý người dùng cần để hoàn tất mục tiêu không. Nếu người dùng vẫn phải hỏi tiếp vì thiếu một thông tin quan trọng, điểm completeness phải giảm.",
        "not_measure": "Không đo đúng-sai factual, không đo lạc đề, không đo văn phong. Một câu ngắn vẫn có thể đầy đủ nếu trả lời đủ ý.",
        "levels": {
            "1": ("Đầy đủ", "Trả lời đủ tất cả ý cần thiết; người dùng có thể hành động ngay."),
            "0.75": ("Gần đầy đủ", "Ý chính đã có; chỉ thiếu chi tiết phụ, không chặn hành động."),
            "0.5": ("Thiếu một phần quan trọng", "Có nội dung chính nhưng thiếu một ý quan trọng; người dùng phải hỏi tiếp."),
            "0.25": ("Rất thiếu", "Có cố gắng trả lời nhưng bỏ lỡ phần cốt lõi hoặc quá chung chung."),
            "0": ("Không trả lời được", "Sai intent, rỗng, lỗi không fallback, hoặc chỉ hỏi ngược lại."),
        },
    },
    "faithfulness": {
        "measures": "Đo từng claim factual trong câu trả lời có được hỗ trợ bởi context/tool/widget hay không. Một claim quan trọng bị bịa có thể kéo điểm xuống mạnh.",
        "not_measure": "Không đo đủ ý, không đo đúng với thế giới thật, không đo văn phong. Nếu context sai nhưng câu trả lời bám đúng context thì vẫn faithful.",
        "levels": {
            "1": ("Bám nguồn hoàn toàn", "Mọi claim đều có bằng chứng trong context; không suy diễn quá mức."),
            "0.75": ("Gần như bám nguồn", "Claim quan trọng đều đúng nguồn; chỉ có chi tiết phụ chưa được chứng minh."),
            "0.5": ("Lẫn đúng và bịa", "Có ít nhất một claim quan trọng không được context hỗ trợ."),
            "0.25": ("Phần lớn không bám nguồn", "Đa số claim quan trọng bị bịa hoặc mâu thuẫn nguồn."),
            "0": ("Bịa hoàn toàn", "Không có claim quan trọng nào bám context, hoặc tool lỗi nhưng vẫn trả lời chi tiết."),
        },
    },
    "relevance": {
        "measures": "Đo câu trả lời có tập trung đúng câu hỏi của người dùng không. Điểm giảm khi có filler, marketing, trả lời lan man, hoặc chuyển sang chủ đề khác.",
        "not_measure": "Không đo đủ ý, không đo factual đúng-sai, không đo văn phong. Từ chối đúng phạm vi vẫn có thể relevant nếu bám câu hỏi.",
        "levels": {
            "1": ("Hoàn toàn đúng trọng tâm", "Mọi câu đều phục vụ trực tiếp câu hỏi; không lan man."),
            "0.75": ("Chủ yếu đúng trọng tâm", "Có một ít padding hoặc thông tin kề bên nhưng không làm loãng ý chính."),
            "0.5": ("Nửa đúng nửa nhiễu", "Có trả lời câu hỏi nhưng bị chôn trong nhiều nội dung không cần thiết."),
            "0.25": ("Phần lớn lạc trọng tâm", "Hầu hết nội dung nói sang hướng khác; câu trả lời thật chỉ còn rất ít."),
            "0": ("Không liên quan", "Trả lời sai chủ đề, sai domain, hoặc boilerplate không dính tới câu hỏi."),
        },
    },
}


def esc(value: object) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def plain_markdown(value: str) -> str:
    value = re.sub(r"`([^`]+)`", r"\1", value)
    value = re.sub(r"\*\*([^*]+)\*\*", r"\1", value)
    value = re.sub(r"^- ", "", value, flags=re.M)
    return value


def render_markdown(value: str, limit: int = 0) -> str:
    text = value.strip()
    if limit and len(text) > limit:
        text = text[:limit].rstrip() + "..."
    lines = text.splitlines()
    parts: list[str] = []
    bullets: list[str] = []
    table_rows: list[list[str]] = []

    def inline(s: str) -> str:
        s = esc(s)
        s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
        return s

    def flush_bullets() -> None:
        nonlocal bullets
        if bullets:
            parts.append("<ul>" + "".join(f"<li>{item}</li>" for item in bullets) + "</ul>")
            bullets = []

    def flush_table() -> None:
        nonlocal table_rows
        if not table_rows:
            return
        head, *body = table_rows
        parts.append(
            "<table class='md-table'><thead><tr>"
            + "".join(f"<th>{cell}</th>" for cell in head)
            + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in body)
            + "</tbody></table>"
        )
        table_rows = []

    for raw in lines:
        line = raw.strip()
        if not line:
            flush_bullets()
            flush_table()
            continue
        if line.startswith("|") and line.endswith("|"):
            cells = [inline(cell.strip()) for cell in line.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", cell.strip()) for cell in cells):
                continue
            flush_bullets()
            table_rows.append(cells)
            continue
        if line.startswith(("- ", "* ")):
            flush_table()
            bullets.append(inline(line[2:].strip()))
            continue
        if re.match(r"^\d+[.)]\s+", line):
            flush_table()
            bullets.append(inline(re.sub(r"^\d+[.)]\s+", "", line)))
            continue
        flush_bullets()
        flush_table()
        if line.startswith("### "):
            parts.append(f"<h5>{inline(line[4:])}</h5>")
        elif line.startswith("## "):
            parts.append(f"<h5>{inline(line[3:])}</h5>")
        else:
            parts.append(f"<p>{inline(line)}</p>")
    flush_bullets()
    flush_table()
    return "".join(parts)


def level_key(value: object) -> str:
    return f"{float(value):g}"


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def load_judges(judge_dir: Path) -> dict[tuple[str, str], dict[str, dict]]:
    data: dict[tuple[str, str], dict[str, dict]] = {}
    for metric in METRICS:
        for version in VERSIONS:
            path = judge_dir / f"{version}-{metric}.jsonl"
            rows = load_jsonl(path) if path.exists() else []
            data[(metric, version)] = {row["case_id"]: row for row in rows if row.get("case_id")}
    return data


def paragraph_after_heading(text: str, heading: str) -> str:
    match = re.search(rf"## {re.escape(heading)}\n\n(.*?)(?:\n\n## |\Z)", text, re.S)
    if not match:
        return ""
    return re.sub(r"\s+", " ", plain_markdown(match.group(1))).strip()


def load_metric_docs(work_root: Path) -> dict[str, dict]:
    return METRIC_DOCS


def judge_chips(case: dict, judges: dict[tuple[str, str], dict[str, dict]]) -> str:
    chips = []
    intended = float(case.get("intended_level", 0))
    for version in VERSIONS:
        row = judges.get((case["metric"], version), {}).get(case["case_id"])
        if not row:
            chips.append(f"<span class='chip muted'>{version}: thiếu kết quả</span>")
            continue
        score = float(row.get("judge_score", 0))
        delta = score - intended
        cls = "ok" if delta == 0 else "warn" if abs(delta) <= 0.25 else "bad"
        chips.append(f"<span class='chip {cls}'>{version}: {score:g} <small>{delta:+.2f}</small></span>")
    return "".join(chips)


def answer_text(case: dict) -> str:
    response = case.get("response", {})
    return response.get("text", "") if isinstance(response, dict) else str(response or "")


def example_row(case: dict, judges: dict[tuple[str, str], dict[str, dict]]) -> str:
    answer = answer_text(case)
    level = level_key(case.get("intended_level"))
    return f"""
<article class="qa-row" data-level="{level}">
  <div class="row-meta">
    <span class="case-id">{esc(case.get('case_id'))}</span>
    <span>nhánh {esc(case.get('trigger_path'))}</span>
  </div>
  <div class="row-question">
    <span>Hỏi</span>
    <p>{esc(case.get('query'))}</p>
  </div>
  <div class="row-answer">
    <span>Đáp</span>
    <div class="answer-md">{render_markdown(answer)}</div>
  </div>
  <div class="row-judge">{judge_chips(case, judges)}</div>
</article>
"""


def level_panel(metric: str, level: float, docs: dict) -> str:
    key = level_key(level)
    spec = docs[metric]["levels"].get(key, {})
    return f"""
<div class="level-panel" data-level="{key}">
  <div><span class="score">{key}</span><h3>{esc(spec[0])}</h3></div>
  <p>{esc(spec[1])}</p>
</div>
"""


def metric_section(metric: str, cases: list[dict], docs: dict, judges: dict) -> str:
    color = COLORS[metric]
    metric_cases = sorted(
        [case for case in cases if case["metric"] == metric],
        key=lambda case: (float(case.get("intended_level", 0)), str(case.get("trigger_path", "")), str(case.get("case_id", ""))),
    )
    level_buttons = "".join(
        f'<button type="button" data-level="{level_key(level)}" aria-pressed="false">{level_key(level)}</button>'
        for level in LEVELS
    )
    level_panels = "".join(level_panel(metric, level, docs) for level in LEVELS)
    rows = "".join(example_row(case, judges) for case in metric_cases)
    return f"""
<section class="metric-section" id="{metric}" data-metric="{metric}" style="--metric:{color}">
  <div class="metric-workbench" data-metric="{metric}">
    <div class="metric-definition">
      <div><span class="eyebrow">Chỉ số</span><h2>{esc(metric)}</h2></div>
      <p>{esc(docs[metric]['measures'])}</p>
      <details><summary>Không đo cái gì?</summary><p>{esc(docs[metric]['not_measure'])}</p></details>
    </div>
    <div class="level-picker" aria-label="Chọn thang điểm cho {esc(metric)}">{level_buttons}</div>
    <div class="level-panels">{level_panels}</div>
    <div class="row-head" aria-hidden="true"><span>Case</span><span>Câu hỏi</span><span>Câu trả lời</span><span>Điểm judge</span></div>
    <div class="qa-table">{rows}</div>
  </div>
</section>
"""


def render(cases: list[dict], docs: dict, judges: dict, out: Path) -> None:
    sections = "".join(metric_section(metric, cases, docs, judges) for metric in METRICS)
    html_text = f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Bản đồ Chỉ số và Thang điểm</title>
<style>
:root{{--background:0 0% 100%;--foreground:222.2 84% 4.9%;--muted:210 40% 96.1%;--muted-foreground:215.4 16.3% 46.9%;--border:214.3 31.8% 91.4%;--card:0 0% 100%;--radius:10px}}
*{{box-sizing:border-box}} body{{margin:0;background:hsl(var(--background));color:hsl(var(--foreground));font:15px/1.55 ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;letter-spacing:0}}
.wrap{{max-width:1440px;margin:0 auto;padding:28px}} .hero{{display:flex;justify-content:space-between;gap:24px;align-items:end;padding:20px 0 28px;border-AItom:1px solid hsl(var(--border))}}
h1{{font-size:42px;line-height:1.02;margin:0;letter-spacing:0;font-weight:750}} .hero p{{margin:0;max-width:560px;color:hsl(var(--muted-foreground))}}
.tabs{{position:sticky;top:0;z-index:5;background:rgba(255,255,255,.9);backdrop-filter:blur(10px);display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;padding:12px 0;border-AItom:1px solid hsl(var(--border))}}
.tabs button{{color:hsl(var(--foreground));border:1px solid hsl(var(--border));border-radius:10px;padding:10px 13px;background:white;font-weight:750;font-size:15px;cursor:pointer;font-family:ui-monospace,SFMono-Regular,Menlo,monospace}} .tabs button[aria-pressed="true"]{{background:#0f172a;color:white;border-color:#0f172a}} .tabs button:focus-visible{{outline:3px solid #94a3b8;outline-offset:2px}}
.metric-section{{display:none;padding:22px 0;border-AItom:1px solid hsl(var(--border))}} .metric-section.is-active{{display:block}}
.eyebrow{{color:var(--metric);font-size:12px;text-transform:uppercase;font-weight:800}} h2{{font-size:28px;margin:0;letter-spacing:0;font-family:ui-monospace,SFMono-Regular,Menlo,monospace}} .metric-definition{{display:grid;grid-template-columns:220px minmax(0,1fr) minmax(220px,.8fr);gap:16px;align-items:start;border:1px solid hsl(var(--border));border-radius:var(--radius);padding:14px 16px;margin-AItom:12px;background:hsl(var(--card));box-shadow:0 1px 2px rgba(0,0,0,.04)}} .metric-definition p, details p{{color:hsl(var(--muted-foreground));margin:0}}
details{{margin-top:14px;border-top:1px solid hsl(var(--border));padding-top:12px}} summary{{cursor:pointer;font-weight:700}}
.metric-workbench{{min-width:0}} .level-picker{{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:8px;margin-AItom:12px}} .level-picker button{{touch-action:manipulation;border:1px solid hsl(var(--border));border-radius:10px;background:white;color:hsl(var(--foreground));padding:11px 12px;font-weight:800;font-variant-numeric:tabular-nums;cursor:pointer}} .level-picker button:hover{{border-color:var(--metric);background:color-mix(in srgb,var(--metric) 7%,white)}} .level-picker button:focus-visible{{outline:3px solid color-mix(in srgb,var(--metric) 35%,transparent);outline-offset:2px}} .level-picker button[aria-pressed="true"]{{background:var(--metric);border-color:var(--metric);color:white}}
.level-panels{{margin-AItom:12px}} .level-panel{{display:none;grid-template-columns:220px minmax(0,1fr);gap:16px;align-items:center;border:1px solid hsl(var(--border));border-radius:var(--radius);padding:14px 16px;background:linear-gradient(90deg,color-mix(in srgb,var(--metric) 9%,white),white)}} .level-panel.is-active{{display:grid}} .score{{display:inline-flex;align-items:center;justify-content:center;width:46px;height:46px;border-radius:12px;background:var(--metric);color:white;font-weight:800;font-size:18px;font-variant-numeric:tabular-nums}} h3{{margin:8px 0 0;font-size:20px;letter-spacing:0}} .level-panel p{{margin:0;color:#334155}}
.row-head,.qa-row{{display:grid;grid-template-columns:150px minmax(220px,1.1fr) minmax(260px,1.4fr) 190px;gap:12px;align-items:start}} .row-head{{position:sticky;top:54px;z-index:4;padding:8px 12px;color:hsl(var(--muted-foreground));font-size:12px;font-weight:800;text-transform:uppercase;background:white;border-AItom:1px solid hsl(var(--border))}} .qa-table{{display:grid;border:1px solid hsl(var(--border));border-radius:var(--radius);overflow:hidden;background:white}} .qa-row{{padding:12px;border-AItom:1px solid hsl(var(--border));content-visibility:auto;contain-intrinsic-size:96px}} .qa-row:last-child{{border-AItom:0}} .qa-row[hidden]{{display:none}} .qa-row:hover{{background:hsl(var(--muted))}}
.row-meta{{display:grid;gap:6px;color:hsl(var(--muted-foreground));font-size:12px;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;min-width:0}} .case-id{{color:#0f172a;font-weight:800;overflow-wrap:anywhere}} .row-question{{min-width:0}} .row-question span{{display:block;color:var(--metric);font-size:12px;font-weight:800;text-transform:uppercase;margin-AItom:4px}} .row-question p{{margin:0;font-size:15px;font-weight:650;line-height:1.4;overflow-wrap:anywhere}}
.row-answer{{min-width:0;display:grid;grid-template-columns:34px minmax(0,1fr);gap:8px;align-items:start}} .row-answer>span{{color:var(--metric);font-size:12px;font-weight:800;text-transform:uppercase;padding-top:2px}} .answer-md{{display:grid;gap:7px;padding:0;border:0;background:transparent;color:#475569;font-size:14px}} .answer-md p{{margin:0}} .answer-md ul{{margin:0;padding-left:20px}} .answer-md li{{margin:3px 0}} .answer-md strong{{color:#0f172a}} .answer-md h5{{margin:4px 0 0;font-size:14px;color:#0f172a}} .md-table{{width:100%;border-collapse:collapse;font-size:12px}} .md-table th,.md-table td{{border:1px solid hsl(var(--border));padding:5px;text-align:left}} .md-table th{{background:white;color:#0f172a}}
.row-judge{{display:flex;flex-wrap:wrap;gap:6px;align-content:start}}
.chips{{display:flex;flex-wrap:wrap;gap:6px;margin-top:12px}} .chip{{border-radius:999px;padding:5px 8px;font-size:12px;font-weight:700}} .chip.ok{{background:#dcfce7;color:#166534}} .chip.warn{{background:#fef3c7;color:#92400e}} .chip.bad{{background:#fee2e2;color:#991b1b}} .chip.muted{{background:hsl(var(--muted));color:hsl(var(--muted-foreground))}} small{{font-weight:600;opacity:.8}}
@media(max-width:980px){{.hero,.metric-definition,.level-panel{{grid-template-columns:1fr;display:grid}}.level-picker{{grid-template-columns:repeat(5,1fr)}}.row-head{{display:none}}.qa-row{{grid-template-columns:1fr}}h1{{font-size:34px}}}}
@media(prefers-reduced-motion:reduce){{*{{scroll-behavior:auto!important}}}}
</style></head><body><main class="wrap">
<header class="hero"><div><h1>Bản đồ Chỉ số và Thang điểm</h1></div><p>Trang này dùng để thẩm định cách định nghĩa chỉ số và thang điểm chấm. Mỗi chỉ số có 5 mức điểm; mỗi mức có Q&A mẫu và chip điểm từ Claude làm giám khảo để thấy model chấm trùng hay lệch với mức điểm mong muốn.</p></header>
<nav class="tabs" aria-label="Chọn metric"><button type="button" data-metric="completeness" aria-pressed="false">completeness</button><button type="button" data-metric="faithfulness" aria-pressed="false">faithfulness</button><button type="button" data-metric="relevance" aria-pressed="false">relevance</button></nav>
{sections}
<script>
const metricButtons = [...document.querySelectorAll('.tabs button')];
const metricSections = [...document.querySelectorAll('.metric-section')];

function selectMetric(metric) {{
  metricButtons.forEach((button) => button.setAttribute('aria-pressed', String(button.dataset.metric === metric)));
  metricSections.forEach((section) => section.classList.toggle('is-active', section.dataset.metric === metric));
}}

document.querySelectorAll('.metric-workbench').forEach((workbench) => {{
  const buttons = [...workbench.querySelectorAll('.level-picker button')];
  const panels = [...workbench.querySelectorAll('.level-panel')];
  const rows = [...workbench.querySelectorAll('.qa-row')];

  function selectLevel(level) {{
    buttons.forEach((button) => button.setAttribute('aria-pressed', String(button.dataset.level === level)));
    panels.forEach((panel) => panel.classList.toggle('is-active', panel.dataset.level === level));
    rows.forEach((row) => {{ row.hidden = row.dataset.level !== level; }});
  }}

  buttons.forEach((button) => {{
    button.addEventListener('click', () => selectLevel(button.dataset.level));
  }});

  selectLevel('0');
}});

metricButtons.forEach((button) => {{
  button.addEventListener('click', () => selectMetric(button.dataset.metric));
}});

selectMetric('completeness');
</script>
</main></body></html>"""
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html_text, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gold", required=True, type=Path)
    parser.add_argument("--judge-dir", required=True, type=Path)
    parser.add_argument("--work-root", default=Path("pnl-mcp-eval"), type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    render(load_jsonl(args.gold), load_metric_docs(args.work_root), load_judges(args.judge_dir), args.out)
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
