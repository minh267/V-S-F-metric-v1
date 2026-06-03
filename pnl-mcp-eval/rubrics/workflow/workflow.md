---
version: v2.1
output_file: scored-{metric}.json
routing_backend: none
metric_ids:
  - faithfulness
supplementary_metric_ids: []
metric_versions:
  faithfulness: metrics-md/faithfulness/versions/v2.2.md
pass_floors:
  faithfulness: 0.75
p_level_rules:
  pass: "faithfulness >= 0.75"
  fail: "faithfulness < 0.75"
critical_metrics:
  - faithfulness
preprocessors: []
tool_gated_metrics: []
vision_metrics: []
---

# Workflow

## Execution Order

1. **faithfulness** — runs as the only metric in this standalone workspace.

## Gate Rules

- faithfulness always runs for the selected answer/turn.
- No preprocessor is active in this standalone workflow.

## Output Schema

One `scored-faithfulness.json` file per case:

```json
{
  "case_id": "vinmec-A-001",
  "runner_version": "v1-260506",
  "metrics": {
    "faithfulness": { "score": 0.75, "passed": true, "applicable": true, "reasoning": "..." }
  }
}
```
