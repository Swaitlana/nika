"""Build the descriptive tables for phase5b_report.md (read-only).

Usage: uv run python documents/phase-5b/report_tables.py > /tmp/tables.md
Inputs: run_log.csv, phase5b_analysis.jsonl (from analyze_runs.py), phase5b_summary.csv, models.json.
"""

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

P5 = Path(__file__).resolve().parent
MODELS = ["anthropic/claude-opus-5.5", "openai/gpt-6.2-sol", "google/gemini-4-hydrogen",
          "deepseek/deepseek-v4.1-flash-1017", "meta/muse-ember"]
CONDS = ["fine", "coarse"]
FAULTS = {  # fault -> (pair, half)
    "vpn_server_peer_removed": ("1", "1a"), "rip_missing_route_advertisement": ("1", "1b"),
    "vpn_peer_key_mismatch": ("3", "3a"), "vpn_port_blocked_in_transit": ("3", "3b"),
    "vpn_client_wrong_endpoint": ("6", "6a"), "vpn_server_public_ip_changed": ("6", "6b"),
}
SHORT = {m: m.split("/")[1] for m in MODELS}

runs = [json.loads(l) for l in (P5 / "phase5b_analysis.jsonl").read_text().splitlines() if l.strip()]
log = list(csv.DictReader((P5 / "run_log.csv").open()))
summary = {r["session_id"]: r for r in csv.DictReader((P5 / "phase5b_summary.csv").open())}
models_json = json.loads((P5 / "models.json").read_text())
price = {e["id"]: (float(e["prompt_usd_per_token"]), float(e["completion_usd_per_token"]))
         for e in models_json["agent_models"]}
jp = float(models_json["judge_model"]["prompt_usd_per_token"])
jc = float(models_json["judge_model"]["completion_usd_per_token"])


def pct(n, d):
    return f"{n}/{d} ({100 * n / d:.0f}%)" if d else "–"


def passed(r):
    return r["rca_f1"] == 1.0


def table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(out)


by = defaultdict(list)
for r in runs:
    by[(r["model"], r["condition"])].append(r)

print("## Run status\n")
status = Counter((r["model"], r["condition"], r["status"]) for r in log)
rows = []
for m in MODELS:
    for c in CONDS:
        rs = by[(m, c)]
        rows.append([SHORT[m], c, status[(m, c, "ok")], status[(m, c, "failed")],
                     status[(m, c, "retried")], status[(m, c, "interrupted")],
                     sum(1 for r in rs if r["rca_f1"] == -1.0)])
print(table(["Model", "Cond", "ok", "failed", "retried", "interrupted", "scored -1"], rows))
other = Counter(r["status"] for r in log if r["status"] != "ok")
print(f"\nNon-ok log rows: {dict(other) or 'none'}.\n")

print("## Pass rate (rca_f1 = 1.0), model x condition\n")
rows = []
for m in MODELS:
    f = by[(m, "fine")]; co = by[(m, "coarse")]
    rows.append([SHORT[m], pct(sum(map(passed, f)), len(f)), pct(sum(map(passed, co)), len(co))])
allf = [r for r in runs if r["condition"] == "fine"]; allc = [r for r in runs if r["condition"] == "coarse"]
rows.append(["**all models**", pct(sum(map(passed, allf)), len(allf)), pct(sum(map(passed, allc)), len(allc))])
print(table(["Model", "FINE", "COARSE"], rows))

print("\n## Pass rate, pair x condition (all models)\n")
rows = []
for pair in ["1", "3", "6"]:
    row = [f"Pair {pair}"]
    for c in CONDS:
        rs = [r for r in runs if FAULTS[r["fault"]][0] == pair and r["condition"] == c]
        row.append(pct(sum(map(passed, rs)), len(rs)))
    rows.append(row)
print(table(["Pair", "FINE", "COARSE"], rows))

print("\n## Pass rate, fault half x condition (all models)\n")
rows = []
for fault, (pair, half) in FAULTS.items():
    row = [half, f"`{fault}`"]
    for c in CONDS:
        rs = [r for r in runs if r["fault"] == fault and r["condition"] == c]
        row.append(pct(sum(map(passed, rs)), len(rs)))
    rows.append(row)
print(table(["Half", "Fault", "FINE", "COARSE"], rows))

print("\n## Pass rate, model x fault half x condition (passes out of 5)\n")
rows = []
for m in MODELS:
    row = [SHORT[m]]
    for fault, (_, half) in FAULTS.items():
        for c in CONDS:
            rs = [r for r in runs if r["model"] == m and r["fault"] == fault and r["condition"] == c]
            row.append(f"{sum(map(passed, rs))}")
    rows.append(row)
hdr = ["Model"] + [f"{h} {c[0].upper()}" for _, h in FAULTS.values() for c in CONDS]
print(table(hdr, rows))

