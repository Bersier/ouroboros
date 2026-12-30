"""What Ouroboros's Python tools share: the check of Python's mode at a tool's start, the files of a repository and
how one is written, the headings of a Markdown text, the repository's settings, its records and its public list, the
folders of Director's repositories, the programs that it runs, the findings judged acceptable, the machine's physical
cores, how every check ends, and how a tool refuses a command line.

The tools read and write text in UTF-8 without naming an encoding, by Python's UTF-8 mode, which is on from Python
3.15 unless a run turns it off (CONVENTIONS.md, "Python"). So this module, which every tool imports, stops such a run
as soon as it is imported, before the tool reads a file."""

from __future__ import annotations

import ctypes
import hashlib
import os
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import tomllib
from collections.abc import Callable, Container, Iterable, Mapping, Sequence, Set
from dataclasses import dataclass
from typing import Any

if not sys.flags.utf8_mode:
    raise SystemExit(
        "common.py: Python's UTF-8 mode is off, as PYTHONUTF8=0 or -X utf8=0 turns it, and the tools read and write "
        "text in UTF-8 by that mode alone: run them with the mode on, as Python 3.15 does by default"
    )

AGENT_FOLDER = "lalima"
"""The folder, at a repository's root, of the agent's files: the shared files of the working agreement but CLAUDE.md,
and Lalima's bookkeeping but the answers and open-questions.md, which Director reads or writes at each turn."""


def agent_file(name: str) -> str:
    """The path, relative to a repository's root, of the agent's file `name`, such as "CHECKPOINT.md"."""
    return f"{AGENT_FOLDER}/{name}"


CORE = agent_file("AGENTS.core.md")
"""The core of the working agreement, which states the budgets."""

COLD_READ = agent_file("COLD_READ.md")
"""The shared file of the cold read's brief, a section of which is each round's own."""

CLEANUP_READ = agent_file("CLEANUP_READ.md")
"""The shared file of the briefs of a cleanup's second pass, a section of which is each focus's own."""

MESSAGE = "DIRECTOR_ANSWER.md"
"""Director's message to Lalima, at the repository's root, which no rule of writing reaches."""

ANSWER = "LALIMA_ANSWER.md"
"""Lalima's answer, at the repository's root, which Director reads at each turn."""

GLOSSARY = "docs/glossary.md"
"""The project's glossary, whose terms are its headings of the deepest level."""

CHECKPOINT = agent_file("CHECKPOINT.md")
"""The bookkeeping file of derived state, which holds the countdowns and the requests to Ouroboros."""

INSTRUCTIONS = agent_file("INSTRUCTIONS.md")
"""The bookkeeping file of the instructions that a project's session leaves for other projects."""

WORKLOG = agent_file("worklog.md")
"""The bookkeeping file of one dated line per turn, which no rule of writing reaches, since it is history."""

STATE = agent_file("STATE.md")
"""Lalima's notepad, which lists the files whose inline notes are still unaddressed."""

REVIEW = agent_file("REVIEW.md")
"""The bookkeeping file of paired mode."""

JUDGED = agent_file("JUDGED.md")
"""The bookkeeping file that lists the findings of the tools that a cleanup judged acceptable, so that the tools leave
them out until their text changes: one line each, "- TOOL HASH: reason", such as "- prose.py 0123456789ab: a list of
the eight cases, which reads well as one passage"."""

JUDGMENT = re.compile(r"^- (\S+) ([0-9a-f]{12})\b:? *(.*)$", re.MULTILINE)
"""A line of JUDGED.md: the tool, then the hash of the finding's text, then the reason after a colon."""

SCALA_VERSION = re.compile(r"(scalaVersion\s*:=\s*\")([^\"]+)(\")")
"""The Scala version that a build.sbt declares, as `scalaVersion := "version"`: the text before the version, the
version, and the closing quote."""

MARK = r"(?<![`\"'])<"
"""The start of the opening mark of an inline note or of a comment of M's or R's, as a regular expression; a mark
written in code, after a backtick or a quote, is a mention, which it leaves out."""

WHOLE_NOTE = re.compile(MARK + r"\|.*?\|>", re.DOTALL)
"""One of Director's inline notes, from its opening mark to its closing one, over several lines if need be."""

