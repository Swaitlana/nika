#!/usr/bin/env bash
# Phase 4 pilot: pair 1 (1a vpn_server_peer_removed, 1b rip_missing_route_advertisement)
# x 2 conditions x 2 repeats = 8 runs, one lab at a time, conditions alternating:
#   repeat 1: fine, coarse; repeat 2: fine, coarse.
# Each step is one `nika benchmark run --csv pilot.csv` call (2 rows). NIKA code is used as is.
#
# Usage (from anywhere):  bash documents/phase-4/pilot/run_pilot.sh
# Writes into this folder: run_log.txt, console-<step>.log, pilot_summary.csv, sessions/<id>/...

set -euo pipefail

PILOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$PILOT_DIR/../../.." && pwd)"
CSV="$PILOT_DIR/pilot.csv"
RUN_LOG="$PILOT_DIR/run_log.txt"
SUMMARY_CSV="$PILOT_DIR/pilot_summary.csv"
SESSIONS_OUT="$PILOT_DIR/sessions"

# LLM calls go through OpenRouter via NIKA's existing `openai` backend (ChatOpenAI), with no code
# change: ChatOpenAI reads OPENAI_API_KEY and OPENAI_API_BASE from the environment / .env.
# Required in .env (or the shell):
#   OPENAI_API_KEY=<your OpenRouter key>
#   OPENAI_API_BASE=https://openrouter.ai/api/v1
MODEL="openai/gpt-5-mini"   # OpenRouter's id for GPT-5-mini; recorded as `model` in run.json
AGENT_ARGS=(-a react -b openai -m "$MODEL" -n 60 -j 1
            --judge --judge-backend openai --judge-model "$MODEL")
STEPS=("1 fine" "1 coarse" "2 fine" "2 coarse")
KEY_FILES=(submission.json ground_truth.json eval_metrics.json llm_judge.json run.json)

cd "$REPO_ROOT"

# --- Pre-flight -------------------------------------------------------------
# Values may come from the shell or from .env (nika/config.py loads .env). Never echo the key.
env_or_dotenv() {  # prints nothing; succeeds if $1 is set in the shell or on an uncommented .env line
  [[ -n "$(printenv "$1" || true)" ]] || grep -qE "^[[:space:]]*(export[[:space:]]+)?$1=[^[:space:]]" .env 2>/dev/null
}
if ! env_or_dotenv OPENAI_API_KEY; then
  echo "ERROR: OPENAI_API_KEY (your OpenRouter key) is not set in the environment or .env." >&2
  exit 1
