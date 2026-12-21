#!/usr/bin/env bash
# Phase 5 Stage A: 2 trial runs per model (vpn_server_peer_removed, fine then coarse) = 10 runs.
# Trials are NOT part of the 300 results. Single-case `nika benchmark run`, one lab at a time.
# A failed run is logged and its leftover session closed; the trials then go on (so every model is seen).
#
# Usage: bash documents/phase-5/run_trials.sh
# Writes: documents/phase-5/trials/trial_log.csv, documents/phase-5/console/trial-*.log (gitignored)

set -uo pipefail

P5_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$P5_DIR/../.." && pwd)"
TRIAL_DIR="$P5_DIR/trials"
CONSOLE_DIR="$P5_DIR/console"
LOG="$TRIAL_DIR/trial_log.csv"

MODELS=(anthropic/claude-opus-5.5 openai/gpt-6.2-sol google/gemini-4-hydrogen
        deepseek/deepseek-v4.1-flash-1017 meta/muse-ember)
FAULT="vpn_server_peer_removed"
JUDGE_MODEL="openai/gpt-5-mini"

cd "$REPO_ROOT"
mkdir -p "$TRIAL_DIR" "$CONSOLE_DIR"

# --- Pre-flight (same checks as the pilot; never echo the key) ---------------
env_or_dotenv() {
  [[ -n "$(printenv "$1" || true)" ]] || grep -qE "^[[:space:]]*(export[[:space:]]+)?$1=[^[:space:]]" .env 2>/dev/null
}
env_or_dotenv OPENAI_API_KEY || { echo "ERROR: OPENAI_API_KEY (OpenRouter key) not set in env or .env" >&2; exit 1; }
{ [[ "${OPENAI_API_BASE:-}" == https://openrouter.ai/* ]] \
  || grep -qE '^[[:space:]]*(export[[:space:]]+)?OPENAI_API_BASE=["'"'"']?https://openrouter\.ai/' .env; } \
  || { echo "ERROR: OPENAI_API_BASE must point to https://openrouter.ai/api/v1" >&2; exit 1; }
if compgen -G "runtime/sessions/*.json" > /dev/null; then
  echo "ERROR: a NIKA session is still running; close it first (nika session close -y)" >&2; exit 1
fi
# shellcheck disable=SC1091
source "$REPO_ROOT/.venv/bin/activate"   # MCP servers are spawned as `python3`

[[ -e "$LOG" ]] || echo "start_time,end_time,model,condition,fault,session_id,status,error" > "$LOG"

cleanup_leftovers() {
  if compgen -G "runtime/sessions/*.json" > /dev/null; then
    echo "  cleaning up leftover session(s):"; nika env ps 2>&1 | sed 's/^/    /'
    nika session close -y 2>&1 | sed 's/^/    /' || true
  fi
}

csv_field() { printf '"%s"' "$(printf '%s' "$1" | tr '\n' ' ' | sed 's/"/""/g' | cut -c1-500)"; }

for model in "${MODELS[@]}"; do
  for cond in fine coarse; do
    tag="$(echo "$model" | tr '/' '_')-$cond"
    console="$CONSOLE_DIR/trial-$tag.log"
    start="$(date '+%Y-%m-%d %H:%M:%S')"
    echo "=== $start  $model  $cond ==="
    TOOL_GRANULARITY="$cond" nika benchmark run rip_small_internet_vpn --problem "$FAULT" -t s \
      -a react -b openai -m "$model" -n 60 \
      --judge --judge-backend openai --judge-model "$JUDGE_MODEL" > "$console" 2>&1
    rc=$?
    end="$(date '+%Y-%m-%d %H:%M:%S')"
    sid="$(sed -nE 's/^benchmark_done session_id=([^ ]+).*/\1/p' "$console" | tail -1)"
    [[ -n "$sid" ]] || sid="$(grep -oE 'session[_ ]id[=: ]+[0-9]{8}-[0-9]{6}-[0-9a-f]{6}' "$console" | grep -oE '[0-9]{8}-[0-9]{6}-[0-9a-f]{6}' | tail -1)"
    if [[ $rc -eq 0 && -n "$sid" ]]; then
      status=ok; err=""
    else
      status=failed
      err="exit=$rc; $(grep -E 'Error|Exception|Traceback|error' "$console" | grep -v -i langfuse | tail -3)"
      echo "  FAILED: $err"
      cleanup_leftovers
    fi
    echo "$start,$end,$model,$cond,$FAULT,$sid,$status,$(csv_field "$err")" >> "$LOG"
    echo "  -> $status $sid"
  done
done
echo "Trials done. Log: $LOG"
