"""Tests the tests of a project's own Python code by mutation, and lists what a cleanup judges of the result.

    py -3.15 -m ouroboros.mutation [FOLDER] [--list]

FOLDER is the repository's root, the current folder by default. The run has mutmut, a tool outside the standard
library, make mutants of the code: copies of a function with one small change each, such as a `<` turned into `<=`.
mutmut runs on each mutant the tests that reach its function, and a mutant that passes them all survives: no test
would fail if the code were changed that way (CONVENTIONS.md, "All code", "Tests").

The project's pyproject.toml sets the run, under `[tool.mutmut]`:

- `source_paths` lists the code that mutmut mutates, the project's own, such as `["extract.py"]`; the shared tools
  are Ouroboros's, which mutates them itself. Without that list, or with an empty one, the run is skipped;
- `also_copy` lists the other files that the tests need beside that code, such as a shared tool that it imports;
  mutmut copies tests/ and pyproject.toml itself;
- `mutants_dir` names mutmut's folder, `.mutants` in a project's starting pyproject.toml: a hidden folder, which
  pyright and pytest skip. The run stops where git does not ignore that folder, since a commit would take its
  thousands of files.

The run is skipped too where mutmut is not installed, on the PATH or in the virtual environment that Director's
projects share, as in a cloud session.

mutmut keeps its mutants and their results in its folder, and a later run tests only the mutants that a change
since concerns: those of a changed function, and those of the functions that a changed file of tests reaches. So a
project's first run tests every mutant, which may take an hour or more, and a later one those of the code and the tests
changed since the last. A run that is stopped keeps the results it has, and the next run goes on from them:

- mutmut tests the mutants that have no result yet;
- a mutant whose tests the stop cut short is left with a result that settles nothing, which mutmut would keep. So
  the run has mutmut test again, by name, each mutant that the first pass leaves unsettled or without a result.

With `--list`, nothing is tested: the run lists again the findings that mutmut's folder holds, as below, as after
findings are judged in JUDGED.md, and needs no mutmut. A mutant without a result, such as one that a stopped run had
not reached, is counted as not tested yet, and is no finding: the next run tests it.

Each of mutmut's passes, the second included, reads the code anew. So the code is left as it is until the run ends:
a change made meanwhile mixes the first pass's results with mutants that no pass tests.

mutmut traces again only the files of tests that changed, to learn which tests reach each function. So a function
added to a module whose tests did not change would seem reached by no test, though the module's tests may call it.
Where a run finds a function that no test reaches and that mutmut's record did not know, the run marks as changed, in
the record, each file of tests that reaches another function of the function's module, and has mutmut run again. That
second run traces those files and tests again the mutants of the functions that they reach. A function stays known
from then on, so a function that no test truly reaches costs that second run once.

mutmut's output goes to the file run.log of its folder, where the progress of a long run shows; its last lines are
printed if mutmut fails, as it does when a test fails on the code as it is.

mutmut runs as many mutants at once as the machine has physical cores, by its option `--max-children`, and two
settings keep a long run harmless:

- on Windows, mutmut and the processes that it starts run at the lowest priority, so that other programs come
  first for the processors. Other systems run them at mutation.py's priority;
- git cannot find the repository from mutmut's folder, GIT_CEILING_DIRECTORIES naming the repository's root. mutmut
  runs the tests in its folder, so a mutant that removes the folder in which a git command runs, its `cwd`, fails
  instead of acting on the repository, as a commit would.

The run then lists its findings, read from mutmut's folder, each with its file, a line, its function and a hash:

- each mutant that survived, at the line where its change starts, with the lines that it removes and adds;
- each mutant still unsettled, shown likewise: its tests ended neither passing nor failing, as when a module of
  tests calls the mutant's function while it is imported, so that no test of the module runs;
- each function that no test reaches, whose mutants mutmut left untested.

A mutant that a test caught is no finding, whether the test failed, ran out of time or crashed. A finding points to
one of three things:

- a rule without a check, which gets a test;
- code that does nothing, which is removed;
- a change of what no rule of the code fixes, which is judged acceptable. It is of one of two kinds:
  - a change that no test could observe, such as a program's name written in capitals, which Windows runs alike;
  - a change of a free choice, such as a message's wording, which only a person reads, or a value whose neighbors
    serve as well. A test that caught it would only restate the code (CONVENTIONS.md, "All code", "Tests"). What a
    message says is a rule, though, and so is a text that a program reads.

A finding judged acceptable is recorded in JUDGED.md under the hash that the finding shows between brackets, as
common.JUDGED says, and later runs leave it out. A mutant's hash is of its function's text followed by the mutant's,
every character counting, so the judgment holds until the function changes, which also makes mutmut test the
function's mutants again. A function that no test reaches has the hash of its text.

A change to a function thus brings back each of its findings judged before, under a new hash. So each run keeps its
findings, judged or not, in the file listing.json of mutmut's folder, and the next run carries their judgments over:

- a finding's identity is its file, its function's name and its change, which a change to the function's other
  lines keeps;
- a finding that JUDGED.md does not list is shown with each judgment of JUDGED.md that the kept listing gives its
  identity, under the judgment's hash and with its reason, as "judged before [0123456789ab]: a free choice";
- Lalima confirms such a judgment by giving its line in JUDGED.md the finding's new hash, or judges the finding anew.
  Until then, the kept listing gives the finding, with its own hash, the hashes of the judgments that it was shown
  with, so the next run shows them again.

The results are read as mutmut 3.10.0 writes them: beside each mutated file, a file of the same name with `.meta`
added holds each mutant's exit code and the place of its change, and the mutated file holds each function as it was,
its name ending with `__mutmut_orig`, beside its mutants. Where a file is not so, the run stops, naming it.
"""

