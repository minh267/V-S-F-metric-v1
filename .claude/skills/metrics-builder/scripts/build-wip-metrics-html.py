#!/usr/bin/env python3
"""Build an HTML index for WIP metric rubric markdown files."""
from __future__ import annotations

import html
import re
from pathlib import Path

ROOT = Path("pnl-mcp-eval/rubrics/metrics-md")
OUT = Path("pnl-mcp-eval/meta-eval/metric-builder-v2/wip-metrics-rubric.html")
CURRENT = [
    "completeness/metric.md",
    "relevance/metric.md",
    "faithfulness/metric.md",
    "coherence/metric.md",
    "completeness_multi_turn/metric.md",
    "relevance_multi_turn/metric.md",
    "faithfulness_multi_turn/metric.md",
    "coherence_multi_turn/metric.md",
    "goal_completion/metric.md",
    "goal_progression/metric.md",
    "context_retention/metric.md",
]


def esc(value: object) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def inline_md(text: str) -> str:
    text = esc(text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", text)
    return text


def render_md(markdown: str) -> str:
    lines = markdown.splitlines()
    body: list[str] = []
    paragraph: list[str] = []
    list_items: list[str] = []
    ordered_items: list[str] = []

    def flush_paragraph() -> None:
        if paragraph:
            body.append(f"<p>{inline_md(' '.join(paragraph))}</p>")
            paragraph.clear()

    def flush_lists() -> None:
        if list_items:
            body.append("<ul>" + "".join(f"<li>{inline_md(item)}</li>" for item in list_items) + "</ul>")
            list_items.clear()
        if ordered_items:
            body.append("<ol>" + "".join(f"<li>{inline_md(item)}</li>" for item in ordered_items) + "</ol>")
            ordered_items.clear()

    for raw in lines:
        line = raw.strip()
        if not line or line == "---":
            flush_paragraph()
            flush_lists()
            continue
        if re.match(r"^[a-zA-Z_]+:", line):
            continue
        heading = re.match(r"^(#{1,4})\s+(.+)$", line)
        if heading:
            flush_paragraph()
            flush_lists()
            level = min(len(heading.group(1)) + 1, 5)
            body.append(f"<h{level}>{inline_md(heading.group(2))}</h{level}>")
            continue
        bullet = re.match(r"^-\s+(.+)$", line)
        if bullet:
            flush_paragraph()
            ordered_items.clear()
            list_items.append(bullet.group(1))
            continue
        ordered = re.match(r"^\d+\.\s+(.+)$", line)
        if ordered:
            flush_paragraph()
            list_items.clear()
            ordered_items.append(ordered.group(1))
            continue
        flush_lists()
        paragraph.append(line)
    flush_paragraph()
    flush_lists()
    return "\n".join(body)


def parse_doc(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    meta = {}
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) >= 3:
            for line in parts[1].splitlines():
                if ":" in line:
                    key, value = line.split(":", 1)
                    meta[key.strip()] = value.strip()
            text = parts[2].strip()
    fallback_name = path.parent.name if path.name == "metric.md" else path.stem.removeprefix("WIP-")
    name = meta.get("id") or fallback_name
    scope = meta.get("scope") or ("multi_turn" if "multi" in name or "multi-turn" in path.stem else "single_turn")
    return {"path": path, "name": name, "scope": scope, "html": render_md(text), "raw": text}


def classify(doc: dict) -> str:
    if doc["name"] in {"goal_completion", "goal_progression", "context_retention"}:
        return "multi-turn goals"
    if doc["name"].endswith("_multi_turn") or "multi-turn" in doc["path"].stem:
        return "single metrics on multi-turn"
    return "single-turn"


def build() -> None:
    docs = [parse_doc(ROOT / name) for name in CURRENT if (ROOT / name).exists()]
    cards = []
    tabs = []
    for index, doc in enumerate(docs):
        group = classify(doc)
        metric_id = re.sub(r"[^a-z0-9]+", "-", doc["name"].lower()).strip("-")
        metric_link = doc["path"].relative_to(ROOT).as_posix()
        tabs.append(
            f'<button class="tab" data-target="{metric_id}"><span>{esc(doc["name"])}</span><small>{esc(group)}</small></button>'
        )
        cards.append(
            f"""
<section class="metric-card" id="{metric_id}" data-group="{esc(group)}">
  <div class="metric-head">
    <div><div class="kicker">{esc(group)}</div><h2>{esc(doc["name"])}</h2></div>
    <a href="../../rubrics/metrics-md/{esc(metric_link)}">Markdown</a>
  </div>
  <div class="metric-body">{doc["html"]}</div>
</section>"""
        )
    html_text = f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>WIP Metrics Rubric</title>
<style>
:root{{--bg:#f6f8fb;--card:#fff;--text:#111827;--muted:#667085;--line:#dce3ef;--soft:#f8fafc;--primary:#111827;--blue:#2563eb}}
body{{margin:0;background:var(--bg);color:var(--text);font-family:Inter,ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}}
main{{max-width:1500px;margin:0 auto;padding:28px}}h1{{font-size:30px;line-height:1.1;margin:0 0 8px;font-weight:850}}.intro{{margin:0;color:var(--muted);line-height:1.5;max-width:920px}}.layout{{display:grid;grid-template-columns:320px 1fr;gap:18px;margin-top:22px;align-items:start}}.sidebar{{position:sticky;top:16px;background:var(--card);border:1px solid var(--line);border-radius:16px;padding:12px;box-shadow:0 1px 3px #1018280d}}.tab{{width:100%;display:flex;align-items:flex-start;justify-content:space-between;gap:12px;text-align:left;border:1px solid transparent;background:transparent;border-radius:10px;padding:10px 12px;color:#344054;font-weight:800;cursor:pointer}}.tab span{{font-size:14px}}.tab small{{font-size:10px;line-height:1.2;color:var(--muted);font-weight:750;text-align:right;max-width:120px}}.tab.active{{background:#111827;color:#fff;border-color:#111827}}.tab.active small{{color:#cbd5e1}}.content{{display:grid;gap:16px}}.metric-card{{display:none;background:var(--card);border:1px solid var(--line);border-radius:18px;box-shadow:0 1px 3px #1018280d;overflow:hidden}}.metric-card.active{{display:block}}.metric-head{{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:20px 22px;border-AItom:1px solid #edf1f7;background:#fff}}.kicker{{font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:var(--muted);font-weight:850;margin-AItom:5px}}h2{{margin:0;font-size:28px;line-height:1.1}}a{{color:#2563eb;text-decoration:none;font-weight:800}}.metric-body{{padding:20px 22px 24px;max-width:1040px}}.metric-body h2{{font-size:22px;margin:24px 0 10px}}.metric-body h3{{font-size:17px;margin:22px 0 8px}}.metric-body h4{{font-size:14px;margin:18px 0 8px;color:#344054}}p{{line-height:1.62;margin:0 0 12px;color:#344054}}ul,ol{{margin:0 0 16px 22px;padding:0;color:#344054;line-height:1.6}}li{{margin:5px 0}}code{{background:#eef2ff;border:1px solid #dbe4ff;color:#3730a3;border-radius:5px;padding:1px 5px;font-size:.92em}}strong{{color:#111827}}@media(max-width:960px){{main{{padding:16px}}.layout{{grid-template-columns:1fr}}.sidebar{{position:static}}}}
</style></head><body><main>
<h1>WIP Metrics Rubric</h1>
<p class="intro">Trang tổng hợp cách đánh giá hiện tại trong <code>metrics-md</code>: single-turn, cách áp dụng 4 metric trên multi-turn, và 4 metric multi-turn riêng. Dùng trang này để review định nghĩa metric trước khi khóa rubric.</p>
<div class="layout"><nav class="sidebar">{''.join(tabs)}</nav><div class="content">{''.join(cards)}</div></div>
</main><script>
const tabs=[...document.querySelectorAll('.tab')];
const cards=[...document.querySelectorAll('.metric-card')];
function show(id){{tabs.forEach(t=>t.classList.toggle('active',t.dataset.target===id));cards.forEach(c=>c.classList.toggle('active',c.id===id));location.hash=id;}}
tabs.forEach(t=>t.onclick=()=>show(t.dataset.target));
show(location.hash.slice(1)||tabs[0]?.dataset.target);
</script></body></html>"""
    OUT.write_text(html_text, encoding="utf-8")
    print(OUT)


if __name__ == "__main__":
    build()
