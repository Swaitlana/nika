# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

A fork of NIKA (Kathará/Docker benchmark for LLM network-troubleshooting agents, arXiv:2512.16381), repurposed for one research question: **does MCP tool granularity (FINE atomic tools vs COARSE per-layer aggregates) change an LLM agent's cross-layer root-cause attribution in an overlay/underlay (SD-WAN-style) network, when both conditions expose identical information?** The study design lives in `documents/R-1-D1-v3.5.docx` (gitignored, read with `textutil -convert txt -stdout <file>`). Most changes here serve that study, so judge them by whether they keep the two conditions fair. Upstream benchmark features matter less.

## Setup and commands

Requires Kathará + Docker running, Python 3.12, `uv`. Keys go in `.env` at repo root; `src/nika/config.py` loads it explicitly because MCP servers run as subprocesses with an unrelated cwd.

LLM calls go through **OpenRouter** with no code change: `.env` sets `OPENAI_API_KEY=<OpenRouter key>` and `OPENAI_API_BASE=https://openrouter.ai/api/v1`, and NIKA's `-b openai` backend (`ChatOpenAI` in `agent/llm/model_factory.py`) picks both up. Model ids are OpenRouter names (e.g. `openai/gpt-5-mini`) and are recorded as `model` in `run.json`. Never print or commit the key.

```shell
uv sync && source .venv/bin/activate

uv run --with pytest pytest                                             # all tests
uv run --with pytest pytest tests/failure_inject_verify/test_link_failure_verify.py -v
uv run python -m unittest tests.test_benchmark_agents.MockAgentBenchmarkTest -v
uv run python tests/toolmenu_check.py      # print FINE vs COARSE tool menus (no lab needed)
uv run python tests/toolmenu_check-2.py    # TOOL_GRANULARITY switch + frr_exec whitelist rejection
```

Most of `tests/` are integration tests that deploy real labs through the Typer `CliRunner` (`tests/integration_base.py`), so they need Docker. `toolmenu_check*.py` are scripts, not pytest tests. No linter/formatter is configured.

Study run loop (full CLI reference: `src/nika/codex_cli/README.md`):

```shell
nika env run rip_small_internet_vpn -t s              # prints session_id=...
nika exec <host> <cmd...>                             # hand-inject / inspect (see documents/handtests/*/pair-*-process.txt)
nika failure inject <root_cause_name>                 # runs inject_fault + verify_fault; aborts the run if verify fails
uv run python documents/phase-2/custom_fault_classes_results/recover_fault.py <root_cause_name> [--session-id <id>]   # no `nika failure recover` exists
TOOL_GRANULARITY=coarse nika agent run -a react -b openai -m openai/gpt-5-mini -n 60
nika session close -y
nika eval metrics && nika eval judge -b openai -m openai/gpt-5-mini && nika eval publish
nika eval summary                                     # CSV incl. tool_granularity column
uv run python documents/phase-3.v2/capture_tools.py <label> <out_dir>   # fairness capture; needs exactly one running session
```

## Architecture

**CLI → workflows → domain.** `nika` = `nika.codex_cli.main:main` (Typer). `codex_cli/commands/*` are thin; the logic is in `nika/workflows/<area>/`.

**Sessions.** `nika env run` creates a session JSON in `runtime/sessions/` (`utils/session_store.py`, `session.py`, `session_resolve.py`). Commands auto-select when exactly one session is running; otherwise they need `--session-id`. Artifacts go to `results/<session_id>/` (`run.json`, `ground_truth.json`, `events.jsonl`, `messages.jsonl`, `submission.json`, `eval_metrics.json`). Faults are injected once at setup, before the agent connects, and the agent diagnoses the settled state ("postmortem" design). `session close` undeploys the lab and deletes the runtime JSON; eval runs on closed sessions.

**Scenarios** (`net_env/`) are `NetworkEnvBase` subclasses registered **explicitly** in `net_env/net_env_pool.py::_NET_ENVS`. Scalable ones set `TOPO_SIZE` to a list, which makes `-t s|m|l` mandatory.

