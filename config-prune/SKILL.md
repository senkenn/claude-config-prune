---
name: config-prune
description: Delete CLAUDE.md lines and memory files that are no longer needed, deciding by evidence instead of asking the user. A scheduled job runs the "collect" mode headless; when the user asks to apply the result ("/config-prune", "clean up my memory", "いらんメモ消そう"), run the "apply" mode. Never add rules from this skill except when the user approves one.
---

# config-prune

The user does not review candidates one by one. Claude decides each deletion from evidence (a test or a verified fact) and reports what it deleted and why. Everything is backed up first, so a wrong deletion is restorable.

Data lives in `$CONFIG_PRUNE_DIR`, default `~/.local/share/config-prune/` (`$D`). Headless runs cannot write under `~/.claude/`, so collect mode only decides and apply mode (interactive) edits.

- `cases.jsonl`: moments the user corrected Claude `{id, ts, project, user, mistake, expected, rule_ref, confidence}`; `rule_ref` is a `work/catalog.json` id or null.
- `reports/YYYY-MM-DD.md`: the month's decisions. `verdicts/YYYY-MM-DD.jsonl`: one line per decided item.
- `backups/`: tarballs of CLAUDE.md and every memory dir, taken before each apply.

## collect mode (headless, monthly)

1. `python3 -I scripts/extract.py $D`, classify `work/pairs.jsonl` with parallel Agents (~300 rows each; a correction is the user correcting HOW Claude worked in a way that recurs; when unsure, drop it), append to `$D/cases.jsonl`, then `python3 -I scripts/stats.py $D`.
2. Static checks, each decided by a verified fact. Check each PR with its own `gh pr view <full URL> --json state`, each branch with `git ls-remote <repo URL> <branch>`, code with `git -C <repo> grep <pattern> <remote ref>`. No loops, pipes or `gh api` (the headless allowlist matches single plain commands only).
   - Finished project work → delete, but move any lasting lesson to a memory that stays.
   - Duplicate of CLAUDE.md, a skill or another memory → delete the memory side, unless it holds something the other lacks (then edit it down to that).
   - Already recorded in the repo → delete or edit down.
   - Two rules that contradict → keep the side matching the user's most recent words (quote them with date from transcripts); delete the other.
   - Broken `[[links]]` → edit.
3. Ablation test for behavior rules with `no_corrections_60d` (both CLAUDE.md lines and feedback memories):
   - Per rule, an Agent writes 4 scenarios to `work/scenarios.jsonl` from real past situations where the rule would matter: `{item, target, remove: [exact substrings of the lines to drop], memory_index?, scenario, prompt, pass_if}`. The model under test has no tools, so the prompt must make the behavior visible in text. `pass_if` checks only the rule's own point; anything extra (a title format, an unrelated step) makes the test measure the wrong thing.
   - `python3 -I scripts/ablate.py work/scenarios.jsonl --out work/ablation --runs 2` runs each scenario with full instructions and with the rule removed.
   - Deletable when the pass rate without the rule is not lower than with it. Before deciding, read the failing replies: a failure caused by the scenario or the judge, not the behavior, does not count.
   - Rules that overlap (say the same thing in different words) can each look deletable alone. Re-run every deletable candidate removed together; drop any whose scenarios then lose passes.
   - Limitation: only MEMORY.md index lines are loaded in the test. A memory whose substance lives only in its body is under-tested; note it in the verdict.
4. Write `$D/verdicts/<today>.jsonl` (`{item, path, action: delete|edit|keep, evidence, edit?}`) and `$D/reports/<today>.md` in the user's language: what will be deleted or edited, each with its evidence in one line (test pass rates "ルールあり 8/8 → なし 0/8", or the fact checked). Keep it short; the user reads only this.
5. Copy `work/pending_state.json`'s `next_last_ts` into `state.json` as `last_ts`.

## apply mode (interactive)

1. Back up: `tar -czf $D/backups/<today>.tar.gz -C ~ .claude/CLAUDE.md <each .claude/projects/*/memory>`.
2. Apply the newest `verdicts/*.jsonl` without asking: deletes, edits, MEMORY.md index lines, and `[[links]]` in other memories that pointed to deleted files.
3. Verify every remaining `[[link]]` and MEMORY.md link resolves.
4. Report in the user's language: counts, each deletion with its evidence in plain words (what the rule made Claude do, not its filename), and the backup path to restore from.
5. Rewrite candidates (rules with `violated_after_created > 0`) and new-rule candidates (unmapped corrections seen 2+ times): mention them after the report, one at a time. These change behavior, so they need the user's yes.
