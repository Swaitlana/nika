"""Read-only analysis of the Phase 4 pilot traces (results/<id>/messages.jsonl).

Usage: uv run python documents/phase-4/pilot/analyze_pilot.py
Reads run_log.txt for the 8 session ids; prints one JSON line per run plus a few totals.
"""

import ast
import json
import re
from pathlib import Path

PILOT_DIR = Path(__file__).resolve().parent
RESULTS = PILOT_DIR.parents[2] / "results"

FINE = {
    "get_reachability", "get_tunnel_status", "get_host_net_config", "netstat",
    "ip_addr_statistics", "curl_web_test", "frr_show_ip_route",
    "frr_show_running_config", "frr_exec",
}
COARSE = {"check_overlay", "check_underlay", "check_endpoint"}
SUBMIT = {"list_avail_problems", "submit"}
MAX_STEPS = 60
GW_ROUTE = re.compile(r"20\.0\.0\.0/24")


def session_ids():
    for line in (PILOT_DIR / "run_log.txt").read_text().splitlines():
        if line[:1].isdigit():
            yield [p.strip() for p in line.split("|")]


def tool_name_of_end(output: str) -> str | None:
    m = re.search(r"\bname='([a-z_]+)'", output)
    return m.group(1) if m else None


def gw_route_check(events):
    """Return 'present' / 'MISSING' / 'not checked' for 20.0.0.0/24 on gateway_router.

    COARSE: check_underlay labels each router (===== gateway_router =====).
    FINE: frr_show_ip_route has no router label in its output; we pair it to its
    tool_start only when that LLM step issued exactly one frr_show_ip_route call.
    """
    seen = []
    batch_inputs = []  # frr_show_ip_route inputs started since the last llm_end
    pending_gw = []
    for e in events:
        ev = e["event"]
        if ev == "llm_end":
            batch_inputs = []
        elif ev == "tool_start" and e["tool"]["name"] == "frr_show_ip_route":
            batch_inputs.append(e["input"])
            pending_gw = batch_inputs[:]
        elif ev == "tool_end":
            out = str(e["output"])
            name = tool_name_of_end(out)
            if name == "check_underlay":
                m = re.search(r"===== gateway_router =====(.*?)(?:\n===== |\Z)", out, re.S)
                if m:
                    route = m.group(1).split("--- running-config ---")[0]
                    seen.append(bool(GW_ROUTE.search(route)))
            elif name == "frr_show_ip_route":
                if len(pending_gw) == 1 and "gateway_router" in pending_gw[0]:
                    seen.append(bool(GW_ROUTE.search(out)))
                elif any("gateway_router" in i for i in pending_gw):
                    seen.append(None)  # ambiguous pairing
    if not seen:
        return "not checked"
    if None in seen and not any(s is not None for s in seen):
        return "ambiguous"
    vals = [s for s in seen if s is not None]
    return "present" if all(vals) else ("MISSING" if not any(vals) else "mixed")


def main():
    total_in = total_out = 0
    max_steps = {"fine": 0, "coarse": 0}
    for _t, rep, cond, fault, sid in session_ids():
        d = RESULTS / sid
        events = [json.loads(l) for l in (d / "messages.jsonl").read_text().splitlines() if l.strip()]
        metrics = json.loads((d / "eval_metrics.json").read_text())
        run = json.loads((d / "run.json").read_text())
        sub_path = d / "submission.json"
        sub = json.loads(sub_path.read_text()) if sub_path.exists() else None
        judge_path = d / "llm_judge.json"
        judge = json.loads(judge_path.read_text()) if judge_path.exists() else None

        diag_tools = [e["tool"]["name"] for e in events if e["event"] == "tool_start" and e["agent"] == "diagnosis_agent"]
        sub_tools = [e["tool"]["name"] for e in events if e["event"] == "tool_start" and e["agent"] != "diagnosis_agent"]
        allowed = FINE if cond == "fine" else COARSE
        foreign = sorted({t for t in diag_tools if t not in allowed} | {t for t in sub_tools if t not in SUBMIT})
        diag_llm_calls = sum(1 for e in events if e["event"] == "llm_end" and e["agent"] == "diagnosis_agent")
        tool_errors = [str(e["output"])[:200] for e in events if e["event"] == "tool_error"]
        rejected = sum(1 for e in events if e["event"] == "tool_end" and "[REJECTED]" in str(e["output"]))
        error_outputs = sum(1 for e in events if e["event"] == "tool_end" and "'error'" in str(e["output"])[:300])

        answer = (sub or {}).get("root_cause_name")
        steps = metrics.get("steps") or 0
        max_steps[cond] = max(max_steps[cond], steps)
        total_in += metrics.get("in_tokens") or 0
        total_out += metrics.get("out_tokens") or 0
        row = {
            "repeat": rep,
            "fault": fault,
            "cond": cond,
            "run_json_granularity": run.get("tool_granularity"),
            "model": run.get("model"),
            "rca_f1": metrics.get("rca_f1"),
            "answer": answer,
            "faulty_devices": (sub or {}).get("faulty_devices"),
            "steps": steps,
            "diag_llm_calls": diag_llm_calls,
            "tool_calls": metrics.get("tool_calls"),
            "diag_tools": diag_tools,
            "sub_tools": sub_tools,
            "foreign_tools": foreign,
            "rejected": rejected,
            "tool_errors": len(tool_errors) + error_outputs,
            "in": metrics.get("in_tokens"),
            "out": metrics.get("out_tokens"),
            "judge_overall": judge and judge["scores"]["overall_score"]["score"],
            "hit_step_limit": steps >= MAX_STEPS,
            "near_miss_host_vpn_membership_missing": bool(answer and "host_vpn_membership_missing" in answer),
            "gw_20_0_0_0": gw_route_check(events),
            "session_id": sid,
        }
        print(json.dumps(row))
    print(json.dumps({"total_in": total_in, "total_out": total_out, "max_steps": max_steps}))


if __name__ == "__main__":
    main()