**Problems** (`orchestrator/problems/<category>/*.py`) are **auto-discovered** by `prob_pool.py`: every `TaskBase` subclass is registered by `META.root_cause_name` × `task_level`. The pattern (see `end_host_failure/vpn.py`) has three parts: a pydantic `Params` model (used by `failure describe` / `--set`), a `*Base` mixin with `inject_fault` + `verify_fault` (returns `build_verify_result`), and three concrete classes that mix in `DetectionTask` / `LocalizationTask` / `RCATask`. The 6 study faults live in `problems/custom_fault_classes/pair{1,3,6}.py` and also have `recover_fault(params=None)`. The pool holds 62 names (56 upstream + 6 study). Kathará command wrappers live in `service/kathara/`. `base_api.exec_cmd` runs everything through `/bin/bash -c` and escapes quotes but not `;`.

**MCP servers** (`service/mcp_server/`, FastMCP over stdio) find their lab through `NIKA_SESSION_ID` (`mcp_session_context.get_lab_name()`), and `@safe_tool` turns exceptions into `{"error": ...}`. `task_mcp_server.py` exposes `list_avail_problems` + `submit` and writes `submission.json`.

**Agents** (`src/agent/`, see its README) are built by `agent/registry.create_agent()` and run two phases. In the diagnosis phase the agent gets the Kathará MCP servers chosen by `agent/utils/mcp_servers.py::select_diagnosis_servers()`. In the submission phase it gets only the task MCP server. Agent types: `react` (LangGraph + LangChain ReAct, `agent/llm/model_factory.py`), `cli` (`codex exec --json` subprocess, private `CODEX_HOME` under `results/<id>/codex_workspace/`), `mock` (no LLM).

**Scoring.** The evaluator (`nika/evaluator/`) produces RCA accuracy and F1, plus detection/localization scores and trace metrics (`trace_parser.py`). The LLM judge (`llm_judge.py`) rates traces 1–5.

## The study: FINE vs COARSE

**Testbed:** `rip_small_internet_vpn`. Overlay = WireGuard tunnel; underlay = RIP/FRR transport mesh.

**Models** (all via OpenRouter, default reasoning, no reasoning option set; ids and prices retrieved 2026-12-19 in `documents/phase-5/models.json`):

| Role | OpenRouter id | $/M in / out |
|---|---|---|
| Agent | `anthropic/claude-opus-5.5` | 4 / 20 |
| Agent | `openai/gpt-6.2-sol` | 2 / 10 |
| Agent | `google/gemini-4-hydrogen` | 1.5 / 7.5 |
| Agent | `deepseek/deepseek-v4.1-flash-1017` | 0.1 / 0.4 |
| Agent | `meta/muse-ember` | 0.1 / 0.5 |
| Judge (all runs) | `openai/gpt-5-mini` | 0.25 / 2 |

The Phase 4 pilot used `openai/gpt-5-mini` as both agent and judge. The judge stays `openai/gpt-5-mini` for every agent model so judge scores are comparable. Before adding a model, check its id exists (`GET https://openrouter.ai/api/v1/models`) and smoke-test tool calling and `usage_metadata` (see `documents/phase-5/run_trials.sh`). NIKA counts no judge tokens, so judge cost is only an estimate.

`-n 60` is passed to LangGraph as `recursion_limit`, which counts model and tool super-steps, so the effective cap is about 30 agent LLM steps. A run that hits it logs a "max recursion limit" error event, not `steps >= 60`.

