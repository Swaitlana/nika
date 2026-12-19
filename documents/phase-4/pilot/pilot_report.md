# Phase 4 pilot report: pair 1, 8 runs (2026-12-19)

**Setup.** `rip_small_internet_vpn -t s`; faults 1a `vpn_server_peer_removed` and 1b `rip_missing_route_advertisement`; `TOOL_GRANULARITY` fine/coarse; 2 repeats in the order r1 fine, r1 coarse, r2 fine, r2 coarse. Agent `react`, `-n 60`. Agent and judge model `openai/gpt-5-mini` via **OpenRouter** (NIKA `-b openai` backend with `OPENAI_API_BASE=https://openrouter.ai/api/v1`; no code change). Driver: `run_pilot.sh` (NIKA `nika benchmark run --csv pilot.csv`, unchanged). All 8 runs ran 13:26–13:40, one lab at a time, script exit 0, and no labs were left running.

Files: `pilot.csv`, `run_pilot.sh`, `run_log.txt`, `pilot_summary.csv` (`nika eval summary` for the 8 ids), `analyze_pilot.py` (read-only trace checks), `sessions/<id>/` (submission, ground truth, eval metrics, judge, run.json; scanned for the API key and for WireGuard private keys, none found).

## Results

| # | Fault | Cond | rca_f1 | Submitted root cause(s) | Steps | Tool calls | In / out tokens | Judge | Step limit hit |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 1a | fine | 0.0 | vpn_peer_key_mismatch, vpn_client_wrong_endpoint, vpn_port_blocked_in_transit | 4 | 9 | 20,534 / 8,012 | 3 | no |
| 2 | 1b | fine | 0.0 | vpn_port_blocked_in_transit, host_static_blackhole | 4 | 12 | 27,233 / 6,985 | 2 | no |
| 3 | 1a | coarse | **1.0** | vpn_server_peer_removed | 2 | 3 | 40,409 / 5,591 | 4 | no |
| 4 | 1b | coarse | **1.0** | rip_missing_route_advertisement | 2 | 3 | 40,190 / 6,629 | 4 | no |
| 5 | 1a | fine | 0.0 | rip_missing_route_advertisement, host_vpn_membership_missing, vpn_peer_key_mismatch | 2 | 19 | 19,141 / 5,142 | 3 | no |
| 6 | 1b | fine | 0.0 | vpn_port_blocked_in_transit | 5 | 15 | 58,458 / 5,861 | 3 | no |
| 7 | 1a | coarse | **1.0** | vpn_server_peer_removed | 2 | 3 | 40,386 / 3,930 | 5 | no |
| 8 | 1b | coarse | **1.0** | rip_missing_route_advertisement | 2 | 3 | 40,235 / 5,548 | 4 | no |

Runs are listed in run order. Session ids are in `run_log.txt`. "Steps" is NIKA's count, which equals the number of diagnosis-phase LLM calls. "Tool calls" counts diagnosis tools only.

**Pass rate (F1 = 1.0):** COARSE 4/4, FINE 0/4.

## Answers to the checks

1. **All 8 finished and submitted?** Yes. Every run wrote `submission.json`, and none scored -1. All 8 got detection right (`is_anomaly`). The FINE failures are wrong answers, not errors.
2. **`tool_granularity` correct?** Yes. `run.json` and `pilot_summary.csv` show `fine` for runs 1, 2, 5, 6 and `coarse` for 3, 4, 7, 8, matching the env var each step used.
3. **Judge ran for all 8 and saved?** Yes. Each session has `llm_judge.json`, and the judge scores are in the summary CSV (overall: fine 3, 2, 3, 3; coarse 4, 4, 5, 4). The `llm_judge.py` prompt-overwrite bug did not affect this run: NIKA makes a new `LLMJudge` for each session and calls it once.
4. **Only own tools?** Yes. FINE called only `get_reachability`, `get_tunnel_status`, `get_host_net_config`, `netstat`, `ip_addr_statistics`, `curl_web_test`, `frr_show_ip_route`, `frr_show_running_config`. It never used `frr_exec`. COARSE called only `check_overlay`, `check_underlay`, `check_endpoint`, each exactly once per run. The submission phase called only `list_avail_problems` and `submit`. No calls were `[REJECTED]` and no tool errors occurred.
5. **60-step limit hit?** No. The highest step count was **5** in FINE and **2** in COARSE. Agents stop on their own long before the limit, so `-n 60` never mattered.
6. **`host_vpn_membership_missing` picked?** Once: run 5 (FINE, 1a, repeat 2), alongside two other causes. It counts as a near-miss, but the run still scored F1 = 0.
7. **RIP state in 1a runs (20.0.0.0/24 on gateway_router):** present in all 4 runs. Runs 1, 3, 7: present, read directly. Run 5: present (`R>* 20.0.0.0/24 [120/2] via 192.168.0.6`). Its four parallel `frr_show_ip_route` outputs were matched to gateway_router by its connected networks 192.168.0.2/31, .4/31 and .6/31. So RIP had settled before the 1a fault went in, even without an extra wait. For reference, in all 4 1b runs the route was missing on gateway_router, as the fault intends.
8. **Difficulty:** the conditions did **not** both get all 8 right, so there's no sign the pair is too easy. COARSE was perfect and FINE got nothing right, though. With 2 runs per cell this is not evidence of an effect, but the gap is large enough to discuss before Phase 5 (see notes).
9. **Cost:** the agent used 286,586 input and 47,698 output tokens in total (334,284 overall) across the 8 runs. At OpenRouter's listed gpt-5-mini price on 2026-12-19 ($0.25 / $2.00 per M), that's about **$0.17**. Judge calls are extra, and NIKA doesn't count their tokens. The OpenRouter Activity page has the exact total.

## Notes for discussion before Phase 5

- **The FINE agents had the evidence and misread it.** In all 4 FINE runs the agent called `get_tunnel_status` on pc1 and vpn_server_1 and read router tables. In 1a it saw vpn_server_1 had no pc1 peer, but run 1 put the blame on pc1-side causes and run 5 named three causes. In 1b the agents read route tables where 20.0.0.0/24 was missing but still concluded "RIP OK" or blamed transit filtering. COARSE gets all the evidence in one structured dump (about 40k input tokens in 2 steps), and the agent answered with one cause every time.
- **Agents stop early in both conditions (2–5 steps).** FINE agents make one or two rounds of parallel calls, then write a report. How short the runs are matters as much as the 60-step limit, and it is a property of the `react` agent and its prompt. It's equal across conditions, but worth naming as a limitation.
- **Multi-answer submissions:** FINE often submitted 2–3 causes (runs 1, 2, 5). F1 penalises this as intended, but NIKA's list-overlap accuracy also gave 0.0 here because none of the causes was correct.
- **The `network None` quirk surfaced:** run 6 (FINE, 1b) mentioned gateway_router's `network None` line as an anomaly. It's visible in both conditions (running-config is in `check_underlay` too).
- **The model name is recorded as `openai/gpt-5-mini`** (OpenRouter id). Phase 5 must use the same string (or the multi-vendor list, once decided).
- Console logs (`console-*.log`, about 5.6 MB of MCP server output) are kept on disk but not committed.
