"""Run crustlint over tests/cases.json and print honest numbers.

  detection   = broken requests where every expected problem was found
  false alarm = correct requests where crustlint reported an error
  fixed       = broken requests whose fixed body passes the re-check with no errors
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from crustlint import lint  # noqa: E402

GOOD_HEADERS = {"authorization": "Bearer test", "x-api-version": "2025-11-01",
                "content-type": "application/json"}

cases = json.load(open(os.path.join(HERE, "cases.json")))["cases"]
broken = [c for c in cases if c["expect"]]
good = [c for c in cases if not c["expect"]]
found = fixed = 0
fails = []
for c in broken:
    rep = lint(c["api"], c["body"], c.get("headers", GOOD_HEADERS))
    codes = {i.code for i in rep.issues}
    miss = [e for e in c["expect"] if e not in codes]
    if miss:
        fails.append(f"MISSED {c['id']} ({c['note']}): wanted {miss}, got {sorted(codes)}")
    else:
        found += 1
    if not rep.remaining:
        fixed += 1
fa = warned = 0
for c in good:
    rep = lint(c["api"], c["body"], c.get("headers", GOOD_HEADERS))
    errs = [i for i in rep.issues if i.severity == "error"]
    if errs:
        fa += 1
        fails.append(f"FALSE ALARM {c['id']} ({c['note']}): " + "; ".join(f"{i.code} at {i.where}" for i in errs))
    if any(i.severity == "warn" for i in rep.issues):
        warned += 1
for f in fails:
    print(f)
print(f"\nBroken requests: {len(broken)}. All expected problems found: {found}/{len(broken)}. "
      f"Fixed body passes the re-check: {fixed}/{len(broken)}.")
print(f"Correct requests: {len(good)}. False alarms: {fa}/{len(good)}. With a warning only: {warned}/{len(good)}.")
sys.exit(1 if fails else 0)
