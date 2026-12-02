"""Deterministic counts the report is built from.

Usage: python3 -I stats.py <data_dir>
Reads cases.jsonl and work/catalog.json, writes work/stats.json.
"""
import datetime, json, os, sys
from collections import defaultdict

data_dir = sys.argv[1]
now = datetime.datetime.now(datetime.timezone.utc)
window = now - datetime.timedelta(days=60)
min_age = now - datetime.timedelta(days=30)

catalog = json.load(open(os.path.join(data_dir, "work", "catalog.json")))
ids = {r["id"] for r in catalog}
cases = [json.loads(l) for l in open(os.path.join(data_dir, "cases.jsonl")) if l.strip()]

by_rule = defaultdict(list)
for c in cases:
    by_rule[c.get("rule_ref")].append(c)

def ts(s):
    return datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))

rules = []
for r in catalog:
    cs = by_rule.get(r["id"], [])
    recent = [c for c in cs if ts(c["ts"]) >= window]
    created = ts(r["created"]) if r.get("created") else None
    after = [c for c in cs if created and ts(c["ts"]) > created]
    rules.append({
        "id": r["id"], "source": r["source"], "type": r.get("type"), "text": r["text"][:160],
        "cases_total": len(cs), "cases_60d": len(recent), "violated_after_created": len(after),
        # Rules younger than 30 days have not had time to be tested
        "no_corrections_60d": not recent and (created is None or created < min_age),
    })

stats = {
    "generated_at": now.isoformat(),
    "cases_total": len(cases),
    "orphan_refs": sorted({c["rule_ref"] for c in cases if c.get("rule_ref") and c["rule_ref"] not in ids}),
    "unmapped_60d": [{"ts": c["ts"], "expected": c["expected"]} for c in by_rule.get(None, []) if ts(c["ts"]) >= window],
    "rules": rules,
}
json.dump(stats, open(os.path.join(data_dir, "work", "stats.json"), "w"), ensure_ascii=False, indent=1)
print(f"{len(cases)} cases; {sum(r['no_corrections_60d'] for r in rules)} rules with no corrections in 60 days")
