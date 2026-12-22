#!/usr/bin/env bash
# Phase 5 Stage B: 6 faults x 2 conditions x 5 models x 5 repeats = 300 runs, one lab at a time.
# Order: repeat 1..5 -> model (fixed order) -> fault -> both conditions
#        (fine first in odd repeats, coarse first in even repeats).
# Each run is one single-case `nika benchmark run` (NIKA code unchanged).
#
# Start (from the repo root):
#   nohup caffeinate -i bash documents/phase-5b/run_phase5b.sh >> documents/phase-5b/console/phase5b_stdout.log 2>&1 &
# Watch:   tail -f documents/phase-5b/console/phase5b_stdout.log
# Pause:   touch documents/phase-5b/PAUSE   (finishes the current run, closes the lab, exits)
# Resume:  run the start command again (skips runs already logged `ok`; removes PAUSE).
#
# run_log.csv statuses:
#   ok          finished; counts toward the 300
#   retried     network/API error; retried once after 60 s
#   failed      network/API error again on the retry; skipped (rerun on the next start)
#   interrupted the Mac slept during the run; result discarded, case rerun at once
#   fatal       any other failure (verify failed, NIKA Python error); the script stops

set -uo pipefail

P5_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$P5_DIR/../.." && pwd)"
CONSOLE_DIR="$P5_DIR/console"
LOG="$P5_DIR/run_log.csv"
PAUSE_FILE="$P5_DIR/PAUSE"
START_COMMIT="1ece196f80d88f4949f1ccc00f055301cb3f84d2"

MODELS=(anthropic/claude-opus-5.5 openai/gpt-6.2-sol google/gemini-4-hydrogen
        deepseek/deepseek-v4.1-flash-1017 meta/muse-ember)
FAULTS=(vpn_server_peer_removed rip_missing_route_advertisement
        vpn_peer_key_mismatch vpn_port_blocked_in_transit
        vpn_client_wrong_endpoint vpn_server_public_ip_changed)
REPEATS=5
JUDGE_MODEL="openai/gpt-5-mini"
# Network/API failure signatures (retry once). Anything else is fatal.
API_ERR='RateLimitError|APITimeoutError|APIConnectionError|InternalServerError|Error code: (408|429|5[0-9][0-9])|ReadTimeout|ConnectTimeout|ConnectError|RemoteProtocolError|Connection error|Server disconnected|Provider returned error|overloaded'

cd "$REPO_ROOT"
mkdir -p "$CONSOLE_DIR"
ts() { date '+%Y-%m-%d %H:%M:%S'; }
say() { echo "[$(ts)] $*"; }

