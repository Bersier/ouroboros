"""Pushes every project of the folder of repositories that holds Ouroboros, a public ouroproject by its private
repository alone.

    push-private               push each project's repository to its remote
    push-private --dry-run     show what would be pushed, pushing nothing

Director runs it by the script push-private, at Ouroboros's root, from any folder of WSL, Linux or macOS.
`py -3.15 -m ouroboros.push`, from Ouroboros's root, does the same on Windows.

The projects are Ouroboros and the ouroprojects (common.projects). They are pushed at the same time, since a push
mostly waits for the remote's answer. For each one, the run prints its folder, then what `git push` printed there,
which pushes the current branch to the branch that it follows. So changes not yet committed stay where they are. A
repository without a remote is named and passed over. A push that fails does not stop the others, and the run ends
with the list of the failures, its exit status then being 1.

A public ouroproject's public repository is never pushed, since what it publishes is Director's to decide each time.
As a safeguard, neither is a repository with a remote in common with a public one, which counts as a failure: a private
repository made as a clone of the public one, whose remote was not removed since, would publish everything it holds."""

from __future__ import annotations

import pathlib
import re
import subprocess
import sys
from collections.abc import Sequence, Set
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from ouroboros import common

DRY_RUN = "--dry-run"
"""The option of `git push` that shows what it would push, which this tool hands on."""

PUSHED_TO = re.compile(r"^\S+\t(.+) \(push\)$", re.MULTILINE)
"""A line of `git remote -v` that gives an address to which a remote is pushed."""

ACCESS = re.compile(r"^(?:\w+://)?(?:[^@/]*@)?")
"""The part of a remote's address that says how it is reached: its protocol, then the user who signs in."""


def place(address: str) -> str:
    """The place that a remote's `address` names, however it is reached, so that two addresses of one repository, as
    `https://github.com/A/b.git` and `git@github.com:A/b`, give the same one."""
    return ACCESS.sub("", address.casefold()).removesuffix("/").removesuffix(".git").replace(":", "/")


def places(repository: pathlib.Path) -> frozenset[str]:
    """The places to which the remotes of `repository` are pushed; none where the folder does not exist."""
    if not repository.is_dir():
        return frozenset()
    done = subprocess.run(["git", "remote", "-v"], cwd=repository, capture_output=True, check=True)
    return frozenset(place(address) for address in PUSHED_TO.findall(done.stdout.decode()))


@dataclass(frozen=True, slots=True)
class Push:
    """The push of a repository: whether it `failed`, and what there is to say of it, `report`."""

    failed: bool
    report: str


def push(repository: pathlib.Path, options: Sequence[str], public: Set[str]) -> Push:
    """The push of `repository` by `git push` with `options`, which is not run where the repository has no remote, or
    has one among `public`, the places of the public repositories."""
    remotes = places(repository)
    if not remotes:
        return Push(failed=False, report="no remote, so nothing to push")
    if not remotes.isdisjoint(public):
        return Push(failed=True, report="not pushed, since one of its remotes is a public repository's")
    command = ["git", "push", *options]
    done = subprocess.run(command, cwd=repository, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    return Push(failed=done.returncode != 0, report=done.stdout.decode(errors="replace").strip())


def push_all(folder: pathlib.Path, options: Sequence[str]) -> int:
    """Pushes each project of `folder`, a folder of repositories, with the `options` of `git push`, as the module's
    docstring says, and returns the exit status."""
    projects = common.projects(folder)
    published = [repository for project in projects if (repository := common.public_repository(project))]
    public = frozenset[str]().union(*map(places, published))
    failures: list[str] = []

    def pushed(project: pathlib.Path) -> Push:
        """The push of `project`, as `push` makes it."""
        return push(project, options, public)

    with ThreadPoolExecutor() as pool:
        pushes = pool.map(pushed, projects)
        for project, done in zip(projects, pushes, strict=True):
            name = project.relative_to(folder).as_posix()
            print(f"{name}\n{done.report}\n", flush=True)
            failures += [f"{name} is not pushed"] if done.failed else []
    return common.finish("push-private", failures, f"failures, of {len(projects)} repositories")


def main(argv: Sequence[str]) -> int:
    """Pushes the projects of the folder of repositories that holds the Ouroboros of this file, `argv` being empty or
    the option DRY_RUN alone."""
    if list(argv) not in ([], [DRY_RUN]):
        return common.usage(__doc__)
    return push_all(common.repositories(pathlib.Path(__file__).resolve().parents[1]), argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
