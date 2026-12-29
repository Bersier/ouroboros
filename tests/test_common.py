"""Checks common.py: its check of Python's mode at each tool's start, its reading of a tool's arguments, of a
repository's files, those of its last commit and those grown since included, of what a file holds of its own, and of
its records, of the repositories in a folder of repositories, and of the findings judged, its count of the machine's
physical cores, how every check ends, and that each tool taking a folder prints its usage for an option it does not
know, rather than reading the option as a folder."""

from __future__ import annotations

import contextlib
import hashlib
import io
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Callable
from dataclasses import dataclass
from unittest import mock

from ouroboros import (
    build,
    common,
    conventions,
    docstrings,
    duplicates,
    hygiene,
    mutation,
    names,
    prose,
    unused,
    versions,
)
from tests.scratch import OPEN, commit, linked_worktree, repository


@dataclass(frozen=True, slots=True)
class Stopped:
    """How a run stopped: the `status` of its exit, None if it did not exit, and what it `printed`."""

    status: object
    printed: str


def stopped_with(run: Callable[[], object]) -> Stopped:
    """The exit status with which `run` stops, and what it printed meanwhile."""
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        try:
            run()
        except SystemExit as stop:
            return Stopped(stop.code, printed.getvalue())
    return Stopped(None, printed.getvalue())


class ModeTest(unittest.TestCase):
    """The check of Python's UTF-8 mode, which common.py makes when a tool imports it."""

    def test_mode_off(self) -> None:
        """Each tool of the package `ouroboros`, started with the mode off, stops with the status 1 and a message that
        says so, before it reads its arguments or prints anything else."""
        package = pathlib.Path(common.__file__).resolve().parent
        for tool in sorted(package.glob("*.py")):
            if tool.name == "__init__.py":
                continue
            with self.subTest(tool=tool.name):
                command = [sys.executable, "-X", "utf8=0", "-m", f"ouroboros.{tool.stem}", "--help"]
                done = subprocess.run(command, cwd=package.parent, capture_output=True, check=False)
                self.assertEqual((done.returncode, done.stdout), (1, b""))
                self.assertIn(b"UTF-8 mode is off", done.stderr)


class GitLocationsTest(unittest.TestCase):
    """git's variables that name a repository, which a program running git elsewhere leaves out."""

    def test_without_git_locations(self) -> None:
        """An environment loses each of git's variables that name a repository, and keeps every other variable, git's
        included. build.py starts its programs so, and the tests run so."""
        variables = {
            "GIT_DIR": "/r/.git/worktrees/w",
            "GIT_INDEX_FILE": "/r/.git/index",
            "GIT_EDITOR": "true",
            "A": "a",
        }
        self.assertEqual(common.without_git_locations(variables), {"GIT_EDITOR": "true", "A": "a"})
        self.assertTrue(set(common.GIT_LOCATIONS).isdisjoint(os.environ))
        with mock.patch.dict(os.environ, {"GIT_DIR": "/r/.git/worktrees/w", "GIT_WORK_TREE": "/w"}):
            self.assertTrue(set(common.GIT_LOCATIONS).isdisjoint(build.environment()))


class FolderAndFlagsTest(unittest.TestCase):
    """common.folder_and_flags: the folder and the known flags, or the usage and the status 2 for anything else."""

    def test_default_folder(self) -> None:
        """No argument gives the current folder and no flag."""
        found = common.folder_and_flags([], {"--commit"}, "usage")
        self.assertEqual(found, common.Invocation(pathlib.Path(".").resolve(), frozenset()))

    def test_folder_and_flag(self) -> None:
        """A known flag and one folder, in either order."""
        expected = common.Invocation(pathlib.Path("x").resolve(), frozenset({"--commit"}))
        self.assertEqual(common.folder_and_flags(["--commit", "x"], {"--commit"}, "usage"), expected)
        self.assertEqual(common.folder_and_flags(["x", "--commit"], {"--commit"}, "usage"), expected)

    def test_refused(self) -> None:
        """An unknown option, a short one, or two folders print the usage and stop with the status 2."""
        for argv in (["--help"], ["-h"], ["a", "b"], ["--commit", "--apply"]):
            with self.subTest(argv=argv):
                stopped = stopped_with(lambda argv=argv: common.folder_and_flags(argv, {"--commit"}, "usage"))
                self.assertEqual(stopped, Stopped(2, "usage\n"))


