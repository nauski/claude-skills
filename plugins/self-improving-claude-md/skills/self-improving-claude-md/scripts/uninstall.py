"""Uninstall the self-improving CLAUDE.md system from a project.

Exact reverse of install.py:
  * removes the three hook scripts from <project>/.claude/hooks/
  * removes the Stop / SessionStart hook entries that ran them from
    <project>/.claude/settings.json (matched by script filename)
  * removes the generated artifacts (review file + state) unless --keep-review
  * removes our block from <project>/.claude/.gitignore

Idempotent: re-running on an already-clean project is a no-op. Leaves any
other hooks, settings, and gitignore lines untouched.

    python3 uninstall.py [project_dir] [--keep-review]

project_dir defaults to $CLAUDE_PROJECT_DIR, then the current directory.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

_SCRIPTS = (
    "propose_claude_md.py",
    "reflect_claude_md.py",
    "session_start_context.py",
)
# Each: (settings event, script filename) — same table install.py adds.
_HOOKS = (
    ("Stop", "propose_claude_md.py"),
    ("SessionStart", "session_start_context.py"),
)
_GITIGNORE_ENTRIES = (
    "claude-md-review.md",
    ".claude-md-review-state",
    ".selfimprove-skip",
)
_GITIGNORE_HEADER = "# self-improving CLAUDE.md system (generated)"
_GENERATED = (
    "claude-md-review.md",
    ".claude-md-review-state",
)


def _target_root(argv: list[str]) -> Path:
    positional = [a for a in argv[1:] if not a.startswith("-")]
    if positional:
        return Path(positional[0]).expanduser().resolve()
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    return (Path(env) if env else Path.cwd()).resolve()


def _remove_scripts(root: Path) -> list[str]:
    hooks_dir = root / ".claude" / "hooks"
    removed: list[str] = []
    for name in _SCRIPTS:
        path = hooks_dir / name
        if path.is_file():
            path.unlink()
            removed.append(name)
    return removed


def _strip_hooks(root: Path) -> list[str]:
    settings_path = root / ".claude" / "settings.json"
    if not settings_path.is_file():
        return []
    try:
        data = json.loads(settings_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"cannot parse {settings_path}: {exc}")
    if not isinstance(data, dict):
        return []

    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        return []

    removed: list[str] = []
    for event, script in _HOOKS:
        entries = hooks.get(event)
        if not isinstance(entries, list):
            continue
        kept = []
        for entry in entries:
            cmds = entry.get("hooks", []) if isinstance(entry, dict) else []
            if any(script in h.get("command", "") for h in cmds):
                removed.append(f"{event} -> {script}")
                continue
            kept.append(entry)
        if kept:
            hooks[event] = kept
        else:
            del hooks[event]  # drop now-empty event list
    if not hooks:
        del data["hooks"]

    settings_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return removed


def _strip_gitignore(root: Path) -> bool:
    path = root / ".claude" / ".gitignore"
    if not path.is_file():
        return False
    lines = path.read_text(encoding="utf-8").splitlines()
    drop = set(_GITIGNORE_ENTRIES) | {_GITIGNORE_HEADER}
    kept = [ln for ln in lines if ln.strip() not in drop]
    # collapse a trailing blank left behind by the removed block
    while kept and not kept[-1].strip():
        kept.pop()
    if kept == lines:
        return False
    if kept:
        path.write_text("\n".join(kept) + "\n", encoding="utf-8")
    else:
        path.unlink()  # file held only our block
    return True


def _remove_generated(root: Path) -> list[str]:
    removed: list[str] = []
    for name in _GENERATED:
        path = root / ".claude" / name
        if path.exists():
            path.unlink()
            removed.append(name)
    return removed


def main(argv: list[str]) -> int:
    keep_review = "--keep-review" in argv
    root = _target_root(argv)

    removed_scripts = _remove_scripts(root)
    removed_hooks = _strip_hooks(root)
    stripped_gi = _strip_gitignore(root)
    removed_gen = [] if keep_review else _remove_generated(root)

    print(f"[selfimprove] uninstalled from {root}")
    print(f"  scripts removed: {', '.join(removed_scripts) or 'none'}")
    print(f"  hooks removed:   {'; '.join(removed_hooks) or 'none'}")
    print(f"  .gitignore:      {'block removed' if stripped_gi else 'unchanged'}")
    if keep_review:
        print("  generated files: kept (--keep-review)")
    else:
        print(f"  generated files: {', '.join(removed_gen) or 'none'}")
    if not (removed_scripts or removed_hooks or stripped_gi or removed_gen):
        print("  nothing to do — project was already clean")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
