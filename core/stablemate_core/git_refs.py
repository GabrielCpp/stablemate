"""Direct reads of git HEAD and linked-worktree metadata without spawning git."""

from __future__ import annotations

from pathlib import Path


def mark(path: Path) -> tuple[int, int, int] | None:
    """A directory by its inode alone, since git writes inside it at every commit; a file also by its mtime and size."""
    try:
        found = path.stat()
    except OSError:
        return None
    if path.is_dir():
        return (found.st_ino, 0, 0)
    return (found.st_ino, found.st_mtime_ns, found.st_size)


def layout(folder: Path, toplevel: Path | None, common: Path | None) -> tuple[object, ...]:
    """What git reads to place ``folder``: the ``.git`` of each folder up to its top level and the origin config."""
    marks: list[object] = []
    for step in (folder, *folder.parents):
        marks.append(mark(step / ".git"))
        if step == toplevel:
            break
    marks.append(mark(common / "config") if common is not None else None)
    return tuple(marks)


def branch_from_head(head_file: Path) -> tuple[bool, str | None]:
    """Return (known, branch_or_none) from a git HEAD file, or (False, None) when unreadable."""
    try:
        text = head_file.read_text(encoding="utf-8").strip()
    except OSError:
        return False, None
    if text.startswith("ref: refs/heads/"):
        branch = text.removeprefix("ref: refs/heads/")
        if branch and branch != ".invalid":
            return True, branch
        return False, None
    if len(text) in (40, 64) and all(c in "0123456789abcdefABCDEF" for c in text):
        return True, None
    return False, None


def checkout_git_dir(toplevel: Path) -> Path | None:
    """The git directory of a main repository or linked worktree checkout."""
    dot_git = toplevel / ".git"
    if dot_git.is_dir():
        return dot_git
    if dot_git.is_file():
        try:
            line = dot_git.read_text(encoding="utf-8").splitlines()[0].strip()
        except (OSError, IndexError):
            return None
        if line.startswith("gitdir:"):
            target = Path(line.removeprefix("gitdir:").strip())
            return target if target.is_absolute() else (toplevel / target).resolve()
    return None


def symbolic_head_from_gitdir(toplevel: Path) -> tuple[bool, str | None]:
    """Return (known, branch_or_none) for *toplevel* from its .git HEAD file."""
    git_dir = checkout_git_dir(toplevel)
    return branch_from_head(git_dir / "HEAD") if git_dir is not None else (False, None)


def checkout_on_from_gitdir(common: Path, main_folder: Path, branch: str) -> Path | None:
    """The checkout folder of *branch* under *common*, or None when no worktree holds it."""
    known, main_branch = branch_from_head(common / "HEAD")
    if known and main_branch == branch:
        return main_folder
    worktrees = common / "worktrees"
    if not worktrees.is_dir():
        return None
    try:
        entries = list(worktrees.iterdir())
    except OSError:
        return None
    for entry in entries:
        known, linked_branch = branch_from_head(entry / "HEAD")
        if not known or linked_branch != branch:
            continue
        try:
            gitdir = Path((entry / "gitdir").read_text(encoding="utf-8").strip())
        except OSError:
            continue
        checkout = gitdir.parent if gitdir.is_absolute() else (entry / gitdir).resolve().parent
        if checkout.is_dir():
            return checkout.resolve()
    return None


def checkout_from_porcelain(listing: str | None, branch: str) -> Path | None:
    """The worktree path checked out on *branch* from `git worktree list --porcelain` output."""
    if not listing:
        return None
    for block in listing.split("\n\n"):
        lines = block.splitlines()
        if f"branch refs/heads/{branch}" in lines:
            for line in lines:
                if line.startswith("worktree "):
                    return Path(line.removeprefix("worktree ")).resolve()
    return None
