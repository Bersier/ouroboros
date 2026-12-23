"""Checks mutation.py: the statuses that it reads from mutmut's results, the findings that it lists with their hashes,
those judged acceptable, the results that it cannot read, the settings that it reads, the program that it finds, the
runs that it skips or stops, and the output, the priority and the environment of mutmut's run. mutmut itself never
runs here: its folder is written as mutmut 3.10.0 writes it, and a script stands in for its program."""

from __future__ import annotations

import contextlib
import ctypes
import hashlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tomllib
import unittest
from collections.abc import Generator, Mapping
from dataclasses import dataclass
from unittest import mock

from ouroboros import common, mutation
from tests.scratch import Run, repository, written_on_output

MUTATED = '''\
def double(n: int) -> int:
    return trampoline(n)


def x_double__mutmut_orig(n: int) -> int:
    """Twice `n`."""
    return n * 2


def x_double__mutmut_1(n: int) -> int:
    """Twice `n`."""
    return n / 2


def x_double__mutmut_2(n: int) -> int:
    """Twice `n`."""
    return n * 3


def x_idle__mutmut_orig() -> None:
    return None


def x_idle__mutmut_1() -> None:
    return 1


def x_idle__mutmut_2() -> None:
    return ""


def x_label__mutmut_orig() -> str:
    return "x_label__mutmut_1"


def x_label__mutmut_1() -> str:
    return "XXx_label__mutmut_1XX"


class Box:
    def xǁBoxǁsize__mutmut_orig(self) -> int:
        return self.width + 1

    def xǁBoxǁsize__mutmut_1(self) -> int:
        return self.width - 1
'''
"""A mutated file as mutmut writes it: each function as it was, beside its mutants."""

CODES: dict[str, object] = {
    "sample.x_double__mutmut_1": 1,
    "sample.x_double__mutmut_2": 0,
    "sample.x_idle__mutmut_1": 33,
    "sample.x_idle__mutmut_2": 33,
    "sample.xǁBoxǁsize__mutmut_1": 0,
}
"""The exit code of each mutant's tests: one mutant caught by a test, two survivors, and two that no test reaches."""

LINES = {
    "sample.x_double__mutmut_1": 3,
    "sample.x_double__mutmut_2": 3,
    "sample.x_idle__mutmut_1": 8,
    "sample.x_idle__mutmut_2": 7,
    "sample.x_label__mutmut_1": 10,
    "sample.xǁBoxǁsize__mutmut_1": 12,
}
"""The line of the source file where each mutant's change starts."""

DOUBLE = 'def x_double__mutmut_orig(n: int) -> int:\n    """Twice `n`."""\n    return n * 2'
"""The function `double` as it was."""

TEXTS = (
    f"{DOUBLE}\n{DOUBLE.replace('n * 2', 'n * 3')}",
    "def x_idle__mutmut_orig() -> None:\n    return None",
    "    def xǁBoxǁsize__mutmut_orig(self) -> int:\n        return self.width + 1\n"
    "    def xǁBoxǁsize__mutmut_orig(self) -> int:\n        return self.width - 1",
)
"""The texts that name the three findings, in the listing's order: for a mutant, its function followed by the mutant
under the function's name, and for a function without a test, its text."""

HASHES = tuple(hashlib.sha256(text.encode()).hexdigest()[:12] for text in TEXTS)
"""The hash of each of those texts, every character counting."""

LISTING = (
    f"sample.py:3: double [{HASHES[0]}]: a mutant passes every test:\n    -    return n * 2\n    +    return n * 3",
    f"sample.py:7: idle [{HASHES[1]}]: no test reaches this function, so 2 mutants are untested",
    f"sample.py:12: Box.size [{HASHES[2]}]: a mutant passes every test:\n"
    "    -        return self.width + 1\n    +        return self.width - 1",
)
"""The three findings as the listing shows them."""

SUMMARY = (
    "Mutants: 5 mutants: 1 caught by a test, 2 survived, 2 in functions that no test reaches, 0 not settled, "
    "0 not tested yet\n"
)
"""The first line of the listing."""

PASSING = 'import sys\nprint("tested", *sys.argv[1:])\n'
"""A script that stands in for a run of mutmut that ends well: it prints the arguments that it is given."""


def arguments() -> str:
    """The options that every run of mutmut is given; a function, so that the tests' import counts no cores."""
    return f"--max-children {mutation.children()}"


