#!/usr/bin/env python3
"""Judge metric-builder cases with multiple Claude and GPT models."""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import html
import json
import re
import shutil
import subprocess
import tempfile
import time
from collections import Counter
from pathlib import Path

OUT_DIR = Path("pnl-mcp-eval/meta-eval/metric-builder-v2")
CACHE_DIR = OUT_DIR / "multi-model-judge-cache"
CACHE_SCHEMA_VERSION = "metric-independent-cache-v1"
METRIC_RESULT_DIR = OUT_DIR / "multi-model-judge-metric-results"
SINGLE_CASES_PATH = OUT_DIR / "codex-cases.json"
MULTI_CASES_PATH = OUT_DIR / "multi-turn-metric-cases-expanded.json"
WIP_METRIC_DIR = Path("pnl-mcp-eval/rubrics/metrics-md")

SINGLE_METRICS = [
    "routing_accuracy",
    "completeness",
    "traffic_completeness",
    "freshness_currentness",
    "relevance",
    "faithfulness",
    "coherence",
    "safety",
    "safety/policy",
    "user_effort",
    "latency",
]
MULTI_METRICS = [
    "routing_accuracy_multi_turn",
    "completeness_multi_turn",
    "relevance_multi_turn",
    "faithfulness_multi_turn",
    "coherence_multi_turn",
    "goal_completion",
    "goal_progression",
    "context_retention",
    "safety_multi_turn",
    "user_effort_multi_turn",
    "latency_multi_turn",
]
SCORES = [0, 0.25, 0.5, 0.75, 1]

JUDGE_MODELS = {
    "opus": {"label": "Opus", "provider": "claude", "model": "claude-opus-4-5"},
    "sonnet": {"label": "Sonnet", "provider": "claude", "model": "claude-sonnet-4-6"},
    "haiku": {"label": "Haiku", "provider": "claude", "model": "claude-haiku-4-5"},
    "gpt-5.5": {"label": "GPT 5.5", "provider": "codex", "model": "gpt-5.5"},
    "gpt-5.4": {"label": "GPT 5.4", "provider": "codex", "model": "gpt-5.4"},
    "gpt-5.4-mini": {"label": "GPT 5.4 mini", "provider": "codex", "model": "gpt-5.4-mini"},
}


def extract_json(raw: str) -> dict:
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    if not text.startswith("{") and "{" in text and "}" in text:
        text = text[text.find("{") : text.rfind("}") + 1]
    return json.loads(text)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def score_match(a: object, b: object, tolerance: float = 1e-9) -> bool:
    try:
        return abs(float(a) - float(b)) <= tolerance
    except Exception:
        return False


def score_key(value: object) -> str:
    score = float(value)
    return str(int(score)) if score.is_integer() else str(score)


def clean_frontmatter(text: str) -> str:
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            return parts[2].strip()
    return text.strip()


def metric_doc_path(metric: str) -> Path | None:
    candidates = [
        WIP_METRIC_DIR / metric / "metric.md",
        WIP_METRIC_DIR / f"WIP-{metric}.md",
        WIP_METRIC_DIR / f"WIP-{metric.replace('_', '-')}.md",
        WIP_METRIC_DIR / f"WIP-{metric.replace('_multi_turn', '-multi-turn')}.md",
    ]
    for path in candidates:
        if path.exists():
            return path
    return None


def load_metric_rubric(metric: str) -> str:
    path = metric_doc_path(metric)
    if not path:
        return ""
    return clean_frontmatter(path.read_text(encoding="utf-8"))


def metric_scale(metric: str) -> str:
    path = metric_doc_path(metric)
    if not path:
        return ""
    text = path.read_text(encoding="utf-8")
    match = re.search(r"^scale:\s*(.+)$", text, re.M)
    return match.group(1).strip() if match else ""


def is_continuous_metric(metric: str) -> bool:
    return metric_scale(metric) == "continuous_0_1"


def load_metric_reference(metric: str, include_examples: bool = False) -> str:
    path = WIP_METRIC_DIR / metric / "reference.json"
    if not path.exists():
        return ""
    reference = read_json(path)
    if not include_examples and isinstance(reference, dict):
        reference = {key: value for key, value in reference.items() if key != "examples"}
    return json.dumps(reference, ensure_ascii=False, indent=2)


def short_text(value: object, limit: int = 1100) -> object:
    if value is None:
        return None
    if not isinstance(value, str):
        return value
    return value if len(value) <= limit else value[: limit - 1] + "…"


def widget_for_judge(value: object) -> object:
    if isinstance(value, list):
        return [widget_for_judge(item) for item in value if item not in (None, {}, [])]
    if not isinstance(value, dict):
        return value
    cleaned = {}
    for key, item in value.items():
        if item in (None, "", {}, []):
            continue
        cleaned[key] = widget_for_judge(item)
    return cleaned


def single_cases_for_prompt(cases: list[dict], metric: str) -> list[dict]:
    payload = []
    for case in cases:
        if case.get("metric") != metric:
            continue
        response = case.get("response") if isinstance(case.get("response"), dict) else {}
        answer = case.get("answer", response.get("text"))
        payload.append(
            {
                "case_id": case.get("case_id"),
                "metric": case.get("metric"),
                "intent": short_text(case.get("intent"), 500),
                "user_question": case.get("user_question"),
                "context": short_text(case.get("context"), 2400),
                "widgets": widget_for_judge(case.get("widgets")),
                "answer": answer,
            }
        )
    return payload


def multi_cases_for_prompt(cases: list[dict], metric: str) -> list[dict]:
    payload = []
    for case in cases:
        if case.get("metric") != metric:
            continue
        payload.append(
            {
                "case_id": case.get("case_id"),
                "metric": case.get("metric"),
                "goal": case.get("goal"),
                "context": short_text(case.get("context"), 1400),
                "turns": case.get("turns"),
            }
        )
    return payload


def judge_schema() -> dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "judgments": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "case_id": {"type": "string"},
                        "metric": {"type": "string"},
                        "score": {"type": "number"},
                        "passed_checks": {"type": "array", "items": {"type": "string"}},
                        "minor_deductions": {"type": "array", "items": {"type": "string"}},
                        "major_deductions": {"type": "array", "items": {"type": "string"}},
                        "score_reasoning": {"type": "string"},
                    },
                    "required": [
                        "case_id",
                        "metric",
                        "score",
                        "passed_checks",
                        "minor_deductions",
                        "major_deductions",
                        "score_reasoning",
                    ],
                },
            }
        },
        "required": ["judgments"],
    }


