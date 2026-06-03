#!/usr/bin/env python3
"""Offline smoke test for the standalone metrics-builder package.

The smoke replays archived intended cases and archived judge outputs into the
existing meta-eval-report contract. It intentionally performs no LLM calls.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


LEVELS = [0.0, 0.25, 0.5, 0.75, 1.0]
ROOT = Path(__file__).resolve().parents[1]
REPORT_SCRIPT = ROOT / ".claude/skills/metrics-builder/scripts/meta-eval-report.py"


def load_json(path: Path) -> object:
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def pick_one_case_per_level(cases: list[dict], metric: str) -> list[dict]:
    selected: list[dict] = []
    seen: set[float] = set()
    for case in cases:
        if case.get("metric") != metric:
            continue
        level = float(case.get("intended_score"))
        if level in seen or level not in LEVELS:
            continue
        seen.add(level)
        selected.append(case)
    missing = [level for level in LEVELS if level not in seen]
    if missing:
        raise RuntimeError(f"Missing intended levels for {metric}: {missing}")
    return selected


def convert_gold(cases: list[dict]) -> list[dict]:
    rows: list[dict] = []
    for case in cases:
        rows.append(
            {
                "case_id": case["case_id"],
                "metric": case["metric"],
                "intended_level": float(case["intended_score"]),
                "query": case.get("user_question", ""),
                "trigger_path": [case.get("source_pnl") or "sample"],
                "intent_parsed": {"intent": case.get("intent")},
                "context": case.get("context"),
                "response": {"text": case.get("answer", "")},
                "rationale": case.get("codex_reasoning", ""),
                "seed_pnl": case.get("source_pnl", ""),
                "seed_case_id": case.get("source_seed_case_id", ""),
            }
        )
    return rows


def convert_judges(
    judgments: list[dict], case_ids: set[str], metric: str, model: str
) -> list[dict]:
    by_case: dict[str, dict] = {}
    for judgment in judgments:
        if judgment.get("metric") != metric:
            continue
        if judgment.get("model_key") != model:
            continue
        case_id = judgment.get("case_id")
        if case_id not in case_ids or case_id in by_case:
            continue
        by_case[case_id] = {
            "case_id": case_id,
            "judge_score": float(judgment["judge_score"]),
            "reasoning": judgment.get("score_reasoning", ""),
            "model": judgment.get("model_label", model),
        }
    missing = sorted(case_ids - set(by_case))
    if missing:
        raise RuntimeError(f"Missing {model} judgments for cases: {missing}")
    return [by_case[case_id] for case_id in sorted(by_case)]


def read_summary(path: Path, metric: str) -> dict:
    summary = load_json(path)
    metrics = summary.get("metrics", [])
    found = [
        row
        for row in metrics
        if row.get("metric") == metric and row.get("version") in {"v1.1", "WIP"}
    ]
    if len(found) != 2:
        raise RuntimeError(f"Expected 2 report rows for {metric}, got {len(found)}")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gold-source", required=True, type=Path)
    parser.add_argument("--judgments-source", required=True, type=Path)
    parser.add_argument("--metric", default="faithfulness")
    parser.add_argument("--model", default="gpt-5.4")
    parser.add_argument("--out-dir", required=True, type=Path)
    args = parser.parse_args()

    if not REPORT_SCRIPT.exists():
        raise RuntimeError(f"Missing report script: {REPORT_SCRIPT}")

    shutil.rmtree(args.out_dir, ignore_errors=True)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    gold_source = load_json(args.gold_source)
    judgment_source = load_json(args.judgments_source)
    cases = pick_one_case_per_level(gold_source["cases"], args.metric)
    case_ids = {case["case_id"] for case in cases}

    gold_jsonl = args.out_dir / "gold.jsonl"
    judge_dir = args.out_dir / "judge-dir"
    report_out = args.out_dir / "report-out"

    write_jsonl(gold_jsonl, convert_gold(cases))
    judge_rows = convert_judges(
        judgment_source["judgments"], case_ids, args.metric, args.model
    )
    write_jsonl(judge_dir / f"v1.1-{args.metric}.jsonl", judge_rows)
    write_jsonl(judge_dir / f"WIP-{args.metric}.jsonl", judge_rows)

    subprocess.run(
        [
            sys.executable,
            str(REPORT_SCRIPT),
            "--gold",
            str(gold_jsonl),
            "--judge-dir",
            str(judge_dir),
            "--out-dir",
            str(report_out),
        ],
        check=True,
        cwd=ROOT,
    )

    expected = [
        report_out / "calibration-matrix.html",
        report_out / "summary.json",
        report_out / f"diag-v1.1-{args.metric}.md",
        report_out / f"diag-WIP-{args.metric}.md",
    ]
    missing = [str(path) for path in expected if not path.exists()]
    if missing:
        raise RuntimeError(f"Smoke missing expected outputs: {missing}")

    summary = read_summary(report_out / "summary.json", args.metric)
    metric_rows = [
        row
        for row in summary["metrics"]
        if row.get("metric") == args.metric and row.get("n") == len(LEVELS)
    ]
    if len(metric_rows) != 2:
        raise RuntimeError(f"Expected two populated metric rows, got {metric_rows}")
    for row in metric_rows:
        if row.get("exact_match") != 1.0 or row.get("tolerance_25") != 1.0:
            raise RuntimeError(f"Unexpected calibration row: {row}")

    smoke_summary = {
        "metric": args.metric,
        "model": args.model,
        "cases": len(cases),
        "report": str(report_out / "calibration-matrix.html"),
        "summary": str(report_out / "summary.json"),
    }
    (args.out_dir / "smoke-summary.json").write_text(
        json.dumps(smoke_summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        "SMOKE_OK "
        f"metric={args.metric} model={args.model} cases={len(cases)} "
        f"report={report_out / 'calibration-matrix.html'}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
