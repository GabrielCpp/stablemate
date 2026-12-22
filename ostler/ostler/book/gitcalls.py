"""What ostler asks git about the application's checkout, and the refusal git gives in its place."""

from __future__ import annotations

import subprocess

from ostler.book.errors import BookError


class GitRefused(subprocess.CalledProcessError, BookError):
    """Git could not answer, as for a folder that is no repository."""

    def __str__(self) -> str:
        return f"`{' '.join(map(str, self.cmd))}` failed: {str(self.stderr or '').strip()}"


def git(app_root: str, *args: str) -> str:
    done = subprocess.run(["git", "-C", app_root, *args], check=False, capture_output=True, text=True)
    if done.returncode:
        raise GitRefused(done.returncode, done.args, done.stdout, done.stderr)
    return done.stdout
