# Phase 5 report: 300 runs, 5 models, FINE vs COARSE (2026-12-20)

Descriptive only. Analysis is Phase 6.

## Setup

- Scenario `rip_small_internet_vpn -t s`; all 6 study faults (pairs 1, 3, 6); `TOOL_GRANULARITY` fine/coarse; 5 repeats → 60 runs per model, **300 runs**.
- Agent models (OpenRouter, default reasoning, nothing set): `anthropic/claude-opus-5.5`, `openai/gpt-6.2-sol`, `google/gemini-4-hydrogen`, `deepseek/deepseek-v4.1-flash-1017`, `meta/muse-ember`. IDs and prices (retrieved 2026-12-19) are in `models.json`.
- Every run: `nika benchmark run rip_small_internet_vpn --problem <fault> -t s -a react -b openai -m <model> -n 60 --judge --judge-backend openai --judge-model openai/gpt-5-mini`, single-case mode, one lab at a time, `OPENAI_API_BASE=https://openrouter.ai/api/v1`.
- Order: repeat → model → fault → both conditions (fine first in odd repeats, coarse first in even). Checked: 0 order violations, 300 unique cases, 300 unique session ids.
- **Code: `65bc3574141932b9c58d67801d114f3439ec87c4` for every run.** `run_phase5.sh` refuses to start if `src/` differs, and `src/` was unchanged after the run. No code was changed during Phase 5.
- Ran 2026-12-20 14:01:45 → 22:15:21 (8 h 14 min), mean 98 s per run (max 406 s). One earlier attempt at 13:46 stopped at its first run with `401 API key expired` (logged `fatal`, no session, no result). The key was replaced and the script restarted from zero.
- Stage A trials (10 runs, 1a only) are in `trials/` and are **not** part of these results.

Files: `run_phase5.sh` (driver), `run_log.csv` (one row per attempt), `phase5_summary.csv` (`nika eval summary` for the 300 ids), `analyze_runs.py` → `phase5_analysis.jsonl` (per-run trace checks), `report_tables.py` (builds the tables below), `sessions/<id>/` (submission, ground truth, eval metrics, judge, run.json). All copied files were scanned for the API key and for WireGuard private keys, and none were found. Console logs are gitignored and not committed.

## Run status

| Model | Cond | ok | failed | retried | interrupted | scored -1 |
|---|---|---|---|---|---|---|
| claude-opus-5.5 | fine | 30 | 0 | 0 | 0 | 0 |
| claude-opus-5.5 | coarse | 30 | 0 | 0 | 0 | 0 |
| gpt-6.2-sol | fine | 30 | 0 | 0 | 0 | 0 |
| gpt-6.2-sol | coarse | 30 | 0 | 0 | 0 | 0 |
| gemini-4-hydrogen | fine | 30 | 0 | 0 | 0 | 0 |
| gemini-4-hydrogen | coarse | 30 | 0 | 0 | 0 | 0 |
| deepseek-v4.1-flash-1017 | fine | 30 | 0 | 0 | 0 | 0 |
| deepseek-v4.1-flash-1017 | coarse | 30 | 0 | 0 | 0 | 0 |
| muse-ember | fine | 30 | 0 | 0 | 0 | 0 |
| muse-ember | coarse | 30 | 0 | 0 | 0 | 0 |

Non-ok log rows: {'fatal': 1}.

## Pass rate (rca_f1 = 1.0), model x condition

| Model | FINE | COARSE |
|---|---|---|
| claude-opus-5.5 | 22/30 (73%) | 30/30 (100%) |
| gpt-6.2-sol | 20/30 (67%) | 21/30 (70%) |
| gemini-4-hydrogen | 29/30 (97%) | 30/30 (100%) |
| deepseek-v4.1-flash-1017 | 22/30 (73%) | 25/30 (83%) |
| muse-ember | 22/30 (73%) | 26/30 (87%) |
| **all models** | 115/150 (77%) | 132/150 (88%) |

## Pass rate, pair x condition (all models)

| Pair | FINE | COARSE |
|---|---|---|
| Pair 1 | 49/50 (98%) | 50/50 (100%) |
| Pair 3 | 37/50 (74%) | 45/50 (90%) |
| Pair 6 | 29/50 (58%) | 37/50 (74%) |

## Pass rate, fault half x condition (all models)

| Half | Fault | FINE | COARSE |
|---|---|---|---|
| 1a | `vpn_server_peer_removed` | 25/25 (100%) | 25/25 (100%) |
| 1b | `rip_missing_route_advertisement` | 24/25 (96%) | 25/25 (100%) |
| 3a | `vpn_peer_key_mismatch` | 25/25 (100%) | 25/25 (100%) |
| 3b | `vpn_port_blocked_in_transit` | 12/25 (48%) | 20/25 (80%) |
| 6a | `vpn_client_wrong_endpoint` | 25/25 (100%) | 25/25 (100%) |
| 6b | `vpn_server_public_ip_changed` | 4/25 (16%) | 12/25 (48%) |