LIBRARY = re.compile(r"\"([\w.-]+)\"\s*(%%?)\s*\"([\w.-]+)\"\s*%\s*(?:\"([^\"]+)\"|scalaVersion\.value)")
"""A library that a build.sbt declares, as `"group" %% "name" % "version"`: its group; `%%` for a Scala library, or `%`
for a Java one; its name; and its version, None where the version is written `scalaVersion.value`, the Scala version,
as for a library published with the compiler."""


def artifact(library: re.Match[str]) -> str:
    """The name of the artifact of a library that LIBRARY matched: its name, followed by `_3` for a Scala library,
    since a library for Scala 3 is published under that name."""
    return f"{library.group(3)}_3" if library.group(2) == "%%" else library.group(3)


STAMP = re.compile(r"copy of ouroboros's (\S+); edit it there\. sha256:([0-9a-f]{16})")
"""The words of the stamp line that opens a copy of a shared file, as ouroboros.Sync writes them within a comment of
the file's language: the shared file's path in Ouroboros, and the first 16 hexadecimal digits of the SHA-256 of the
copy's text after the stamp line."""


def stamped(text: str) -> bool:
    """Whether `text` is a copy of a shared file, its first line a stamp. A copy is checked at its source, in
    Ouroboros, so the listings of a project's cleanup leave out what lies in copies alone."""
    return STAMP.search(text.partition("\n")[0]) is not None


def own_text(text: str) -> str:
    """What the file of text `text` holds of its own: its text without its first line where that is a stamp, which
    Sync writes, and without Director's inline notes, which are messages to Lalima. A budget measures it, and the
    public repository receives it (public.py)."""
    return WHOLE_NOTE.sub("", text.partition("\n")[2] if stamped(text) else text)


def decoded(data: bytes) -> str | None:
    """The text of a file whose bytes are `data`, its line endings made `\\n`, or None if it is not UTF-8 text."""
    if b"\0" in data[:8192]:
        return None
    try:
        return data.decode().replace("\r\n", "\n")
    except UnicodeDecodeError:
        return None


FENCE = re.compile(r"^\s*(```|~~~)")
"""A line of a Markdown text that opens or closes a code block."""

HEADING = re.compile(r"(#{1,6}) +(.*?)\s*")
"""A line that is a heading: its marks the first group, its title the second."""


@dataclass(frozen=True, slots=True)
class Heading:
    """A heading of a Markdown text, on its line numbered `line`, from 1: its `level`, the number of its marks, and its
    `title`, the text after them."""

    line: int
    level: int
    title: str


def headings(text: str) -> list[Heading]:
    """The headings of the Markdown `text`, in order, a line of a code block being none."""
    found: list[Heading] = []
    fenced = False
    for number, line in enumerate(text.split("\n"), start=1):
        fenced ^= FENCE.match(line) is not None
        if not fenced and (heading := HEADING.fullmatch(line)):
            found.append(Heading(number, len(heading[1]), heading[2]))
    return found


@dataclass(frozen=True, slots=True)
class Located:
    """A text that a tool found in the file `path`, opening at the line `line`: a finding that JUDGED.md may list by
    the hash of `text`."""

    path: str
    line: int
    text: str


@dataclass(frozen=True, slots=True)
class Violation:
    """A violation of a rule that a check refuses at every commit, in the file `path`, at the line `line`, as
    `message` says."""

    path: str
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.message}"


def committed_agent_file(root: pathlib.Path, commit: str, path: str) -> str:
    """The text of the agent's file at `path`, such as CHECKPOINT, in the `commit` of the repository at `root`: at that
    path, else at the root under the file's name, where a commit from before the agent's files moved into AGENT_FOLDER
    holds it; empty where neither holds it, or where `commit` is empty."""
    if not commit:
        return ""
    for candidate in (path, path.removeprefix(AGENT_FOLDER + "/")):
        done = subprocess.run(["git", "show", f"{commit}:./{candidate}"], cwd=root, capture_output=True, check=False)
        if done.returncode == 0:
            return done.stdout.decode()
    return ""