class AgentFileTest(unittest.TestCase):
    """common.committed_agent_file: an agent's file read from a commit, before or after the move into its folder."""

    def test_committed_agent_file(self) -> None:
        """A commit from before the move gives the file at the root, one after it gives the file in the folder, and a
        commit that holds the file nowhere, or no commit, gives an empty text."""
        with repository({"CHECKPOINT.md": "before\n"}) as root:
            commit(root)
            before = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, check=True)
            (root / "CHECKPOINT.md").replace(root / common.CHECKPOINT)
            (root / common.CHECKPOINT).write_text("after\n", newline="\n")
            commit(root)
            first = before.stdout.decode().strip()
            self.assertEqual(common.committed_agent_file(root, first, common.CHECKPOINT), "before\n")
            self.assertEqual(common.committed_agent_file(root, "HEAD", common.CHECKPOINT), "after\n")
            self.assertEqual(common.committed_agent_file(root, "HEAD", common.STATE), "")
            self.assertEqual(common.committed_agent_file(root, "", common.CHECKPOINT), "")


class TextsAtTest(unittest.TestCase):
    """common.texts_at: the texts of files read from a commit."""

    def test_texts_at(self) -> None:
        """The texts are those that the commit has, whatever the files are since: one that is empty, one without a
        final newline, one of bytes that are not UTF-8, whose bad byte is replaced, and one named with a space. No
        path gives no text, even in a repository without a commit."""
        files: dict[str, str | bytes] = {"a.md": "One.\n", "b c.md": "", "d/e.py": "no end", "f.txt": b"caf\xe9\n"}
        with repository(files) as root:
            self.assertEqual(common.texts_at(root, "HEAD", []), {})
            commit(root)
            (root / "a.md").write_text("Two.\n", newline="\n")
            expected = {"a.md": "One.\n", "b c.md": "", "d/e.py": "no end", "f.txt": "caf\ufffd\n"}
            self.assertEqual(common.texts_at(root, "HEAD", list(expected)), expected)


class JudgedTest(unittest.TestCase):
    """common.digest and common.judged: the hash of a finding's text, and the hashes that JUDGED.md lists."""

    def test_digest(self) -> None:
        """The hash is the first 12 hexadecimal digits of the SHA-256 of the text, its blanks collapsed into single
        spaces, so it ignores how the text's lines are wrapped; the exact hash is of the text as it is."""
        self.assertEqual(common.exact_digest("a  b\nc"), hashlib.sha256(b"a  b\nc").hexdigest()[:12])
        self.assertEqual(common.digest("a  b\nc"), hashlib.sha256(b"a b c").hexdigest()[:12])
        self.assertEqual(common.digest("a  b\nc"), common.digest("a b c"))
        self.assertNotEqual(common.digest("a b"), common.digest("a c"))

    def test_judged(self) -> None:
        """Each tool's hashes are read from JUDGED.md, other lines ignored; no file gives none."""
        text = "# Judged\n\n- prose.py 0123456789ab: a reason\n- duplicates.py abcdefabcdef: another\n- prose.py bad\n"
        with repository({"lalima/JUDGED.md": text}) as root:
            self.assertEqual(common.judged(root, "prose.py"), frozenset({"0123456789ab"}))
            self.assertEqual(common.judged(root, "duplicates.py"), frozenset({"abcdefabcdef"}))
            self.assertEqual(common.judgments(root, "prose.py"), {"0123456789ab": "a reason"})
            hashes = ["abcdefabcdef", "0123456789ab", "abcdefabcdef"]
            left = common.unjudged(root, "prose.py", hashes, key=lambda found: found)
            self.assertEqual(left, ["abcdefabcdef", "abcdefabcdef"], "in order, by the tool's own judgments")
        with repository({"a.md": "a\n"}) as root:
            self.assertEqual(common.judged(root, "prose.py"), frozenset())


