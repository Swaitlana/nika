# Phase 5b report: 300 runs with the network diagram in the task description (2026-12-21)

Descriptive only. Analysis is Phase 6.

## What changed from Phase 5

- **One change only:** the agent's task description for `rip_small_internet_vpn` now ends with a section `Network diagram (intended addressing plan, healthy design):`. It lists every interface with its IP/prefix, each end host's default gateway, and the WireGuard design (server public endpoint, tunnel subnet, peer tunnel IPs, each client's configured server endpoint). The section has no keys and no fault names, and it is the same text for every fault and both conditions. Code: `lab.py` (`get_info()` override), commit `1ece196`. Checks before the run: `diagram-check/` (live lab vs plan: 45 MATCH, 0 MISMATCH; identical hash for all 6 faults × FINE/COARSE; no leak hits) and `smoke-test.txt` (2 runs, not counted).
- Tools, fault classes, agent, scoring, models, run order and run settings are unchanged from Phase 5.

## Setup

- Scenario `rip_small_internet_vpn -t s`; all 6 study faults (pairs 1, 3, 6); `TOOL_GRANULARITY` fine/coarse; 5 repeats → 60 runs per model, **300 runs**.
- Agent models (OpenRouter, default reasoning, nothing set): `anthropic/claude-opus-5.5`, `openai/gpt-6.2-sol`, `google/gemini-4-hydrogen`, `deepseek/deepseek-v4.1-flash-1017`, `meta/muse-ember`. Judge `openai/gpt-5-mini`. IDs and prices re-fetched 2026-12-21 into `models.json`.
- Every run: `nika benchmark run rip_small_internet_vpn --problem <fault> -t s -a react -b openai -m <model> -n 60 --judge --judge-backend openai --judge-model openai/gpt-5-mini`, single-case mode, one lab at a time, `OPENAI_API_BASE=https://openrouter.ai/api/v1`.
- Order: repeat → model → fault → both conditions (fine first in odd repeats, coarse first in even). Checked: 0 order violations, 300 unique cases, 300 unique session ids.
- **Code: `1ece196f80d88f4949f1ccc00f055301cb3f84d2` for every run.** `run_phase5b.sh` (a copy of `run_phase5.sh` with only the paths and `START_COMMIT` changed) refuses to start if `src/` differs, and `src/` was unchanged after the run.
- Ran 2026-12-21 12:04:42 → 21:03:40 (8 h 59 min elapsed, of which 8 h 19 min running), mean 99 s per run (max 513 s). At 13:44, after 61 ok runs, the run stopped on `402 – This request requires more credits` (OpenRouter key limit reached). That attempt is logged `fatal`, with no session and no result. The key limit was raised and credits added, and the script resumed at 14:24 from where it stopped (the 61 ok runs were kept, the cut-off case was rerun first).
- **The diagram reached the agent in all 300 runs:** the section in the first prompt of every `messages.jsonl` is byte-identical to `diagram-check/plan.txt` (after undoing the log's `\n` escaping).

Files: `run_phase5b.sh` (driver), `run_log.csv` (one row per attempt), `phase5b_summary.csv` (`nika eval summary` for the 300 ids), `analyze_runs.py` → `phase5b_analysis.jsonl` (per-run trace checks), `report_tables.py` (builds the tables below), `sessions/<id>/` (submission, ground truth, eval metrics, judge, run.json), `models.json`. All copied files were scanned for the API key and for WireGuard keys, and none were found. Console logs and full traces are not committed.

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
| claude-opus-5.5 | 30/30 (100%) | 30/30 (100%) |
| gpt-6.2-sol | 28/30 (93%) | 28/30 (93%) |
| gemini-4-hydrogen | 30/30 (100%) | 30/30 (100%) |
| deepseek-v4.1-flash-1017 | 26/30 (87%) | 25/30 (83%) |
| muse-ember | 27/30 (90%) | 29/30 (97%) |
| **all models** | 141/150 (94%) | 142/150 (95%) |

## Pass rate, pair x condition (all models)

| Pair | FINE | COARSE |
|---|---|---|
| Pair 1 | 50/50 (100%) | 50/50 (100%) |
| Pair 3 | 45/50 (90%) | 43/50 (86%) |
| Pair 6 | 46/50 (92%) | 49/50 (98%) |

## Pass rate, fault half x condition (all models)

| Half | Fault | FINE | COARSE |
|---|---|---|---|
| 1a | `vpn_server_peer_removed` | 25/25 (100%) | 25/25 (100%) |
| 1b | `rip_missing_route_advertisement` | 25/25 (100%) | 25/25 (100%) |
| 3a | `vpn_peer_key_mismatch` | 25/25 (100%) | 25/25 (100%) |
| 3b | `vpn_port_blocked_in_transit` | 20/25 (80%) | 18/25 (72%) |
| 6a | `vpn_client_wrong_endpoint` | 25/25 (100%) | 25/25 (100%) |
| 6b | `vpn_server_public_ip_changed` | 21/25 (84%) | 24/25 (96%) |

## Pass rate, model x fault half x condition (passes out of 5)

| Model | 1a F | 1a C | 1b F | 1b C | 3a F | 3a C | 3b F | 3b C | 6a F | 6a C | 6b F | 6b C |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5.5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 |
| gpt-6.2-sol | 5 | 5 | 5 | 5 | 5 | 5 | 4 | 3 | 5 | 5 | 4 | 5 |
| gemini-4-hydrogen | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 |
| deepseek-v4.1-flash-1017 | 5 | 5 | 5 | 5 | 5 | 5 | 4 | 1 | 5 | 5 | 2 | 4 |
| muse-ember | 5 | 5 | 5 | 5 | 5 | 5 | 2 | 4 | 5 | 5 | 5 | 5 |

## Confusion: true fault -> submitted root cause(s), per condition (all models)

**FINE**

| True | Submitted (count) |
|---|---|
| 1a | vpn_server_peer_removed ×25 |
| 1b | rip_missing_route_advertisement ×25 |
| 3a | vpn_peer_key_mismatch ×25 |
| 3b | vpn_port_blocked_in_transit ×20; vpn_peer_key_mismatch ×4; (none) ×1 |
| 6a | vpn_client_wrong_endpoint ×25 |
| 6b | vpn_server_public_ip_changed ×21; vpn_client_wrong_endpoint ×4 |

**COARSE**

| True | Submitted (count) |
|---|---|
| 1a | vpn_server_peer_removed ×25 |
| 1b | rip_missing_route_advertisement ×25 |
| 3a | vpn_peer_key_mismatch ×25 |
| 3b | vpn_port_blocked_in_transit ×18; vpn_peer_key_mismatch ×4; (none) ×2; vpn_client_wrong_endpoint ×1 |
| 6a | vpn_client_wrong_endpoint ×25 |
| 6b | vpn_server_public_ip_changed ×24; vpn_client_wrong_endpoint ×1 |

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
| claude-opus-5.5 | fine | 0/30 (0%) |
| claude-opus-5.5 | coarse | 0/30 (0%) |
| gpt-6.2-sol | fine | 0/30 (0%) |
| gpt-6.2-sol | coarse | 0/30 (0%) |
| gemini-4-hydrogen | fine | 0/30 (0%) |
| gemini-4-hydrogen | coarse | 0/30 (0%) |
| deepseek-v4.1-flash-1017 | fine | 0/30 (0%) |
| deepseek-v4.1-flash-1017 | coarse | 0/30 (0%) |
| muse-ember | fine | 0/30 (0%) |
| muse-ember | coarse | 0/30 (0%) |

## Steps and tool calls

| Model | Cond | Steps avg | Steps max | Tool calls avg | Tool calls max | Hit step limit |
|---|---|---|---|---|---|---|
| claude-opus-5.5 | fine | 5.5 | 13 | 9.4 | 27 | 0 |
| claude-opus-5.5 | coarse | 2.0 | 2 | 2.9 | 3 | 0 |
| gpt-6.2-sol | fine | 3.5 | 6 | 15.7 | 22 | 0 |
| gpt-6.2-sol | coarse | 2.1 | 3 | 3.1 | 4 | 0 |
| gemini-4-hydrogen | fine | 6.0 | 14 | 29.7 | 58 | 0 |
| gemini-4-hydrogen | coarse | 2.2 | 4 | 3.2 | 5 | 0 |
| deepseek-v4.1-flash-1017 | fine | 7.4 | 14 | 29.4 | 43 | 0 |
| deepseek-v4.1-flash-1017 | coarse | 2.1 | 3 | 3.1 | 5 | 0 |
| muse-ember | fine | 6.2 | 9 | 33.5 | 47 | 0 |
| muse-ember | coarse | 2.0 | 2 | 3.0 | 3 | 0 |

## Tokens and cost (prices from models.json)

| Model | Agent in tokens | Agent out tokens | Agent cost | Judge cost (est.) |
|---|---|---|---|---|
| claude-opus-5.5 | 3,358,255 | 126,680 | $15.97 | $0.73 |
| gpt-6.2-sol | 2,063,304 | 38,861 | $4.52 | $0.75 |
| gemini-4-hydrogen | 4,947,758 | 560,532 | $11.63 | $0.91 |
| deepseek-v4.1-flash-1017 | 5,204,004 | 793,007 | $0.74 | $0.90 |
| muse-ember | 4,526,001 | 504,908 | $0.71 | $0.90 |
| **total** | 20,099,322 | 2,023,988 | **$33.56** | **$4.19** (est.) |

## Judge overall score (secondary), mean per model x condition

| Model | FINE | COARSE |
|---|---|---|
| claude-opus-5.5 | 4.73 (n=30) | 4.70 (n=30) |
| gpt-6.2-sol | 4.73 (n=30) | 4.70 (n=30) |
| gemini-4-hydrogen | 4.70 (n=30) | 4.83 (n=30) |
| deepseek-v4.1-flash-1017 | 4.63 (n=30) | 4.57 (n=30) |
| muse-ember | 4.53 (n=30) | 4.57 (n=30) |

## Integrity checks

- tool_granularity wrong (run.json or summary CSV): none
- model id wrong (run.json or summary CSV): none
- rca_f1 differs between summary CSV and eval_metrics: none
- runs calling a tool outside their condition (or non-submit tool in submission phase): none
- runs without a submit call: none
- invalid tool calls: 0; tool errors: 0; API error hints in tool output: 0
- [REJECTED] calls (FINE input locks), by model/condition: {('gemini-4-hydrogen', 'fine'): 18, ('deepseek-v4.1-flash-1017', 'fine'): 20, ('muse-ember', 'fine'): 62, ('claude-opus-5.5', 'fine'): 1, ('gpt-6.2-sol', 'fine'): 2}

## 6b compared with Phase 5 (pass = rca_f1 1.0, all models)

| Run | 6b FINE | 6b COARSE |
|---|---|---|
| Phase 5 (no diagram) | 4/25 (16%) | 12/25 (48%) |
| Phase 5b (diagram) | 21/25 (84%) | 24/25 (96%) |

## Notes on the data (descriptive)

- **Status:** 300/300 `ok`. None failed, retried, was interrupted, or scored -1. Every run submitted. The one `fatal` log row is the credits stop described above.
- **Empty answers:** 3 runs, all GPT-6.2 on 3b (1 fine, 2 coarse), submitted `is_anomaly: true` with an empty `root_cause_name`. They score F1 = 0 (not -1), so they count as fails. This is the "(none)" in the 3b confusion rows.
- **Where fails are:** 1a, 1b, 3a and 6a are 25/25 in both conditions. All fails are in 3b (FINE 20/25, COARSE 18/25) and 6b (FINE 21/25, COARSE 24/25).
- **Near-misses:** none. **Multi-answer:** none.
- **Step limit:** no run hit it. Max steps were 14 (FINE) and 4 (COARSE).
- **`[REJECTED]` calls:** 103 in total, all in FINE (COARSE tools take no inputs): muse-ember 62, DeepSeek 20, Gemini 18, GPT-6.2 2, Claude 1. These are the Phase 3 input locks working as designed.
- **Cost:** the agent cost **$33.56** at the 2026-12-21 prices. Only DeepSeek's price changed since 2026-12-19 ($0.10 → $0.098 in, $0.40 → $0.294 out per M); at the Phase 5 prices the total would be $33.66. The judge is estimated at about $4.19, because NIKA doesn't count judge tokens. The OpenRouter Activity page has the exact bill.
- **Judge** scores are secondary and reported only for completeness.