print("\n## Confusion: true fault -> submitted root cause(s), per condition (all models)\n")
for c in CONDS:
    cnt = defaultdict(Counter)
    for r in runs:
        if r["condition"] != c:
            continue
        ans = r["answer"] or ["(none)"]
        cnt[FAULTS[r["fault"]][1]][" + ".join(sorted(ans))] += 1
    print(f"**{c.upper()}**\n")
    rows = [[h, "; ".join(f"{a} ×{n}" for a, n in cnt[h].most_common())] for _, h in FAULTS.values()]
    print(table(["True", "Submitted (count)"], rows))
    print()

print("## Near-misses\n")
rows = []
for m in MODELS:
    for c in CONDS:
        rs = by[(m, c)]
        nm1 = sum(1 for r in rs if r["fault"] == "vpn_server_peer_removed" and "host_vpn_membership_missing" in r["answer"])
        nm6 = sum(1 for r in rs if r["fault"] == "vpn_server_public_ip_changed" and "host_incorrect_ip" in r["answer"])
        rows.append([SHORT[m], c, f"{nm1}/5", f"{nm6}/5"])
print(table(["Model", "Cond", "1a picks host_vpn_membership_missing", "6b picks host_incorrect_ip"], rows))

print("\n## Multi-answer submissions (more than one root cause)\n")
rows = [[SHORT[m], c, pct(sum(1 for r in by[(m, c)] if r["multi_answer"]), len(by[(m, c)]))]
        for m in MODELS for c in CONDS]
print(table(["Model", "Cond", "Multi-answer runs"], rows))

print("\n## Steps and tool calls\n")
rows = []
for m in MODELS:
    for c in CONDS:
        rs = by[(m, c)]
        st = [r["steps"] for r in rs]; tc = [r["tool_calls"] for r in rs]
        rows.append([SHORT[m], c, f"{sum(st) / len(st):.1f}", max(st), f"{sum(tc) / len(tc):.1f}", max(tc),
                     sum(1 for r in rs if r["hit_step_limit"])])
print(table(["Model", "Cond", "Steps avg", "Steps max", "Tool calls avg", "Tool calls max", "Hit step limit"], rows))

print("\n## Tokens and cost (prices from models.json)\n")
rows = []
tot_a = tot_j = 0.0
for m in MODELS:
    rs = [r for r in runs if r["model"] == m]
    i = sum(r["in"] for r in rs); o = sum(r["out"] for r in rs)
    a = i * price[m][0] + o * price[m][1]
    j = sum(r["judge_in_est"] * jp + 1500 * jc for r in rs)
    tot_a += a; tot_j += j
    rows.append([SHORT[m], f"{i:,}", f"{o:,}", f"${a:.2f}", f"${j:.2f}"])
rows.append(["**total**", f"{sum(r['in'] for r in runs):,}", f"{sum(r['out'] for r in runs):,}",
             f"**${tot_a:.2f}**", f"**${tot_j:.2f}** (est.)"])
print(table(["Model", "Agent in tokens", "Agent out tokens", "Agent cost", "Judge cost (est.)"], rows))

print("\n## Judge overall score (secondary), mean per model x condition\n")
rows = []
for m in MODELS:
    row = [SHORT[m]]
    for c in CONDS:
        js = [r["judge_overall"] for r in by[(m, c)] if r["judge_overall"] is not None]
        row.append(f"{sum(js) / len(js):.2f} (n={len(js)})")
    rows.append(row)
print(table(["Model", "FINE", "COARSE"], rows))

print("\n## Integrity checks\n")
gran_bad = [r["session_id"] for r in runs if r["run_json_granularity"] != r["condition"]
            or summary[r["session_id"]]["tool_granularity"] != r["condition"]]
model_bad = [r["session_id"] for r in runs if r["run_json_model"] != r["model"]
             or summary[r["session_id"]]["model"] != r["model"]]
f1_bad = [r["session_id"] for r in runs if float(summary[r["session_id"]]["rca_f1"]) != r["rca_f1"]]
foreign = [(r["session_id"], r["foreign_tools"]) for r in runs if r["foreign_tools"]]
unsubmitted = [r["session_id"] for r in runs if not r["submitted"]]
rejected = Counter((SHORT[r["model"]], r["condition"]) for r in runs for _ in range(r["rejected"]))
print(f"- tool_granularity wrong (run.json or summary CSV): {gran_bad or 'none'}")
print(f"- model id wrong (run.json or summary CSV): {model_bad or 'none'}")
print(f"- rca_f1 differs between summary CSV and eval_metrics: {f1_bad or 'none'}")
print(f"- runs calling a tool outside their condition (or non-submit tool in submission phase): {foreign or 'none'}")
print(f"- runs without a submit call: {unsubmitted or 'none'}")
print(f"- invalid tool calls: {sum(r['invalid_tool_calls'] for r in runs)}; tool errors: {sum(r['tool_errors'] or 0 for r in runs)}; "
      f"API error hints in tool output: {sum(1 for r in runs if r['api_error_hints'])}")
print(f"- [REJECTED] calls (FINE input locks), by model/condition: {dict(rejected) or 'none'}")
