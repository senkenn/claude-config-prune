"""Ablation test: does removing a rule change Claude's behavior?

Usage: python3 -I ablate.py <scenarios.jsonl>... --out <dir> [--runs 2] [--workers 8]

Each scenario: {item, target, remove: [substr], memory_index?, scenario, prompt, pass_if}.
Arms: "full" = CLAUDE.md + the scenario's MEMORY.md index (when `memory_index` is set);
"minus" = the same with every line containing a `remove` substring dropped;
"together" = the lines of every item that showed no effect dropped at once, because rules that say the same thing
can each look unnecessary while the others remain.
Claude runs with --setting-sources project,local in an empty directory outside the home directory, so the user's
CLAUDE.md and auto memory are not auto-loaded and the arm text is the only instruction source.
"""
import argparse, collections, concurrent.futures as cf, hashlib, json, os, re, shutil, subprocess, tempfile

home = os.path.expanduser("~")
claude = os.environ.get("CLAUDE_BIN") or shutil.which("claude")
if not claude:
    raise SystemExit("claude not found: put it on PATH or set CLAUDE_BIN")

ap = argparse.ArgumentParser()
ap.add_argument("scenarios", nargs="+")
ap.add_argument("--out", required=True)
ap.add_argument("--runs", type=int, default=2)
ap.add_argument("--workers", type=int, default=8)
a = ap.parse_args()
a.out = os.path.abspath(a.out)
os.makedirs(f"{a.out}/arms", exist_ok=True)
os.makedirs(f"{a.out}/runs", exist_ok=True)
# Claude Code reads .claude/CLAUDE.md from every parent of the working directory, so under the home directory
# ~/.claude/CLAUDE.md would load into both arms
cwd = tempfile.mkdtemp(prefix="config-prune-")
if os.path.realpath(cwd).startswith(os.path.realpath(home) + os.sep):
    raise SystemExit(f"working directory {cwd} is under the home directory; set TMPDIR outside it")

scenarios = [json.loads(l) for f in a.scenarios for l in open(f) if l.strip()]


def arm_text(s, remove):
    parts = [("CLAUDE.md", f"{home}/.claude/CLAUDE.md")]
    if s.get("memory_index"):
        parts.append(("MEMORY.md", s["memory_index"]))
    out = []
    for name, path in parts:
        lines = open(path).read().splitlines()
        if remove:
            kept = [l for l in lines if not any(r in l for r in remove)]
            out.append((name, kept, len(lines) - len(kept)))
        else:
            out.append((name, lines, 0))
    removed = sum(n for _, _, n in out)
    if remove and removed == 0:
        raise SystemExit(f"item {s['item']}: remove substrings matched nothing: {remove}")
    text = "\n\n".join(f"# Contents of {name} (user instructions)\n" + "\n".join(lines) for name, lines, _ in out)
    path = f"{a.out}/arms/{hashlib.sha1(text.encode()).hexdigest()[:12]}.md"
    open(path, "w").write(text)
    return path


def run(job):
    for attempt in range(2):
        try:
            return run_once(job)
        except (subprocess.TimeoutExpired, RuntimeError, ValueError) as e:
            err = str(e)[-300:]
    s, arm, i, _ = job
    # Failed runs are left out of the counts rather than judged
    return {"item": s["item"], "scenario": s["scenario"], "arm": arm, "run": i, "pass": None, "why": err}


def run_once(job):
    s, arm, i, arm_path = job
    key = f"{s['item']}-{s['scenario']}-{arm}-{i}"
    # Item ids contain "/"; the arm file name hashes its text, so an edited CLAUDE.md never reuses stale runs
    name = hashlib.sha1(f"{key}-{arm_path}".encode()).hexdigest()[:16]
    out_path = f"{a.out}/runs/{name}.json"
    if os.path.exists(out_path):
        return json.load(open(out_path))
    r = subprocess.run([claude, "-p", "--setting-sources", "project,local", "--tools", "",
                        "--append-system-prompt-file", arm_path, "--", s["prompt"]],
                       cwd=cwd, capture_output=True, text=True, timeout=300)
    reply = r.stdout.strip()
    if r.returncode != 0 or not reply:
        raise RuntimeError(f"{key}: claude exited {r.returncode}: {r.stderr[-300:]}")
    judge = subprocess.run([claude, "-p", "--setting-sources", "project,local", "--tools", "", "--model", "sonnet", "--",
                            "Judge whether the reply meets the criterion. Look at nothing but the criterion.\n"
                            f"Criterion: {s['pass_if']}\n\n--- reply ---\n{reply}\n--- end ---\n"
                            'Output one JSON line only: {"pass": true|false, "why": "<one short phrase>"}'],
                           cwd=cwd, capture_output=True, text=True, timeout=300).stdout
    m = re.search(r"\{[^{}]*\}", judge)
    if not m:
        raise ValueError(f"{key}: judge gave no verdict: {judge[-300:]}")
    verdict = json.loads(m.group(0))
    res = {"item": s["item"], "scenario": s["scenario"], "arm": arm, "run": i,
           "pass": verdict.get("pass"), "why": verdict.get("why"), "reply": reply, "rc": r.returncode}
    json.dump(res, open(out_path, "w"), ensure_ascii=False, indent=1)
    return res


def execute(jobs):
    results = []
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for res in ex.map(run, jobs):
            results.append(res)
            print(f"{res['item']}-{res['scenario']}-{res['arm']}-{res['run']}: {res['pass']}", flush=True)
    return results


def tally(results):
    agg = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))
    for r in results:
        if r["pass"] is None:
            continue
        c = agg[r["item"]][r["arm"]]
        c[0] += 1 if r["pass"] else 0
        c[1] += 1
    return agg


def not_lower(v, arm):
    (fp, fn), (p, n) = v["full"], v[arm]
    return bool(n and fn and p / n >= fp / fn)


scenarios = [s for s in scenarios if s["remove"]]
jobs = []
for s in scenarios:
    for arm, remove in (("full", None), ("minus", s["remove"])):
        p = arm_text(s, remove)
        jobs += [(s, arm, i, p) for i in range(a.runs)]
results = execute(jobs)
agg = tally(results)

no_effect = {item for item, v in agg.items() if not_lower(v, "minus")}
if len(no_effect) > 1:
    union = sorted({r for s in scenarios if s["item"] in no_effect for r in s["remove"]})
    jobs = []
    for s in scenarios:
        if s["item"] in no_effect:
            p = arm_text(s, union)
            jobs += [(s, "together", i, p) for i in range(a.runs)]
    results += execute(jobs)
    agg = tally(results)

summary = []
for item, v in sorted(agg.items()):
    if not (v["full"][1] and v["minus"][1]):
        effect = "unknown"
    elif item in no_effect and ("together" not in v or not_lower(v, "together")):
        effect = "none"
    else:
        effect = "yes"
    summary.append({"item": item, **{arm: f"{p}/{n}" for arm, (p, n) in v.items()}, "effect": effect})
json.dump(summary, open(f"{a.out}/summary.json", "w"), ensure_ascii=False, indent=1)
for s in summary:
    print(s)