GIT_LOCATIONS = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_COMMON_DIR",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
)
"""The variables by which git, as it runs a hook, names the repository whose hook runs, for the hook's own git
commands. A program that runs git in another repository, such as a test's scratch one, runs without them: in a linked
worktree they hold absolute paths, so its git commands would act on the hook's repository."""


def without_git_locations(variables: Mapping[str, str]) -> dict[str, str]:
    """The environment `variables` without GIT_LOCATIONS."""
    return {name: value for name, value in variables.items() if name not in GIT_LOCATIONS}


def listed_files(root: pathlib.Path, under: Sequence[str] = ()) -> list[str]:
    """The paths, relative to `root`, of the files that git tracks or would track, in order, only those under the
    paths `under` if any are given; those in ignore/, Director's folder, which Lalima does not read, are left out."""
    done = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *under],
        cwd=root,
        capture_output=True,
        check=True,
    )
    paths = {path for path in done.stdout.decode().split("\0") if path}
    return sorted(path for path in paths if (root / path).is_file() and not path.startswith("ignore/"))


def crlf_kept(root: pathlib.Path, paths: Sequence[str]) -> set[str]:
    """The paths among `paths`, relative to `root`, that git checks out with CRLF line endings by their attribute
    `eol`, which .gitattributes sets so for a batch file; every other text file has LF line endings."""
    if not paths:
        return set()
    done = subprocess.run(
        ["git", "check-attr", "-z", "--stdin", "eol"],
        cwd=root,
        input="\0".join(paths).encode(),
        capture_output=True,
        check=True,
    )
    fields = done.stdout.decode().split("\0")
    return {path for path, _, value in zip(fields[0::3], fields[1::3], fields[2::3], strict=False) if value == "crlf"}


def in_python_files[F](root: pathlib.Path, found_in: Callable[[pathlib.Path, str], Iterable[F]]) -> list[F]:
    """What `found_in` finds, given `root` and a file's path, in each Python file of the repository at `root` that is
    its own code (`own_code`), in the order of the files."""
    return [found for path in own_code(root, {".py"}) for found in found_in(root, path)]


CODE = frozenset({".py", ".scala", ".java", ".js", ".ts", ".sh"})
"""The suffixes of the files of code: those of the languages that duplicates.py reads."""


def checked_code(root: pathlib.Path, suffixes: Container[str]) -> list[str]:
    """The paths of the files of the repository at `root` whose suffix is one of `suffixes`, such as ".py", in order,
    its records left out."""
    patterns = records(root)
    paths = listed_files(root)
    return [path for path in paths if pathlib.PurePosixPath(path).suffix in suffixes and not matches(path, patterns)]


def own_code(root: pathlib.Path, suffixes: Container[str]) -> list[str]:
    """Those of `checked_code` that are no copies of shared files, which Ouroboros checks at their source: the files
    that the code checks hold to their rules."""
    return [path for path in checked_code(root, suffixes) if not stamped((root / path).read_text())]


def frozen_code(paths: Iterable[str], patterns: Iterable[str]) -> list[str]:
    """Those of `paths` that are records of code, kept as they are until a port replaces them (CONVENTIONS.md, "All
    code", "Frozen code"): records by the glob patterns `patterns`, with a suffix of CODE."""
    kept = tuple(patterns)
    return [path for path in paths if pathlib.PurePosixPath(path).suffix in CODE and matches(path, kept)]


def committed_paths(root: pathlib.Path) -> frozenset[str] | None:
    """The paths of the files that the last commit of the repository at `root` holds; None before its first commit."""
    command = ["git", "ls-tree", "-r", "-z", "--name-only", "HEAD"]
    done = subprocess.run(command, cwd=root, capture_output=True, check=False)
    return frozenset(path for path in done.stdout.decode().split("\0") if path) if done.returncode == 0 else None


def blob_contents(root: pathlib.Path, blobs: Sequence[str]) -> dict[str, bytes]:
    """The bytes of `blobs`, the contents of files that git stores for the repository at `root`, by the names given
    here, each a hash or `COMMIT:PATH`, read in one call of git."""
    if not blobs:
        return {}
    request = "".join(f"{blob}\n" for blob in blobs).encode()
    output = subprocess.run(["git", "cat-file", "--batch"], cwd=root, input=request, capture_output=True, check=True)
    contents: dict[str, bytes] = {}
    data, position = output.stdout, 0
    for blob in blobs:
        header_end = data.index(b"\n", position)
        end = header_end + 1 + int(data[position:header_end].split()[2])
        contents[blob] = data[header_end + 1 : end]
        position = end + 1
    return contents