def plain_run() -> str:
    """What PASSING prints when run with the options alone."""
    return f"tested {arguments()}\n"


FAILING = """\
import sys
for number in range(29):
    sys.stderr.buffer.write(b"line %d\\n" % number)
sys.stderr.buffer.write(b"caf\\xe9\\n")
sys.exit(3)
"""
"""A script that stands in for a run of mutmut that fails, after 30 lines of output on its standard error, the last of
which holds a byte that is not UTF-8, an "é" in Windows' code page 1252."""

FOUND = """\
import subprocess
print(subprocess.run(["git", "rev-parse"], cwd=".mutants", capture_output=True, check=False).returncode)
"""
"""A script that prints the exit status of git asked, in mutmut's folder, whether it is in a repository."""

PRIORITY = """\
import ctypes
kernel = ctypes.WinDLL("kernel32")
kernel.GetCurrentProcess.restype = ctypes.c_void_p
kernel.GetPriorityClass.argtypes = [ctypes.c_void_p]
print(kernel.GetPriorityClass(kernel.GetCurrentProcess()))
"""
"""A script that prints, on Windows, the priority class of its own process."""

SHARED_VENV = {
    ".venv/Scripts/mutmut.cmd": f'@"{sys.executable}" run %*\r\n',
    ".venv/bin/mutmut": f'#!/bin/sh\nexec "{sys.executable}" run "$@"\n',
}
"""The virtual environment that Director's projects share, beside a project, whose program mutmut is a stand-in: it
runs the script `run` of the folder in which it runs, with the arguments that it is given. It is a batch file for
Windows, and a shell script for other systems."""


@dataclass(frozen=True, slots=True)
class Outcome:
    """What a run of mutation.py leaves: what it `printed`, its exit `status`, and the `log` of mutmut's folder, each
    byte that is not UTF-8 replaced, None where the run wrote none."""

    printed: str
    status: int
    log: str | None


def project(codes: Mapping[str, object] = CODES, mutated: str = MUTATED) -> dict[str, str]:
    """The files of a project whose mutmut left `codes` as its mutants' exit codes and `mutated` as its mutated
    file: its settings, and mutmut's folder, which git ignores."""
    meta = {
        "exit_code_by_key": dict(codes),
        "durations_by_key": {key: 0.5 for key in codes},
        "source_span_by_key": {key: [LINES[key], 4, LINES[key], 9] for key in codes},
    }
    return {
        ".gitignore": ".mutants/\n",
        "pyproject.toml": '[tool.mutmut]\nsource_paths = ["sample.py"]\nmutants_dir = ".mutants"\n',
        "sample.py": "# The source file that mutmut mutates.\n",
        ".mutants/sample.py": mutated,
        ".mutants/sample.py.meta": json.dumps(meta),
    }


def reported(root: pathlib.Path) -> Run:
    """What mutation.py's report on the repository at `root` leaves."""
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        status = mutation.report(root, root / ".mutants")
    return Run(status, printed.getvalue())


def outcome(root: pathlib.Path, folder: str = ".mutants") -> Outcome:
    """What mutation.py leaves when run on the repository at `root`, whose mutmut's folder is `folder`."""
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        status = mutation.main([str(root)])
    log = root / folder / mutation.LOG
    text = log.read_text(errors="replace") if log.is_file() else None
    return Outcome(printed.getvalue(), status, text)


def run(files: Mapping[str, str], program: str | None, folder: str = ".mutants") -> Outcome:
    """What mutation.py leaves when run on a repository of `files`, whose mutmut's folder is `folder`. `program`
    stands in for mutmut's: it is run with the argument `run`, so Python as `program` runs the script that `files`
    holds under that name."""
    with repository(files) as root, mock.patch.object(common, "program", return_value=program):
        return outcome(root, folder)


@contextlib.contextmanager
def normal_priority() -> Generator[None]:
    """Runs the block with this process at Windows' normal priority class, then gives the process its own class back.
    A program that a process at the idle class starts has that class too, unless the start names another, and the
    tests have the idle class when mutation.py's own run of mutmut runs them: at the normal class, a program has the
    idle class only where its start names it."""
    if sys.platform != "win32":
        raise NotImplementedError("priority classes are Windows' alone")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    kernel.GetPriorityClass.argtypes = [ctypes.c_void_p]
    kernel.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    process = kernel.GetCurrentProcess()
    own = kernel.GetPriorityClass(process)
    if not kernel.SetPriorityClass(process, subprocess.NORMAL_PRIORITY_CLASS):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        yield
    finally:
        kernel.SetPriorityClass(process, own)


