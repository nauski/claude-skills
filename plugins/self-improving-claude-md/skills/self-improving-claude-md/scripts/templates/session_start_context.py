"""SessionStart hook that prints a short orientation block.

Claude Code injects this script's stdout into the new session's context, so
Claude opens already knowing which CLAUDE.md-governed areas have uncommitted
work, the recent commit direction, and whether a CLAUDE.md proposal from a past
session is waiting to be reviewed.

Run standalone to preview the block:

    python3 session_start_context.py
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REVIEW_PATH = ".claude/claude-md-review.md"

SKIP_DIRS = frozenset({
    ".git", ".venv", "venv", "env", "node_modules", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", "build", "dist",
})


def use_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8")
            except (OSError, ValueError):
                pass


def project_root() -> Path:
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    return Path(env) if env else Path(__file__).resolve().parents[2]


def run_git(root: Path, *args: str) -> str:
    try:
        proc = subprocess.run(
            ("git", *args),
            cwd=root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return proc.stdout


def governed_dirs(root: Path) -> set[str]:
    found: set[str] = set()
    for dirpath, subdirs, names in os.walk(root):
        subdirs[:] = [d for d in subdirs if d not in SKIP_DIRS]
        if "CLAUDE.md" in names:
            found.add(Path(dirpath).relative_to(root).as_posix())
    return found


def owning_dir(path: str, governed: set[str]) -> str | None:
    segments = path.split("/")
    for cut in range(len(segments) - 1, 0, -1):
        prefix = "/".join(segments[:cut])
        if prefix in governed:
            return prefix
    return "." if "." in governed else None


def active_areas(root: Path) -> list[str]:
    governed = governed_dirs(root)
    areas: set[str] = set()
    for line in run_git(root, "status", "--porcelain").splitlines():
        if len(line) <= 3:
            continue
        path = line[3:].strip().replace("\\", "/")
        area = owning_dir(path, governed)
        if area is not None:
            areas.add(area)
    return sorted(areas)


def recent_commits(root: Path, limit: int = 5) -> list[str]:
    out = run_git(root, "log", f"-{limit}", "--pretty=format:%h %s")
    return [line.strip() for line in out.splitlines() if line.strip()]


def build_block(root: Path) -> str:
    lines = ["## Session orientation", ""]

    areas = active_areas(root)
    if areas:
        lines.append(f"Active area(s) this session: **{', '.join(areas)}**.")
        lines.append("Load the matching `CLAUDE.md` in each before editing.")
    else:
        lines.append("Working tree is clean — no area has pending work.")

    if (root / REVIEW_PATH).is_file():
        lines += [
            "",
            "**Pending CLAUDE.md proposal** at `.claude/claude-md-review.md` — a "
            "prior session flagged possible doc drift. Review it before editing; "
            "delete the file once handled.",
        ]

    commits = recent_commits(root)
    if commits:
        lines += ["", "Recent commits (newest first):"]
        lines += [f"- {c}" for c in commits]

    if (root / "CODEBASE_MAP.md").is_file():
        lines += [
            "",
            "Use `CODEBASE_MAP.md` to find where a feature lives before exploring.",
        ]

    return "\n".join(lines)


def main() -> int:
    use_utf8()
    try:
        sys.stdin.read()  # consume hook payload; unused here
    except (OSError, ValueError):
        pass
    print(build_block(project_root()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