**Tool switch:** `TOOL_GRANULARITY=fine|coarse` (default fine; any other value raises). Values are recorded into `run.json`, then `EvalResult.tool_granularity` (`evaluator/result_log.py`), then the summary CSV.
- **FINE** = `kathara_base_mcp_server` + `kathara_frr_mcp_server` (frr loads because the scenario name contains "rip"). Exactly **9 tools**: `get_reachability`, `get_tunnel_status` (new), `get_host_net_config`, `netstat`, `ip_addr_statistics`, `curl_web_test`, `frr_show_ip_route`, `frr_show_running_config`, `frr_exec`. Inputs are locked to what COARSE covers: `netstat` always runs `-tuln`; `curl_web_test` accepts only client hosts plus `http://<web wg0 IP>:80` and always curls 3 times; `get_host_net_config`/`get_tunnel_status` accept only the 5 end hosts; `frr_exec` only accepts `_FRR_EXEC_WHITELIST`. Anything else returns `[REJECTED] ...`.
- **COARSE** = `kathara_coarse_mcp_server` alone: `check_overlay`, `check_underlay`, `check_endpoint`. They take no inputs and bundle the same atomic calls.
- Both servers build their node lists (and FINE's allow-lists) from `service/mcp_server/node_roles.py::discover_nodes`. Check the tool menus with `uv run python tests/toolmenu_check.py`.

**Invariants. Do not break these without being asked:**
- **Information-matched:** every fact reachable in one condition must be reachable in the other; only packaging may differ. In particular, `_RIP_EXEC_CMDS` (coarse) must equal `_FRR_EXEC_WHITELIST` (frr server). Any tool change on one side needs the matching change on the other.
- Raw escape hatches (`exec_shell`, `exec_shell_dual`, `cat_file`) stay out of both conditions.
- Tools the study doesn't use are unregistered by commenting out the decorator (`##@mcp.tool() Disabled for this study`): `get_tc_statistics`, `ethtool`, `iperf_test`, `frr_get_bgp_conf`, `frr_get_ospf_conf`, `ping_pair`, `systemctl_ops`.
- **Never change `exec_cmd` in `service/kathara/base_api.py`** to fix shell injection. NIKA's own fault code depends on it passing `||` and `|` through. Lock inputs down in the MCP tool layer instead.
- No FINE tool may take free text that reaches a shell command.
- `get_tunnel_status` must stay available in both conditions, so the overlay layer has tooling just like the underlay.

**Fault pairs** (same tunnel-layer symptom, cause visible only one layer down):

| Pair | Symptom | a: overlay cause | b: underlay cause |
|---|---|---|---|
| 1 | Tunnel dead, no handshake | Peer removed from server wg config (`vpn_server_peer_removed`) | Edge router stops advertising server subnet in RIP (`rip_missing_route_advertisement`) |
| 3 | Handshake sent, never answered | Wrong peer public key (`vpn_peer_key_mismatch`) | Transit router drops UDP 51820 (`vpn_port_blocked_in_transit`) |
| 6 | No handshake, endpoint silent | Wrong endpoint IP in client wg config (`vpn_client_wrong_endpoint`) | Server public interface IP misconfigured (`vpn_server_public_ip_changed`) |

Pair 6 is weaker: pc1's wg config shows a different endpoint in each half (and a hand ping pc1 → 20.0.0.2 passes in 6a, fails in 6b), so it's reported separately. Since `ping_pair` was removed, no tool in either condition can make that exact ping. The halves are still told apart, equally in both conditions, by the mismatch between pc1's endpoint and vpn_server_1's eth0 address. The research doc's pair 6 note, which says the ping is "available in both conditions", is out of date. The doc also says the call-order handshake effect "should be noted under Limitations", but its Limitations list doesn't include it yet. The user updates the docx; don't edit it.

**Fault classes** (`problems/custom_fault_classes/`, all `MISCONFIGURATION`, added 2026-12-06). Each class copies its hand test in `documents/handtests/` exactly; don't add steps the hand test didn't have.
- Defaults are fixed (pc1, vpn_server_1, gateway_router, external_router_1), with no random choices. `--set` overrides are allowed, but `faulty_devices` (the ground truth) always uses the defaults, as the upstream classes do.
- WireGuard public keys are read live (`wg show wg0 public-key`). The 3a fake key is a `Params` default.
- All 6 share `symptom_desc = "Some hosts cannot reach services over the VPN."`, which must never differ between halves.
- 6a and 6b end by removing and re-adding pc1's peer on vpn_server_1, which clears the server's learned endpoint, as the hand tests did. 1a and 3a remove the peer as the fault itself. 1b and 3b don't touch it.
- inject/verify send no tunnel traffic (ping/curl), so pc1 stays cold.
- 1a's recover re-adds pc1 with `endpoint 10.0.0.2:51803`, copied from the hand test (the port is a typo; WireGuard roams it on pc1's next handshake).
- `host_vpn_membership_missing` and `host_incorrect_ip` stay registered on purpose.
- Evidence: `documents/phase-2/custom_fault_classes_results/`, with one fresh lab per fault: inject + verify, 4 symptom checks, recover, 4 restore checks, close. It also holds the pool/describe and toolmenu checks. All passed.

