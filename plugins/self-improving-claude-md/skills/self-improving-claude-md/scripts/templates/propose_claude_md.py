"""Stop hook that triggers the self-improving CLAUDE.md reflection.

This is the cheap half of the loop. It runs at the end of every turn, decides —
using only git and a small state file — whether anything worth reflecting on
changed, and if so launches `reflect_claude_md.py` in the background and returns
at once. The reflector does the slow model call out of band.

Three things keep it quiet and safe:
  * Recursion guard — the reflector spawns a headless `claude`, which fires its
    own Stop hook (this file). When CLAUDE_MD_REFLECT_LOCK is set we do nothing,
    so the loop cannot feed itself.
  * Diff fingerprint — the Stop hook fires every turn, but the working-tree diff
    is usually unchanged turn to turn. We hash the diff of the touched areas and
    skip when it matches the last reflection.
  * No hard dependency on `claude` — the reflector handles its own absence.

Run standalone to dry-run the trigger:

    python3 propose_claude_md.py
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path

LOCK_ENV = "CLAUDE_MD_REFLECT_LOCK"
STATE_PATH = ".claude/.claude-md-review-state"
REFLECTOR_NAME = "reflect_claude_md.py"
WIN_DETACHED = 0x00000008  # DETACHED_PROCESS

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
    """Directories (relative posix, root as '.') that carry their own CLAUDE.md.
    Root is the fallback area when nothing deeper matches a change."""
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


def touched_areas(root: Path) -> set[str]:
    governed = governed_dirs(root)
    areas: set[str] = set()
    for line in run_git(root, "status", "--porcelain").splitlines():
        if len(line) <= 3:
            continue
        path = line[3:].strip().replace("\\", "/")
        area = owning_dir(path, governed)
        if area is not None:
            areas.add(area)
    return areas


def diff_fingerprint(root: Path, areas: set[str]) -> str:
    raw = run_git(root, "diff", "HEAD", "--", *sorted(areas))
    return hashlib.sha256(raw.encode("utf-8", "replace")).hexdigest()


def already_seen(state: Path, fingerprint: str) -> bool:
    try:
        return state.read_text(encoding="utf-8").strip() == fingerprint
    except OSError:
        return False


def launch_reflector(reflector: Path, root: Path) -> bool:
    kwargs: dict = {}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | WIN_DETACHED
    else:
        kwargs["start_new_session"] = True
    try:
        subprocess.Popen(
            (sys.executable, str(reflector)),
            cwd=str(root),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            **kwargs,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"[propose] could not launch reflector: {exc}", file=sys.stderr)
        return False
    return True


def main() -> int:
    use_utf8()
    try:
        sys.stdin.read()  # consume hook payload; unused here
    except (OSError, ValueError):
        pass

    if os.environ.get(LOCK_ENV):
        return 0  # inside a reflection-spawned claude; do nothing

    root = project_root()
    areas = touched_areas(root)
    if not areas:
        return 0

    fingerprint = diff_fingerprint(root, areas)
    state = root / STATE_PATH
    if already_seen(state, fingerprint):
        return 0

    reflector = Path(__file__).with_name(REFLECTOR_NAME)
    if not reflector.is_file():
        print(f"[propose] {REFLECTOR_NAME} not found — skipped", file=sys.stderr)
        return 0
    if not launch_reflector(reflector, root):
        return 0

    try:
        state.parent.mkdir(parents=True, exist_ok=True)
        state.write_text(fingerprint, encoding="utf-8")
    except OSError:
        pass  # losing the fingerprint only risks a redundant reflection

    print(
        f"[propose] {len(areas)} area(s) changed ({', '.join(sorted(areas))}) — "
        f"reflecting in background → .claude/claude-md-review.md",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