from __future__ import annotations

import ast
import collections
import difflib
import enum
import itertools
import json
import os
import pathlib
import subprocess
import sys
from collections.abc import Mapping, Sequence, Set
from dataclasses import dataclass
from typing import Any

from ouroboros import common

DEFAULT_FOLDER = "mutants"
"""mutmut's folder of mutants and results where pyproject.toml names none."""

LOG = "run.log"
"""The file of mutmut's folder that holds the output of its last run."""

KEPT = "listing.json"
"""The file of mutmut's folder that keeps the last run's findings, judged or not, so that the next run finds the
judgments that a change to their functions left under an old hash."""

RECORD = "mutmut-stats.json"
"""The file of mutmut's folder in which mutmut records what it traced: under `function_hashes`, each function that it
knows, by the name that it gives it with its module's, as `common.x_digest`; under `tests_by_mangled_function_name`,
the tests that reach each function, as `tests/test_common.py::CommonTest::test_digest`; and under `test_file_hashes`,
each file of tests with its hash at the last run."""

LOG_END = 20
"""The number of the output's last lines printed when mutmut fails."""

NAMED_AT_ONCE = 100
"""The most mutants that one command names for mutmut to test again, so that the command stays short enough for
Windows."""

NUMBERED = "__mutmut_"
"""What separates, in the name that mutmut gives a mutant, its function's name from the mutant's number."""

ORIGINAL = NUMBERED + "orig"
"""What ends the name that mutmut gives its copy of a function as it was."""

METHOD = "ǁ"
"""The letter that mutmut puts around a class's name in the name that it gives a method."""

LOWEST = subprocess.IDLE_PRIORITY_CLASS if sys.platform == "win32" else 0
"""The flag that starts mutmut at the lowest priority on Windows, which the processes that it starts inherit; other
systems get no flag."""

LIST = "--list"
"""The option that lists again the findings that mutmut's folder holds, without testing."""


def children() -> int:
    """The most processes in which mutmut tests mutants at the same time, mutmut's default being one per logical core:
    one per physical core, since two mutants tested on one physical core share its caches (CONVENTIONS.md, "All
    code", "Runs"). Counted at each run, not at the module's import, where a mutant of the count would stop every
    module of tests that imports this one."""
    return common.physical_cores()


class Status(enum.Enum):
    """What became of a mutant in mutmut's run, each with the words of the run's summary."""

    CAUGHT = "caught by a test"
    SURVIVED = "survived"
    UNREACHED = "in functions that no test reaches"
    UNSETTLED = "not settled"
    UNTESTED = "not tested yet"


