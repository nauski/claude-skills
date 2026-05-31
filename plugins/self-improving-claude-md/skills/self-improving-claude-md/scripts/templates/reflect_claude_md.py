"""Background reflector for the self-improving CLAUDE.md system.

Runs after `propose_claude_md.py` decides a session's diff is worth reviewing.
For every CLAUDE.md-governed directory the diff touched, it asks a Claude model
whether that directory's CLAUDE.md still describes reality, and records any
concrete proposed edit in `.claude/claude-md-review.md`. It never edits any
CLAUDE.md itself.

Run directly for a synchronous reflection:

    python3 reflect_claude_md.py

Safety:
  * Recursion guard — the `claude` subprocess it launches fires its own Stop
    hook. That child runs with CLAUDE_MD_REFLECT_LOCK=1, and this module exits
    immediately when the variable is present, so reflections never nest.
  * Offline fallback — with no `claude` on PATH (or a failed call) it writes a
    plain "re-read these CLAUDE.md files" note instead of nothing.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

LOCK_ENV = "CLAUDE_MD_REFLECT_LOCK"
REVIEW_PATH = ".claude/claude-md-review.md"
JUDGE_MODEL = os.environ.get("CLAUDE_MD_REFLECT_MODEL", "haiku")
DIFF_BUDGET = 12_000
CLAUDE_TIMEOUT = 180

SKIP_DIRS = frozenset({
    ".git", ".venv", "venv", "env", "node_modules", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", "build", "dist",
})


def use_utf8() -> None:
    """Force UTF-8 on stdout/stderr — reflection text carries dashes and quotes
    a Windows code page would otherwise corrupt in the injected context."""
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


def run_git(root: Path, *args: str, timeout: int = 10) -> str:
    try:
        proc = subprocess.run(
            ("git", *args),
            cwd=root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return proc.stdout


def changed_files(root: Path) -> list[str]:
    files = []
    for line in run_git(root, "status", "--porcelain").splitlines():
        if len(line) > 3:
            files.append(line[3:].strip().replace("\\", "/"))
    return files


def governed_dirs(root: Path) -> set[str]:
    """Relative posix paths of every directory that holds its own CLAUDE.md,
    with the repo root expressed as '.'. Root is the catch-all area."""
    found: set[str] = set()
    for dirpath, subdirs, names in os.walk(root):
        subdirs[:] = [d for d in subdirs if d not in SKIP_DIRS]
        if "CLAUDE.md" in names:
            found.add(Path(dirpath).relative_to(root).as_posix())
    return found


def owning_dir(path: str, governed: set[str]) -> str | None:
    """Closest governed directory enclosing `path`; '.' if only the root
    qualifies, else None when nothing governs it."""
    segments = path.split("/")
    for cut in range(len(segments) - 1, 0, -1):
        prefix = "/".join(segments[:cut])
        if prefix in governed:
            return prefix
    return "." if "." in governed else None


def area_file_counts(root: Path) -> dict[str, int]:
    governed = governed_dirs(root)
    counts: dict[str, int] = {}
    for path in changed_files(root):
        area = owning_dir(path, governed)
        if area is not None:
            counts[area] = counts.get(area, 0) + 1
    return counts


def compose_prompt(root: Path, areas: dict[str, int], diff: str) -> str:
    docs = []
    for area in sorted(areas):
        doc = root / area / "CLAUDE.md"
        text = doc.read_text(encoding="utf-8") if doc.is_file() else "(no CLAUDE.md here yet)"
        docs.append(f"### {area}/CLAUDE.md\n\n{text}")
    return (
        "A coding session just modified this repository. CLAUDE.md is the "
        "instruction file an AI coding agent reads for a given part of the repo. "
        "Decide whether each CLAUDE.md below still matches the code after the "
        "changes shown.\n\n"
        "Respond per area with exactly one of:\n"
        "- `No change needed` if the CLAUDE.md still holds; or\n"
        "- a concrete edit: the exact line(s) to add/change/remove, and one "
        "sentence saying why.\n\n"
        "Only suggest an edit when the diff brings a real new convention, "
        "gotcha, command, or constraint the CLAUDE.md is missing. Skip stylistic "
        "rewrites. Keep it short. Plain text only; do not call tools.\n\n"
        "## Uncommitted diff\n\n```diff\n" + diff + "\n```\n\n"
        "## Current CLAUDE.md file(s)\n\n" + "\n\n".join(docs) + "\n"
    )


def ask_claude(prompt: str, root: Path) -> str | None:
    binary = shutil.which("claude")
    if not binary:
        return None
    env = {**os.environ, LOCK_ENV: "1"}  # stop the child's Stop hook re-triggering us
    try:
        proc = subprocess.run(
            (binary, "-p", "--output-format", "text", "--model", JUDGE_MODEL),
            cwd=root,
            input=prompt,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=CLAUDE_TIMEOUT,
            env=env,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip() or None


def offline_note(root: Path, areas: dict[str, int], stamp: str) -> str:
    rows = [
        f"# CLAUDE.md review — {stamp}",
        "",
        "_No `claude` CLI available — offline fallback. These areas changed this "
        "session; re-check their CLAUDE.md by hand._",
        "",
    ]
    for area, count in sorted(areas.items()):
        if (root / area / "CLAUDE.md").is_file():
            rows.append(f"- **{area}** ({count} file(s)) — does `{area}/CLAUDE.md` still hold?")
        else:
            rows.append(f"- **{area}** ({count} file(s)) — no `{area}/CLAUDE.md`; consider adding one.")
    return "\n".join(rows) + "\n"


def prepend_review(root: Path, entry: str) -> bool:
    """Add `entry` at the top of the review file, keeping any older unreviewed
    proposal below a separator. Returns False on write failure."""
    target = root / REVIEW_PATH
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        prior = target.read_text(encoding="utf-8") if target.is_file() else ""
        merged = f"{entry}\n---\n\n{prior}" if prior.strip() else entry
        target.write_text(merged, encoding="utf-8")
    except OSError as exc:
        print(f"[reflector] cannot write {REVIEW_PATH}: {exc}", file=sys.stderr)
        return False
    return True


def reflect() -> int:
    use_utf8()
    if os.environ.get(LOCK_ENV):
        return 0

    root = project_root()
    areas = area_file_counts(root)
    if not areas:
        return 0

    diff = run_git(root, "diff", "HEAD", "--", *sorted(areas))
    if len(diff) > DIFF_BUDGET:
        diff = diff[:DIFF_BUDGET] + "\n... (diff truncated for the reflection)"
    if not diff.strip():
        return 0

    stamp = datetime.now().isoformat(timespec="seconds")
    verdict = ask_claude(compose_prompt(root, areas, diff), root)

    if verdict:
        entry = (
            f"# CLAUDE.md review — {stamp}\n\n"
            f"_Judged by `claude -p` ({JUDGE_MODEL}) over {len(areas)} area(s): "
            f"{', '.join(sorted(areas))}._\n\n{verdict}\n"
        )
        mode = "LLM reflection"
    else:
        entry = offline_note(root, areas, stamp)
        mode = "offline fallback"

    if not prepend_review(root, entry):
        return 1
    print(f"[reflector] wrote {REVIEW_PATH} ({mode})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(reflect())
