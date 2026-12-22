"""Read-only per-run analysis for Phase 5 run logs (trials or the 300 runs).

Usage: uv run python documents/phase-5b/analyze_runs.py <run_log.csv> [--json out.jsonl]
The log needs columns model, condition, fault, session_id, status (repeat optional).
Prints one line per run, then per-model token use and cost from documents/phase-5b/models.json.
Judge tokens are not counted by NIKA; they are estimated as len(parsed trace)/4 + prompt.
"""

import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

P5 = Path(__file__).resolve().parent
RESULTS = P5.parents[1] / "results"

FINE = {
    "get_reachability", "get_tunnel_status", "get_host_net_config", "netstat",
    "ip_addr_statistics", "curl_web_test", "frr_show_ip_route",
    "frr_show_running_config", "frr_exec",
}
COARSE = {"check_overlay", "check_underlay", "check_endpoint"}
SUBMIT = {"list_avail_problems", "submit"}
NEAR_MISS = {"vpn_server_peer_removed": "host_vpn_membership_missing",
             "vpn_server_public_ip_changed": "host_incorrect_ip"}
MAX_STEPS = 60
# API-level error signatures only (bare numbers like "564 B" in wg output are not HTTP codes).
ERR_PAT = re.compile(r"rate.?limit|error code: ?(429|5\d\d)|status(_code)?[=: ]+(429|5\d\d)|Internal Server Error|"
                     r"Bad Gateway|Service Unavailable|APIError|APITimeoutError|BadRequestError", re.I)


def load_prices():
    m = json.loads((P5 / "models.json").read_text())
    prices = {e["id"]: (float(e["prompt_usd_per_token"]), float(e["completion_usd_per_token"]))
              for e in m["agent_models"]}
    j = m["judge_model"]
    return prices, (float(j["prompt_usd_per_token"]), float(j["completion_usd_per_token"]))


def judge_in_estimate(events):
    """Approximate the judge's input tokens from the trace it is given (see llm_judge._parse_trace)."""
    kept = []
    for e in events:
        if e["event"] == "llm_start":
            kept.append(e.get("prompts", ""))
        elif e["event"] == "llm_end":
            kept.append(e.get("text", ""))
        else:
            kept.append(e)
    return len(json.dumps(kept, ensure_ascii=False)) // 4 + 1500


def analyze(row):
    sid = row["session_id"]
    d = RESULTS / sid
    out = {k: row.get(k) for k in ("repeat", "model", "condition", "fault", "session_id", "status")}
    if not sid or not (d / "messages.jsonl").exists():
        out["missing"] = True
        return out
    events = [json.loads(l) for l in (d / "messages.jsonl").read_text().splitlines() if l.strip()]
    metrics = json.loads((d / "eval_metrics.json").read_text()) if (d / "eval_metrics.json").exists() else {}
    run = json.loads((d / "run.json").read_text())
    sub = json.loads((d / "submission.json").read_text()) if (d / "submission.json").exists() else None
    judge = json.loads((d / "llm_judge.json").read_text()) if (d / "llm_judge.json").exists() else None

    diag = [e["tool"]["name"] for e in events if e["event"] == "tool_start" and e["agent"] == "diagnosis_agent"]
    subm = [e["tool"]["name"] for e in events if e["event"] == "tool_start" and e["agent"] != "diagnosis_agent"]
    allowed = FINE if row["condition"] == "fine" else COARSE
    answer = (sub or {}).get("root_cause_name") or []
    invalid_tc = sum(len(e.get("invalid_tool_calls") or []) for e in events if e["event"] == "llm_end")
    err_events = [str(e)[:200] for e in events if e["event"] in ("tool_error", "llm_end_error", "llm_error")]
    text_errs = sorted({m.group(0).lower() for e in events if e["event"] == "tool_end"
                        for m in [ERR_PAT.search(str(e["output"])[:400])] if m})
    out.update({
        "run_json_granularity": run.get("tool_granularity"),
        "run_json_model": run.get("model"),
        "submitted": sub is not None and "submit" in subm,
        "rca_f1": metrics.get("rca_f1"),
        "answer": answer,
        "multi_answer": len(answer) > 1,
        "near_miss": NEAR_MISS.get(row["fault"]) in answer if row["fault"] in NEAR_MISS else None,
        "steps": metrics.get("steps"),
        "tool_calls": metrics.get("tool_calls"),
        # -n 60 is LangGraph's recursion_limit (model + tool super-steps), so the agent stops after ~30
        # LLM steps; NIKA then logs this error event and submits "ERROR_MAX_STEPS_REACHED".
        "hit_step_limit": any("max recursion limit" in str(e) for e in events if e["event"] == "error"),
        "foreign_tools": sorted({t for t in diag if t not in allowed} | {t for t in subm if t not in SUBMIT}),
        "rejected": sum(1 for e in events if e["event"] == "tool_end" and "[REJECTED]" in str(e["output"])),
        "tool_errors": metrics.get("tool_errors"),
        "invalid_tool_calls": invalid_tc,
        "error_events": err_events,
        "api_error_hints": text_errs,
        "in": metrics.get("in_tokens") or 0,
        "out": metrics.get("out_tokens") or 0,
        "judge_overall": judge and judge["scores"]["overall_score"]["score"],
        "judge_in_est": judge_in_estimate(events),
    })
    return out


def main():
    log = Path(sys.argv[1])
    rows = list(csv.DictReader(log.open()))
    prices, (jp, jc) = load_prices()
    results = [analyze(r) for r in rows]
    if "--json" in sys.argv:
        Path(sys.argv[sys.argv.index("--json") + 1]).write_text("\n".join(json.dumps(r) for r in results) + "\n")
    for r in results:
        print(json.dumps(r))
    agg = defaultdict(lambda: {"runs": 0, "in": 0, "out": 0, "judge_in": 0, "agent_usd": 0.0, "judge_usd": 0.0})
    for r in results:
        if r.get("missing"):
            continue
        a = agg[r["model"]]
        p, c = prices.get(r["model"], (0, 0))
        a["runs"] += 1
        a["in"] += r["in"]
        a["out"] += r["out"]
        a["judge_in"] += r["judge_in_est"]
        a["agent_usd"] += r["in"] * p + r["out"] * c
        a["judge_usd"] += r["judge_in_est"] * jp + 1500 * jc  # ~1.5k judge output tokens per run
    print(json.dumps({"per_model": agg}, default=float))


if __name__ == "__main__":
    main()