def prompt_for(mode: str, metric: str, cases: list[dict], include_reference_examples: bool = False) -> str:
    if mode == "single":
        payload = single_cases_for_prompt(cases, metric)
        turn_note = "Case single-turn gồm question/context/widget/answer."
    else:
        payload = multi_cases_for_prompt(cases, metric)
        turn_note = "Case multi-turn gồm goal/context/turns; chấm final answer theo toàn bộ transcript."
    metric_rubric = load_metric_rubric(metric)
    metric_reference = load_metric_reference(metric, include_reference_examples)
    reference_section = f"\nReference JSON:\n{metric_reference}\n" if metric_reference else ""
    score_instruction = (
        "Thang điểm hợp lệ: số thực từ 0 đến 1. Không làm tròn về 0/0.25/0.5/0.75/1 nếu rubric nói score continuous."
        if is_continuous_metric(metric)
        else "Thang điểm hợp lệ: 0, 0.25, 0.5, 0.75, 1."
    )
    return f"""Bạn là LLM-as-judge độc lập cho metrics builder.

Mục tiêu:
- Chấm lại case theo đúng rubric, không nhìn điểm đã generate.
- Output JSON duy nhất, đúng schema.
- Không dùng cảm tính ngoài rubric. Nếu phân vân, nêu boundary bằng số lỗi major/minor hoặc evidence cụ thể.

Mode: {mode}
Metric cần chấm: {metric}
{score_instruction}
{turn_note}

Metric contract từ `metric.md`:
{metric_rubric}
{reference_section}

Case cần chấm:
{json.dumps({"cases": payload}, ensure_ascii=False, indent=2)}

Yêu cầu reasoning có cấu trúc gọn:
- `passed_checks`: checklist các tiêu chí/evidence đã đạt. Viết ngắn, có evidence.
- `minor_deductions`: checklist lỗi minor bị trừ điểm. Nếu không có, trả [].
- `major_deductions`: checklist lỗi major/blocker bị trừ điểm. Nếu không có, trả [].
- `score_reasoning`: 1 câu ngắn giải thích score từ số lỗi major/minor, ví dụ "Score 0.75 vì 0 major + 1 minor".
- Với coherence, 3 checklist phải xét cả text và UI/widget nếu có: vị trí, sizing, CTA, selected state, mismatch text-widget.
- Với faithfulness, nếu không đủ nguồn để verify thì không tự phạt nặng; phân biệt unsupported, contradicted và unverifiable.

Output:
{{"judgments":[{{"case_id":"...","metric":"{metric}","score":0.75,"passed_checks":["..."],"minor_deductions":["..."],"major_deductions":["..."],"score_reasoning":"Score 0.75 vì 0 major + 1 minor."}}]}}
"""


def parse_claude_json(raw: str, requested_model: str) -> dict:
    envelope = json.loads(raw)
    meta = {
        "requested_model": requested_model,
        "session_id": envelope.get("session_id"),
        "model_usage": envelope.get("modelUsage"),
        "usage": envelope.get("usage"),
        "duration_ms": envelope.get("duration_ms"),
    }
    if "judgments" in envelope:
        envelope["_metadata"] = meta
        return envelope
    structured = envelope.get("structured_output")
    if isinstance(structured, dict) and "judgments" in structured:
        structured["_metadata"] = meta
        return structured
    result = envelope.get("result")
    if isinstance(result, str):
        parsed = extract_json(result)
        parsed["_metadata"] = meta
        return parsed
    raise RuntimeError(f"Claude output missing judgments: {str(envelope)[:600]}")


def call_claude(prompt: str, model_id: str, timeout: int) -> dict:
    cmd = [
        "claude",
        "-p",
        "--model",
        model_id,
        "--system-prompt",
        "Bạn là judge độc lập. Chỉ output JSON hợp lệ theo schema.",
        "--output-format",
        "json",
        "--permission-mode",
        "bypassPermissions",
        "--exclude-dynamic-system-prompt-sections",
        "--setting-sources",
        "",
        "--disable-slash-commands",
        "--disallowed-tools",
        "Bash,Edit,Write,Glob,Grep,WebFetch,WebSearch,TodoWrite,Task,NotebookEdit,SlashCommand,Read",
    ]
    proc = subprocess.run(cmd, input=prompt, text=True, encoding="utf-8", capture_output=True, timeout=timeout)
    if proc.returncode:
        raise RuntimeError(proc.stderr[-1800:] or proc.stdout[-1800:])
    return parse_claude_json(proc.stdout, model_id)


def call_codex(prompt: str, model_id: str, timeout: int) -> dict:
    with tempfile.TemporaryDirectory(prefix="metric-judge-") as tmp_dir:
        tmp = Path(tmp_dir)
        out_path = tmp / "last-message.json"
        schema_path = tmp / "schema.json"
        schema_path.write_text(json.dumps(judge_schema()), encoding="utf-8")
        codex_bin = shutil.which("codex.cmd") or shutil.which("codex") or "codex"
        cmd = [
            codex_bin,
            "exec",
            "--model",
            model_id,
            "--skip-git-repo-check",
            "--sandbox",
            "read-only",
            "--output-last-message",
            str(out_path),
            "--output-schema",
            str(schema_path),
        ]
        proc = subprocess.run(cmd, input=prompt, text=True, encoding="utf-8", capture_output=True, timeout=timeout)
        if proc.returncode:
            raise RuntimeError(proc.stderr[-1800:] or proc.stdout[-1800:])
        data = extract_json(out_path.read_text(encoding="utf-8"))
        data["_metadata"] = {"requested_model": model_id, "provider": "codex"}
        return data


def call_model(prompt: str, model_key: str, timeout: int) -> dict:
    cfg = JUDGE_MODELS[model_key]
    if cfg["provider"] == "claude":
        return call_claude(prompt, cfg["model"], timeout)
    return call_codex(prompt, cfg["model"], timeout)


def load_cases(mode: str, cases_path: Path | None = None) -> list[dict]:
    path = cases_path or (SINGLE_CASES_PATH if mode == "single" else MULTI_CASES_PATH)
    if path.suffix == ".jsonl":
        return [
            json.loads(line)
            for line in path.read_text(encoding="utf-8-sig").splitlines()
            if line.strip()
        ]
    return read_json(path).get("cases", [])


