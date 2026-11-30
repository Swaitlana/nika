"""compare_capture.py

Phase 3 v2 fairness check: reads one capture file made by capture_tools.py and
checks whether FINE and COARSE showed the same information.

In simple terms: it splits each COARSE tool's output into its parts (one per
machine and command), finds the FINE tool call that gives the same thing, and
marks each part as:
    IDENTICAL   - the text is exactly the same
    VOLATILE    - the same once numbers that change by themselves are ignored
                  (packet/byte counters, handshake ages, route ages, RIP timers,
                  curl timings)
    DIFFERENT   - anything else; the differing lines are printed below it
    EXCLUDED    - get_reachability (random destinations on every call)
    MISSING     - a part that only one condition has
It only reads the file. It never touches the lab.

Usage:
    python3 documents/phase-3.v2/compare_capture.py <tools-file>
    e.g. python3 documents/phase-3.v2/compare_capture.py documents/phase-3.v2/pair-1.v2/tools-1a.txt

The compare-*.txt verdicts in this folder were made with this script.
"""
import difflib
import re
import sys

BAR = "=" * 80
TIME = re.compile(r"\b\d{1,2}:\d{2}(:\d{2})?\b")
COUNTER_LINE = re.compile(r"(packets|bytes|errors|dropped|overrun|carrier|collisions|handshake|transfer|"
                          r"due in|Last Update|namelookup|frame|missed|mcast)", re.I)
NUMERIC_ONLY = re.compile(r"^[\s\d]+$")


def blocks(text):
    """Yield (title, body) for each BAR/title/BAR call block."""
    lines = text.split("\n")
    i, out = 0, []
    while i < len(lines):
        if lines[i] == BAR and i + 2 < len(lines) and lines[i + 2] == BAR:
            title, j = lines[i + 1], i + 3
            body = []
            while j < len(lines) and not (lines[j] == BAR and j + 2 < len(lines) and lines[j + 2] == BAR):
                body.append(lines[j])
                j += 1
            out.append((title, "\n".join(body).strip("\n")))
            i = j
        else:
            i += 1
    return out


def subsections(body, pattern):
    parts, key, cur = {}, None, []
    for ln in body.split("\n"):
        m = pattern.match(ln)
        if m:
            if key is not None:
                parts[key] = "\n".join(cur).strip("\n")
            key, cur = m.group(1), []
        else:
            cur.append(ln)
    if key is not None:
        parts[key] = "\n".join(cur).strip("\n")
    return parts


def parse(text):
    coarse, fine = {}, {}
    sec = re.compile(r"^===== (.+) =====$")
    for title, body in blocks(text):
        if title == "COARSE: check_overlay()":
            for k, v in subsections(body, sec).items():
                coarse[("tunnel", k.split(" : ")[0])] = v
        elif title == "COARSE: check_underlay()":
            for router, rbody in subsections(body, sec).items():
                for cmd, v in subsections(rbody, re.compile(r"^--- (.+) ---$")).items():
                    coarse[("frr", router, cmd)] = v
        elif title == "COARSE: check_endpoint()":
            for k, v in subsections(body, sec).items():
                if k == "reachability matrix":
                    coarse[("reachability",)] = v
                elif " : net config" in k:
                    coarse[("netconfig", k.split(" : ")[0])] = v
                elif " : netstat -tuln" in k:
                    coarse[("netstat", k.split(" : ")[0])] = v
                elif " : ip -s addr" in k:
                    coarse[("ipaddr", k.split(" : ")[0])] = v
                elif " -> " in k:
                    m = re.match(r"(\S+) -> \S+ \((\S+)\)", k)
                    coarse[("curl", m.group(1), m.group(2))] = v
                else:
                    coarse[("other", k)] = v
        elif title.startswith("FINE: "):
            call = title[6:]
            args = dict(re.findall(r"(\w+)='([^']*)'", call))
            name = call.split("(")[0]
            if name == "get_reachability":
                fine[("reachability",)] = body
            elif name == "get_tunnel_status":
                fine[("tunnel", args["host_name"])] = body
            elif name == "frr_show_ip_route":
                fine[("frr", args["router_name"], "ip route")] = body
            elif name == "frr_show_running_config":
                fine[("frr", args["router_name"], "running-config")] = body
            elif name == "frr_exec":
                fine[("frr", args["router_name"], args["command"])] = body
            elif name == "get_host_net_config":
                fine[("netconfig", args["host_name"])] = body
            elif name == "netstat":
                fine[("netstat", args["host_name"])] = body
            elif name == "ip_addr_statistics":
                fine[("ipaddr", args["host_name"])] = body
            elif name == "curl_web_test":
                fine[("curl", args["host_name"], args["url"])] = body
            else:
                fine[("other", call)] = body
    return coarse, fine


def normalize(text):
    out = []
    # get_host_net_config returns a dict repr with the command output on one line
    text = text.replace("\\n", "\n")
    # byte counters switch units as they grow (B -> KiB), e.g. "(1.2 KiB)", "12.3 KiB received"
    text = re.sub(r"\d+(\.\d+)? (B|KB|KiB|MB|MiB|GB|GiB)\b", "N UNIT", text)
    for ln in text.split("\n"):
        if NUMERIC_ONLY.match(ln):
            ln = re.sub(r"\d+", "N", ln)
        elif COUNTER_LINE.search(ln):
            ln = re.sub(r"\d+(\.\d+)?", "N", ln)
        ln = TIME.sub("T", ln)
        # get_host_net_config dicts carry ifconfig counters inside one long repr line
        ln = re.sub(r"(packets|bytes|errors|dropped|overruns|frame|carrier|collisions) \d+", r"\1 N", ln)
        ln = re.sub(r"\(\d+(\.\d+)? (B|KB|KiB|MB|MiB|GB|GiB)\)", "(N)", ln)
        out.append(ln)
    return "\n".join(out)


def main():
    text = open(sys.argv[1], encoding="utf-8").read()
    coarse, fine = parse(text)
    keys = sorted(set(coarse) | set(fine))
    counts = {"IDENTICAL": 0, "SAME EXCEPT COUNTERS/TIMERS": 0, "DIFFERENT": 0, "EXCLUDED": 0, "MISSING": 0}
    for k in keys:
        label = "/".join(k)
        if k == ("reachability",):
            counts["EXCLUDED"] += 1
            print(f"EXCLUDED   {label} (random destinations every call)")
            continue
        if k not in coarse or k not in fine:
            counts["MISSING"] += 1
            print(f"MISSING    {label} only in {'COARSE' if k in coarse else 'FINE'}")
            continue
        a, b = coarse[k], fine[k]
        if a == b:
            counts["IDENTICAL"] += 1
            print(f"IDENTICAL  {label}")
        elif normalize(a) == normalize(b):
            counts["SAME EXCEPT COUNTERS/TIMERS"] += 1
            print(f"VOLATILE   {label}")
        else:
            counts["DIFFERENT"] += 1
            print(f"DIFFERENT  {label}")
            for d in difflib.unified_diff(normalize(a).split("\n"), normalize(b).split("\n"),
                                          "COARSE", "FINE", lineterm="", n=1):
                print("    " + d)
    print("\nSUMMARY:", counts)


if __name__ == "__main__":
    main()