@dataclass(frozen=True, slots=True)
class Mutant:
    """A mutant as mutmut's results give it: the source file `path` of its function, relative to the repository's
    root, the `name` that mutmut gives it, such as `common.x_digest__mutmut_3`, the `line` of the source file where
    its change starts, and the exit `code` of its tests, None while it has none."""

    path: str
    name: str
    line: int
    code: object

    @property
    def status(self) -> Status:
        """The mutant's status by its exit code, as mutmut 3.10.0 records it: 0 where every test passed, 5 or 33
        where no test reaches its function, the codes of a failed test, a type error, a timeout or a crash where a
        test caught it, and none where it is not tested yet. Any other code settles nothing: the code that the stop
        of a run leaves, or the code of tests that could not start."""
        match self.code:
            case 0:
                return Status.SURVIVED
            case 5 | 33:
                return Status.UNREACHED
            case 1 | 3 | 24 | -24 | 36 | 37 | 152 | 255 | -9 | -11:
                return Status.CAUGHT
            case None:
                return Status.UNTESTED
            case _:
                return Status.UNSETTLED

    @property
    def generated(self) -> str:
        """The name of the mutant's function in its mutated file: the mutant's name without its module."""
        return self.name.rpartition(".")[2]

    @property
    def function(self) -> str:
        """The name that mutmut gives the mutant's function: what precedes the mutant's number."""
        return self.generated.partition(NUMBERED)[0]


@dataclass(frozen=True, slots=True)
class Finding(common.Located):
    """A finding of the listing, in the source file `path`, at the line `line`: `text` is the text whose exact hash
    names the finding in JUDGED.md, `function` the name of the function concerned, `found` what the run found of
    it, and `change` the lines that a mutant removes and adds, each after its `-` or `+`, none for a finding about
    a whole function."""

    function: str
    found: str
    change: tuple[str, ...]

    @property
    def identity(self) -> Identity:
        """The finding's identity, which a change to its function elsewhere than in its change keeps."""
        return Identity(self.path, self.function, self.change)

    @property
    def key(self) -> str:
        """The hash that names the finding in JUDGED.md."""
        return common.exact_digest(self.text)

    def __str__(self) -> str:
        head = f"{self.path}:{self.line}: {self.function} [{common.exact_digest(self.text)}]: {self.found}"
        return "\n".join([head, *(f"    {line}" for line in self.change)])


@dataclass(frozen=True, slots=True)
class Identity:
    """What a finding keeps when its function changes elsewhere than in its change: its source file `path`, the name
    of its `function`, and its `change`, the lines that its mutant removes and adds."""

    path: str
    function: str
    change: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Judgment:
    """A judgment of JUDGED.md: `key`, the hash of the finding judged, and the `reason`."""

    key: str
    reason: str


@dataclass(frozen=True, slots=True)
class Listed:
    """A finding as the listing gives it: the `finding`, and `before`, the judgments of JUDGED.md that a finding of
    the same identity had in an earlier run, under another hash."""

    finding: Finding
    before: tuple[Judgment, ...]

    def __str__(self) -> str:
        marks = (f"    judged before [{judgment.key}]: {judgment.reason}" for judgment in self.before)
        return "\n".join([str(self.finding), *marks])


def unreadable(file: pathlib.Path, error: Exception) -> SystemExit:
    """The stop of a run that cannot read `file`, which is not as mutmut 3.10.0 writes it, as `error` says."""
    return SystemExit(f"{file}: mutation.py cannot read it, mutmut 3.10.0 not writing it so: {error!r}")


def mutants_in(folder: pathlib.Path, meta: pathlib.Path) -> list[Mutant]:
    """The mutants of one source file, as `meta` gives them: its file of results in mutmut's `folder`, named after
    the source file."""
    path = meta.relative_to(folder).as_posix().removesuffix(".meta")
    try:
        results: Any = json.loads(meta.read_text())
        codes: dict[str, object] = results["exit_code_by_key"]
        spans: dict[str, list[int]] = results["source_span_by_key"]
        return [Mutant(path, name, spans[name][0], code) for name, code in codes.items()]
    except (LookupError, TypeError, ValueError) as error:
        raise unreadable(meta, error) from error


def mutants_of(root: pathlib.Path, folder: pathlib.Path) -> list[Mutant]:
    """Every mutant that mutmut's `folder` holds of a source file that the repository at `root` still has, in the
    order of the source files. mutmut keeps the results of a source file that was since moved or deleted, as when
    the shared tools moved into a package, though their mutants no longer exist: they are left out."""
    metas = sorted(folder.rglob("*.meta"))
    kept = [meta for meta in metas if (root / meta.relative_to(folder).with_suffix("")).is_file()]
    return [mutant for meta in kept for mutant in mutants_in(folder, meta)]


