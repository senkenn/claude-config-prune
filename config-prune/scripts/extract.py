"""Collect new human messages (paired with the preceding assistant text) and the current rule catalog.

Usage: python3 -I extract.py <data_dir>
Writes <data_dir>/work/pairs.jsonl and <data_dir>/work/catalog.json.
Reads <data_dir>/state.json {"last_ts": ISO8601} to only pick messages after the previous run.
"""
import datetime, glob, json, os, re, sys

home = os.path.expanduser("~")
data_dir = sys.argv[1]
work = os.path.join(data_dir, "work")
os.makedirs(work, exist_ok=True)
projects = f"{home}/.claude/projects"

state_path = os.path.join(data_dir, "state.json")
last_ts = json.load(open(state_path))["last_ts"] if os.path.exists(state_path) else "1970-01-01T00:00:00Z"

skip_prefix = ("<command", "<local-command", "<task-notification", "<system-reminder",
               "[Request interrupted", "This session is being continued")
# Automated sessions: their "user" turns are prompts written by scripts, not corrections.
# CONFIG_PRUNE_SKIP_DIRS adds a regex for your own automated sessions' project directories.
skip_dir = re.compile("|".join(filter(None, [r"-private-tmp", r"config-prune", os.environ.get("CONFIG_PRUNE_SKIP_DIRS")])))

pairs, max_ts = [], last_ts
for f in glob.glob(f"{projects}/*/*.jsonl"):
    if skip_dir.search(f):
        continue
    if datetime.datetime.fromtimestamp(os.path.getmtime(f), datetime.timezone.utc).isoformat() < last_ts:
        continue
    last_assistant = ""
    for line in open(f, errors="replace"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("isSidechain"):
            continue
        c = (e.get("message") or {}).get("content")
        if e.get("type") == "assistant" and isinstance(c, list):
            t = "\n".join(b.get("text", "") for b in c if b.get("type") == "text").strip()
            if t:
                last_assistant = t
        elif e.get("type") == "user" and not e.get("isMeta"):
            t = c if isinstance(c, str) else "\n".join(b.get("text", "") for b in c or [] if isinstance(b, dict) and b.get("type") == "text")
            t = t.strip()
            ts = e.get("timestamp") or ""
            if not t or t.startswith(skip_prefix) or ts <= last_ts:
                continue
            max_ts = max(max_ts, ts)
            pairs.append({"id": f"{os.path.basename(f)[:8]}:{e['uuid'][:8]}", "file": f, "uuid": e["uuid"],
                          "ts": ts, "project": os.path.basename(os.path.dirname(f)),
                          "prev_assistant": last_assistant[-1200:], "user": t[:1500]})

pairs.sort(key=lambda r: r["ts"])
with open(os.path.join(work, "pairs.jsonl"), "w") as fh:
    for r in pairs:
        fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def birth(p):
    return datetime.datetime.fromtimestamp(os.stat(p).st_birthtime, datetime.timezone.utc).isoformat()


catalog = []
cm = f"{home}/.claude/CLAUDE.md"
for line in open(cm):
    m = re.match(r"^\s*- (.+)", line)
    if m:
        text = m.group(1).strip()
        # The bullet's opening words are its id: editing the opening resets its history, which is intended
        catalog.append({"id": "CLAUDE.md:" + re.sub(r"\s+", " ", text)[:40], "source": "CLAUDE.md", "text": text})
for p in glob.glob(f"{projects}/*/memory/*.md"):
    if os.path.basename(p) == "MEMORY.md":
        continue
    body = open(p, errors="replace").read()
    d = re.search(r"^description:\s*(.+)$", body, re.M)
    t = re.search(r"^\s*type:\s*(\w+)", body, re.M)
    catalog.append({"id": f"memory:{os.path.basename(os.path.dirname(os.path.dirname(p)))}/{os.path.basename(p)}",
                    "source": "memory", "path": p, "type": t.group(1) if t else None,
                    "text": d.group(1).strip() if d else "", "created": birth(p)})
json.dump(catalog, open(os.path.join(work, "catalog.json"), "w"), ensure_ascii=False, indent=1)
json.dump({"next_last_ts": max_ts}, open(os.path.join(work, "pending_state.json"), "w"))
print(f"{len(pairs)} new messages since {last_ts}; {len(catalog)} rules")