**Metric:** pass = RCA **F1 == 1.0**, meaning the agent named exactly the correct cause. NIKA's headline accuracy is a list-overlap check, so naming both or every cause still scores full marks; use F1 instead. Drop runs scored `-1` (invalid or failed) before averaging. Chance is about 25%, because scoring runs against the whole problem pool; report a confusion matrix. The LLM judge is secondary only.

**Phase status** (phases run strictly in order; any agent run before Phase 3 is complete gets thrown away):
- Phases 0–2 are done (lab bring-up, tool conditions + `tool_granularity` recording, hand-tested pairs, and, as a Phase 2 leftover finished 2026-12-06, the 6 fault problem classes).
- **Phase 3 (fairness check) is complete: all fixes and the v2 captures passed (2026-11-29) and the user signed it off.** Phase 4 can start. The v1 captures (`documents/phase-3/tools-*.txt`) matched, but a code review on 2026-11-28 found gaps, all of which favor FINE. In v1, FINE tools with free-text inputs let an agent run any shell command (`netstat` printed `BACKDOOR-WORKS`). FINE could also see facts COARSE could not, `ping_pair` had no COARSE equivalent, and `systemctl_ops` gave a FINE-only false clue. Fixes, in order:
  1. ✅ `ping_pair` removed from FINE (decorator commented out). `check_endpoint`'s comment, which wrongly claimed its matrix covers `ping_pair`, has been corrected.
  2. ✅ `systemctl_ops` removed from FINE the same way.
  3. ✅ `netstat` has no `args` input and always runs `-tuln`, as COARSE does on all 9 nodes.
  4. ✅ `curl_web_test` accepts only client hosts and `http://<web wg0 IP>:80`, built the way COARSE builds them (not hard-coded). `times` is removed and fixed at 3. Anything else is `[REJECTED]`.
  5. ✅ `get_host_net_config` and `get_tunnel_status` accept only the 5 end hosts (`hosts` + `servers["vpn"]` + `servers["web"]`); routers are `[REJECTED]`.
  6. ✅ Tool menu checked: FINE shows 9 tools, COARSE shows 3.
  7. ✅ Back-door test re-run: all 8 checks pass. Evidence: `documents/phase-3.v2/backdoor-check.txt`.
  8. ✅ `documents/phase-3.v2/capture_tools.py <label> <out_dir>` is the v2 capture script: no `ping_pair`/`systemctl_ops` calls, FRR tools on every router. It refuses to overwrite an existing capture. The v1 script in `documents/phase-3/` is kept unchanged as evidence.
  9. ✅ All seven captures re-run with the v2 script (2026-11-29). FINE and COARSE match in every one: per half, 52 matched sections, 0 different (the rest identical or differing only in counters/timers; `get_reachability` excluded). In the healthy baseline, pc1's handshake differs only because of the call-order effect below. The facts that tell each pair's halves apart appear identically in both conditions. Verdicts: `documents/phase-3.v2/baseline.v2/compare-baseline.txt` and `pair-*.v2/compare-*.txt`, made with `uv run python documents/phase-3.v2/compare_capture.py <tools-file>` (read-only).
  10. Don't fix `network None` in gateway_router's config. Leave it and keep it documented.

  **How the v2 captures were run** (repeat this exactly if they are ever redone):
  - A fresh `nika env run rip_small_internet_vpn -t s` lab for each of the 7 captures (baseline, 1a, 1b, 3a, 3b, 6a, 6b), closed after the restore. Check RIP has converged (`20.0.0.0/24` in gateway_router's `show ip route`) before starting.
  - Per half: `<half>-baseline.txt` (same checks as the v1 baseline, pings included), then the inject from `documents/handtests/pair-*/` with `<half>-fault-injection.txt` (immediate checks, about a 2 min wait or 2.5 min for 1b, post-wait checks), then `tools-<half>.txt`, then the restore and heal proof in `<half>-restore.txt`. 3a also gets `3a-fakekey.txt` (new key each run). The post-inject checks are the same commands as v1 (`documents/phase-3/pair-*/<half>-fault-injection.txt`), except: 3a adds one `wg show` on vpn_server_1 after the wait, and 3b's "forced ping" between the two handshake checks is pc1 → 172.16.1.1 (`-c 3`) instead of v1's pc1 → 172.16.1.21 and vpn_server_1 → pc1 (`-c 4`).
  - Files start with `## Phase 3 v2 — Pair <half> (…) — <Step>` and `## Session: <id>`, then each `(nika) uv run nika exec --session-id <id> …` command followed by its output, matching `documents/phase-3/`.
  - The user approves every inject and restore command before it runs.
- **Phase 4 (pilot) is done (2026-12-19):** pair 1 × 2 conditions × 2 repeats = 8 runs, `openai/gpt-5-mini`, all plumbing checks passed (`documents/phase-4/pilot/pilot_report.md`). The LLM judge bug (`llm_judge.py` sets `self.prompt = self.prompt.format(...)`, overwriting its template after the first call) was left unpatched: NIKA creates a new `LLMJudge` per session and calls it once, so it never triggers in these flows. Patch it before reusing one judge instance across sessions.
- **Phase 5 (full run) is done (2026-12-20):** 3 pairs × 2 halves × 2 conditions × 5 models × 5 repeats = **300 runs**, all `ok`, at code `65bc357` (`run_phase5.sh` refuses to start if `src/` differs). It replaced the original single-model plan of 120 runs. Results, report and per-session files are in `documents/phase-5/` (`phase5_report.md`, descriptive only). Stage A trials (`documents/phase-5/trials/`) are not part of the results. No code changes mid-run; if a bug turns up, fix it and restart all runs from zero.
- Phases 6 and 7 are analysis and write-up.

**Known quirks** (record them, don't "fix" them silently):
- `get_reachability` picks two destinations at random with no seed (`base_api.py`), so it's excluded from text diffs.
- `curl`/`ping` "read" tools can trigger WireGuard handshakes, which makes call order matter in healthy captures.
- gateway_router's RIP config contains `network None` (upstream `kathara_lab_generator.py` template).
- pc2 has no WireGuard interface, so its web tests always fail.
- `get_reachability` lists every host's real address in its header on every call (e.g. `"vpn_server_1":"20.0.0.5"` in 6b), whichever destinations it then picks.
- No tool in either condition runs `iptables`, so the 3b DROP rules are invisible in both. An agent can only infer 3b: keys correct, underlay ping works, handshakes unanswered. It's equal across conditions, but 3b is harder than 3a.
- vpn_server_1 → pc1 ping fails at once ("Destination Host Unreachable") in 3a but times out in 3b once the lab is warm, because the server has learned pc1's endpoint from earlier tunnel traffic. On a cold lab both halves behave the same (`documents/phase-3/pair-3/pair-3-coldstate-check.txt`). It only shows in hand checks; no tool runs that ping. Through the problem classes on fresh labs, all 6 faults gave "Destination Host Unreachable" (1b and 3b timed out in the warm hand tests), so the 4 symptom checks are identical within every pair.
- On a fresh lab the two web servers handshake on their own at startup; pc1 never does until something sends tunnel traffic.
- 1b converges fast: gateway_router dropped `20.0.0.0/24` about 10 s after `no network` (the hand test expected 2–3 min) and relearned it at once after recover. `verify_fault` still polls every 10 s for up to 180 s.

`results/`, `runtime/`, `.env`, `documents/handtests/Runbook.md` and `documents/*.docx` are gitignored.