def texts_at(root: pathlib.Path, commit: str, paths: Sequence[str]) -> dict[str, str]:
    """The texts of the files at `paths`, each of which `commit` of the repository at `root` holds, by their paths; a
    byte that is not UTF-8 is replaced by a mark."""
    contents = blob_contents(root, [f"{commit}:{path}" for path in paths])
    return {path: contents[f"{commit}:{path}"].decode(errors="replace") for path in paths}


def grown_paths(root: pathlib.Path) -> frozenset[str]:
    """The paths of the files of the repository at `root` that have gained a line since its last commit, in the index
    or in the working tree, by git's count of the lines added to each; a binary file's count is unknown, and counts
    as a gain."""
    done = subprocess.run(
        ["git", "diff", "--numstat", "--no-renames", "-z", "HEAD"],
        cwd=root,
        capture_output=True,
        check=True,
    )
    entries = [entry.split("\t", 2) for entry in done.stdout.decode().split("\0") if entry]
    return frozenset(path for added, _, path in entries if added != "0")


def write_through(file: pathlib.Path, data: bytes) -> None:
    """Writes `data` to `file` through a temporary file beside it, which then replaces `file`, so that a run stopped
    midway leaves `file` as it was or as written, never in part (CONVENTIONS.md, "All code")."""
    temporary = file.with_name(file.name + ".part")
    temporary.write_bytes(data)
    temporary.replace(file)


def settings(root: pathlib.Path) -> dict[str, Any]:
    """What the pyproject.toml of the repository at `root` sets, by table; nothing where there is no such file."""
    path = root / "pyproject.toml"
    return tomllib.loads(path.read_text()) if path.is_file() else {}


def program(root: pathlib.Path, name: str) -> str | None:
    """The program `name` that a tool runs for the repository at `root`: the one on the PATH, else the one of the
    virtual environment that Director's projects share, .venv in the folder of repositories (`repositories`); None
    where neither has it."""
    shared = repositories(root) / ".venv"
    found = [shutil.which(name), *(shutil.which(name, path=str(shared / folder)) for folder in ("Scripts", "bin"))]
    return next((path for path in found if path), None)


def ouroboros_table(root: pathlib.Path) -> dict[str, Any]:
    """What the pyproject.toml of the repository at `root` sets under `[tool.ouroboros]`; nothing where it sets
    nothing there."""
    return settings(root).get("tool", {}).get("ouroboros", {})


def texts_of(table: Mapping[str, Any], key: str) -> tuple[str, ...]:
    """The texts, such as glob patterns, that `table`, a table of settings, lists as `key`; none without that list,
    and a list of anything but texts stops the run."""
    match table.get(key, []):
        case [*texts] if all(isinstance(text, str) for text in texts):
            return tuple(texts)
        case wrong:
            raise SystemExit(f"the setting `{key}` is not a list of texts: {wrong!r}")


def records(root: pathlib.Path) -> tuple[str, ...]:
    """The glob patterns of the records of the repository at `root`: the files that the project keeps as they are, so
    that no tool holds them to the rules of the project's own writing and code. They are text written elsewhere,
    such as the transcript of a conversation, and frozen code (CONVENTIONS.md, "All code", "Frozen code"). The
    project's pyproject.toml lists them under `[tool.ouroboros]`, as `records = ["conversations/*/original.md"]`."""
    return texts_of(ouroboros_table(root), "records")


PUBLIC = agent_file("public.toml")
"""The settings of a public ouroproject's private repository: its public repository, its public list and its private
words (public.py). They have a file of their own, in the folder of the agent's files, which no public list publishes,
so that a published pyproject.toml neither tells of a private repository nor names a folder that another machine
lacks."""


def public_table(root: pathlib.Path) -> dict[str, Any]:
    """The settings that PUBLIC holds in the repository at `root`; none where it has no such file."""
    path = root / PUBLIC
    return tomllib.loads(path.read_text()) if path.is_file() else {}


