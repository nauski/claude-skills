---
name: self-improving-claude-md
description: Install or remove the self-improving CLAUDE.md system in the current project — a Stop hook that reflects on each session's git diff and proposes CLAUDE.md updates when conventions drift. Use when the user asks to "set up self-improving hooks", "make this project self-improving", "activate the CLAUDE.md reflector", "remove/uninstall the self-improving hooks", or similar, on any new or existing project.
---

Install (or remove) the self-improving CLAUDE.md system in the project the user is currently working in.

## Locating the bundled scripts

The installer/uninstaller and templates ship inside this skill, under `scripts/`. Resolve their directory in this order:

1. If `$CLAUDE_PLUGIN_ROOT` is set (installed as a plugin): `$CLAUDE_PLUGIN_ROOT/skills/self-improving-claude-md/scripts`
2. Otherwise (skill copied straight into `~/.claude/skills/`): the `scripts/` directory next to this `SKILL.md`.

Call the rest of this doc's commands with `<scripts>` standing for that directory.

## What it installs

Three stdlib-only Python scripts into `<project>/.claude/hooks/`, plus merged hook entries in `<project>/.claude/settings.json`:

- **`propose_claude_md.py`** (Stop hook) — cheap, deterministic trigger. After each turn, finds which CLAUDE.md-governed areas changed in the git working tree, fingerprint-dedups so an unchanged diff doesn't re-fire, and spawns the reflector in the background.
- **`reflect_claude_md.py`** (background reflector) — the LLM call. Scopes `git diff HEAD` to the touched areas, asks `claude -p --model haiku` whether each area's CLAUDE.md still holds, and **prepends** any proposal to `.claude/claude-md-review.md` (never auto-edits CLAUDE.md, never overwrites a prior unreviewed proposal). Falls back to a deterministic "re-check these files" note if the `claude` CLI is missing.
- **`session_start_context.py`** (SessionStart hook) — prints orientation (active areas, recent commits) and surfaces any pending `.claude/claude-md-review.md`.

An "area" = any directory carrying its own `CLAUDE.md`. The repo root `.` is the fallback area, so single-CLAUDE.md repos work too.

## Install

```bash
python3 "<scripts>/install.py" "<project-root>"
```

Use the user's current project directory as `<project-root>` (the working directory you're in, or the path the user names). The installer is **idempotent** — re-running never duplicates files or hook entries, so it's safe on a project that already has it.

### Steps

1. Determine the project root. Default to the current working directory unless the user names a different path.
2. Check it's a git repo (`.git` present). If not, tell the user the reflector needs `git diff` and offer to `git init`. The installer still works without git but stays dormant.
3. Run the install command above.
4. Report what it did: scripts copied, hook entries added (or "already registered"), and that `.claude/.gitignore` was written for the generated artifacts.
5. Note: the first reflection lands in `.claude/claude-md-review.md` the next time the Stop hook fires on a new diff in a CLAUDE.md-governed area. Proposals are advisory — Claude reviews, the user decides; delete the review file once handled.

## Uninstall

Exact reverse of install — removes the three scripts, the Stop/SessionStart hook entries (matched by script filename, leaving any other hooks intact), the generated artifacts, and the `.gitignore` block:

```bash
python3 "<scripts>/uninstall.py" "<project-root>"
```

Idempotent and surgical: only touches what install added. Pass `--keep-review` to leave `.claude/claude-md-review.md` and its state file in place. Use this when the user asks to remove, disable, or undo the system.

## Notes

- Judge model override: set `CLAUDE_MD_REFLECT_MODEL` env var (default `haiku`).
- Recursion guard env var: `CLAUDE_MD_REFLECT_LOCK` — set on the nested `claude` so its own Stop hook no-ops.
- If the project has no `CLAUDE.md` anywhere, the system installs cleanly but produces nothing until one exists. Mention this if relevant.
- Safety: the reflector never edits code or CLAUDE.md and never blocks a turn; worst case is an advisory suggestion the user ignores. Fails quiet when git or the `claude` CLI is absent.