class OwnTextTest(unittest.TestCase):
    """common.own_text: what a file holds of its own."""

    def test_own_text(self) -> None:
        """A stamp on the first line is left out with its line, and one on a later line is kept. Each of Director's
        notes is left out up to its own closing mark, over several lines if need be, and a mark in code is kept."""
        stamp = "# copy of ouroboros's a.py; edit it there. sha256:0123456789abcdef\n"
        self.assertEqual(common.own_text(f"{stamp}x = 1\n{stamp}"), f"x = 1\n{stamp}")
        noted = f"One{OPEN}why?|> two,\n{OPEN}and\n\nhere|>three, `{OPEN}` and `|>`.\n"
        self.assertEqual(common.own_text(noted), f"One two,\nthree, `{OPEN}` and `|>`.\n")
        self.assertEqual(common.own_text(""), "")


class RecordsTest(unittest.TestCase):
    """common.records and common.matches: the patterns that a project lists, and the paths that they match."""

    def test_records(self) -> None:
        """The patterns are read from pyproject.toml; no such file, or one without the list, gives none, and a list
        that holds a number stops the run."""
        with repository({"pyproject.toml": '[tool.ouroboros]\nrecords = ["a/*.md", "b/**"]\n'}) as root:
            self.assertEqual(common.records(root), ("a/*.md", "b/**"))
        with repository({"pyproject.toml": "[tool.ruff]\nline-length = 120\n"}) as root:
            self.assertEqual(common.records(root), ())
        with repository({"a.md": "a\n"}) as root:
            self.assertEqual(common.records(root), ())
        wrong = {"pyproject.toml": '[tool.ouroboros]\nrecords = ["a/*.md", 1]\n'}
        with repository(wrong) as root, self.assertRaises(SystemExit) as stop:
            common.records(root)
        self.assertIn("`records`", str(stop.exception.code))

    def test_is_record(self) -> None:
        """A pattern matches a whole path, case counting: `*` within one name, `**` over any number of folders."""
        patterns = ("conversations/*/run-*/answer.md", "originals/**", "**/original.md")
        for path in ("conversations/a/run-1/answer.md", "originals/b/c.md", "original.md", "x/y/original.md"):
            self.assertTrue(common.matches(path, patterns), path)
        others = (
            "conversations/a/b/run-1/answer.md",
            "x/conversations/a/run-1/answer.md",
            "conversations/a/run-1/Answer.md",
            "conversations/a/run-1/notes.md",
        )
        for path in others:
            self.assertFalse(common.matches(path, patterns), path)
        self.assertFalse(common.matches("original.md", ()))

    def test_checked_code(self) -> None:
        """The code checked is the files of the suffixes asked for, the records left out. A project's own code, which
        the code checks and in_python_files read, leaves out the copies of shared files too. The records of code are
        those records whose suffix is a language's."""
        stamp = "# copy of ouroboros's f.py; edit it there. sha256:0123456789abcdef\n"
        files = {"pyproject.toml": '[tool.ouroboros]\nrecords = ["old/*"]\n', "old/a.py": "", "b.py": "", "c.scala": ""}
        with repository(files | {"old/d.md": "", "e.md": "", "f.py": stamp}) as root:
            self.assertEqual(common.checked_code(root, {".py"}), ["b.py", "f.py"])
            self.assertEqual(common.checked_code(root, {".py", ".scala"}), ["b.py", "c.scala", "f.py"])
            self.assertEqual(common.own_code(root, {".py", ".scala"}), ["b.py", "c.scala"])
            self.assertEqual(common.in_python_files(root, lambda _, path: [path]), ["b.py"])
            listed = common.listed_files(root)
            self.assertEqual(common.frozen_code(listed, common.records(root)), ["old/a.py"])


