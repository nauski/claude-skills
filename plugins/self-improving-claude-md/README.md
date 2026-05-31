# self-improving-claude-md

A Claude Code plugin that keeps your `CLAUDE.md` files honest. After each session,
a Stop hook reflects on what changed in the git working tree and — when the diff
introduces a genuine new convention, gotcha, command, or constraint the docs don't
yet capture — proposes a concrete edit.

**Advisory only.** It never edits `CLAUDE.md` or your code. Proposals are written to
`.claude/claude-md-review.md` for you to review, apply, or reject. Worst case is a
suggestion you ignore.

## How it works

```
you finish a turn
   │
   ▼
Stop hook (propose_claude_md.py) — cheap, every turn
   │  git status → which CLAUDE.md-governed areas changed?
   │  none changed → exit
   │  hash diff of those areas → same as last reflection? → exit (dedup)
   │  else spawn reflector in background (detached), save fingerprint
   ▼
Reflector (reflect_claude_md.py) — async LLM call
   │  git diff HEAD scoped to touched areas + each area's current CLAUDE.md
   │  claude -p --model haiku  →  "No change needed" or a concrete edit
   │  prepend verdict → .claude/claude-md-review.md
   ▼
next session (session_start_context.py)
   │  surfaces "Pending CLAUDE.md proposal at .claude/claude-md-review.md"
   ▼
YOU review → apply / reject / edit → delete the file
```

An **area** is any directory with its own `CLAUDE.md`. The repo root `.` is the
fallback area, so single-`CLAUDE.md` repos work too.

### Grading rubric

For each touched area the judge outputs exactly one of:

- `No change needed` — the `CLAUDE.md` still holds, or
- a concrete proposed edit (specific lines + one sentence why).

It only proposes when the diff introduces a genuine new **convention, gotcha,
command, or constraint** the `CLAUDE.md` does not yet capture. No stylistic
rewrites. Most turns get `No change needed`.

## Install

### As a plugin (recommended)

```
/plugin marketplace add nauski/claude-skills
/plugin install self-improving-claude-md
```

Then, in any project, ask Claude to "set up the self-improving hooks" (or run the
bundled `install.py` directly). The skill installs three stdlib-only Python scripts
into `<project>/.claude/hooks/` and merges `<project>/.claude/settings.json`.

### As a bare skill

Copy `skills/self-improving-claude-md/` into `~/.claude/skills/`. The skill resolves
its bundled `scripts/` directory relative to itself when `$CLAUDE_PLUGIN_ROOT` is unset.

### Manual

```bash
python3 skills/self-improving-claude-md/scripts/install.py /path/to/project
```

## Uninstall

```bash
python3 skills/self-improving-claude-md/scripts/uninstall.py /path/to/project
```

Surgical reverse of install: removes only the three scripts, the matching hook
entries, the generated artifacts, and the `.gitignore` block. Other hooks,
settings, and gitignore lines are left untouched. `--keep-review` keeps the
review file. Idempotent.

## Configuration

| Env var | Default | Effect |
|---------|---------|--------|
| `CLAUDE_MD_REFLECT_MODEL` | `haiku` | Model the judge runs as (`claude -p --model …`) |
| `CLAUDE_MD_REFLECT_LOCK`  | _(unset)_ | Recursion guard; set automatically on the nested `claude`. Don't set by hand. |

## Requirements

- A git repo (the reflector uses `git diff`). Without git it installs but stays dormant.
- The `claude` CLI on `PATH` for LLM reflections; without it, a deterministic
  "re-check these files" note is written instead.

## Limitations

- Grades the **uncommitted git diff** of touched areas against their current
  `CLAUDE.md` — it does not see the session transcript, so it can't reason about
  *why* a change was made or catch struggles/corrections, only code-delta vs docs.
- One reflection per new diff per turn (deduped); back-to-back distinct diffs each
  cost one small-model call.
- Reflection diffs via `git diff HEAD`, which excludes **untracked** files. A
  session that only adds brand-new files (never `git add`-ed) produces an empty
  diff and no proposal until those files are tracked. Edits to tracked files work
  as expected.

## License

Licensed under the [MIT License](LICENSE).