# --- Pre-flight ---------------------------------------------------------------
env_or_dotenv() {
  [[ -n "$(printenv "$1" || true)" ]] || grep -qE "^[[:space:]]*(export[[:space:]]+)?$1=[^[:space:]]" .env 2>/dev/null
}
env_or_dotenv OPENAI_API_KEY || { say "ERROR: OPENAI_API_KEY (OpenRouter key) not set"; exit 1; }
{ [[ "${OPENAI_API_BASE:-}" == https://openrouter.ai/* ]] \
  || grep -qE '^[[:space:]]*(export[[:space:]]+)?OPENAI_API_BASE=["'"'"']?https://openrouter\.ai/' .env; } \
  || { say "ERROR: OPENAI_API_BASE must point to https://openrouter.ai/api/v1"; exit 1; }
# No code change allowed during Phase 5: src/ must match the start commit, committed and uncommitted.
if ! git diff --quiet "$START_COMMIT" -- src/ || [[ -n "$(git status --porcelain -- src/)" ]]; then
  say "ERROR: src/ differs from Phase 5 start commit $START_COMMIT. All runs must use the same code."; exit 1
fi
# shellcheck disable=SC1091
source "$REPO_ROOT/.venv/bin/activate"   # MCP servers are spawned as `python3`

rm -f "$PAUSE_FILE"
[[ -e "$LOG" ]] || echo "start_time,end_time,repeat,model,condition,fault,session_id,status,error" > "$LOG"

cleanup_leftovers() {
  if compgen -G "runtime/sessions/*.json" > /dev/null; then
    say "  closing leftover session(s):"; nika session ps 2>&1 | sed 's/^/    /'
    nika session close -y 2>&1 | sed 's/^/    /' || true
  fi
  if ! nika env ps 2>&1 | grep -q "No running env instances"; then
    say "  ERROR: a lab is still deployed after cleanup:"; nika env ps 2>&1 | sed 's/^/    /'
    return 1
  fi
}

csv_field() { printf '"%s"' "$(printf '%s' "$1" | tr '\n\r' '  ' | sed 's/"/""/g' | cut -c1-600)"; }
log_row() {  # start end repeat model cond fault sid status error
  echo "$1,$2,$3,$4,$5,$6,$7,$8,$(csv_field "$9")" >> "$LOG"
}
is_done() {  # repeat model cond fault
  grep -qF ",$1,$2,$3,$4," "$LOG" && grep -F ",$1,$2,$3,$4," "$LOG" | grep -q ',ok,'
}
slept_between() {  # "start" "end": did macOS enter sleep in this window?
  pmset -g log 2>/dev/null \
    | grep -E '^[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9:]{8} [-+][0-9]{4} Sleep +.*Entering Sleep' \
    | awk -v s="$1" -v e="$2" '{t=$1" "$2; if (t>=s && t<=e) {found=1}} END {exit !found}'
}

# Start from a clean slate (a crash or sleep may have left a lab behind).
cleanup_leftovers || exit 1

# --- One run -----------------------------------------------------------------
# Returns 0 = ok, 1 = api failure, 2 = fatal, 3 = interrupted by sleep.
RUN_SID=""; RUN_ERR=""
run_once() {  # repeat model cond fault console
  local rep="$1" model="$2" cond="$3" fault="$4" console="$5" rc
  local start end
  start="$(ts)"
  TOOL_GRANULARITY="$cond" nika benchmark run rip_small_internet_vpn --problem "$fault" -t s \
    -a react -b openai -m "$model" -n 60 \
    --judge --judge-backend openai --judge-model "$JUDGE_MODEL" > "$console" 2>&1
  rc=$?
  end="$(ts)"
  RUN_START="$start"; RUN_END="$end"
  RUN_SID="$(sed -nE 's/^benchmark_done session_id=([^ ]+).*/\1/p' "$console" | tail -1)"
  [[ -n "$RUN_SID" ]] || RUN_SID="$(grep -oE '[0-9]{8}-[0-9]{6}-[0-9a-f]{6}' "$console" | tail -1)"
  if slept_between "$start" "$end"; then
    RUN_ERR="Mac slept between $start and $end (exit=$rc)"; return 3
  fi
  if [[ $rc -eq 0 && -n "$RUN_SID" ]] && grep -q '^benchmark_done ' "$console"; then
    RUN_ERR=""; return 0
  fi
  RUN_ERR="exit=$rc; $(grep -E 'Error|Exception|error:' "$console" | grep -vi langfuse | tail -3)"
  if grep -qE "$API_ERR" "$console"; then return 1; fi
  return 2
}

# --- Main loop ---------------------------------------------------------------
total=$((REPEATS * ${#MODELS[@]} * ${#FAULTS[@]} * 2))
say "Phase 5 Stage B start. $(grep -c ',ok,' "$LOG" | tr -d ' ')/$total already ok."
for rep in $(seq 1 "$REPEATS"); do
  if (( rep % 2 == 1 )); then CONDS=(fine coarse); else CONDS=(coarse fine); fi
  for model in "${MODELS[@]}"; do
    for fault in "${FAULTS[@]}"; do
      for cond in "${CONDS[@]}"; do
        is_done "$rep" "$model" "$cond" "$fault" && continue
        if [[ -e "$PAUSE_FILE" ]]; then
          say "PAUSE file found; stopping cleanly. $(grep -c ',ok,' "$LOG" | tr -d ' ')/$total ok. Re-run the start command to resume."
          exit 0
        fi
        console="$CONSOLE_DIR/r${rep}-$(echo "$model" | tr '/' '_')-${fault}-${cond}.log"
        api_retries=0
        while :; do
          say "RUN  r$rep  $model  $fault  $cond"
          run_once "$rep" "$model" "$cond" "$fault" "$console"; res=$?
          case $res in
            0) log_row "$RUN_START" "$RUN_END" "$rep" "$model" "$cond" "$fault" "$RUN_SID" ok ""
               say "  ok $RUN_SID   ($(grep -c ',ok,' "$LOG" | tr -d ' ')/$total)"; break ;;
            3) log_row "$RUN_START" "$RUN_END" "$rep" "$model" "$cond" "$fault" "$RUN_SID" interrupted "$RUN_ERR"
               say "  INTERRUPTED: $RUN_ERR; rerunning"
               cleanup_leftovers || exit 1 ;;
            1) cleanup_leftovers || exit 1
               if (( api_retries == 0 )); then
                 log_row "$RUN_START" "$RUN_END" "$rep" "$model" "$cond" "$fault" "$RUN_SID" retried "$RUN_ERR"
                 say "  API/network error: $RUN_ERR; retrying in 60 s"
                 api_retries=1; sleep 60
               else
                 log_row "$RUN_START" "$RUN_END" "$rep" "$model" "$cond" "$fault" "$RUN_SID" failed "$RUN_ERR"
                 say "  FAILED after retry: $RUN_ERR; moving on"; break
               fi ;;
            *) log_row "$RUN_START" "$RUN_END" "$rep" "$model" "$cond" "$fault" "$RUN_SID" fatal "$RUN_ERR"
               say "  FATAL (not a network/API error): $RUN_ERR"
               say "  Console: $console"
               cleanup_leftovers
               say "STOPPED. Fix or report, then re-run the start command to resume."
               exit 2 ;;
          esac
        done
      done
    done
  done
done
say "Phase 5 Stage B done. $(grep -c ',ok,' "$LOG" | tr -d ' ')/$total ok; failed: $(grep -c ',failed,' "$LOG" | tr -d ' ')."