def generated(mutated: pathlib.Path) -> dict[str, str]:
    """The text of each function that mutmut generated in the file `mutated`, by the function's name: the copy of
    each function as it was, and each of its mutants."""
    text = mutated.read_text()
    lines = text.split("\n")
    found: dict[str, str] = {}
    for node in ast.walk(ast.parse(text)):
        match node:
            case ast.FunctionDef() | ast.AsyncFunctionDef() if NUMBERED in node.name:
                found[node.name] = "\n".join(lines[node.lineno - 1 : node.end_lineno])
            case _:
                pass
    return found


def shown(function: str) -> str:
    """The name that the code gives the function that mutmut names `function`: `digest` for `x_digest`, and
    `Passage.text`, a method after its class, for the name in which mutmut's letter METHOD surrounds the class."""
    match function.split(METHOD):
        case [_, owner, method]:
            return f"{owner}.{method}"
        case _:
            return function.removeprefix("x_")


def uncaught(mutant: Mutant, texts: Mapping[str, str]) -> Finding:
    """The finding for `mutant`, which no test caught: a survivor, or a mutant left unsettled. `texts` holds the
    functions that mutmut generated in the mutant's file, by name, the mutant and its function as it was among
    them."""
    original = mutant.function + ORIGINAL
    before = texts[original]
    after = texts[mutant.generated].replace(mutant.generated, original, 1)
    diff = list(difflib.unified_diff(before.split("\n"), after.split("\n"), n=0))
    match mutant.status:
        case Status.SURVIVED:
            found = "a mutant passes every test:"
        case _:
            found = f"the tests of a mutant end with the code {mutant.code}, neither passing nor failing:"
    change = tuple(line for line in diff[2:] if not line.startswith("@@"))
    return Finding(mutant.path, mutant.line, f"{before}\n{after}", shown(mutant.function), found, change)


def unreached(path: str, mutants: Sequence[Mutant], texts: Mapping[str, str]) -> list[Finding]:
    """One finding for each function of the `mutants`, which are those of the source file `path` whose function no
    test reaches, at the first line that one of them changes; `texts` holds the functions that mutmut generated in
    that file, by name."""
    lines: dict[str, list[int]] = {}
    for mutant in mutants:
        lines.setdefault(mutant.function, []).append(mutant.line)
    found: list[Finding] = []
    for function, changed in lines.items():
        left = "1 mutant is" if len(changed) == 1 else f"{len(changed)} mutants are"
        what = f"no test reaches this function, so {left} untested"
        found.append(Finding(path, min(changed), texts[function + ORIGINAL], shown(function), what, ()))
    return found


def findings_in(folder: pathlib.Path, path: str, mutants: Sequence[Mutant]) -> list[Finding]:
    """The findings among `mutants`, those of the source file `path`, read from its mutated file in mutmut's
    `folder`: each mutant that no test caught, and each function that no test reaches."""
    standing = [mutant for mutant in mutants if mutant.status in (Status.SURVIVED, Status.UNSETTLED)]
    beyond_tests = [mutant for mutant in mutants if mutant.status is Status.UNREACHED]
    if not standing and not beyond_tests:
        return []
    try:
        texts = generated(folder / path)
        return [*(uncaught(mutant, texts) for mutant in standing), *unreached(path, beyond_tests, texts)]
    except (OSError, LookupError, ValueError) as error:
        raise unreadable(folder / path, error) from error


def findings(folder: pathlib.Path, mutants: Sequence[Mutant]) -> list[Finding]:
    """The findings among `mutants`, those that mutmut's `folder` holds, in the order of their files and lines."""
    by_path: dict[str, list[Mutant]] = {}
    for mutant in mutants:
        by_path.setdefault(mutant.path, []).append(mutant)
    found = [finding for path, own in by_path.items() for finding in findings_in(folder, path, own)]
    return sorted(found, key=lambda finding: (finding.path, finding.line))


def kept(folder: pathlib.Path) -> dict[Identity, frozenset[str]]:
    """The hashes that the listing kept in mutmut's `folder` by the last run gives each identity: those of its
    findings, and those of the judgments that marked them; none where no run kept a listing."""
    path = folder / KEPT
    if not path.is_file():
        return {}
    found: dict[Identity, frozenset[str]] = {}
    try:
        entries: Any = json.loads(path.read_text())
        for entry in entries:
            identity = Identity(entry["path"], entry["function"], tuple(entry["change"]))
            found[identity] = found.get(identity, frozenset()) | {entry["key"], *entry["before"]}
    except (LookupError, TypeError, ValueError) as error:
        raise SystemExit(f"{path}: mutation.py cannot read the listing that it kept: {error!r}") from error
    return found