fi
if ! { [[ "${OPENAI_API_BASE:-}" == https://openrouter.ai/* ]] \
       || grep -qE '^[[:space:]]*(export[[:space:]]+)?OPENAI_API_BASE=["'"'"']?https://openrouter\.ai/' .env 2>/dev/null; }; then
  echo "ERROR: OPENAI_API_BASE must be https://openrouter.ai/api/v1 (env or .env); otherwise calls go to api.openai.com." >&2
  exit 1
fi
if [[ -e "$RUN_LOG" ]]; then
  echo "ERROR: $RUN_LOG already exists; refusing to mix pilot runs. Move it away first." >&2
  exit 1
fi
if compgen -G "runtime/sessions/*.json" > /dev/null; then
  echo "ERROR: a NIKA session is still running (runtime/sessions/). Close it first: nika session close -y" >&2
  exit 1
fi

# MCP servers are spawned as `python3`, so the venv must be on PATH.
# shellcheck disable=SC1091
source "$REPO_ROOT/.venv/bin/activate"

# Live smoke test through NIKA's own load_model (a few tokens, no lab): checks the OpenRouter
# model id, tool calling (agent), json_schema structured output (judge), and usage_metadata
# (eval token counts). Prints only OK/FAIL lines, never the key.
python - "$MODEL" <<'PY'
import sys
from pydantic import BaseModel
from langchain_core.tools import tool
import nika.config  # loads .env
from agent.llm.model_factory import load_model

model = sys.argv[1]
llm = load_model(llm_backend="openai", model=model)
base = str(getattr(llm, "openai_api_base", "") or "")
assert base.startswith("https://openrouter.ai/"), f"base_url is not OpenRouter: {base!r}"

@tool
def ping_tool(x: int) -> int:
    """Return x."""
    return x

msg = llm.bind_tools([ping_tool]).invoke("Call ping_tool with x=1. Do not answer in text.")
assert msg.tool_calls, "no tool call returned"
assert (msg.usage_metadata or {}).get("input_tokens"), "no usage_metadata.input_tokens"
print(f"OK  tool call + usage via {base} model={model} "
      f"(in={msg.usage_metadata['input_tokens']} out={msg.usage_metadata['output_tokens']})")

class Tiny(BaseModel):
    score: int
r = llm.with_structured_output(Tiny).invoke("Return score=3.")
assert isinstance(r, Tiny), f"structured output failed: {r!r}"
print("OK  structured output (judge path)")
PY

echo "# Phase 4 pilot run log (started $(date '+%Y-%m-%d %H:%M:%S %Z'))" > "$RUN_LOG"
echo "# time_done | repeat | condition | fault | session_id" >> "$RUN_LOG"

# --- Runs -------------------------------------------------------------------
for step in "${STEPS[@]}"; do
  read -r rep cond <<< "$step"
  console="$PILOT_DIR/console-r${rep}-${cond}.log"
  echo "=== repeat $rep, TOOL_GRANULARITY=$cond  ($(date '+%H:%M:%S')) ==="

  # pipefail: a non-zero exit from nika stops the script here (set -e).
  TOOL_GRANULARITY="$cond" nika benchmark run --csv "$CSV" "${AGENT_ARGS[@]}" 2>&1 \
    | tee "$console" \
    | while IFS= read -r line; do
        if [[ "$line" == benchmark_done\ * ]]; then
          sid="$(sed -nE 's/.*session_id=([^ ]+).*/\1/p' <<< "$line")"
          prob="$(sed -nE 's/.*problem=([^ ]+).*/\1/p' <<< "$line")"
          echo "$(date '+%Y-%m-%d %H:%M:%S') | $rep | $cond | $prob | $sid" >> "$RUN_LOG"
        fi
      done

  n_done="$(grep -c "^[0-9].* | $rep | $cond | " "$RUN_LOG" || true)"
  if [[ "$n_done" -ne 2 ]]; then
    echo "ERROR: repeat $rep $cond finished with $n_done/2 benchmark_done lines. See $console" >&2
    exit 1
  fi
done

# --- Summary ----------------------------------------------------------------
SIDS=()   # bash 3.2 on macOS has no mapfile
while IFS= read -r sid; do SIDS+=("$sid"); done < <(grep -E '^[0-9]' "$RUN_LOG" | awk -F' [|] ' '{print $5}')
sid_args=()
for sid in "${SIDS[@]}"; do sid_args+=(--session-id "$sid"); done
nika eval summary "${sid_args[@]}" -o "$SUMMARY_CSV"
rows="$(($(wc -l < "$SUMMARY_CSV") - 1))"
echo "pilot_summary.csv: $rows rows"
[[ "$rows" -eq 8 ]] || { echo "ERROR: expected 8 summary rows, got $rows" >&2; exit 1; }

# --- Copy key session files, after a secret scan -----------------------------
# Blocks: the API key itself, any sk- style key, WireGuard private keys in config or `wg` output.
secret_hit() {
  local f="$1"
  if [[ -n "${OPENAI_API_KEY:-}" ]] && grep -qF -- "$OPENAI_API_KEY" "$f"; then return 0; fi
  grep -qE 'sk-[A-Za-z0-9_-]{20,}|PrivateKey[[:space:]]*=|private[ _-]key[" :]+[A-Za-z0-9+/]{42,43}=' "$f"
}
for sid in "${SIDS[@]}"; do
  src="$REPO_ROOT/results/$sid"
  dst="$SESSIONS_OUT/$sid"
  mkdir -p "$dst"
  for f in "${KEY_FILES[@]}"; do
    if [[ ! -f "$src/$f" ]]; then echo "WARN: $sid/$f missing"; continue; fi
    if secret_hit "$src/$f"; then
      echo "ERROR: $sid/$f matches a secret pattern; not copied. Inspect it by hand." >&2
      exit 1
    fi
    cp "$src/$f" "$dst/$f"
  done
done
for c in "$PILOT_DIR"/console-*.log; do
  if secret_hit "$c"; then echo "ERROR: $c matches a secret pattern; remove it before committing." >&2; exit 1; fi
done

echo "Pilot done. Session ids:"; printf '  %s\n' "${SIDS[@]}"
