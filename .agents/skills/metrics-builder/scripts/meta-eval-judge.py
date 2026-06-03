#!/usr/bin/env python3
"""meta-eval-judge.py — Run a candidate LLM-as-judge prompt over a gold dataset.

Reuses the `claude` CLI subprocess pattern from orchestrator/runner.py so we
inherit the project's auth + JSON-schema validation. Each input case is judged
against the supplied rubric prompt and the result is appended as JSONL.

Usage:
    meta-eval-judge.py \
        --prompt-file pnl-mcp-eval/rubrics/metrics-md/faithfulness/versions/v1.1.md \
        --dataset pnl-mcp-eval/meta-eval/gold-dataset/v1-260508/cases.jsonl \
        --metric faithfulness \
        --output pnl-mcp-eval/meta-eval/judge-runs/v1.1-faithfulness-260508.jsonl \
        [--prompt-version v1.1] \
        [--model claude-sonnet-4-6] \
        [--limit 5]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

DEFAULT_MODEL = "claude-sonnet-4-6"
DISALLOWED_TOOLS = "Bash,Edit,Write,Read,Glob,Grep,WebFetch,WebSearch,TodoWrite,Task,NotebookEdit,SlashCommand"

JUDGE_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "case_id": {"type": "string"},
        "metric": {"type": "string"},
        "judge_score": {"type": "number"},
        "passed": {"type": "boolean"},
        "reasoning": {"type": "string"},
    },
    "required": ["case_id", "metric", "judge_score", "reasoning"],
}


def _extract_inner_json(text: str) -> dict:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    if text.startswith("{"):
        return json.loads(text)
    raise RuntimeError(f"no JSON in judge output: {text[:300]}")


def call_claude_judge(prompt: str, model: str, timeout: int = 120) -> dict:
    cmd = [
        "claude", "-p",
        "--model", model,
        "--system-prompt",
        "Bạn là LLM judge cho metrics builder. Output JSON hợp lệ duy nhất. "
        "Trường 'reasoning' viết bằng tiếng Việt, ngắn gọn.",
        "--exclude-dynamic-system-prompt-sections",
        "--setting-sources", "",
        "--disable-slash-commands",
        "--output-format", "json",
        "--permission-mode", "bypassPermissions",
        f"--disallowed-tools={DISALLOWED_TOOLS}",
        "--json-schema", json.dumps(JUDGE_JSON_SCHEMA, ensure_ascii=False),
    ]
    proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"claude exit {proc.returncode}: {proc.stderr[:300]}")
    envelope = json.loads(proc.stdout.strip())
    # When --json-schema is used, payload is in structured_output (result is empty).
    so = envelope.get("structured_output")
    if isinstance(so, dict):
        return so
    return _extract_inner_json(envelope.get("result") or "")


def build_judge_prompt(rubric_md: str, case: dict, metric: str) -> str:
    """Compose the full prompt: rubric body + case fields the judge needs."""
    case_block = {
        "case_id": case.get("case_id"),
        "query": case.get("query"),
        "intent": case.get("intent"),
        "intent_parsed": case.get("intent_parsed", {}),
        "context": case.get("context", {}),
        "response": case.get("response", {}),
        "widgets": case.get("widgets", {}),
    }
    return (
        f"{rubric_md}\n\n"
        f"---\n"
        f"CASE TO EVALUATE (metric={metric})\n"
        f"```json\n{json.dumps(case_block, ensure_ascii=False, indent=2)}\n```\n"
        f"\n"
        f"Score the case using the rubric above. Return JSON: "
        f"{{\"case_id\": \"...\", \"metric\": \"{metric}\", \"judge_score\": <0|0.25|0.5|0.75|1.0>, "
        f"\"passed\": <bool>, \"reasoning\": \"...\"}}.\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--prompt-file", required=True, type=Path)
    parser.add_argument("--dataset", required=True, type=Path)
    parser.add_argument("--metric", required=True, choices=["completeness", "faithfulness", "relevance"])
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--prompt-version", default="")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--limit", type=int, default=0, help="0 = no limit")
    parser.add_argument("--throttle", type=float, default=0.5, help="seconds sleep between calls")
    args = parser.parse_args()

    rubric_md = args.prompt_file.read_text(encoding="utf-8")
    args.output.parent.mkdir(parents=True, exist_ok=True)

    cases: list[dict] = []
    with args.dataset.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            if obj.get("metric") == args.metric:
                cases.append(obj)
    if args.limit:
        cases = cases[: args.limit]

    print(f"Judging {len(cases)} cases for metric={args.metric} with prompt={args.prompt_file.name}", file=sys.stderr)

    written = 0
    errors = 0
    with args.output.open("w", encoding="utf-8") as out:
        for case in cases:
            prompt = build_judge_prompt(rubric_md, case, args.metric)
            try:
                result = call_claude_judge(prompt, model=args.model)
            except Exception as e:
                errors += 1
                print(f"ERR case={case.get('case_id')}: {e}", file=sys.stderr)
                time.sleep(1.0)
                continue

            result.setdefault("case_id", case.get("case_id"))
            result.setdefault("metric", args.metric)
            result["prompt_version"] = args.prompt_version or args.prompt_file.stem
            result["model"] = args.model
            result["intended_level"] = case.get("intended_level")
            result["trigger_path"] = case.get("trigger_path")
            out.write(json.dumps(result, ensure_ascii=False) + "\n")
            out.flush()
            written += 1
            time.sleep(args.throttle)

    print(f"DONE: wrote={written} errors={errors} -> {args.output}", file=sys.stderr)
    return 0 if errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
