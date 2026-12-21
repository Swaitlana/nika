# Phase 5 Stage A: model check and trial runs (2026-12-19)

Trial runs only. **They are not part of the 300 Phase 5 results.**

- Code at the start of Phase 5: `65bc3574141932b9c58d67801d114f3439ec87c4` (also in `../models.json`).
- Model IDs and prices: `../models.json`. All 5 agent models and the judge (`openai/gpt-5-mini`) exist on OpenRouter, with tool calling and structured output.
- Driver: `../run_trials.sh`, single-case `nika benchmark run rip_small_internet_vpn --problem vpn_server_peer_removed -t s -a react -b openai -m <model> -n 60 --judge --judge-backend openai --judge-model openai/gpt-5-mini`, fine then coarse, one lab at a time. 10 runs, 14:27–14:40, all `ok`, and no labs were left running.
- Per-run detail: `trial_log.csv`, `trial_analysis.jsonl` (from `../analyze_runs.py`).

## Trial runs (fault 1a `vpn_server_peer_removed`)

| Model | Cond | Finished | Tools called | Submitted | rca_f1 | Steps | Tool calls | In / out tokens | Judge | Errors |
|---|---|---|---|---|---|---|---|---|---|---|
| anthropic/claude-opus-5.5 | fine | yes | yes | yes | 1.0 | 5 | 7 | 36,457 / 1,722 | 5 | none |
| anthropic/claude-opus-5.5 | coarse | yes | yes | yes | 1.0 | 3 | 3 | 95,716 / 1,857 | 5 | none |
| openai/gpt-6.2-sol | fine | yes | yes | yes | 1.0 | 4 | 18 | 47,268 / 801 | 5 | none |
| openai/gpt-6.2-sol | coarse | yes | yes | yes | 1.0 | 2 | 3 | 40,413 / 510 | 5 | none |
| google/gemini-4-hydrogen | fine | yes | yes | yes | 1.0 | 4 | 27 | 67,557 / 5,962 | 5 | none |
| google/gemini-4-hydrogen | coarse | yes | yes | yes | 1.0 | 2 | 3 | 44,541 / 5,245 | 5 | none |
| deepseek/deepseek-v4.1-flash-1017 | fine | yes | yes | yes | 1.0 | 6 | 25 | 70,326 / 8,934 | 5 | 1 `[REJECTED]` call (see below) |
| deepseek/deepseek-v4.1-flash-1017 | coarse | yes | yes | yes | 1.0 | 2 | 3 | 40,934 / 5,831 | 5 | none |
| meta/muse-ember | fine | yes | yes | yes | 1.0 | 5 | 30 | 84,712 / 10,753 | 5 | none |
| meta/muse-ember | coarse | yes | yes | yes | 1.0 | 2 | 3 | 41,474 / 4,622 | 4 | none |

Checks across all 10: each submitted exactly one cause; `tool_granularity` and model id in `run.json` are correct; each condition used only its own tools; there were no tool errors, no invalid or malformed tool calls, and no rate-limit or 5xx errors in the traces or console logs; and no run came near 60 steps (max 6).

The one rejection: deepseek (fine) asked `frr_exec` for `show ip rip neighbors`. That's not in `_FRR_EXEC_WHITELIST`, so it got `[REJECTED]`. This is the Phase 3 input lock working as designed, not a bug. The agent carried on and solved the case.

## Cost estimate for Phase 5 (60 runs per model)

Average trial cost per run × 60, at the `models.json` prices. Judge input is estimated as (trace size / 4) plus the prompt, with about 1.5k judge output per run. NIKA doesn't count judge tokens.

| Model | Agent $/run | Agent, 60 runs | Judge, 60 runs |
|---|---|---|---|
| anthropic/claude-opus-5.5 ($4 / $20 per M) | 0.300 | $18.01 | $0.72 |
| openai/gpt-6.2-sol ($2 / $10) | 0.094 | $5.65 | $0.78 |
| google/gemini-4-hydrogen ($1.5 / $7.5) | 0.126 | $7.57 | $0.85 |
| deepseek/deepseek-v4.1-flash-1017 ($0.1 / $0.4) | 0.0085 | $0.51 | $0.84 |
| meta/muse-ember ($0.1 / $0.5) | 0.010 | $0.61 | $0.87 |
| **Total (300 runs)** | | **$32.35** | **$4.07** |

**Point estimate: about $36 for all of Phase 5.** The trials only used 1a. Other faults, especially 1b, 3b and 6b in FINE, may need more router calls and steps, and gpt-5-mini's judge reasoning tokens could be well above 1.5k. A budget of **about $55 (1.5×)** is safer. The OpenRouter Activity page has the real totals.

Time: the trials averaged about 80 s per run, so 300 runs take about 6.5–7 h, plus retries.

## Point to discuss before Stage B

All 10 trials scored F1 = 1.0 in both conditions, with every model given the judge's top or near-top score. On 1a these models may be at the ceiling, which would leave no room to see a FINE vs COARSE difference (the gpt-5-mini pilot showed 0/4 vs 4/4). This is one fault only, and the harder halves (3b, 6b) may still separate them. But if every model passes nearly every case, Phase 5 can't answer the research question.
