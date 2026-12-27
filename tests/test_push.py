"""Checks push.py: which repositories it pushes and which it leaves, that a dry run and a failure push nothing more, the
place that a remote's address names, and the script push-private that runs it."""

from __future__ import annotations

import pathlib
import shutil
import subprocess
import tempfile
import unittest

from ouroboros import common, push
from tests.scratch import outcome


def git(folder: pathlib.Path, *arguments: str) -> str:
    """What git prints when run in `folder` with `arguments`, which must succeed."""
    done = subprocess.run(["git", *arguments], cwd=folder, capture_output=True, check=True)
    return done.stdout.decode().strip()


def project(root: pathlib.Path, files: dict[str, str], remote: pathlib.Path | None) -> None:
    """Makes at `root` a repository of one commit that holds `files`, whose branch follows that of a new, empty
    repository at `remote`, if one is given, to which nothing is pushed yet."""
    root.mkdir(parents=True)
    for path, text in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, newline="\n")
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "--all")
    git(root, "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-q", "-m", "A commit")
    if remote is not None:
        if not remote.is_dir():
            git(root, "init", "-q", "--bare", "-b", "main", str(remote))
        git(root, "remote", "add", "origin", str(remote))
        git(root, "config", "branch.main.remote", "origin")
        git(root, "config", "branch.main.merge", "refs/heads/main")


def branches(remotes: pathlib.Path) -> dict[str, str]:
    """The branches that each repository of the folder `remotes` holds, by its name."""
    return {remote.name: git(remote, "branch", "--format=%(refname:short)") for remote in sorted(remotes.iterdir())}


MEMBER = {"ouroboros.txt": "templates 0\n"}
"""The files of an ouroproject's repository."""

PRIVATE = {**MEMBER, common.PUBLIC: 'public_repository = "../public"\n'}
"""The files of the private repository of a public ouroproject, whose public repository is beside it."""


class PushTest(unittest.TestCase):
    """The pushes of push.py, to repositories on the computer."""

    def test_push_all(self) -> None:
        """Ouroboros, an ouroproject and a private repository are pushed. A public repository, a repository that is no
        ouroproject and one without a remote are left, without a failure. A dry run pushes nothing."""
        with tempfile.TemporaryDirectory() as scratch:
            folder, remotes = pathlib.Path(scratch) / "repositories", pathlib.Path(scratch) / "remotes"
            project(folder / "ouroboros", {"vendored.txt": "core a.md\n"}, remotes / "ouroboros")
            project(folder / "plain", MEMBER, remotes / "plain")
            project(folder / "local", MEMBER, None)
            project(folder / "other", {"a.md": "a\n"}, remotes / "other")
            project(folder / "both" / "private", PRIVATE, remotes / "private")
            project(folder / "both" / "public", {"vendored.txt": "core a.md\n"}, remotes / "public")
            dry = outcome(lambda: push.push_all(folder, [push.DRY_RUN]))
            self.assertEqual((dry.result, set(branches(remotes).values())), (0, {""}))
            done = outcome(lambda: push.push_all(folder, []))
            self.assertEqual(done.result, 0)
            pushed = {"other": "", "ouroboros": "main", "plain": "main", "private": "main", "public": ""}
            self.assertEqual(branches(remotes), pushed)
            self.assertIn("local\nno remote, so nothing to push\n", done.printed)
            self.assertIn("0 failures, of 4 repositories", done.printed)

    def test_failures(self) -> None:
        """A private repository that still has the public one's remote is not pushed, and neither is one whose remote is
        gone: both are failures, and the project after them is pushed all the same."""
        with tempfile.TemporaryDirectory() as scratch:
            folder, remotes = pathlib.Path(scratch) / "repositories", pathlib.Path(scratch) / "remotes"
            project(folder / "a" / "public", {"a.md": "a\n"}, remotes / "public")
            project(folder / "a" / "private", PRIVATE, remotes / "public")
            project(folder / "b", MEMBER, remotes / "gone")
            project(folder / "c", MEMBER, remotes / "c")
            (remotes / "gone").rename(pathlib.Path(scratch) / "moved")
            done = outcome(lambda: push.push_all(folder, []))
            self.assertEqual(done.result, 1)
            self.assertEqual(branches(remotes), {"c": "main", "public": ""})
            failed = ["push-private: a/private is not pushed", "push-private: b is not pushed"]
            self.assertEqual(done.printed.splitlines()[-3:-1], failed)

    def test_place(self) -> None:
        """The addresses of one repository name one place, whatever the protocol, the user and the ending, and those
        of two repositories do not."""
        addresses = (
            "https://github.com/A/b.git",
            "https://a@github.com/A/b",
            "git@github.com:A/b.git",
            "ssh://git@github.com/a/b/",
        )
        self.assertEqual({push.place(address) for address in addresses}, {"github.com/a/b"})
        self.assertNotEqual(push.place("https://github.com/A/b-private.git"), push.place(addresses[0]))

    def test_usage(self) -> None:
        """An option that the tool does not know prints its usage, and pushes nothing."""
        refused = outcome(lambda: push.main(["--help"]))
        self.assertEqual(refused.result, 2)
        self.assertIn("push-private --dry-run", refused.printed)

    @unittest.skipIf(shutil.which("sh") is None or shutil.which("python3") is None, "no sh or no python3")
    def test_script(self) -> None:
        """The script push-private finds the package from another folder, through a symbolic link, even where that
        folder holds a package `ouroboros` of its own."""
        script = pathlib.Path(__file__).resolve().parents[1] / "push-private"
        with tempfile.TemporaryDirectory() as scratch:
            folder = pathlib.Path(scratch)
            (folder / "ouroboros").mkdir()
            (folder / "ouroboros" / "__init__.py").write_text("raise SystemExit(7)\n", newline="\n")
            try:
                (folder / "link").symlink_to(script)
            except OSError:
                self.skipTest("the system does not let this user make a symbolic link")
            run = subprocess.run(["sh", str(folder / "link"), "--help"], cwd=folder, capture_output=True, check=False)
            self.assertEqual(run.returncode, 2, run.stderr.decode())


if __name__ == "__main__":
    unittest.main()