def public_patterns(root: pathlib.Path) -> tuple[str, ...]:
    """The public list of the repository at `root`, the private repository of a public ouroproject: the glob patterns
    of the files that its public repository receives (public.py), which PUBLIC lists, as
    `public = ["README.md", "src/**"]`."""
    return texts_of(public_table(root), "public")


def private_words(root: pathlib.Path) -> tuple[str, ...]:
    """The private words of the repository at `root`, the private repository of a public ouroproject: the words that
    nothing public may contain, such as the name of a private project, which PUBLIC lists, as
    `private_words = ["Secretproject"]`."""
    return texts_of(public_table(root), "private_words")


def matches(path: str, patterns: Iterable[str]) -> bool:
    """Whether one of the glob `patterns` matches the whole of `path`, a file's path relative to its repository's
    root, case counting, a `*` standing for any part of one name and a `**` between slashes for any number of
    folders."""
    return any(pathlib.PurePosixPath(path).full_match(pattern) for pattern in patterns)


def public_repository(root: pathlib.Path) -> pathlib.Path | None:
    """The public repository of the public ouroproject whose private repository is at `root`: the folder that PUBLIC
    names, as `public_repository = "../project"`, resolved against `root`, whether or not it exists. None where it
    names none, or names `root` itself, as a published copy of the settings does; a name that is not a text stops the
    run."""
    match public_table(root).get("public_repository"):
        case None:
            return None
        case str(path):
            folder = (root / path).resolve()
            return None if folder == root.resolve() else folder
        case wrong:
            raise SystemExit(f"the setting `public_repository` is not a path: {wrong!r}")


def full_project(root: pathlib.Path) -> pathlib.Path:
    """The folder of the whole project whose repository is at `root`: `root` itself, or, for the private repository
    of a public ouroproject, the folder that holds both of its repositories, whose name is the project's."""
    return root.resolve().parent if public_repository(root) else root.resolve()


def repositories(root: pathlib.Path) -> pathlib.Path:
    """The folder of repositories, Director's, that holds the project whose repository is at `root`, beside
    Ouroboros and the other projects: the parent of the project's folder (`full_project`)."""
    return full_project(root).parent


def repositories_holding(folder: pathlib.Path, name: str) -> list[pathlib.Path]:
    """The repositories in `folder`, a folder of repositories, that hold the file `name`, such as ouroboros.txt, in
    the order of their projects' names: each folder of it that holds the file, and, within each of the others, the
    private repository of a public ouroproject that holds it, a folder whose project's folder (`full_project`) is
    that one. So a public repository is left out, which holds no settings of the export."""
    found: list[pathlib.Path] = []
    for project in sorted(path for path in folder.iterdir() if path.is_dir()):
        if (project / name).is_file():
            found.append(project)
            continue
        inner = (path for path in sorted(project.iterdir()) if path.is_dir() and (path / name).is_file())
        found += [path for path in inner if full_project(path) == project.resolve()]
    return found


MEMBERS = ("vendored.txt", "ouroboros.txt")
"""The files that mark the projects that work together: Ouroboros holds the first, and each ouroproject the second."""


def projects(folder: pathlib.Path) -> list[pathlib.Path]:
    """The projects of `folder`, a folder of repositories, each by its repository, a public ouroproject by its private
    one: Ouroboros, then the ouroprojects, in the order of their names."""
    return [repository for mark in MEMBERS for repository in repositories_holding(folder, mark)]


@dataclass(frozen=True, slots=True)
class Invocation:
    """What a tool's command line gives: the repository's `root`, and the `flags` among those that the tool knows."""

    root: pathlib.Path
    flags: frozenset[str]


def folder_and_flags(argv: Sequence[str], flags: Set[str], usage: str) -> Invocation:
    """The repository's root that `argv` names, the current folder by default, and the flags among `flags` that it
    gives. If `argv` gives another option, such as `--help`, or more than one folder, it prints the tool's `usage`
    and exits with the status 2, rather than read an option as a folder."""
    given = frozenset(argument for argument in argv if argument.startswith("-"))
    folders = [argument for argument in argv if not argument.startswith("-")]
    if not given <= flags or len(folders) > 1:
        print(usage)
        raise SystemExit(2)
    return Invocation(pathlib.Path(folders[0] if folders else ".").resolve(), given)


