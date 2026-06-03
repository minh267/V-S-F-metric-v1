# traffic-completeness-manual-260602

Manual Pha 2 gold-case draft for the WIP `traffic_completeness` metric.

This dataset is intended for calibration and judge dry-runs only. It is not an official metric version and does not imply workflow promotion.

## Contents

- `cases.jsonl`: 25 human-authored cases, 5 per intended score bucket.
- `cases.json`: adapter for `run-metric-builder-multi-judge.py`, with top-level `{ "cases": [...] }` and `answer` copied from `response.text`.

## Judge Blindness

When running a judge, do not expose these gold-only fields in the judge prompt:

- `intended_score`
- `intended_level`
- `expected_facets`
- `reviewer_notes`

Keep them for agreement checks and human diagnostics after the judged score is produced.

The current multi-judge runner sends only the judging subset (`case_id`, `metric`, `intent`, `user_question`, `context`, `widgets`, `answer`) to the model.

## Example Commands

Dry-run one model on a small slice:

```powershell
python .agents/skills/metrics-builder/scripts/run-metric-builder-multi-judge.py `
  --mode single `
  --metrics traffic_completeness `
  --models haiku `
  --cases-path pnl-mcp-eval/meta-eval/gold-dataset/traffic-completeness-manual-260602/cases.json `
  --output-stem traffic-completeness-manual-260602-haiku-limit5 `
  --limit-per-metric 5 `
  --workers 1
```

Full panel:

```powershell
python .agents/skills/metrics-builder/scripts/run-metric-builder-multi-judge.py `
  --mode single `
  --metrics traffic_completeness `
  --models opus,haiku,gpt-5.5,gpt-5.4,gpt-5.4-mini `
  --cases-path pnl-mcp-eval/meta-eval/gold-dataset/traffic-completeness-manual-260602/cases.json `
  --output-stem traffic-completeness-manual-260602-panel `
  --workers 3
```

## Distribution

- Scores: `0`, `0.25`, `0.5`, `0.75`, `1`, with 5 cases each.
- Trigger paths: A/B/C represented across the set.
- Themes include battery/range, destination feasibility, charging station lookup, route charging planning, vehicle warning/error, missing live data, navigation support, and safety-critical support.
