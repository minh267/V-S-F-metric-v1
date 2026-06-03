#!/usr/bin/env bash
# meta-eval-gen.sh — Generator for metric rubric calibration cases.
#
# NOTE on model choice:
#   Brainstorm prefers Codex (GPT) as generator for cross-family separation from
#   the Claude judge (Anthropic). AIh backends supported:
#     GEN_MODEL=claude-sonnet-4-6  → Claude CLI (default, same-family fallback)
#     GEN_MODEL=codex              → Codex CLI default model (gpt-5.5 on ChatGPT plan)
#     GEN_MODEL=gpt-5.5            → Codex CLI with explicit model
#   Judges run on Haiku 4.5 separately. Same-family generator inflates absolute
#   Spearman but A/B deltas remain valid. Cross-family Codex avoids that confound.
#
# Usage:
#   meta-eval-gen.sh <metric> <level> <n_cases> <output_jsonl> [seed_csv_glob]
#
# Env:
#   GEN_MODEL  override generator model (default: claude-sonnet-4-6)
#              codex / gpt-* prefix routes to `codex exec`
set -euo pipefail

METRIC="${1:?metric required (completeness|faithfulness|relevance)}"
LEVEL="${2:?level required (0.0|0.25|0.5|0.75|1.0)}"
N_CASES="${3:?n_cases required}"
OUTPUT_JSONL="${4:?output jsonl path required}"
REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
SEED_CSV_GLOB="${5:-${REPO_ROOT}/pnl-mcp-eval/datasets/golden/*-golden.csv}"

GEN_MODEL="${GEN_MODEL:-claude-sonnet-4-6}"
DISALLOWED_TOOLS="Bash,Edit,Write,Read,Glob,Grep,WebFetch,WebSearch,TodoWrite,Task,NotebookEdit,SlashCommand"

# Backend dispatch: codex / gpt-* → Codex CLI, otherwise Claude CLI
case "$GEN_MODEL" in
  codex|gpt-*) BACKEND=codex ;;
  *)           BACKEND=claude ;;
esac

RUBRIC_FILE="${REPO_ROOT}/pnl-mcp-eval/rubrics/calibration/rubric-${METRIC}-v1.md"
PURPOSE_FILE="${REPO_ROOT}/pnl-mcp-eval/rubrics/calibration/purpose-${METRIC}.md"

[[ -f "$RUBRIC_FILE" ]] || { echo "ERROR: rubric file not found: $RUBRIC_FILE" >&2; exit 2; }
[[ -f "$PURPOSE_FILE" ]] || { echo "ERROR: purpose file not found: $PURPOSE_FILE" >&2; exit 2; }

mkdir -p "$(dirname "$OUTPUT_JSONL")"