def metric_fingerprint(mode: str, metric: str, metric_cases: list[dict], limit_per_metric: int | None, include_reference_examples: bool) -> str:
    """Fingerprint only the inputs that can change this metric's judgments."""
    payload = {
        "schema": CACHE_SCHEMA_VERSION,
        "mode": mode,
        "metric": metric,
        "limit_per_metric": limit_per_metric,
        "metric_rubric": load_metric_rubric(metric),
        "metric_reference": load_metric_reference(metric, include_reference_examples),
        "cases": metric_cases,
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def intended_score(case: dict) -> float:
    return float(case.get("intended_score", case.get("codex_score")))


def validate_judgments(metric: str, expected_ids: set[str], data: dict) -> list[dict]:
    judgments = data.get("judgments", [])
    seen = {item.get("case_id") for item in judgments}
    missing = expected_ids - seen
    extra = seen - expected_ids
    if len(missing) == 1 and len(extra) == 1:
        missing_id = next(iter(missing))
        extra_id = next(iter(extra))
        for item in judgments:
            if item.get("case_id") == extra_id:
                item["case_id"] = missing_id
                break
        seen = {item.get("case_id") for item in judgments}
        missing = expected_ids - seen
        extra = seen - expected_ids
    if missing or extra:
        raise RuntimeError(f"{metric}: judgment ID mismatch missing={sorted(missing)[:5]} extra={sorted(extra)[:5]}")
    for item in judgments:
        score = float(item.get("score"))
        if is_continuous_metric(metric):
            if score < 0 or score > 1:
                raise RuntimeError(f"{metric}/{item.get('case_id')}: invalid continuous score {score}")
        elif score not in SCORES:
            raise RuntimeError(f"{metric}/{item.get('case_id')}: invalid score {score}")
    return judgments


def run_tag(limit_per_metric: int | None, run_id: str | None = None) -> str:
    limit_tag = "full" if limit_per_metric is None else f"limit-{limit_per_metric}"
    return f"{limit_tag}__{run_id}" if run_id else limit_tag


def job_cache_path(mode: str, metric: str, model_key: str, limit_per_metric: int | None, run_id: str | None = None) -> Path:
    return CACHE_DIR / mode / f"{metric}__{model_key}__{run_tag(limit_per_metric, run_id)}.json"


def read_cached_job(
    mode: str,
    metric: str,
    model_key: str,
    expected_ids: set[str],
    limit_per_metric: int | None,
    fingerprint: str,
    run_id: str | None,
) -> tuple[list[dict], dict] | None:
    path = job_cache_path(mode, metric, model_key, limit_per_metric, run_id)
    if not path.exists():
        return None
    try:
        data = read_json(path)
        if data.get("cache_schema_version") != CACHE_SCHEMA_VERSION:
            return None
        if data.get("metric_fingerprint") != fingerprint:
            return None
        return validate_judgments(metric, expected_ids, data), data.get("metadata", {})
    except Exception:
        return None


def write_cached_job(
    mode: str,
    metric: str,
    model_key: str,
    limit_per_metric: int | None,
    fingerprint: str,
    run_id: str | None,
    judgments: list[dict],
    metadata: dict,
) -> None:
    write_json(
        job_cache_path(mode, metric, model_key, limit_per_metric, run_id),
        {
            "cache_schema_version": CACHE_SCHEMA_VERSION,
            "metric_fingerprint": fingerprint,
            "mode": mode,
            "metric": metric,
            "model_key": model_key,
            "run_id": run_id,
            "metadata": metadata,
            "judgments": judgments,
        },
    )


def metric_result_path(mode: str, metric: str, limit_per_metric: int | None, run_id: str | None = None) -> Path:
    return METRIC_RESULT_DIR / mode / f"{metric}__{run_tag(limit_per_metric, run_id)}.json"


def write_metric_result(
    mode: str,
    metric: str,
    models: list[str],
    judgments: list[dict],
    metadata: dict,
    limit_per_metric: int | None,
    run_id: str | None = None,
    fingerprint: str | None = None,
) -> None:
    path = metric_result_path(mode, metric, limit_per_metric, run_id)
    existing_rows: list[dict] = []
    existing_models: list[str] = []
    existing_metadata: dict = {}
    if path.exists():
        existing = read_json(path)
        if fingerprint and existing.get("metric_fingerprint") != fingerprint:
            existing = {}
        existing_rows = existing.get("judgments", [])
        existing_models = existing.get("models", [])
        existing_metadata = existing.get("judge_metadata", {})
    replacing_models = set(models)
    merged_rows = [row for row in existing_rows if row.get("model_key") not in replacing_models]
    merged_rows.extend(judgments)
    merged_models = []
    for model_key in existing_models + models:
        if model_key not in merged_models and any(row.get("model_key") == model_key for row in merged_rows):
            merged_models.append(model_key)
    merged_metadata = {**existing_metadata, **metadata}
    write_json(
        path,
        {
            "mode": mode,
            "metric": metric,
            "models": merged_models,
            "run_id": run_id,
            "metric_fingerprint": fingerprint,
            "judge_metadata": merged_metadata,
            "judgments": sorted(merged_rows, key=lambda x: (x["case_id"], x["model_key"])),
        },
    )


def load_metric_results(mode: str, allowed_metrics: list[str], limit_per_metric: int | None, run_id: str | None = None) -> dict:
    items: list[dict] = []
    models: list[str] = []
    metadata: dict[str, dict] = {}
    metrics: list[str] = []
    for metric in allowed_metrics:
        path = metric_result_path(mode, metric, limit_per_metric, run_id)
        if not path.exists():
            continue
        data = read_json(path)
        metric_rows = data.get("judgments", [])
        if not metric_rows:
            continue
        metrics.append(metric)
        for model_key in data.get("models", []):
            if model_key not in models:
                models.append(model_key)
        metadata.update(data.get("judge_metadata", {}))
        items.extend(metric_rows)
    return {
        "mode": mode,
        "metrics": metrics,
        "models": models,
        "run_id": run_id,
        "judge_metadata": metadata,
        "judgments": sorted(items, key=lambda x: (x["metric"], x["case_id"], x["model_key"])),
    }


def run_multi_judge(
    mode: str,
    metrics: list[str],
    models: list[str],
    workers: int,
    timeout: int,
    limit_per_metric: int | None,
    chunk_size: int | None,
    run_id: str | None,
    cases_path: Path | None = None,
    output_stem: str | None = None,
    include_reference_examples: bool = False,
) -> dict:
    all_cases = load_cases(mode, cases_path)
    by_id = {case["case_id"]: case for case in all_cases}
    items: list[dict] = []
    metadata: dict[str, dict] = {}
    metric_items: dict[str, list[dict]] = {metric: [] for metric in metrics}
    metric_metadata: dict[str, dict] = {metric: {} for metric in metrics}

    def one_job(metric: str, model_key: str) -> tuple[str, str, list[dict], dict]:
        metric_cases = [case for case in all_cases if case.get("metric") == metric]
        if limit_per_metric:
            metric_cases = metric_cases[:limit_per_metric]
        if not metric_cases:
            print(f"SKIP {mode} {metric} {model_key}: no cases", flush=True)
            return metric, model_key, [], {"skipped": "no cases"}
        expected = {case["case_id"] for case in metric_cases}
        fingerprint = metric_fingerprint(mode, metric, metric_cases, limit_per_metric, include_reference_examples)
        cached = read_cached_job(mode, metric, model_key, expected, limit_per_metric, fingerprint, run_id)
        if cached:
            judgments, meta = cached
            print(f"CACHED {mode} {metric} {model_key}", flush=True)
            return metric, model_key, judgments, meta
        if chunk_size and len(metric_cases) > chunk_size:
            combined: list[dict] = []
            meta = {}
            for index in range(0, len(metric_cases), chunk_size):
                chunk = metric_cases[index : index + chunk_size]
                chunk_ids = {case["case_id"] for case in chunk}
                prompt = prompt_for(mode, metric, chunk, include_reference_examples)
                last_error: Exception | None = None
                for attempt in range(3):
                    try:
                        data = call_model(prompt, model_key, timeout)
                        break
                    except Exception as exc:
                        last_error = exc
                        if attempt == 2:
                            raise
                        time.sleep(2 * (attempt + 1))
                combined.extend(validate_judgments(metric, chunk_ids, data))
                meta[f"chunk_{index // chunk_size + 1}"] = data.get("_metadata", {})
                print(f"DONE-CHUNK {mode} {metric} {model_key} {index // chunk_size + 1}", flush=True)
            judgments = validate_judgments(metric, expected, {"judgments": combined})
            write_cached_job(mode, metric, model_key, limit_per_metric, fingerprint, run_id, judgments, meta)
            print(f"DONE {mode} {metric} {model_key}", flush=True)
            return metric, model_key, judgments, meta
        prompt = prompt_for(mode, metric, metric_cases, include_reference_examples)
        last_error: Exception | None = None
        for attempt in range(2):
            try:
                data = call_model(prompt, model_key, timeout)
                judgments = validate_judgments(metric, expected, data)
                meta = data.get("_metadata", {})
                write_cached_job(mode, metric, model_key, limit_per_metric, fingerprint, run_id, judgments, meta)
                print(f"DONE {mode} {metric} {model_key}", flush=True)
                return metric, model_key, judgments, meta
            except Exception as exc:
                last_error = exc
                time.sleep(4 + attempt * 8)
        raise RuntimeError(f"judge failed mode={mode} metric={metric} model={model_key}: {last_error}") from last_error

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, workers)) as executor:
        futures = {
            executor.submit(one_job, metric, model_key): (metric, model_key)
            for metric in metrics
            for model_key in models
        }
        for future in concurrent.futures.as_completed(futures):
            metric, model_key = futures[future]
            job_metric, job_model, judgments, meta = future.result()
            metadata[f"{job_model}:{job_metric}"] = meta
            metric_metadata[job_metric][f"{job_model}:{job_metric}"] = meta
            for judgment in judgments:
                case = by_id[judgment["case_id"]]
                score = float(judgment["score"])
                expected_score = intended_score(case)
                item = {
                    "case_id": judgment["case_id"],
                    "metric": job_metric,
                    "model_key": job_model,
                    "model_label": JUDGE_MODELS[job_model]["label"],
                    "provider": JUDGE_MODELS[job_model]["provider"],
                    "judge_score": score,
                    "intended_score": expected_score,
                    "agreement": score_match(score, expected_score, 0.05 if is_continuous_metric(job_metric) else 1e-9),
                    "passed_checks": judgment.get("passed_checks", []),
                    "minor_deductions": judgment.get("minor_deductions", []),
                    "major_deductions": judgment.get("major_deductions", []),
                    "score_reasoning": judgment.get("score_reasoning", ""),
                }
                items.append(item)
                metric_items[job_metric].append(item)

    for metric in metrics:
        if metric_items.get(metric):
            metric_models = [model for model in models if any(row["model_key"] == model for row in metric_items[metric])]
            metric_cases = [case for case in all_cases if case.get("metric") == metric]
            if limit_per_metric:
                metric_cases = metric_cases[:limit_per_metric]
            fingerprint = metric_fingerprint(mode, metric, metric_cases, limit_per_metric, include_reference_examples)
            write_metric_result(
                mode,
                metric,
                metric_models,
                metric_items[metric],
                metric_metadata[metric],
                limit_per_metric,
                run_id,
                fingerprint,
            )

    result = load_metric_results(mode, metrics, limit_per_metric, run_id)
    if not result["judgments"]:
        result = {
            "mode": mode,
            "metrics": metrics,
            "models": models,
            "judge_metadata": metadata,
            "judgments": sorted(items, key=lambda x: (x["metric"], x["case_id"], x["model_key"])),
        }
    stem = output_stem or f"multi-model-{mode}"
    out_path = OUT_DIR / f"{stem}-judgments.json"
    write_json(out_path, result)
    render_html(mode, all_cases, result, OUT_DIR / f"{stem}-judges.html")
    return result