class MutationTest(unittest.TestCase):
    """One test per rule of the listing and of the run."""

    def test_statuses(self) -> None:
        """mutmut's exit codes are read as its version 3.10.0 gives them: a survivor, a function without a test, a
        mutant that a test caught by a failure, a timeout, a type error or a crash, none as not tested yet, and any
        other code as settling nothing, such as the code of tests that could not start, a stopped run's, or one
        unknown."""
        expected = {
            mutation.Status.SURVIVED: [0],
            mutation.Status.UNREACHED: [5, 33],
            mutation.Status.CAUGHT: [1, 3, 24, -24, 36, 37, 152, 255, -9, -11],
            mutation.Status.UNSETTLED: [2, 34, 35, 143, 99, "0"],
            mutation.Status.UNTESTED: [None],
        }
        for status, codes in expected.items():
            for code in codes:
                self.assertEqual(mutation.Mutant("a.py", "a.x_f__mutmut_1", 1, code).status, status, code)

    def test_stale_results(self) -> None:
        """The results that mutmut kept of a source file that the repository no longer has, as one moved into a
        package, are left out."""
        files = project()
        with repository(files | {".mutants/gone.py.meta": files[".mutants/sample.py.meta"]}) as root:
            self.assertEqual({mutant.path for mutant in mutation.mutants_of(root, root / ".mutants")}, {"sample.py"})

    def test_findings(self) -> None:
        """Each survivor is listed with its function, a method after its class, the line of its change and the
        lines that it changes; a function that no test reaches is listed once, at its first change, whether or not
        a mutant of its file survives; a mutant that a test caught is not listed."""
        with repository(project()) as root:
            mutants = mutation.mutants_of(root, root / ".mutants")
            self.assertEqual(len(mutants), 5)
            found = mutation.findings(root / ".mutants", mutants)
            self.assertEqual(tuple(str(finding) for finding in found), LISTING)
            expected = SUMMARY + "".join(f"Mutants: {finding}\n" for finding in LISTING)
            self.assertEqual(reported(root), Run(1, expected + "Mutants: 3 findings not judged acceptable\n"))
        unreached = {"sample.x_double__mutmut_1": 1, "sample.x_idle__mutmut_1": 33, "sample.x_idle__mutmut_2": 33}
        with repository(project(codes=unreached)) as root:
            found = mutation.findings(root / ".mutants", mutation.mutants_of(root, root / ".mutants"))
            self.assertEqual([str(finding) for finding in found], [LISTING[1]])

    def test_mutant_named_inside(self) -> None:
        """A survivor's change is listed as the mutant makes it, even where its function's text holds the name that
        mutmut gives the mutant: only the mutant's own definition takes its function's name."""
        with repository(project(codes={"sample.x_label__mutmut_1": 0})) as root:
            [found] = mutation.findings(root / ".mutants", mutation.mutants_of(root, root / ".mutants"))
        self.assertEqual(found.change, ('-    return "x_label__mutmut_1"', '+    return "XXx_label__mutmut_1XX"'))

    def test_judged(self) -> None:
        """A finding whose hash JUDGED.md lists under mutation.py is left out, until its function's text changes,
        even on a line that the mutant leaves as it is, or by a blank alone."""
        judged = "".join(f"- mutation.py {key}: it changes nothing\n" for key in HASHES)
        with repository(project() | {"lalima/JUDGED.md": judged}) as root:
            self.assertEqual(reported(root), Run(0, SUMMARY + "Mutants: 0 findings not judged acceptable\n"))
        for old, new in (("Twice `n`", "Two times `n`"), ("return n * ", "return n  * ")):
            changed = project(mutated=MUTATED.replace(old, new))
            with repository(changed | {"lalima/JUDGED.md": judged}) as root:
                report = reported(root)
                self.assertEqual(report.status, 1)
                self.assertIn("sample.py:3: double [", report.printed)
                self.assertIn("Mutants: 1 findings not judged acceptable\n", report.printed)

    def test_judged_before(self) -> None:
        """A finding whose function changed elsewhere than in its change is shown with the judgment that the same
        file, function and change had under its old hash, in the listing kept by the last run, and again at each run
        until JUDGED.md gives the judgment the new hash; a finding never judged, or of another change, is shown
        without one. The listing is kept even where every finding is judged."""
        judged = f"- mutation.py {HASHES[0]}: n * 3 is a free choice\n- mutation.py {HASHES[2]}: no rule\n"
        changed = project(mutated=MUTATED.replace("Twice `n`", "Two times `n`").replace("width - 1", "width - 2"))
        with repository(project() | {"lalima/JUDGED.md": judged}) as root:
            self.assertEqual(reported(root).status, 1)
            for name, text in changed.items():
                (root / name).write_text(text, newline="\n")
            first = reported(root).printed
            self.assertIn(f"    +    return n * 3\n    judged before [{HASHES[0]}]: n * 3 is a free choice\n", first)
            self.assertEqual(first.count("judged before"), 1)
            self.assertEqual(reported(root).printed, first)
            renewed = common.exact_digest(TEXTS[0].replace("Twice `n`", "Two times `n`"))
            (root / "lalima/JUDGED.md").write_text(judged.replace(HASHES[0], renewed), newline="\n")
            self.assertNotIn("judged before", reported(root).printed)
            kept = json.loads((root / ".mutants" / mutation.KEPT).read_text())
            self.assertEqual(
                {entry["key"] for entry in kept},
                {renewed, HASHES[1], common.exact_digest(TEXTS[2].replace("width - 1", "width - 2"))},
            )

    def test_kept_same_identity(self) -> None:
        """Two findings of the kept listing with one identity, as two mutants making the same change at two places
        of a function, give that identity the hashes of both, with those of their judgments."""
        entry = {"path": "a.py", "function": "f", "change": ["-  x", "+  y"]}
        entries = [entry | {"key": "a" * 12, "before": ["c" * 12]}, entry | {"key": "b" * 12, "before": []}]
        with repository({".mutants/listing.json": json.dumps(entries)}) as root:
            found = mutation.kept(root / ".mutants")
        identity = mutation.Identity("a.py", "f", ("-  x", "+  y"))
        self.assertEqual(found, {identity: frozenset({"a" * 12, "b" * 12, "c" * 12})})

    def test_kept_unreadable(self) -> None:
        """A kept listing that is not as mutation.py writes it stops the run, which names the file."""
        with repository(project() | {".mutants/listing.json": "[{}]"}) as root, self.assertRaises(SystemExit) as stop:
            reported(root)
        self.assertTrue(str(stop.exception.code).startswith(f"{root / '.mutants' / 'listing.json'}: "))

    def test_unsettled(self) -> None:
        """A mutant whose exit code settles nothing is tested again, by name, in a second pass of mutmut; one that
        stays so is a finding, listed with its code and its change."""
        codes = {"sample.x_double__mutmut_1": 35, "sample.x_double__mutmut_2": 1}
        left = run(project(codes=codes) | {"run": PASSING}, sys.executable)
        self.assertEqual(left.log, f"{plain_run()}tested {arguments()} sample.x_double__mutmut_1\n")
        self.assertEqual(left.status, 1)
        self.assertIn(
            "1 caught by a test, 0 survived, 0 in functions that no test reaches, 1 not settled", left.printed
        )
        found = "the tests of a mutant end with the code 35, neither passing nor failing:\n"
        self.assertIn(f"]: {found}    -    return n * 2\n    +    return n / 2\n", left.printed)

    def test_listed_again(self) -> None:
        """With --list, the run tests nothing and needs no mutmut: it lists the findings that mutmut's folder holds,
        where a mutant without a result is counted as not tested yet and is no finding; where no run has made the
        folder, a notice says so."""
        untested = project(codes=CODES | {"sample.x_label__mutmut_1": None})
        expected = SUMMARY.replace("5 mutants", "6 mutants").replace("0 not tested yet", "1 not tested yet")
        expected += "".join(f"Mutants: {finding}\n" for finding in LISTING)
        expected += "Mutants: 3 findings not judged acceptable\n"
        without_folder = {".gitignore": ".mutants/\n", "pyproject.toml": untested["pyproject.toml"]}
        for files, left in ((untested, Run(1, expected)), (without_folder, Run(0, "Mutants: no run has left"))):
            with repository(files) as root, mock.patch.object(common, "program", return_value=None):
                printed = io.StringIO()
                with contextlib.redirect_stdout(printed):
                    status = mutation.main([str(root), mutation.LIST])
                self.assertEqual(status, left.status)
                self.assertTrue(printed.getvalue().startswith(left.printed), printed.getvalue())
                self.assertFalse((root / ".mutants" / mutation.LOG).exists())

    def test_unreadable(self) -> None:
        """Results that are not as mutmut 3.10.0 writes them stop the run, which names the file and what is wrong in
        it: a file of results that is not JSON, at the place where it stops being so, or that lacks the exit codes,
        and a mutated file that lacks a survivor's function."""
        wrong = {
            ".mutants/sample.py.meta": [("{", "line 1 column 2"), ('{"durations_by_key": {}}', "exit_code_by_key")],
            ".mutants/sample.py": [(MUTATED.replace("x_double__mutmut_orig", "x_double"), "x_double__mutmut_orig")],
        }
        for path, cases in wrong.items():
            for text, fault in cases:
                with repository(project() | {path: text}) as root, self.assertRaises(SystemExit) as stop:
                    mutation.findings(root / ".mutants", mutation.mutants_of(root, root / ".mutants"))
                message = str(stop.exception.code)
                self.assertTrue(message.startswith(f"{root / path}: "), message)
                self.assertIn(fault, message)

    def test_skipped(self) -> None:
        """A project that names no code to mutate, in an empty list or in none, and an environment without mutmut
        skip the run, which succeeds with one line and starts no program."""
        without_code = {"pyproject.toml": '[tool.mutmut]\nsource_paths = []\nmutants_dir = ".mutants"\n'}
        cases = ((without_code, sys.executable), ({"pyproject.toml": ""}, sys.executable), (project(), None))
        for files, program in cases:
            left = run(files | {"run": PASSING}, program)
            self.assertEqual((left.status, left.log), (0, None))
            self.assertTrue(left.printed.startswith("Mutants: skipped, "), left.printed)
            self.assertEqual(left.printed.count("\n"), 1)

    def test_code_named(self) -> None:
        """pyproject.toml names code to mutate by a list `source_paths` under `[tool.mutmut]` that is not empty, and
        by nothing else; the answer is a Boolean."""
        cases = {
            '[tool.mutmut]\nsource_paths = ["sample.py"]\n': True,
            "[tool.mutmut]\nsource_paths = []\n": False,
            '[tool.mutmut]\nsource_paths = "sample.py"\n': False,
            '[tool.mutmut]\nmutants_dir = ".mutants"\n': False,
            '[tool.other]\nsource_paths = ["sample.py"]\n': False,
            "": False,
        }
        for text, expected in cases.items():
            self.assertIs(mutation.mutates(tomllib.loads(text)), expected, text)

    def test_folder(self) -> None:
        """mutmut's folder, which holds the run's log, is the one that pyproject.toml names, made with the folders
        that hold it, or else mutmut's default, `mutants`."""
        code = '[tool.mutmut]\nsource_paths = ["sample.py"]\n'
        for folder, named in (("mutants", ""), ("build/mutants", 'mutants_dir = "build/mutants"\n')):
            files = {".gitignore": f"{folder}/\n", "pyproject.toml": code + named, "run": PASSING}
            left = run(files, sys.executable, folder)
            self.assertEqual((left.status, left.log), (0, plain_run()), folder)

    def test_folder_not_ignored(self) -> None:
        """Where git does not ignore mutmut's folder, the run stops before mutmut starts."""
        left = run(project() | {".gitignore": "other/\n", "run": PASSING}, sys.executable)
        self.assertEqual((left.status, left.log), (1, None))
        self.assertIn("git does not ignore mutmut's folder", left.printed)

    def test_check_quiet(self) -> None:
        """git's check of whether it ignores mutmut's folder prints nothing: a program that the run starts writes on
        the run's own output unless told otherwise, where its words would join the listing."""
        with repository(project()) as root:
            ignored: list[bool] = []
            written = written_on_output(lambda: ignored.append(mutation.ignored(root, root / ".mutants")))
            self.assertEqual((ignored, written), ([True], b""))

    def test_program_found(self) -> None:
        """Where the PATH has no mutmut, the run finds its program in the virtual environment that Director's
        projects share, ../.venv, and gives it the command `run`."""
        files = {f"project/{path}": text for path, text in (project() | {"run": PASSING}).items()} | SHARED_VENV
        git = pathlib.Path(shutil.which("git") or "git").parent
        with repository(files) as root, mock.patch.dict(os.environ, {"PATH": str(git)}):
            (root / ".venv" / "bin" / "mutmut").chmod(0o755)
            left = outcome(root / "project")
        self.assertEqual((left.status, left.log), (1, f"tested run {arguments()}\n"))

    def test_run(self) -> None:
        """A run has mutmut's program test the mutants, its output going to the log, then lists the findings; a
        program that fails ends the run with the last 20 lines of its output, its standard error included and each
        byte that is not UTF-8 replaced, and no listing."""
        left = run(project() | {"run": PASSING}, sys.executable)
        self.assertEqual((left.status, left.log), (1, plain_run()))
        self.assertTrue(left.printed.startswith(SUMMARY), left.printed)
        left = run(project() | {"run": FAILING}, sys.executable)
        self.assertEqual(left.status, 1)
        self.assertIn("exit status 3", left.printed)
        self.assertEqual([line for line in left.printed.splitlines() if line.startswith("line ")][0], "line 10")
        self.assertTrue(left.printed.endswith("\ncaf�\n"), left.printed)
        self.assertNotIn("findings", left.printed)

    def test_retraced(self) -> None:
        """Where a function that no test reaches, as `idle`, is new to mutmut's record, the run marks with an empty
        hash each file of tests that reaches another function of its module, and has mutmut run again; another file
        keeps its hash, also where the module lies in a package, as `pkg.sample`. mutmut runs once where the record
        knew the function, where no test reaches the module's other functions, and where there is no record, as before
        mutmut's first run."""
        sample = {"sample.x_double": ["tests/test_sample.py::SampleTest::test_double"]}
        other = {"other.x_twice": ["tests/test_other.py::OtherTest::test_twice"]}

        def recorded(known: list[str], reaching: Mapping[str, list[str]]) -> dict[str, str]:
            """The files of a project whose mutmut's record knows the functions `known`, and the tests `reaching`
            each function, beside two files of tests with their hashes."""
            record = {
                "function_hashes": dict.fromkeys(known, "0123456789ab"),
                "tests_by_mangled_function_name": dict(reaching),
                "test_file_hashes": {"tests/test_sample.py": "aaaa", "tests/test_other.py": "bbbb"},
            }
            return project() | {"run": PASSING, f".mutants/{mutation.RECORD}": json.dumps(record)}

        def packaged(files: Mapping[str, str]) -> dict[str, str]:
            """The `files` of a project, with its module `sample` moved into the package `pkg`."""
            moved = {path: path.replace("sample.py", "pkg/sample.py") for path in files if "sample.py" in path}
            return {moved.get(path, path): text.replace('"sample.', '"pkg.sample.') for path, text in files.items()}

        files = recorded(["sample.x_double", "other.x_twice"], sample | other)
        for project_files in (files, packaged(files)):
            with repository(project_files) as root, mock.patch.object(common, "program", return_value=sys.executable):
                left = outcome(root)
                kept = json.loads((root / ".mutants" / mutation.RECORD).read_text())["test_file_hashes"]
            self.assertEqual(left.log, plain_run() * 2)
            self.assertEqual(kept, {"tests/test_sample.py": "", "tests/test_other.py": "bbbb"})
        once = [
            recorded(["sample.x_double", "sample.x_idle"], sample | other),
            recorded(["sample.x_double"], other),
            project() | {"run": PASSING},
        ]
        self.assertEqual([run(files, sys.executable).log for files in once], [plain_run()] * 3)

    def test_walled(self) -> None:
        """git, which finds the repository from mutmut's folder, fails to find it in mutmut's run."""
        with repository(project()) as root:
            found = subprocess.run(["git", "rev-parse"], cwd=root / ".mutants", check=False)
            self.assertEqual(found.returncode, 0)
        left = run(project() | {"run": FOUND}, sys.executable)
        self.assertEqual(left.log, "128\n")

    @unittest.skipUnless(sys.platform == "win32", "the lowest priority is set on Windows alone")
    def test_lowest_priority(self) -> None:
        """mutmut runs at the idle priority class, numbered 64 by Windows, even where mutation.py runs at the normal
        class, since mutation.py names the class in starting mutmut."""
        with normal_priority():
            left = run(project() | {"run": PRIORITY}, sys.executable)
        self.assertEqual(left.log, "64\n")


if __name__ == "__main__":
    unittest.main()