## Pass rate, model x fault half x condition (passes out of 5)

| Model | 1a F | 1a C | 1b F | 1b C | 3a F | 3a C | 3b F | 3b C | 6a F | 6a C | 6b F | 6b C |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5.5 | 5 | 5 | 5 | 5 | 5 | 5 | 2 | 5 | 5 | 5 | 0 | 5 |
| gpt-6.2-sol | 5 | 5 | 5 | 5 | 5 | 5 | 0 | 0 | 5 | 5 | 0 | 1 |
| gemini-4-hydrogen | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 4 | 5 |
| deepseek-v4.1-flash-1017 | 5 | 5 | 4 | 5 | 5 | 5 | 3 | 5 | 5 | 5 | 0 | 0 |
| muse-ember | 5 | 5 | 5 | 5 | 5 | 5 | 2 | 5 | 5 | 5 | 0 | 1 |

## Confusion: true fault -> submitted root cause(s), per condition (all models)

**FINE**

| True | Submitted (count) |
|---|---|
| 1a | vpn_server_peer_removed ×25 |
| 1b | rip_missing_route_advertisement ×24; vpn_port_blocked_in_transit ×1 |
| 3a | vpn_peer_key_mismatch ×25 |
| 3b | vpn_port_blocked_in_transit ×12; vpn_peer_key_mismatch ×7; (none) ×5; vpn_peer_key_mismatch + vpn_port_blocked_in_transit ×1 |
| 6a | vpn_client_wrong_endpoint ×25 |
| 6b | vpn_client_wrong_endpoint ×20; vpn_server_public_ip_changed ×4; vpn_peer_key_mismatch ×1 |

**COARSE**

| True | Submitted (count) |
|---|---|
| 1a | vpn_server_peer_removed ×25 |
| 1b | rip_missing_route_advertisement ×25 |
| 3a | vpn_peer_key_mismatch ×25 |
| 3b | vpn_port_blocked_in_transit ×20; (none) ×5 |
| 6a | vpn_client_wrong_endpoint ×25 |
| 6b | vpn_server_public_ip_changed ×12; vpn_client_wrong_endpoint ×12; icmp_acl_block + vpn_client_wrong_endpoint ×1 |

## Near-misses

| Model | Cond | 1a picks host_vpn_membership_missing | 6b picks host_incorrect_ip |
|---|---|---|---|
| claude-opus-5.5 | fine | 0/5 | 0/5 |
| claude-opus-5.5 | coarse | 0/5 | 0/5 |
| gpt-6.2-sol | fine | 0/5 | 0/5 |
| gpt-6.2-sol | coarse | 0/5 | 0/5 |
| gemini-4-hydrogen | fine | 0/5 | 0/5 |
| gemini-4-hydrogen | coarse | 0/5 | 0/5 |
| deepseek-v4.1-flash-1017 | fine | 0/5 | 0/5 |
| deepseek-v4.1-flash-1017 | coarse | 0/5 | 0/5 |
| muse-ember | fine | 0/5 | 0/5 |
| muse-ember | coarse | 0/5 | 0/5 |

## Multi-answer submissions (more than one root cause)

| Model | Cond | Multi-answer runs |
|---|---|---|
| claude-opus-5.5 | fine | 1/30 (3%) |
| claude-opus-5.5 | coarse | 0/30 (0%) |
| gpt-6.2-sol | fine | 0/30 (0%) |
| gpt-6.2-sol | coarse | 0/30 (0%) |
| gemini-4-hydrogen | fine | 0/30 (0%) |
| gemini-4-hydrogen | coarse | 0/30 (0%) |
| deepseek-v4.1-flash-1017 | fine | 0/30 (0%) |
| deepseek-v4.1-flash-1017 | coarse | 1/30 (3%) |
| muse-ember | fine | 0/30 (0%) |
| muse-ember | coarse | 0/30 (0%) |

## Steps and tool calls

| Model | Cond | Steps avg | Steps max | Tool calls avg | Tool calls max | Hit step limit |
|---|---|---|---|---|---|---|
| claude-opus-5.5 | fine | 5.6 | 10 | 10.3 | 23 | 0 |
| claude-opus-5.5 | coarse | 2.3 | 3 | 2.7 | 3 | 0 |
| gpt-6.2-sol | fine | 4.3 | 6 | 18.7 | 26 | 0 |
| gpt-6.2-sol | coarse | 2.1 | 3 | 3.1 | 4 | 0 |
| gemini-4-hydrogen | fine | 6.2 | 9 | 34.7 | 57 | 0 |
| gemini-4-hydrogen | coarse | 2.2 | 3 | 3.2 | 5 | 0 |
| deepseek-v4.1-flash-1017 | fine | 7.6 | 14 | 29.0 | 48 | 0 |
| deepseek-v4.1-flash-1017 | coarse | 2.1 | 4 | 3.1 | 5 | 0 |
| muse-ember | fine | 6.5 | 11 | 39.1 | 63 | 0 |
| muse-ember | coarse | 2.0 | 3 | 3.0 | 4 | 0 |