class ProgramTest(unittest.TestCase):
    """common.program: a program on the PATH, else in the virtual environment beside the repository's folder."""

    def test_program(self) -> None:
        """A program of the PATH is found there, and one that neither the PATH nor ../.venv holds is not found; one
        that only ../.venv holds is found in either of its folders of programs, Scripts, as on Windows, or bin,
        each named with these letters."""
        name = "a-program-of-no-path"
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder) / "project"
            root.mkdir()
            self.assertEqual(common.program(root, "git"), shutil.which("git"))
            self.assertIsNone(common.program(root, name))
        for programs in ("Scripts", "bin"):
            with tempfile.TemporaryDirectory() as folder:
                root = pathlib.Path(folder) / "project"
                for file in (f"{name}.bat", name):
                    path = pathlib.Path(folder) / ".venv" / programs / file
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text("", newline="\n")
                    path.chmod(0o755)
                found = pathlib.Path(common.program(root, name) or "")
                self.assertEqual((found.parent.parent.name, found.parent.name), (".venv", programs))


class ListedFilesTest(unittest.TestCase):
    """common.listed_files and common.grown_paths: a failure outside a repository."""

    def test_no_repository(self) -> None:
        """In a folder that is no git repository, git fails, and the failure stops the tool rather than listing no
        file, or no file grown, which would let a record of code grow unchecked."""
        for read in (common.listed_files, common.grown_paths):
            with (
                self.subTest(read=read.__name__),
                tempfile.TemporaryDirectory() as folder,
                self.assertRaises(subprocess.CalledProcessError),
            ):
                read(pathlib.Path(folder))


class CommittedTest(unittest.TestCase):
    """common.committed_paths and common.grown_paths: the files of the last commit, and those that have gained a line
    since."""

    def test_linked_worktree(self) -> None:
        """In a linked worktree, such as one that Claude Code makes for a session, the last commit is the worktree's
        own, not the one of the repository's main worktree."""
        with repository({"a.py": "x = 1\ny = 2\n", "b.py": "z = 3\n"}) as root:
            commit(root)
            (root / "a.py").write_text("x = 1\n", newline="\n")
            (root / "b.py").unlink()
            commit(root)
            with linked_worktree(root) as linked:
                (linked / "b.py").write_text("z = 3\nw = 4\n", newline="\n")
                self.assertEqual(common.committed_paths(linked), frozenset({"a.py", "b.py"}))
                self.assertEqual(common.grown_paths(linked), frozenset({"b.py"}))

    def test_count_read(self) -> None:
        """git's count is read in the form that `git diff --numstat -z` prints: for each file, the lines added, a tab,
        the lines deleted, a tab, then the path as it is, whatever blanks or tabs it holds. A file with no line added
        has not grown, and a binary file, whose counts git writes "-", has."""
        entries = [b"1\t0\t lead.py", b"2\t1\ta\tb.py", b"0\t3\tshrunk.py", b"-\t-\tdata.bin"]
        printed = subprocess.CompletedProcess(args=[], returncode=0, stdout=b"\0".join(entries) + b"\0")
        with mock.patch.object(subprocess, "run", return_value=printed):
            self.assertEqual(common.grown_paths(pathlib.Path(".")), frozenset({" lead.py", "a\tb.py", "data.bin"}))


class RepositoriesTest(unittest.TestCase):
    """common.repositories_holding: the repositories, in a folder of repositories, that hold a file."""

    def test_repositories_holding(self) -> None:
        """A project's folder that holds the file is listed, and so is a private repository within its project's
        folder that holds it, but not a private repository that lacks it, though its settings make that folder its
        project's."""
        private = 'public_repository = "../public"\n'
        layout = {
            "plain/ouroboros.txt": "",
            "proj/private/ouroboros.txt": "",
            f"proj/private/{common.PUBLIC}": private,
            f"other/private/{common.PUBLIC}": private,
        }
        with tempfile.TemporaryDirectory() as folder:
            repositories = pathlib.Path(folder)
            for path, text in layout.items():
                (repositories / path).parent.mkdir(parents=True, exist_ok=True)
                (repositories / path).write_text(text, newline="\n")
            listed = common.repositories_holding(repositories, "ouroboros.txt")
            self.assertEqual(listed, [repositories / "plain", repositories / "proj" / "private"])


