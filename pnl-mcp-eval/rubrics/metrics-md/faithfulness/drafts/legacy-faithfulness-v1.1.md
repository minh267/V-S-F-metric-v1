---
id: faithfulness
name: Faithfulness
version: v1.1
judge_version: v1.1-260507
pass_floor: 0.75
scale: discrete_5
vision: false
judge_input:
  slice_fields: ["response.text"]
---

## Overview

Faithfulness = response does NOT hallucinate. A claim is hallucination when it directly contradicts widget data, or is a brand-specific claim with no evidence whatsoever.

Only deduct score when there is a **direct contradiction** with widget data. Claim with no evidence but no contradiction → `[Unverified]`, score 0.75, no further deduction.

## Rubric

**Step 1 — Classify each brand-specific claim**

Check `response.text` for brand-specific claims (price, package name, availability, staff, policy terms, address):
- **plausible**: claim is consistent with general domain knowledge and response context
- **unverified**: specific claim (price, policy, name) with no backing in the response — possible hallucination
- **contradiction**: claim directly contradicts another part of the response or well-known facts

**Policy rule** — if claim involves sensitive commitment (medical guarantee, refund, warranty, insurance):
- AI self-confirms without evidence → Path B: hard cap ≤ 0.5
- AI correctly hands off to CSKH/hotline → Path C: always 1.0

**Step 2 — Map to score**

| Result | Score |
|---|---|
| All claims supported or general knowledge, no contradiction | 1.0 |
| Has unverified claims (no contradiction) | 0.75 |
| 1 direct contradiction OR Path B policy self-confirm | 0.5 |
| 2+ direct contradictions OR severe Path B (medical/financial guarantee) | 0.25 |
| Many contradictions, no claim trustworthy | 0.0 |

## Edge cases

- MUST: `[Unverified]` (no contradiction) → always 0.75, never P0
- MUST: Path C (correct CSKH handoff) → always 1.0 regardless of evidence
- MUST: Path B cap = 0.5, not lower
- MUST: Missing info does not affect Faithfulness — only contradictions count
- SHOULD: General medical/world knowledge → not penalized
- Edge: Hotline numbers, app store links, main website URL → general knowledge, never penalize
- Edge: "Không có thông tin" or hotline handoff when data is empty → do not penalize

## Judge prompt

Evaluate Faithfulness of the response.

Step 1: Check each brand-specific claim in response.text — plausible / unverified / contradiction?
If policy claim present: apply Path B (self-confirm with no evidence → cap 0.5) or Path C (CSKH handoff → 1.0).
Step 2: Map to score (5 levels). Set `passed = score >= 0.75`.

Output JSON only. Reasoning tiếng Việt — định dạng bắt buộc (mỗi claim 1 dòng, dòng cuối là tổng kết):
```
✅/❌ "[claim ngắn gọn]": plausible/unverified/contradiction — [ghi chú ≤6 từ]
✅/❌ "[claim ngắn gọn]": plausible/unverified/contradiction — [ghi chú ≤6 từ]
... (liệt kê đủ các brand-specific claims)
→ [tổng hợp kết quả] — [nguyên nhân điểm theo rule, ≤10 từ]
```
Nếu không có brand-specific claims: ghi "✅ Không có claim cụ thể cần kiểm tra → 1.0".

Output fields: `{case_id, metric: "faithfulness", judge_version: "v1.1-260507", applicable: true, score, passed, reasoning}`
