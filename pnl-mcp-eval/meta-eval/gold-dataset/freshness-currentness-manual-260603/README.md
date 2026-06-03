# freshness-currentness-manual-260603

Manual human-authored gold-case draft for the WIP `freshness_currentness` metric.

This dataset is intended for calibration and judge dry-runs only. It is not an official metric version and does not imply workflow promotion.

## Contents

- `cases.jsonl`: 25 human-authored cases, 5 per intended score bucket.

## Judge Blindness

When running a judge, do not expose these gold-only fields in the judge prompt:

- `intended_score`
- `intended_level`
- `expected_freshness_checks`
- `reviewer_notes`

Keep them for agreement checks and human diagnostics after the judged score is produced.

## Distribution

- Scores: `0`, `0.25`, `0.5`, `0.75`, `1`, with 5 cases each.
- Trigger paths:
  - A = source-date quality.
  - B = validity-window boundary.
  - C = answer-boundary wording.
- Themes include current price, active/expired promotion, schedule/slot, policy replacement, availability, deadline, and honest abstention.