class FinishTest(unittest.TestCase):
    """common.finish: each finding after the check's name, then their number, and the exit status."""

    def test_finish(self) -> None:
        """Findings are printed one per line and give the status 1; none gives the status 0."""
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            self.assertEqual(common.finish("Check", ["a.md: long", "b.md: long"], "problems"), 1)
            self.assertEqual(common.finish("Check", [], "problems"), 0)
        expected = "Check: a.md: long\nCheck: b.md: long\nCheck: 2 problems\nCheck: 0 problems\n"
        self.assertEqual(printed.getvalue(), expected)


class WriteTest(unittest.TestCase):
    """common.write_through: a file written through a temporary file beside it."""

    def test_write_through(self) -> None:
        """The file holds the bytes given, line endings unchanged, over what it held, and no temporary file is left."""
        with tempfile.TemporaryDirectory() as folder:
            file = pathlib.Path(folder) / "a.md"
            file.write_bytes(b"old\n")
            common.write_through(file, b"new\r\nlines\n")
            self.assertEqual(file.read_bytes(), b"new\r\nlines\n")
            self.assertEqual([path.name for path in pathlib.Path(folder).iterdir()], ["a.md"])

    @unittest.skipUnless(sys.platform == "win32", "Windows' own count of physical cores")
    def test_windows_cores(self) -> None:
        """On Windows, the physical cores are those that the processors' description in CIM counts, read through
        PowerShell, an independent source."""
        command = "(Get-CimInstance Win32_Processor | Measure-Object -Property NumberOfCores -Sum).Sum"
        done = subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, check=True)
        self.assertEqual(common.windows_cores(), int(done.stdout))
        self.assertEqual(common.physical_cores(), int(done.stdout))

    def test_cores_by_system(self) -> None:
        """The physical cores are those that the system itself counts: Windows' count on Windows, Linux's
        elsewhere."""
        with (
            mock.patch.object(common, "windows_cores", return_value=7),
            mock.patch.object(common, "linux_cores", return_value=5),
        ):
            for platform, physical in (("win32", 7), ("linux", 5)):
                with mock.patch.object(common.sys, "platform", platform):
                    self.assertEqual(common.physical_cores(), physical)

    def test_linux_cores(self) -> None:
        """In Linux's listing, two logical cores of one physical core count once, the same core number in another
        package counts again, and a folder without the listing counts none."""
        with tempfile.TemporaryDirectory() as folder:
            cpus = pathlib.Path(folder)
            self.assertIsNone(common.linux_cores(cpus))
            for cpu, package, core in ((0, 0, 0), (1, 0, 0), (2, 0, 1), (3, 1, 0), (4, 1, 0)):
                topology = cpus / f"cpu{cpu}" / "topology"
                topology.mkdir(parents=True)
                (topology / "physical_package_id").write_text(f"{package}\n", newline="\n")
                (topology / "core_id").write_text(f"{core}\n", newline="\n")
            (cpus / "cpufreq" / "topology").mkdir(parents=True)
            self.assertEqual(common.linux_cores(cpus), 3)

    def test_cores_assumed(self) -> None:
        """Where the system does not say, half the logical cores are assumed, at least one, as a whole number."""
        for logical, physical in ((16, 8), (1, 1), (None, 1)):
            with (
                mock.patch.object(common, "windows_cores", return_value=None),
                mock.patch.object(common, "linux_cores", return_value=None),
                mock.patch.object(common.os, "cpu_count", return_value=logical),
            ):
                self.assertEqual(common.physical_cores(), physical)
                self.assertIs(type(common.physical_cores()), int)


class UsageTest(unittest.TestCase):
    """Each tool that takes a folder answers `--help` with its usage and the status 2."""

    def test_help(self) -> None:
        """hygiene.py, versions.py, duplicates.py, docstrings.py, conventions.py, prose.py, mutation.py, names.py and
        unused.py print their docstring, which gives the command that runs them."""
        for module in (hygiene, versions, duplicates, docstrings, conventions, prose, mutation, names, unused):
            with self.subTest(tool=module.__name__):
                stopped = stopped_with(lambda module=module: module.main(["--help"]))
                self.assertEqual(stopped.status, 2)
                self.assertIn(f"-m {module.__name__}", stopped.printed)


if __name__ == "__main__":
    unittest.main()
