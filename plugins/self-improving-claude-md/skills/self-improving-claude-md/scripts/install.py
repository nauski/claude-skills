"""Install the self-improving CLAUDE.md system into a project.

Copies the three hook scripts into <project>/.claude/hooks/ and merges the
project's <project>/.claude/settings.json so Claude Code runs them:

  * SessionStart -> session_start_context.py  (per-project orientation)
  * Stop         -> propose_claude_md.py       (cheap trigger -> background reflect)

Idempotent: re-running never duplicates files or hook entries. Safe to run by
hand at any time — e.g. if you declined the SessionStart offer and changed your
mind, just run this directly.

    python3 install.py [project_dir]

project_dir defaults to $CLAUDE_PROJECT_DIR, then the current directory.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

_TEMPLATES = Path(__file__).with_name("templates")
_SCRIPTS = (
    "propose_claude_md.py",
    "reflect_claude_md.py",
    "session_start_context.py",
)
# Each: (settings event, script filename)
_HOOKS = (
    ("Stop", "propose_claude_md.py"),
    ("SessionStart", "session_start_context.py"),
)


def _target_root(argv: list[str]) -> Path:
    if len(argv) > 1:
        return Path(argv[1]).expanduser().resolve()
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    return (Path(env) if env else Path.cwd()).resolve()


def _command_for(script: str) -> str:
    # Stdlib-only scripts → plain python3, no uv. CLAUDE_PROJECT_DIR is set by
    # Claude Code when it runs hooks, giving an absolute path regardless of cwd.
    return f'python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/{script}"'


def _copy_scripts(root: Path) -> list[str]:
    hooks_dir = root / ".claude" / "hooks"
    hooks_dir.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []
    for name in _SCRIPTS:
        src = _TEMPLATES / name
        if not src.is_file():
            raise FileNotFoundError(f"template missing: {src}")
        shutil.copy2(src, hooks_dir / name)
        copied.append(name)
    return copied


def _entry_exists(entries: list, script: str) -> bool:
    """True if any hook entry already runs this script (match by filename)."""
    for entry in entries:
        for hook in entry.get("hooks", []):
            if script in hook.get("command", ""):
                return True
    return False


def _merge_settings(root: Path) -> list[str]:
    settings_path = root / ".claude" / "settings.json"
    if settings_path.is_file():
        try:
            data = json.loads(settings_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SystemExit(f"cannot parse existing {settings_path}: {exc}")
    else:
        data = {}
    if not isinstance(data, dict):
        raise SystemExit(f"{settings_path} is not a JSON object")

    hooks = data.setdefault("hooks", {})
    added: list[str] = []
    for event, script in _HOOKS:
        entries = hooks.setdefault(event, [])
        if _entry_exists(entries, script):
            continue
        entries.append({"hooks": [{"type": "command", "command": _command_for(script)}]})
        added.append(f"{event} -> {script}")

    settings_path.parent.mkdir(parents=True, exist_ok=True)
    settings_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return added


# Generated per-session, not source — keep them out of git.
_GITIGNORE_ENTRIES = (
    "claude-md-review.md",
    ".claude-md-review-state",
    ".selfimprove-skip",
)


def _ensure_gitignore(root: Path) -> None:
    """Append our generated artifacts to .claude/.gitignore, without dupes."""
    path = root / ".claude" / ".gitignore"
    existing = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    have = {line.strip() for line in existing}
    missing = [e for e in _GITIGNORE_ENTRIES if e not in have]
    if not missing:
        return
    block = existing + ([""] if existing and existing[-1].strip() else [])
    block += ["# self-improving CLAUDE.md system (generated)"] + missing
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(block) + "\n", encoding="utf-8")


def main(argv: list[str]) -> int:
    root = _target_root(argv)
    if not (root / ".git").exists():
        print(f"[selfimprove] warning: {root} is not a git repo — the reflector "
              f"needs `git diff` to work.", file=sys.stderr)

    copied = _copy_scripts(root)
    added = _merge_settings(root)
    _ensure_gitignore(root)

    print(f"[selfimprove] installed into {root}")
    print(f"  scripts: {', '.join(copied)} -> .claude/hooks/")
    if added:
        print(f"  hooks registered: {'; '.join(added)}")
    else:
        print("  hooks already registered — settings.json unchanged")
    print("  next session: Stop hook reflects on diffs -> .claude/claude-md-review.md")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