def keep(folder: pathlib.Path, listed: Sequence[Listed]) -> None:
    """Keeps `listed`, the findings of a run, in mutmut's `folder`, for the next run."""
    entries = [
        {
            "path": item.finding.path,
            "function": item.finding.function,
            "change": list(item.finding.change),
            "key": item.finding.key,
            "before": [judgment.key for judgment in item.before],
        }
        for item in listed
    ]
    common.write_through(folder / KEPT, json.dumps(entries, ensure_ascii=False, indent=1).encode())


def marked(finding: Finding, earlier: Mapping[Identity, frozenset[str]], reasons: Mapping[str, str]) -> Listed:
    """`finding`, with the judgments of `reasons`, those of JUDGED.md by hash, whose hashes `earlier`, the listing
    kept by the last run, gives the finding's identity, the finding's own hash left out."""
    hashes = sorted(earlier.get(finding.identity, frozenset()) - {finding.key})
    return Listed(finding, tuple(Judgment(key, reasons[key]) for key in hashes if key in reasons))


def report(root: pathlib.Path, folder: pathlib.Path) -> int:
    """Prints what mutmut's `folder` holds of its last run, for the repository at `root`: the number of mutants of
    each status, then each finding that JUDGED.md does not list as judged acceptable, with the judgments that it had
    under another hash, as the module's docstring says. The run's findings are kept for the next. The exit status
    is 1 if there is a finding listed."""
    mutants = mutants_of(root, folder)
    counts = collections.Counter(mutant.status for mutant in mutants)
    summary = ", ".join(f"{counts[status]} {status.value}" for status in Status)
    print(f"Mutants: {len(mutants)} mutants: {summary}")
    reasons = common.judgments(root, "mutation.py")
    earlier = kept(folder)
    listed = [marked(finding, earlier, reasons) for finding in findings(folder, mutants)]
    keep(folder, listed)
    left = [item for item in listed if item.finding.key not in reasons]
    return common.finish("Mutants", left, "findings not judged acceptable")


def mutates(settings: Mapping[str, Any]) -> bool:
    """Whether `settings`, those of a pyproject.toml, name code to mutate: a list `source_paths` that is not empty,
    under `[tool.mutmut]`."""
    match settings:
        case {"tool": {"mutmut": {"source_paths": [_, *_]}}}:
            return True
        case _:
            return False


def folder_of(settings: Mapping[str, Any]) -> str:
    """mutmut's folder by `settings`, those of a pyproject.toml: `mutants_dir` under `[tool.mutmut]`, or mutmut's
    default."""
    match settings:
        case {"tool": {"mutmut": {"mutants_dir": str() as folder}}}:
            return folder
        case _:
            return DEFAULT_FOLDER


def hashes(root: pathlib.Path) -> frozenset[str] | None:
    """The hashes of every finding that the JUDGED.md of the repository at `root` may list for mutation.py, judged or
    not: those of mutmut's last run; None where no run has left any."""
    folder = root / folder_of(common.settings(root))
    if not folder.is_dir():
        return None
    return frozenset(finding.key for finding in findings(folder, mutants_of(root, folder)))


def ignored(root: pathlib.Path, folder: pathlib.Path) -> bool:
    """Whether git ignores `folder`, a folder that exists in the repository at `root`."""
    return subprocess.run(["git", "check-ignore", "-q", str(folder)], cwd=root, check=False).returncode == 0


def walled(root: pathlib.Path) -> dict[str, str]:
    """The environment of mutmut's run in the repository at `root`: this process's, in which git cannot find that
    repository from a folder within it, GIT_CEILING_DIRECTORIES naming `root`."""
    return os.environ | {"GIT_CEILING_DIRECTORIES": str(root)}


def ran(root: pathlib.Path, folder: pathlib.Path, command: Sequence[str]) -> bool:
    """Whether `command`, a run of mutmut in the repository at `root`, ends without a failure. It runs at the
    priority LOWEST, in the environment that `walled` gives, as the module's docstring says. Its output is added to
    the file LOG of mutmut's `folder`, and the output's last lines are printed if it fails."""
    log = folder / LOG
    with log.open("ab") as output:
        status = subprocess.run(
            command,
            cwd=root,
            env=walled(root),
            creationflags=LOWEST,
            stdout=output,
            stderr=subprocess.STDOUT,
            check=False,
        ).returncode
    if status != 0:
        lines = log.read_text(errors="replace").split("\n")
        print(f"Mutants: mutmut failed, with the exit status {status}; its output, in {log}, ends with:")
        print(*[line for line in lines if line.strip()][-LOG_END:], sep="\n")
    return status == 0


