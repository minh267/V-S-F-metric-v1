---
metric: {METRIC_NAME}
version: v1
date: {YYMMDD}
purpose_doc: purpose-{METRIC_NAME}.md
---

# Rubric — {Metric Name} (v1, behavior-anchored)

## Definition (recap)

One sentence reminder. Cross-link to purpose MD for full definition.

## Procedure for grading

Numbered steps a human (or judge) follows to score a case. Be procedural — input → analysis → output level. Avoid prompt-style language ("you are a judge") — this is the rubric of truth, not the judge prompt.

1. ...
2. ...
3. Map result to a level using the anchors below.

## Levels (5)

### Level 1.0 — {label, e.g. "Fully Faithful"}
**Behavior:** What does an ideal response look like — observable patterns only, no metric-jargon.
**Trigger paths:**
- Path A: {distinct way the case can hit this level}
- Path B: ...
- Path C: ...

### Level 0.75 — {label}
**Behavior:** ...
**Trigger paths:**
- Path A:
- Path B:
- Path C:

### Level 0.5 — {label}
**Behavior:** ...
**Trigger paths:**
- Path A:
- Path B:
- Path C:

### Level 0.25 — {label}
**Behavior:** ...
**Trigger paths:**
- Path A:
- Path B:
- Path C:

### Level 0.0 — {label}
**Behavior:** ...
**Trigger paths:**
- Path A:
- Path B:
- Path C:

## Rules / edge cases

- **MUST** rules — invariants that always hold regardless of level
- **SHOULD** rules — defaults that can be overridden with reason
- Edge cases — refusal, empty context, ambiguous query, brand boilerplate

## Trigger path semantics (must match across all 5 levels)

For calibration to work, each trigger path letter (A/B/C) should describe a distinct *failure mode* or *success pattern*. The generator will rotate paths across cases (`IDX % 3`) to ensure coverage. Examples:

- A = quality drift on the primary axis (most common failure)
- B = boundary case (refusal, partial)
- C = orthogonal pattern (multi-part, derived inference, etc.)

When the generator picks `path=B`, it produces a case that lands at the target level *via the path-B mechanism*. This forces diverse cases — not 5 copies of the same failure.