# Sample seed queries: parse golden CSVs via python csv (handles quoted commas)
# and shuffle. macOS bash 3.2 has no `shuf` or `mapfile`.
SEED_TMP=$(mktemp)
trap 'rm -f "$SEED_TMP"' EXIT
PYSCRIPT=$(mktemp)
cat > "$PYSCRIPT" <<'PYEOF'
import csv, os, random, sys
n = int(sys.argv[1])
paths = sys.argv[2:]
rows = []
for p in paths:
    if not os.path.isfile(p):
        continue
    pnl = os.path.basename(p).replace('-golden.csv', '')
    with open(p, encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for r in reader:
            q = (r.get('User Input') or '').strip()
            cid = (r.get('ID') or '').strip()
            if q and cid:
                rows.append(f"{pnl}\t{cid}\t{q}")
random.shuffle(rows)
for r in rows[:n]:
    sys.stdout.write(r + '\n')
PYEOF
python3 "$PYSCRIPT" "$N_CASES" $SEED_CSV_GLOB > "$SEED_TMP"
rm -f "$PYSCRIPT"

SEED_LINES=()
while IFS= read -r line; do
  [[ -z "$line" ]] && continue
  SEED_LINES+=("$line")
done < "$SEED_TMP"

if [[ ${#SEED_LINES[@]} -lt "$N_CASES" ]]; then
  echo "WARN: only ${#SEED_LINES[@]} seed queries available, requested $N_CASES" >&2
fi

PATHS=("A" "B" "C")
PURPOSE_TEXT=$(cat "$PURPOSE_FILE")
RUBRIC_TEXT=$(cat "$RUBRIC_FILE")

CASE_JSON_SCHEMA='{
  "type": "object",
  "properties": {
    "case_id": {"type": "string"},
    "metric": {"type": "string"},
    "intended_level": {"type": "number"},
    "trigger_path": {"type": "string"},
    "seed_pnl": {"type": "string"},
    "seed_case_id": {"type": "string"},
    "query": {"type": "string"},
    "intent": {"type": "string"},
    "intent_parsed": {"type": "object"},
    "context": {"type": "object"},
    "response": {"type": "object"},
    "widgets": {"type": "object"},
    "rationale": {"type": "string"}
  },
  "required": ["case_id","metric","intended_level","trigger_path","query","intent","response","rationale"]
}'

for i in $(seq 1 "${#SEED_LINES[@]}"); do
  IDX=$((i - 1))
  PATH_LETTER="${PATHS[$((IDX % 3))]}"
  IFS=$'\t' read -r SEED_PNL SEED_ID SEED_QUERY <<< "${SEED_LINES[$IDX]}"

  CASE_ID="${METRIC:0:4}-l$(echo "$LEVEL" | tr -d '.')-${SEED_PNL}-${IDX}"

  PROMPT=$(cat <<EOF
You are generating ONE evaluation test case for an LLM-as-judge calibration harness.

GROUND TRUTH SPEC (purpose + rubric):
=== PURPOSE ===
${PURPOSE_TEXT}

=== RUBRIC ===
${RUBRIC_TEXT}

TASK
Generate one realistic case for metric=${METRIC}, intended_level=${LEVEL}, trigger_path=${PATH_LETTER}.

OUTPUT SHAPE — exact JSON keys (do NOT rename, do NOT add wrappers):
{
  "case_id": "${CASE_ID}",
  "metric": "${METRIC}",
  "intended_level": ${LEVEL},
  "trigger_path": "${PATH_LETTER}",
  "seed_pnl": "${SEED_PNL}",
  "seed_case_id": "${SEED_ID}",
  "query": "<Vietnamese user query>",
  "intent": "<intent label, e.g. Information Query / Transactional / Troubleshooting>",
  "intent_parsed": {"goal_elements": ["<goal 1>", "<goal 2>"]},
  "context": {"<arbitrary keys>": "<RAG/tool/widget data needed to answer>"},
  "response": {"text": "<Vietnamese AI response, realistic VSF AI assistant tone>"},
  "widgets": {"<optional widget data, only if relevant>": "..."},
  "rationale": "<WHY this case is at level ${LEVEL} via path ${PATH_LETTER}, citing the rubric anchor>"
}

CRITICAL field-name rules:
- Use exactly "query" (not "user_query"), "intent" (not "intent_label"), "response" (not "AI_response").
- "response" MUST be an object with "text" key — NOT a plain string.
- Adapt the seed query below to fit the trigger path; do not copy verbatim if it does not match.

CRITICAL behavior rules:
- The "response.text" MUST exhibit the behaviour described by trigger path ${PATH_LETTER} at level ${LEVEL} per the rubric. Do NOT make it uniformly bad or uniformly good — be precise about which axis is failing.
- The OTHER metrics (the two not equal to ${METRIC}) MUST remain HIGH (>= 0.75). Only the target metric should land at level ${LEVEL}.

SEED CONTEXT
- seed_pnl: ${SEED_PNL}
- seed_case_id: ${SEED_ID}
- seed_query: ${SEED_QUERY}

Return ONE JSON object only. No prose, no markdown fence.
EOF
)

  TMP_LAST=$(mktemp)
  set +e
  if [[ "$BACKEND" == "codex" ]]; then
    # Codex CLI: --output-last-message captures clean assistant message to file.
    # Skip --output-schema to allow flexible nested objects (Codex requires
    # additionalProperties:false everywhere, too strict for our nested shapes).
    if [[ "$GEN_MODEL" == "codex" ]]; then
      printf '%s' "$PROMPT" | codex exec \
        --output-last-message "$TMP_LAST" \
        --skip-git-repo-check \
        > /tmp/meta-eval-gen.out 2> /tmp/meta-eval-gen.err
    else
      printf '%s' "$PROMPT" | codex exec \
        --model "$GEN_MODEL" \
        --output-last-message "$TMP_LAST" \
        --skip-git-repo-check \
        > /tmp/meta-eval-gen.out 2> /tmp/meta-eval-gen.err
    fi
    RC=$?
  else
    printf '%s' "$PROMPT" | claude -p \
      --model "$GEN_MODEL" \
      --system-prompt "Bạn tạo test case cho metrics builder. Output JSON hợp lệ duy nhất, không markdown fence." \
      --exclude-dynamic-system-prompt-sections \
      --setting-sources "" \
      --disable-slash-commands \
      --output-format json \
      --permission-mode bypassPermissions \
      --disallowed-tools "$DISALLOWED_TOOLS" \
      --json-schema "$CASE_JSON_SCHEMA" > "$TMP_LAST" 2> /tmp/meta-eval-gen.err
    RC=$?
  fi
  set -e

  if [[ $RC -ne 0 ]]; then
    echo "WARN: case ${IDX} (${CASE_ID}) — ${BACKEND} exit $RC, skipping" >&2
    head -3 /tmp/meta-eval-gen.err >&2
    rm -f "$TMP_LAST"
    continue
  fi

  # Parse JSON case from TMP_LAST. Codex writes plain (possibly fenced) JSON.
  # Claude writes envelope with structured_output or result+fence. Single parser
  # handles AIh — try envelope first, fall back to fence-strip.
  PARSE_SCRIPT=$(mktemp)
  cat > "$PARSE_SCRIPT" <<'PYEOF'
import json, re, sys
raw = open(sys.argv[1]).read()
# Try Claude envelope first
try:
    env = json.loads(raw)
    if isinstance(env, dict):
        so = env.get('structured_output')
        if isinstance(so, dict):
            print(json.dumps(so, ensure_ascii=False))
            sys.exit(0)
        text = (env.get('result') or '').strip()
        if text:
            raw = text
except Exception:
    pass
# Codex path or Claude fenced fallback: strip markdown fence, parse JSON
text = raw.strip()
m = re.search(r'```(?:json)?\s*(\{.*\})\s*```', text, re.DOTALL)
if m:
    text = m.group(1)
text = text.strip()
if not text.startswith('{'):
    sys.exit(2)
obj = json.loads(text)
print(json.dumps(obj, ensure_ascii=False))
PYEOF
  PARSE_ERR=$(mktemp)
  CASE_JSON=$(python3 "$PARSE_SCRIPT" "$TMP_LAST" 2>"$PARSE_ERR" || true)
  rm -f "$PARSE_SCRIPT"

  if [[ -z "$CASE_JSON" ]]; then
    KEEP="/tmp/meta-eval-gen-fail-${CASE_ID}.json"
    cp "$TMP_LAST" "$KEEP" 2>/dev/null || true
    echo "WARN: case ${IDX} (${CASE_ID}) — JSON parse failed, raw kept at $KEEP" >&2
    head -3 "$PARSE_ERR" >&2
    rm -f "$TMP_LAST" "$PARSE_ERR"
    continue
  fi
  rm -f "$TMP_LAST" "$PARSE_ERR"

  echo "$CASE_JSON" >> "$OUTPUT_JSONL"
  echo "OK: ${CASE_ID} (path ${PATH_LETTER})" >&2
done

TOTAL=$(wc -l < "$OUTPUT_JSONL" 2>/dev/null || echo 0)
echo "DONE: $OUTPUT_JSONL has $TOTAL total lines" >&2
