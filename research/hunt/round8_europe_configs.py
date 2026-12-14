#!/usr/bin/env python3
"""Round 8 spec research/hunt/specs/round8_europe_open.md, Step 2: the round-3 expiry-day trend buy with its entry moved
to the European cash open (12:30 IST in European summer time, 13:30 in winter), every other setting unchanged.
Usage: python3 research/hunt/round8_europe_configs.py DATES.json   (DATES.json from `opt_engine europe-study --dates-out`)
Writes configs/hunt/round8_europe_open_nifty.jsonl: one portfolio per round-3 config, "R8E <round-3 id>", with a summer
part (entry 12:30, summer dates) and a winter part (entry 13:30, winter dates)."""
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
dates = json.load(open(sys.argv[1]))
src = os.path.join(ROOT, "configs/hunt/round3_trend_delta_nifty.jsonl")
out = os.path.join(ROOT, "configs/hunt/round8_europe_open_nifty.jsonl")
rows = []
for line in open(src):
    if not line.strip():
        continue
    r = json.loads(line)
    parts = []
    for season, entry in (("summer", "12:30"), ("winter", "13:30")):
        c = copy.deepcopy(r["config"])
        st = c["strategy"]
        st["name"] = f"R8E {r['id']} {season}"
        st["entry_time"] = entry
        st["no_reentry_after"] = max(st.get("no_reentry_after", entry), entry)
        st["allowed_dates"] = sorted(dates[season])
        parts.append(c)
    rows.append({"id": f"R8E {r['id']}", "config": {"portfolio": parts, "exec": parts[0].get("exec", {})}})
with open(out, "w") as f:
    for r in rows:
        f.write(json.dumps(r) + "\n")
print(len(rows), "configs ->", out)
