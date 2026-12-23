"""What the tests of Ouroboros's Python tools share: a scratch git repository, in which they run the tools, and the
mark of an inline note."""

from __future__ import annotations

import contextlib
import io
import os
import pathlib
import subprocess
import tempfile
from collections.abc import Callable, Generator, Mapping
from dataclasses import dataclass

from ouroboros import common

OPEN = "<" + "|"
"""The opening mark of an inline note, built so that no file of the tests holds a note for a tool to find."""


@dataclass(frozen=True, slots=True)
class Outcome:
    """What a call of a tool's function returned, its `result`, and what it `printed`."""

    result: object
    printed: str


def outcome(call: Callable[[], object]) -> Outcome:
    """What `call`, a call of a tool's function, returns and prints through `sys.stdout`."""
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        result = call()
    return Outcome(result, printed.getvalue())


@dataclass(frozen=True, slots=True)
class Run:
    """A run of a tool's `main`: its exit `status`, and what it `printed`."""

    status: int
    printed: str


@contextlib.contextmanager
def repository(files: Mapping[str, str | bytes]) -> Generator[pathlib.Path]:
    """A scratch git repository holding `files`, each path with its text or its bytes, with an author for commits, and
    the folder of the agent's files, as every project has, so that a test can write one of them there."""
    with tempfile.TemporaryDirectory() as folder:
        root = pathlib.Path(folder)
        (root / common.AGENT_FOLDER).mkdir()
        for command in (["init", "-q"], ["config", "user.name", "Test"], ["config", "user.email", "test@example.com"]):
            subprocess.run(["git", *command], cwd=root, check=True)
        for path, content in files.items():
            file = root / path
            file.parent.mkdir(parents=True, exist_ok=True)
            match content:
                case bytes():
                    file.write_bytes(content)
                case str():
                    file.write_bytes(content.encode())
        yield root


def commit(root: pathlib.Path) -> None:
    """Commits every file of the repository at `root`."""
    subprocess.run(["git", "add", "--all"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "A commit"], cwd=root, check=True)


@contextlib.contextmanager
def linked_worktree(root: pathlib.Path) -> Generator[pathlib.Path]:
    """A linked worktree of the repository at `root`, such as one that Claude Code makes for a session, in a scratch
    folder: its checkout is the commit before the last, so that its last commit is not the main worktree's."""
    with tempfile.TemporaryDirectory() as folder:
        linked = pathlib.Path(folder) / "linked"
        subprocess.run(["git", "worktree", "add", "-q", str(linked), "HEAD~1"], cwd=root, check=True)
        yield linked


def written_on_output(call: Callable[[], object]) -> bytes:
    """What `call` writes on this process's standard output as the system has it, where a program that `call` starts
    writes unless told otherwise, and where Python's redirection of `sys.stdout` does not reach."""
    with tempfile.TemporaryFile() as output:
        kept = os.dup(1)
        os.dup2(output.fileno(), 1)
        try:
            call()
        finally:
            os.dup2(kept, 1)
            os.close(kept)
        output.seek(0)
        return output.read()