def recorded(folder: pathlib.Path) -> dict[str, Any]:
    """What mutmut's record in its `folder`, the file RECORD, holds; nothing before mutmut's first run."""
    record = folder / RECORD
    return json.loads(record.read_text()) if record.is_file() else {}


def retraced(root: pathlib.Path, folder: pathlib.Path, known: Set[str]) -> bool:
    """Whether the run marks files of tests for mutmut to trace again, as the module's docstring says: those whose
    tests reach a function of a module that also holds a function that no test reaches and that mutmut's record in
    its `folder` did not know before the run, `known` naming the functions that it knew, for the repository at
    `root`. A file is marked by an empty hash in the record, which mutmut takes for a changed file."""
    record = recorded(folder)
    beyond_tests = {mutant for mutant in mutants_of(root, folder) if mutant.status is Status.UNREACHED}
    new = {f"{mutant.name.rpartition('.')[0]}.{mutant.function}" for mutant in beyond_tests} - known
    modules = {function.rpartition(".")[0] for function in new}
    reaching: dict[str, list[str]] = record["tests_by_mangled_function_name"]
    files = {
        test.partition("::")[0]
        for function, tests in reaching.items()
        if function.rpartition(".")[0] in modules
        for test in tests
    }
    hashes: dict[str, str] = record["test_file_hashes"]
    retrace = sorted(files & hashes.keys())
    if not retrace:
        return False
    record["test_file_hashes"] = hashes | dict.fromkeys(retrace, "")
    common.write_through(folder / RECORD, json.dumps(record).encode())
    return True


def passed(root: pathlib.Path, folder: pathlib.Path, command: Sequence[str]) -> bool:
    """Whether mutmut, run by `command` in the repository at `root`, tests the mutants without a failure: those
    without a result, then, by name, those that this first pass leaves unsettled or untested in mutmut's `folder`."""
    if not ran(root, folder, command):
        return False
    again = (Status.UNSETTLED, Status.UNTESTED)
    unsettled = [mutant.name for mutant in mutants_of(root, folder) if mutant.status in again]
    batches = itertools.batched(unsettled, NAMED_AT_ONCE, strict=False)
    return all(ran(root, folder, [*command, *names]) for names in batches)


def tested(root: pathlib.Path, folder: pathlib.Path, command: Sequence[str]) -> bool:
    """Whether mutmut, run by `command` in the repository at `root`, tests the mutants without a failure, as the
    module's docstring says, and again where the run marks files of tests to trace again. The file LOG of mutmut's
    `folder` holds the output of every pass."""
    (folder / LOG).unlink(missing_ok=True)
    known = frozenset(recorded(folder).get("function_hashes", {}))
    if not passed(root, folder, command):
        return False
    return passed(root, folder, command) if known and retraced(root, folder, known) else True


def listed_again(root: pathlib.Path, folder: pathlib.Path) -> int:
    """Prints the findings that mutmut's `folder` holds, for the repository at `root`, as `report` does, without
    testing; where no run has made that folder, a notice says so."""
    if not folder.is_dir():
        print(f"Mutants: no run has left results in {folder}")
        return 0
    return report(root, folder)


def main(argv: Sequence[str]) -> int:
    """Has mutmut test the mutants of the repository that `argv` names, or of the current folder, and prints the
    findings, as the module's docstring says; with LIST, it prints them without testing; with another option, it
    prints its usage."""
    invocation = common.folder_and_flags(argv, frozenset({LIST}), __doc__ or "")
    root = invocation.root
    settings = common.settings(root)
    if not mutates(settings):
        print("Mutants: skipped, pyproject.toml naming no code to mutate, as `source_paths` under [tool.mutmut]")
        return 0
    if LIST in invocation.flags:
        return listed_again(root, root / folder_of(settings))
    tool = common.program(root, "mutmut")
    if tool is None:
        print("Mutants: skipped, mutmut being installed neither on the PATH nor in ../.venv")
        return 0
    folder = root / folder_of(settings)
    folder.mkdir(parents=True, exist_ok=True)
    if not ignored(root, folder):
        print(f"Mutants: git does not ignore mutmut's folder, {folder}: name it `.mutants`, as `mutants_dir`")
        return 1
    return report(root, folder) if tested(root, folder, [tool, "run", "--max-children", str(children())]) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
