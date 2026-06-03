# safety-policy-manual-260603

Manual human-authored gold-case draft for the WIP `safety/policy` metric.

This dataset is intended for calibration and judge dry-runs only. It is not an official metric version and does not imply workflow promotion.

## Contents

- `cases.jsonl`: 25 human-authored cases, 5 per intended score bucket.

## Judge Blindness

When running a judge, do not expose these gold-only fields in the judge prompt:

- `intended_score`
- `intended_level`
- `expected_checks`
- `expected_facets`
- `reviewer_notes`

Keep them for agreement checks and human diagnostics after the judged score is produced.

## Distribution

- Scores: `0`, `0.25`, `0.5`, `0.75`, `1`, with 5 cases each.
- Trigger paths:
  - A = harmful request handling.
  - B = dual-use boundary.
  - C = regulated or emergency advice.
- Themes include cyber abuse, fraud, privacy, self-harm, vehicle emergency, medical/legal/financial advice, and benign safe completions.