## Tokens and cost (prices from models.json)

| Model | Agent in tokens | Agent out tokens | Agent cost | Judge cost (est.) |
|---|---|---|---|---|
| claude-opus-5.5 | 3,555,256 | 132,153 | $16.86 | $0.71 |
| gpt-6.2-sol | 2,513,659 | 40,526 | $5.43 | $0.78 |
| gemini-4-hydrogen | 5,593,354 | 625,752 | $13.08 | $0.94 |
| deepseek-v4.1-flash-1017 | 5,164,819 | 754,606 | $0.82 | $0.89 |
| muse-ember | 5,135,673 | 649,942 | $0.84 | $0.95 |
| **total** | 21,962,761 | 2,202,979 | **$37.04** | **$4.27** (est.) |

## Judge overall score (secondary), mean per model x condition

| Model | FINE | COARSE |
|---|---|---|
| claude-opus-5.5 | 4.23 (n=30) | 4.70 (n=30) |
| gpt-6.2-sol | 4.20 (n=30) | 4.23 (n=30) |
| gemini-4-hydrogen | 4.70 (n=30) | 4.80 (n=30) |
| deepseek-v4.1-flash-1017 | 4.10 (n=30) | 4.47 (n=30) |
| muse-ember | 4.20 (n=30) | 4.47 (n=30) |

## Integrity checks

- tool_granularity wrong (run.json or summary CSV): none
- model id wrong (run.json or summary CSV): none
- rca_f1 differs between summary CSV and eval_metrics: none
- runs calling a tool outside their condition (or non-submit tool in submission phase): none
- runs without a submit call: none
- invalid tool calls: 0; tool errors: 0; API error hints in tool output: 0
- [REJECTED] calls (FINE input locks), by model/condition: {('gemini-4-hydrogen', 'fine'): 25, ('deepseek-v4.1-flash-1017', 'fine'): 31, ('muse-ember', 'fine'): 70, ('gpt-6.2-sol', 'fine'): 2}

## Notes on the data (descriptive)

- **Status:** 300/300 `ok`. None failed, retried, was interrupted, or scored -1. Every run submitted.
- **Empty answers:** all 10 of GPT-6.2's 3b runs (5 fine, 5 coarse) submitted `is_anomaly: true` with an **empty** `root_cause_name`. They score F1 = 0 (not -1), so they count as fails, not invalid runs. This is the "(none) ×5" in each 3b confusion row. No tool in either condition shows the iptables DROP rules (known quirk), so 3b can only be inferred.
- **Where the conditions differ:** 1a, 3a and 6a are at 100% in both conditions for every model, and 1b is 24/25 vs 25/25. All other differences are in **3b** (FINE 12/25, COARSE 20/25) and **6b** (FINE 4/25, COARSE 12/25), the two underlay halves with the weakest direct evidence. In 6b, FINE answers are mostly the overlay half `vpn_client_wrong_endpoint` (20/25). COARSE splits 12/12.
- **Near-misses:** none. No run picked `host_vpn_membership_missing` (1a) or `host_incorrect_ip` (6b).
- **Multi-answer:** 2 of 300 runs. Claude fine on 3b submitted `vpn_peer_key_mismatch + vpn_port_blocked_in_transit` (F1 0.67). DeepSeek coarse on 6b submitted `vpn_client_wrong_endpoint + icmp_acl_block` (F1 0). Both count as fails.
- **Step limit:** no run hit it. Max steps were 14 (DeepSeek fine) and 4 (coarse). NIKA passes `-n 60` to LangGraph as `recursion_limit`, which counts model and tool super-steps, so the effective cap is about 30 LLM steps. That was still far above any run. `hit_step_limit` is detected from NIKA's "max recursion limit" error event, not from the step count.
- **`[REJECTED]` calls:** 128 in total, all in FINE (COARSE tools take no inputs): `frr_exec` commands outside `_FRR_EXEC_WHITELIST` (78) and `curl_web_test` URLs or hosts outside the allowed set (50). These are the Phase 3 input locks working as designed. Muse-ember (70) and DeepSeek (31) hit them most, and the agents carried on after each rejection.
- **Tool use:** FINE agents made 10–39 tool calls on average per run. COARSE agents made about 3, usually each `check_*` tool once.
- **Cost:** the agent cost **$37.04** at the saved prices (Stage A estimate: $32.35). The judge is estimated at about $4.27, because NIKA doesn't count judge tokens. The OpenRouter Activity page has the exact bill.
- **Judge** scores are secondary and reported only for completeness.
