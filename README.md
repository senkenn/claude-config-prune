# config-prune

A Claude Code skill that deletes the `CLAUDE.md` lines and memory files you no longer need. Claude decides each deletion from evidence and reports why, so you do not review candidates one by one.

Instruction files only grow. Every correction becomes a new rule, rules duplicate each other, project notes outlive their project, and a newer model may follow a rule without being told. Reading all of it by hand does not scale.

## How it decides

**Verified facts** for memory that describes the world:

- finished work: the linked PRs are merged (`gh pr view`), the branch is gone (`git ls-remote`)
- already in the repo: the code on the remote branch (`git grep <ref>`) does what the note says
- duplicates of `CLAUDE.md`, a skill or another memory. If the memory holds something the other side lacks, it is cut down to that instead of deleted
- contradictions: the side matching your most recent words in the transcripts wins

**An ablation test** for every behavior rule older than 30 days. A rule nobody corrects may work, or Claude may behave that way anyway. A rule the user keeps correcting may help a little, or not at all. To tell which:

1. An agent writes 4 scenarios from your real past conversations where the rule would matter.
2. Claude answers each scenario twice with your full instructions, and twice with that one rule removed (`--setting-sources project,local` keeps your own `CLAUDE.md` and memory out, so the test controls exactly what is loaded).
3. A judge checks each reply against the rule's criterion.
4. Rules whose pass rate does not drop are removed all together and re-run, because rules that overlap can each look unnecessary while the others are still there.
5. A rule with no effect is deleted if nobody corrected it in 60 days. If you still correct it, its wording is what fails, so a rewrite is proposed instead.

## How it runs

```
1st of the month, 09:00 (launchd)      when you say "/config-prune"
  collect corrections from transcripts     apply the verdicts
  check facts, write test scenarios  ──►   report each deletion with its evidence
  run ablation tests (script)              propose rewrites one at a time
  write verdicts + report, open it
```

Headless runs cannot write under `~/.claude/`, so the scheduled run only decides. The ablation test runs from `run.sh` rather than inside Claude, since it outlasts a Bash tool call. Applying happens in an interactive session. Rewriting a rule or adding a new one changes behavior, so those are proposed one at a time instead.

## No backup

config-prune deletes and edits your files in place and keeps no copy. Put `CLAUDE.md` and your memory directories (`~/.claude/projects/*/memory/`) under version control, for example a private git repository, before the first apply, so that a deletion you disagree with can be read and restored.

## Install

```sh
git clone https://github.com/senkenn/claude-config-prune
ln -s "$PWD/claude-config-prune/config-prune" ~/.claude/skills/config-prune
```

To schedule it on macOS, edit the paths in `launchd/config-prune.plist`, copy it to `~/Library/LaunchAgents/` and load it:

```sh
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/config-prune.plist
```

Requires Claude Code, Python 3, `gh` and `jq`.

## Settings

| Variable | Default | Used by |
|---|---|---|
| `CLAUDE_BIN` | `claude` on `PATH` | `run.sh`, `ablate.py` |
| `CONFIG_PRUNE_DIR` | `~/.local/share/config-prune` | `run.sh` |
| `CONFIG_PRUNE_OPEN_APP` | the app registered for `.md` | `run.sh` |
| `CONFIG_PRUNE_SKIP_DIRS` | none | `extract.py`: regex of project dirs whose sessions are automated, so their prompts are not mistaken for your corrections |

## Data

Everything it collects stays in `CONFIG_PRUNE_DIR`: extracted corrections (quotes from your conversations), reports, and test scenarios and replies. Do not commit that directory anywhere.

## Limits

- 8 runs per rule cannot separate a difference of 1 or 2 passes from noise. Unclear results keep the rule.
- The model under test has no tools, so scenarios ask it to write the commands or steps it would take.
- Only the `MEMORY.md` index line is loaded for memory rules. A memory whose substance lives in its body is under-tested.
- Tests run with your default model. When the model changes, the next run re-tests the rules against it.

## License

MIT