def exact_digest(text: str) -> str:
    """The hash that names in JUDGED.md a finding whose text is `text`, every character of which counts, as in a
    finding of code whose indentation is syntax: the first 12 hexadecimal digits of the text's SHA-256."""
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def digest(text: str) -> str:
    """The hash that names in JUDGED.md a finding whose text is `text`, read as prose: the exact hash of the text
    with its blanks collapsed, so that rewrapping its lines keeps the hash."""
    return exact_digest(" ".join(text.split()))


def judgments(root: pathlib.Path, tool: str) -> dict[str, str]:
    """The reason of each finding of `tool`, such as "prose.py", that the JUDGED.md of the repository at `root` lists
    as judged acceptable, by the finding's hash; none if it has no JUDGED.md."""
    path = root / JUDGED
    text = path.read_text() if path.is_file() else ""
    return {found[2]: found[3] for found in JUDGMENT.finditer(text) if found[1] == tool}


def judged(root: pathlib.Path, tool: str) -> frozenset[str]:
    """The hashes of the findings of `tool`, such as "prose.py", that the JUDGED.md of the repository at `root` lists
    as judged acceptable; none if it has no JUDGED.md."""
    return frozenset(judgments(root, tool))


def unjudged[F](root: pathlib.Path, tool: str, findings: Iterable[F], key: Callable[[F], str]) -> list[F]:
    """Those of `findings`, made by `tool`, that the JUDGED.md of the repository at `root` does not list as judged
    acceptable, `key` giving the hash that names a finding there."""
    known = judged(root, tool)
    return [finding for finding in findings if key(finding) not in known]


CORE_RELATION = 0
"""The relation `RelationProcessorCore` of Windows' `GetLogicalProcessorInformationEx`, which asks for one record per
physical core."""


def windows_cores() -> int | None:
    """The physical cores that Windows counts, one record of `GetLogicalProcessorInformationEx` each, a record's
    second 32-bit field being its length; None elsewhere, or where the call fails."""
    if sys.platform != "win32":
        return None
    kernel = ctypes.WinDLL("kernel32")
    size = ctypes.c_ulong(0)
    kernel.GetLogicalProcessorInformationEx(CORE_RELATION, None, ctypes.byref(size))
    records = ctypes.create_string_buffer(size.value)
    if not kernel.GetLogicalProcessorInformationEx(CORE_RELATION, records, ctypes.byref(size)):
        return None
    count, offset = 0, 0
    while offset < size.value:
        offset += struct.unpack_from("<I", records, offset + 4)[0]
        count += 1
    return count


def linux_cores(cpus: pathlib.Path = pathlib.Path("/sys/devices/system/cpu")) -> int | None:
    """The physical cores that Linux lists in the folder `cpus`: the distinct pairs of a logical core's package and
    the number of its physical core within the package; None where it lists none, as on another system."""
    topologies = [folder for folder in cpus.glob("cpu[0-9]*/topology") if (folder / "core_id").is_file()]
    pairs = {((folder / "physical_package_id").read_text(), (folder / "core_id").read_text()) for folder in topologies}
    return len(pairs) or None


def physical_cores() -> int:
    """The machine's physical cores, each of which runs one thread at a time, or two with simultaneous
    multithreading, each thread's place then counting as a logical core. Windows and Linux say how many; elsewhere,
    half the logical cores, at least one, are assumed, the common case of two threads per physical core."""
    counted = windows_cores() if sys.platform == "win32" else linux_cores()
    return counted or max((os.cpu_count() or 2) // 2, 1)


def finish(check_name: str, found: Sequence[object], noun: str) -> int:
    """Prints each of `found` after "`check_name`: ", then their number followed by `noun`, and returns the exit
    status, 1 if there is any: how every Python check of Ouroboros ends."""
    for item in found:
        print(f"{check_name}: {item}")
    print(f"{check_name}: {len(found)} {noun}")
    return 1 if found else 0


def usage(doc: str | None) -> int:
    """Prints a tool's usage, its module's docstring `doc`, which Python types as possibly missing, and returns the
    exit status 2: how a tool refuses a command line that it does not accept."""
    print(doc)
    return 2