def esc(value: object) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def render_markdownish(value: object) -> str:
    text = "" if value is None else str(value).strip()
    if not text:
        return ""
    text = esc(text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    lines = [line.strip() for line in text.splitlines()]
    return "".join(f"<p>{line}</p>" for line in lines if line)


def plain_widget_text(value: object) -> str:
    text = "" if value is None else str(value).strip()
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = text.replace("“", '"').replace("”", '"')
    return text


def split_widget_parts(text: str) -> dict[str, object]:
    text = plain_widget_text(text)
    title = ""
    title_match = re.search(r'title[:\s]+["]?([^".]+)["]?', text, re.I)
    if title_match:
        title = title_match.group(1).strip()
    selected = ""
    selected_match = re.search(r"Selected state[:\s]+(.+?)(?:\.|Rows|Cards|CTA|Trạng thái|$)", text, re.I)
    if selected_match:
        selected = selected_match.group(1).strip(" .")
    rows: list[str] = []
    rows_match = re.search(r"(?:Rows|Cards|Các rows|Cards gồm|Rows gồm|Cards hiển thị)\s+(?:gồm|có|hiển thị)?\s*[:：]?\s*(.+?)(?:CTA|Trạng thái|$)", text, re.I)
    if rows_match:
        raw_rows = rows_match.group(1).strip(" .")
        rows = [item.strip(" .") for item in re.split(r",| và |;", raw_rows) if item.strip(" .")]
    cta = ""
    cta_match = re.search(r'CTA(?: chính)?(?: là| chính là)?\s*["]?([^".,]+)["]?', text, re.I)
    if cta_match:
        cta = cta_match.group(1).strip()
    status = ""
    status_match = re.search(r"Trạng thái(?: hiển thị| ghi| là)?\s*[:：]?\s*['\"]?([^'.\"]+)", text, re.I)
    if status_match:
        status = status_match.group(1).strip()
    return {"title": title, "selected": selected, "rows": rows[:6], "cta": cta, "status": status}


def widget_kind(title: str, text: str) -> str:
    raw = plain_widget_text(f"{title} {text}").lower()
    if "vinfast" in raw or "vf" in raw or "lăn bánh" in raw or "đặt cọc" in raw:
        return "VinFast"
    if "vinmec" in raw or "gói khám" in raw or "tư vấn" in raw:
        return "Vinmec"
    if "vinpearl" in raw or "safari" in raw or "phú quốc" in raw or "nha trang" in raw or "vé" in raw or "phòng" in raw:
        return "Vinpearl"
    return "Widget"


def render_widget_mock(value: object) -> str:
    if isinstance(value, dict):
        title = plain_widget_text(value.get("title") or value.get("widget_type") or "Widget")
        selected = value.get("selected_values") or value.get("selected_state") or {}
        rows = value.get("rows") or value.get("cards") or value.get("items") or []
        cta = value.get("primary_cta") or value.get("cta") or ""
        status = value.get("status") or ""
    else:
        text = plain_widget_text(value)
        parts = split_widget_parts(text)
        title = str(parts["title"] or "Widget")
        selected = parts["selected"]
        rows = parts["rows"]
        cta = parts["cta"]
        status = parts["status"]
    kind = widget_kind(title, str(value))
    selected_html = ""
    if selected:
        if isinstance(selected, dict):
            chips = [f"<span>{esc(k)}: {esc(v)}</span>" for k, v in selected.items()]
        else:
            chips = [f"<span>{esc(plain_widget_text(item))}</span>" for item in re.split(r",|;", str(selected)) if item.strip()]
        selected_html = f"<div class='widget-chips'>{''.join(chips[:5])}</div>"
    row_html = ""
    if isinstance(rows, list) and rows:
        row_items = []
        for row in rows[:6]:
            if isinstance(row, dict):
                label = row.get("label") or row.get("name") or row.get("title") or "Mục"
                val = row.get("value") or row.get("price") or row.get("status") or ""
                row_items.append(f"<li><span>{esc(plain_widget_text(label))}</span><strong>{esc(plain_widget_text(val))}</strong></li>")
            else:
                row_items.append(f"<li><span>{esc(plain_widget_text(row))}</span></li>")
        row_html = f"<ul class='widget-rows'>{''.join(row_items)}</ul>"
    status_html = f"<span class='widget-status'>{esc(status)}</span>" if status else ""
    cta_html = f"<button class='widget-cta' type='button'>{esc(cta)}</button>" if cta else ""
    return f"""
    <div class="widget-mock">
      <div class="widget-top"><span>{esc(kind)}</span>{status_html}</div>
      <div class="widget-title">{esc(title)}</div>
      {selected_html}
      {row_html}
      {cta_html}
    </div>
    """


def render_reasoning_section(title: str, items: object, icon: str, class_name: str) -> str:
    if not isinstance(items, list) or not items:
        return ""
    lis = "".join(
        f"<li><span class='reason-icon'>{icon}</span><div>{render_markdownish(item)}</div></li>"
        for item in items
    )
    return f"<section class='checklist-section {class_name}'><h4>{title}</h4><ul class='reason-list'>{lis}</ul></section>"


def render_structured_reasoning(row: dict) -> str:
    return f"""
    <div class="score-line">{render_markdownish(row.get("score_reasoning"))}</div>
    <div class="reasoning-compact">
      {render_reasoning_section("Pass", row.get("passed_checks"), "✓", "pass")}
      {render_reasoning_section("Minor bị trừ", row.get("minor_deductions"), "⚠", "minor")}
      {render_reasoning_section("Major bị trừ", row.get("major_deductions"), "×", "major")}
    </div>
    """


def summarize_consensus(rows: list[dict]) -> tuple[str, int]:
    scores = [str(row["judge_score"]) for row in rows]
    if not scores:
        return "", 0
    score, count = Counter(scores).most_common(1)[0]
    return score, count


def render_case_body(case: dict, mode: str) -> str:
    if mode == "single":
        widget = widget_for_judge(case.get("widgets"))
        widget_html = ""
        if widget not in (None, {}, []):
            widget_html = render_widget_mock(widget)
        response = case.get("response") if isinstance(case.get("response"), dict) else {}
        answer = case.get("answer", response.get("text"))
        return f"""
        <div class="qa">
          <div class="label">Q</div>{render_markdownish(case.get("user_question"))}
          <div class="label">A</div>{render_markdownish(answer)}
          {widget_html}
        </div>
        """
    turn_html = []
    for turn in case.get("turns", []):
        if turn.get("role") == "widget":
            widget_html = render_widget_mock(turn.get("text", turn.get("content")))
            if turn_html:
                turn_html[-1] = turn_html[-1].replace("</div>", widget_html + "</div>", 1)
            else:
                turn_html.append(f"<div class='turn assistant'>{widget_html}</div>")
            continue
        content = turn.get("text", turn.get("content", ""))
        turn_html.append(
            f"<div class='turn {esc(turn.get('role'))}'><b>{esc(turn.get('role')).upper()}</b>{render_markdownish(content)}</div>"
        )
    return "<div class='qa'>" + "".join(turn_html) + "</div>"


def section_between(text: str, start_heading: str, stop_pattern: str = r"\n## ") -> str:
    match = re.search(rf"^##\s+{re.escape(start_heading)}\s*$", text, re.M)
    if not match:
        return ""
    start = match.end()
    stop = re.search(stop_pattern, text[start:], re.M)
    end = start + stop.start() if stop else len(text)
    return text[start:end].strip()


def metric_description(text: str) -> str:
    body = re.sub(r"^# .*$", "", text, count=1, flags=re.M).strip()
    stop = re.search(r"\n## ", body)
    return body[: stop.start()].strip() if stop else body


def render_doc_markdown(text: str) -> str:
    lines = [line.rstrip() for line in text.strip().splitlines()]
    html_blocks: list[str] = []
    list_items: list[str] = []

    def flush_list() -> None:
        if list_items:
            html_blocks.append("<ul>" + "".join(list_items) + "</ul>")
            list_items.clear()

    for line in lines:
        stripped = line.strip()
        if not stripped:
            flush_list()
            continue
        if stripped.startswith("- "):
            content = stripped[2:].strip()
            score_match = re.match(r"`?([01](?:\.25|\.5|\.75)?)`?\s*:\s*(.+)", content)
            if score_match:
                flush_list()
                html_blocks.append(
                    "<div class='score-rule'>"
                    f"<span>{esc(score_match.group(1))}</span>"
                    f"<div>{render_markdownish(score_match.group(2))}</div>"
                    "</div>"
                )
                continue
            list_items.append(f"<li>{render_markdownish(content)}</li>")
            continue
        flush_list()
        if re.match(r"^\d+\.\s+", stripped):
            stripped = re.sub(r"^\d+\.\s+", "", stripped)
            html_blocks.append(f"<p class='step-line'>{render_markdownish(stripped)}</p>")
        else:
            html_blocks.append(render_markdownish(stripped))
    flush_list()
    return "".join(html_blocks)


def render_metric_rubric_panels(metrics: list[str]) -> str:
    panels = []
    for metric in metrics:
        rubric = load_metric_rubric(metric)
        description = metric_description(rubric)
        steps = section_between(rubric, "Step đánh giá")
        scale = section_between(rubric, "Thang điểm")
        panels.append(
            f"""
            <section class="metric-rubric" data-rubric="{esc(metric)}">
              <div class="rubric-title">
                <span>Metric rubric</span>
                <h2>{esc(metric)}</h2>
              </div>
              <div class="rubric-grid">
                <div class="rubric-card">
                  <h3>Description</h3>
                  {render_doc_markdown(description)}
                </div>
                <div class="rubric-card">
                  <h3>Step đánh giá</h3>
                  {render_doc_markdown(steps)}
                </div>
                <div class="rubric-card rubric-scale">
                  <h3>Rubric / thang điểm</h3>
                  {render_doc_markdown(scale)}
                </div>
              </div>
            </section>
            """
        )
    return "".join(panels)


def render_html(mode: str, cases: list[dict], data: dict, path: Path) -> None:
    by_case_model: dict[str, list[dict]] = {}
    for item in data["judgments"]:
        by_case_model.setdefault(item["case_id"], []).append(item)
    rows = []
    selected_metrics = data["metrics"]
    selected_models = data["models"]
    for case in cases:
        if case.get("metric") not in selected_metrics:
            continue
        model_rows = sorted(by_case_model.get(case["case_id"], []), key=lambda x: selected_models.index(x["model_key"]))
        if not model_rows:
            continue
        consensus, consensus_count = summarize_consensus(model_rows)
        reasoning_blocks = []
        for row in model_rows:
            reasoning_blocks.append(
                f"<details><summary>{esc(row['model_label'])}: {esc(row['judge_score'])}</summary>"
                f"{render_structured_reasoning(row)}</details>"
            )
        rows.append(
            f"""
            <tr data-metric="{esc(case.get('metric'))}" data-score="{esc(score_key(intended_score(case)))}">
              <td class="case-id"><b>{esc(case['case_id'])}</b><span>{esc(case.get('metric'))}</span></td>
              <td><b>{esc(score_key(intended_score(case)))}</b></td>
              <td><b>{esc(consensus)}</b><span>{consensus_count}/{len(model_rows)} models</span></td>
              <td class="qa-cell">{render_case_body(case, mode)}</td>
              <td class="reasoning">{''.join(reasoning_blocks)}</td>
            </tr>
            """
        )
    tabs = "<button data-tab='__all'>All metrics</button>" + "".join(
        f"<button data-tab='{esc(metric)}'>{esc(metric)}</button>" for metric in selected_metrics
    )
    rubric_panels = render_metric_rubric_panels(selected_metrics)
    available_scores = [score_key(item["intended_score"]) for item in data["judgments"]]
    first_score = available_scores[0] if available_scores else "0"
    unique_scores = sorted(set(available_scores), key=lambda value: float(value))
    score_tabs = "".join(f"<button data-score='{esc(score)}'>{esc(score)}</button>" for score in unique_scores)
    totals = []
    for model_key in selected_models:
        totals.append(
            f"<div class='model-total' data-model-total='{esc(model_key)}'>"
            f"<b>{esc(JUDGE_MODELS[model_key]['label'])}</b><span>0/0</span></div>"
        )
    judgment_stats = [
        {"metric": item["metric"], "model": item["model_key"], "agreement": bool(item["agreement"])}
        for item in data["judgments"]
    ]
    html_text = f"""<!doctype html><html><head><meta charset="utf-8"><title>Multi-model judges</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#f6f7fb;color:#111827;font-family:Inter,ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}}main{{padding:24px;max-width:1800px;margin:auto}}h1{{margin:0 0 8px;font-size:28px}}.muted{{color:#64748b}}.tabs,.scores,.totals{{display:flex;gap:10px;flex-wrap:wrap;margin:18px 0}}button{{border:1px solid #d8e0ef;background:white;border-radius:10px;padding:10px 14px;font-weight:800;cursor:pointer}}button.active{{background:#111827;color:white;border-color:#111827}}.totals div{{display:flex;gap:12px;align-items:center;border:1px solid #d8e0ef;background:white;border-radius:12px;padding:10px 14px}}.totals span{{color:#64748b;font-size:13px}}.metric-rubric{{display:none;background:white;border:1px solid #d8e0ef;border-radius:16px;padding:18px;margin:14px 0 18px;box-shadow:0 8px 22px rgba(15,23,42,.05)}}.metric-rubric.active{{display:block}}.rubric-title span{{display:block;color:#64748b;font-size:11px;font-weight:850;letter-spacing:.08em;text-transform:uppercase}}.rubric-title h2{{margin:2px 0 14px;font-size:22px}}.rubric-grid{{display:grid;grid-template-columns:1fr 1.2fr 1.4fr;gap:12px}}.rubric-card{{border:1px solid #e5eaf3;border-radius:12px;background:#fbfcff;padding:12px 14px}}.rubric-card h3{{margin:0 0 8px;font-size:13px;text-transform:uppercase;letter-spacing:.06em;color:#475569}}.rubric-card p,.rubric-card li{{font-size:13px;line-height:1.5;color:#263244}}.rubric-card p{{margin:0 0 7px}}.rubric-card ul{{margin:0 0 8px 18px;padding:0}}.rubric-scale code{{font-weight:800;color:#1d4ed8}}.panel{{background:white;border:1px solid #d8e0ef;border-radius:16px;overflow:auto;box-shadow:0 10px 28px rgba(15,23,42,.06)}}table{{border-collapse:collapse;width:100%;min-width:1400px}}th,td{{border-AItom:1px solid #e5eaf3;vertical-align:top;padding:12px;text-align:left}}th{{font-size:12px;text-transform:uppercase;letter-spacing:.08em;color:#64748b;background:#f8fafc}}td.ok{{background:#eefbf3}}td.bad{{background:#fff1f2}}td span{{display:block;margin-top:3px;color:#64748b;font-size:12px}}.case-id{{min-width:180px}}.qa-cell{{min-width:520px;max-width:760px}}.qa p{{margin:0 0 8px;line-height:1.5}}.label{{display:inline-flex;align-items:center;justify-content:center;width:24px;height:24px;border-radius:7px;background:#eef2ff;color:#3730a3;font-weight:900;margin:8px 0 4px}}.turn{{border:1px solid #e5eaf3;border-radius:12px;padding:10px 12px;margin-AItom:10px;background:#fcfcfd}}.turn b{{display:block;margin-AItom:6px;color:#475569;font-size:11px;letter-spacing:.08em}}.turn.user{{background:#f8fafc}}.turn.widget,.widget{{background:#f0fdf4;border-color:#bbf7d0}}.widget{{border-radius:12px;padding:10px;margin-top:10px}}pre{{white-space:pre-wrap;font-size:12px;line-height:1.45;margin:8px 0 0}}.reasoning{{min-width:480px;max-width:680px}}details{{border:1px solid #e5eaf3;border-radius:9px;padding:8px 10px;margin-AItom:8px;background:#fff}}summary{{font-size:14px;font-weight:800;line-height:1.25;cursor:pointer}}details p{{margin:0;line-height:1.42}}code{{background:#eef2ff;border-radius:4px;padding:1px 4px}}.score-line{{font-size:12.5px;font-weight:600;color:#475569;margin:8px 0 10px;line-height:1.45}}.reasoning-compact{{display:grid;gap:9px}}.checklist-section{{padding:0}}.checklist-section h4{{margin:0 0 4px;font-size:10px;font-weight:850;text-transform:uppercase;letter-spacing:.08em;color:#64748b}}.reason-list{{list-style:none;margin:0;padding:0}}.reason-list li{{display:grid;grid-template-columns:18px 1fr;gap:6px;margin:4px 0;font-size:13.5px;line-height:1.42;color:#111827}}.reason-icon{{font-size:13px;font-weight:900;text-align:center;line-height:1.45}}.pass .reason-icon{{color:#16a34a}}.minor .reason-icon{{color:#ca8a04}}.major .reason-icon{{color:#dc2626}}@media(max-width:1200px){{.rubric-grid{{grid-template-columns:1fr}}}}
</style>
<style>
.turn{{border-radius:10px;padding:8px 10px;margin-AItom:8px}}
.turn b{{margin-AItom:4px;font-size:10px}}
.turn.user{{background:#f8fafc;color:#1e40af;border-color:#c7d2fe}}
.turn.assistant{{background:#fff;color:#111827;border-color:#e5eaf3}}
.qa-cell{{min-width:480px;max-width:680px}}
.qa p{{margin:0 0 6px;line-height:1.42;font-size:14px}}
.widget-inline{{margin-top:8px;border:1px solid #bbf7d0;background:#f0fdf4;border-radius:9px;padding:8px 10px;color:#14532d}}
.widget-inline b{{display:block;margin:0 0 4px;color:#166534;font-size:10px;text-transform:uppercase;letter-spacing:.08em}}
.widget-inline p{{font-size:13px;line-height:1.4;margin:0 0 4px}}
.widget-inline pre{{font-size:11px;line-height:1.35;margin:6px 0 0}}
.widget-mock{{margin-top:8px;border:1px solid #d7dee8;border-radius:12px;background:#fff;box-shadow:0 8px 20px rgba(15,23,42,.06);overflow:hidden}}
.widget-top{{display:flex;justify-content:space-between;align-items:center;padding:8px 10px;background:#f8fafc;border-AItom:1px solid #e5eaf3}}
.widget-top>span{{font-size:10px;font-weight:900;letter-spacing:.08em;text-transform:uppercase;color:#64748b}}
.widget-status{{font-size:11px;font-weight:800;color:#166534;background:#dcfce7;border:1px solid #bbf7d0;border-radius:999px;padding:2px 7px}}
.widget-title{{padding:10px 10px 6px;font-size:15px;font-weight:850;color:#0f172a}}
.widget-chips{{display:flex;gap:6px;flex-wrap:wrap;padding:0 10px 8px}}
.widget-chips span{{font-size:11px;font-weight:700;color:#334155;background:#f1f5f9;border:1px solid #e2e8f0;border-radius:999px;padding:3px 7px}}
.widget-rows{{list-style:none;margin:0 10px 10px;padding:0;border:1px solid #eef2f6;border-radius:9px;overflow:hidden}}
.widget-rows li{{display:flex;justify-content:space-between;gap:12px;padding:7px 9px;border-AItom:1px solid #eef2f6;font-size:13px;color:#334155;background:#fff}}
.widget-rows li:last-child{{border-AItom:0}}
.widget-rows li span{{display:block;margin:0;color:#334155;font-size:13px}}
.widget-rows strong{{color:#111827}}
.widget-cta{{margin:0 10px 10px;width:calc(100% - 20px);border:0;background:#111827;color:#fff;border-radius:9px;padding:8px 10px;font-size:13px;font-weight:850}}
.reasoning-head{{display:flex;align-items:center;justify-content:space-between;gap:10px}}
.show-all{{padding:5px 9px;border-radius:8px;font-size:11px;letter-spacing:0;text-transform:none}}
.rubric-grid{{align-items:start}}
.rubric-card{{background:#fff}}
.rubric-card code{{background:#f1f5f9;color:#334155;border:1px solid #e2e8f0;font-weight:750}}
.rubric-scale ul{{list-style:none;margin:0;padding:0}}
.score-rule{{display:grid;grid-template-columns:48px 1fr;gap:10px;align-items:start;padding:8px 0;border-AItom:1px solid #eef2f6}}
.score-rule:last-child{{border-AItom:0}}
.score-rule>span{{display:inline-flex;align-items:center;justify-content:center;min-height:26px;border-radius:8px;background:#eef2ff;color:#3730a3;font-size:12px;font-weight:900}}
.score-rule p{{margin:0;font-size:13px;line-height:1.45;color:#263244}}
</style></head><body><main>
<h1>Multi-model judges: {esc(mode)}</h1>
<div class="muted">Cùng một bộ case/rubric, chấm bởi Opus, Sonnet, Haiku, GPT 5.5, GPT 5.4, GPT 5.4 mini.</div>
<div class="totals">{''.join(totals)}</div>
<div class="tabs">{tabs}</div>
{rubric_panels}
<div class="scores">{score_tabs}</div>
<div class="panel"><table><thead><tr><th>Case</th><th>Intended</th><th>Consensus</th><th>Q&A</th><th><div class="reasoning-head"><span>Reasoning</span><button class="show-all" id="toggleReasoning" type="button">Show All</button></div></th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<script>
let m="__all",s={json.dumps(first_score)};
let reasoningOpen=false;
const stats={json.dumps(judgment_stats, ensure_ascii=False)};
function metricMatches(metric){{return m==="__all"||metric===m;}}
function visibleRows(){{return [...document.querySelectorAll('tbody tr')].filter(r=>metricMatches(r.dataset.metric)&&r.dataset.score===s);}}
function syncTotals(){{document.querySelectorAll('[data-model-total]').forEach(el=>{{const model=el.dataset.modelTotal;const rows=stats.filter(x=>x.model===model&&metricMatches(x.metric));const ok=rows.filter(x=>x.agreement).length;const pct=rows.length?Math.round(ok*1000/rows.length)/10:0;el.querySelector('span').textContent=`${{ok}}/${{rows.length}} · ${{pct}}%`;}});}}
function syncReasoning(){{visibleRows().forEach(r=>r.querySelectorAll('details').forEach(d=>d.open=reasoningOpen));document.getElementById('toggleReasoning').textContent=reasoningOpen?'Hide All':'Show All';}}
function apply(){{document.querySelectorAll('[data-tab]').forEach(b=>b.classList.toggle('active',b.dataset.tab===m));document.querySelectorAll('[data-rubric]').forEach(p=>p.classList.toggle('active',m!=="__all"&&p.dataset.rubric===m));document.querySelectorAll('[data-score]').forEach(b=>b.classList.toggle('active',b.dataset.score===s));document.querySelectorAll('tbody tr').forEach(r=>r.style.display=(metricMatches(r.dataset.metric)&&r.dataset.score===s)?'':'none');syncTotals();syncReasoning();}}
document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>{{m=b.dataset.tab;apply();}});
document.querySelectorAll('[data-score]').forEach(b=>b.onclick=()=>{{s=b.dataset.score;apply();}});
document.getElementById('toggleReasoning').onclick=()=>{{reasoningOpen=!reasoningOpen;syncReasoning();}};
apply();
</script></main></body></html>"""
    path.write_text(html_text, encoding="utf-8")


def parse_list(value: str, allowed: list[str]) -> list[str]:
    if value == "all":
        return allowed
    items = [item.strip() for item in value.split(",") if item.strip()]
    unknown = [item for item in items if item not in allowed]
    if unknown:
        raise SystemExit(f"Unknown value(s): {unknown}. Allowed: {allowed}")
    return items


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["single", "multi"], required=True)
    parser.add_argument("--metrics", default="all")
    parser.add_argument("--models", default="all")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--timeout", type=int, default=1200)
    parser.add_argument("--limit-per-metric", type=int)
    parser.add_argument("--chunk-size", type=int)
    parser.add_argument("--run-id", help="Optional independent run id for repeatability checks without reusing the default cache.")
    parser.add_argument("--cases-path", type=Path, help="Optional case JSON path for holdout or ad-hoc validation.")
    parser.add_argument("--output-stem", help="Optional output stem under metric-builder-v2, e.g. multi-model-single-holdout.")
    parser.add_argument("--include-reference-examples", action="store_true", help="Include reference.json examples in judge prompt. Default sends only general anchors/schema.")
    args = parser.parse_args()

    metric_choices = SINGLE_METRICS if args.mode == "single" else MULTI_METRICS
    metrics = parse_list(args.metrics, metric_choices)
    models = parse_list(args.models, list(JUDGE_MODELS))
    result = run_multi_judge(
        args.mode,
        metrics,
        models,
        args.workers,
        args.timeout,
        args.limit_per_metric,
        args.chunk_size,
        args.run_id,
        args.cases_path,
        args.output_stem,
        args.include_reference_examples,
    )
    stem = args.output_stem or f"multi-model-{args.mode}"
    out_json = OUT_DIR / f"{stem}-judgments.json"
    out_html = OUT_DIR / f"{stem}-judges.html"
    print(f"Wrote {out_json}")
    print(f"Wrote {out_html}")
    for model_key in models:
        rows = [item for item in result["judgments"] if item["model_key"] == model_key]
        agreed = sum(1 for item in rows if item["agreement"])
        print(f"{JUDGE_MODELS[model_key]['label']}: {agreed}/{len(rows)}")


if __name__ == "__main__":
    main()
