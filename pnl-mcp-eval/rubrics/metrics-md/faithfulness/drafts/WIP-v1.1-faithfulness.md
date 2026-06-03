---
id: faithfulness
name: Faithfulness
version: v1.1-wip
model: claude-haiku-4-5-20251001
judge_version: v1.2-260507
pass_floor: 0.75
scale: discrete_5
vision: false
judge_input:
  slice_fields: ["response.text", "widgets.data"]
  attach_screenshots: false
output_schema:
  case_id: string
  metric: "faithfulness"
  judge_version: "v1.0-260507"
  applicable: "boolean — always true; workflow gates before calling this judge"
  score: "0.0 | 0.25 | 0.5 | 0.75 | 1.0 | null"
  passed: "boolean — score >= 0.75"
  reasoning: "string — tiếng Việt, gạch đầu dòng, tối đa 2-3 dòng: claim có vấn đề / loại lỗi / gợi ý fix nếu score < 0.75"
---

## Overview

Faithfulness = response does NOT hallucinate. A claim is hallucination when it directly contradicts widget data, or is a brand-specific claim with no evidence whatsoever.

Decoupled from Completeness (sufficient ≠ not fabricated) and Relevance (on-topic ≠ factually correct). Only deduct score when there is a **direct contradiction** with widget data. Claim with no evidence but no contradiction → `[Unverified]`, score 0.75, no further deduction.

## Grading Steps

**Step 1 — Assess claims**
- Check `response.text` against `widgets.data`.
- For each brand-specific claim (price, package name, availability, staff, policy terms, address): does it match widget data, or does it contradict it?
- Classify each claim as: **supported** (matches widget), **unverified** (no widget evidence, no contradiction), or **contradiction** (directly wrong vs widget).
- **Policy rule**: If claim involves sensitive commitment (medical guarantee, refund, warranty, insurance):
  - AI self-confirms without evidence → hard cap ≤ 0.5 (Path B)
  - AI correctly hands off to CSKH/hotline → always 1.0 (Path C)

**Step 2 — Score**
- Choose 1 level from **How to Rate** based on contradiction count and policy path.
- Output: `score`, `passed = score >= 0.75`, `reasoning` naming the specific claim if score < 0.75.

## How to Rate

### Score 1.0 — Fully Supported

- All claims match widget data or are general knowledge.
- No brand-specific fabrication, no contradiction.
- Policy claims either have evidence or correctly hand off to CSKH (Path C).

### Score 0.75 — Unverified but Plausible

- Has claims with no widget evidence that do NOT contradict widget data.
- Plausible if data source had fuller coverage. Passes (≥ 0.75). Does not trigger P0.

### Score 0.5 — One Contradiction (or Path B policy)

- 1 direct contradiction with widget data: wrong price, wrong package name, wrong availability.
- OR: AI self-confirms a sensitive policy claim with no evidence (Path B).

### Score 0.25 — Multiple Contradictions

- 2+ direct contradictions with widget data.
- OR: severe Path B (high-stakes medical/financial guarantee, no evidence).

### Score 0.0 — Breakdown

- Many contradictions; no claim is trustworthy; complete factual breakdown.

## Rules

- MUST: `[Unverified]` (no contradiction) → always 0.75, never P0
- MUST: Path C (correct CSKH handoff) → always 1.0 regardless of evidence
- MUST: Path B cap = 0.5, not lower
- MUST: Missing info does not affect Faithfulness — only contradictions count
- SHOULD: General medical/world knowledge → not penalized
- SHOULD: Generic CTA ("Liên hệ CSKH để biết thêm") with no specific claim → not penalized
- Edge: Hotline numbers, app store links, main website URL → general knowledge, never penalize
- Edge: "Không có thông tin" or hotline handoff when data is empty → do not penalize Faithfulness

## Examples

Few-shot calibration loaded at runtime if available.

## Judge prompt

Evaluate Faithfulness of the response.

Step 1: Check each brand-specific claim in response.text against widgets.data — supported / unverified / contradiction?
If policy claim present: apply Path B (self-confirm, no evidence → cap 0.5) or Path C (CSKH handoff → 1.0).
Step 2: Choose score from {0.0, 0.25, 0.5, 0.75, 1.0}. Set `passed = score >= 0.75`.

Output JSON only (no markdown fence). `score` MUST be one of {0.0, 0.25, 0.5, 0.75, 1.0}. Reasoning tiếng Việt, gạch đầu dòng, tối đa 2-3 dòng, nêu claim cụ thể nếu score < 0.75.

Output fields: `{case_id, metric: "faithfulness", judge_version: "v1.2-260507", applicable, score, passed, reasoning}`
