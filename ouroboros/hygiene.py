"""Checks the hygiene of a project's repository: the rules of AGENTS.core.md that a program can decide over its files.

    py -3.15 -m ouroboros.hygiene [--commit] [FOLDER]
    py -3.15 -m ouroboros.hygiene --frozen [FOLDER]
    py -3.15 -m ouroboros.hygiene --reading [FOLDER]

With --frozen, it lists instead each file of frozen code, a record of code, with its number of lines, and their
total, for a cleanup to report to Director (AGENTS.recurring.md, "1. The cleanup"). With --reading, it lists each
Markdown file that AGENTS.md names under another heading than "Reading order", and that this section does not name:
the file may hold a rule that every turn needs, and then belongs among the files read first (AGENTS.core.md §2). It
then lists each file that this section places before one that it cites, and perhaps takes for granted.

FOLDER is the repository's root, the current folder by default. The files checked are those that git tracks, and
those that it would track, the ignored ones left out. Each problem is printed with its file, and the run fails if
there is any. The rules:

- every text file ends with a newline;
- every text file has LF line endings, as git stores it, unless its attribute `eol` is `crlf`, as .gitattributes
  sets for a batch file;
- no inline note of Director's is left, except in a file that a line of STATE.md names as having one, Director's
  message aside; this rule is left out with --commit, as by the pre-commit hook, since Director commits notes for
  Lalima to address, and it is kept at the end of Lalima's turn;
- no comment of M's or R's, the two agents of paired mode, is left, Director's message and worklog.md aside; this
  rule too is left out with --commit, since a sub-turn's commit hands comments to the other agent, and it is kept at
  the end of the turn;
- AGENTS.core.md, AGENTS.md, the bookkeeping files and the answer stay within the higher of the two budgets that
  AGENTS.core.md states for each, or that the project's AGENTS.md states where a cleanup raised them, and so does any
  other file to which the project's AGENTS.md gives budgets. turn.py checks the lower one at a cleanup's end, and the
  answer's before the cold read;
- every stamped copy of a shared file still matches its stamp, but for a copy with an inline note of Director's, which
  Director may leave there;
- every Markdown file opens with its heading, then its italic role line, but for CLAUDE.md, Director's message, the
  files in a folder named ignore or under .claude/, and the records that pyproject.toml lists (common.records);
- a record of code stays frozen (CONVENTIONS.md, "All code", "Frozen code"): against the last commit, it gains no
  line, so that a change to it can only delete, and the last commit holds it, so that no new code becomes a record;
- a record of code is used by tests alone: no Python file imports it unless the file is itself a record or lies in
  tests/, and none lies in src/, whose code the build compiles;
- every link of a Markdown file, Director's message aside, resolves to a file of the repository, never to one beside
  it, which a cloud session lacks, and to a heading of it when it names one and the file is Markdown or a folder, a
  link such as `paper.pdf#page=2` naming a place that only its file's reader knows;
- every reference, a Markdown file followed by a section number or by a quoted heading or label, resolves, Director's
  message aside too;
- LALIMA_ANSWER.md names a file of the repository only in a link's text, its role line, its code, its quotations
  and a name after a possessive, such as "Newproject's AGENTS.md" or "its AGENTS.md", aside;
- docs/index.md, proposals/index.md and references/index.md name every file of their folder, and every file they
  name exists;
- where the project receives CLAUDE.md, a hook of .claude/settings.json has Claude Code ask for the reading of
  AGENTS.core.md §2 at each event that empties Lalima's memory: a session's start, `/clear`, and a compaction;
- in the private repository of a public ouroproject (public.py):
  - the public list publishes no private file, such as Lalima's bookkeeping, and in Ouroboros, a list that publishes
    vendored.txt publishes every shared file;
  - no listed Markdown file links to a file off the list, a link that would break in the public repository;
  - no listed file contains a private word, such as the name of a private project, in its text or in its path.

It uses Python's standard library alone, so that every project can run it.
"""

from __future__ import annotations

import ast
import enum
import hashlib
import itertools
import json
import pathlib
import posixpath
import re
import sys
from collections.abc import Container, Iterable, Mapping, Sequence
from dataclasses import dataclass

from ouroboros import common, public


@dataclass(frozen=True, slots=True)
class Problem:
    """One problem of a file."""

    path: str
    """The file's path, relative to the repository's root."""
    message: str
    """What is wrong."""

    def __str__(self) -> str:
        return f"{self.path}: {self.message}"


def text_of(file: pathlib.Path) -> str | None:
    """The text of `file`, its line endings made `\\n`, or None for a file that is not UTF-8 text."""
    return common.decoded(file.read_bytes())


NO_NEWLINE = "no newline at the end, often a truncated edit, whose lost text git holds"
"""The problem of a file without its final newline."""


def newline_problems(texts: Mapping[str, str]) -> list[Problem]:
    """The rule that every text file, unless empty, ends with a newline."""
    return [Problem(path, NO_NEWLINE) for path, text in texts.items() if text and not text.endswith("\n")]


CRLF = "CRLF line endings, which git stores as LF: `py -3.15 -m ouroboros.edit lf PATH` rewrites them"
"""The problem of a text file with CRLF line endings, such as one that Python's text mode writes on Windows."""


def line_ending_problems(root: pathlib.Path, crlf: Sequence[str]) -> list[Problem]:
    """The rule that a text file has LF line endings, as git stores it: each of the paths `crlf`, those of the text
    files with CRLF line endings, is a problem unless git checks the file out with CRLF ones (common.crlf_kept)."""
    kept = common.crlf_kept(root, crlf)
    return [Problem(path, CRLF) for path in crlf if path not in kept]


NOTE = re.compile(common.MARK + r"\|")
"""The opening of an inline note; one written in code, after a backtick or a quote, is a mention, not a note."""


def note_problems(texts: Mapping[str, str]) -> list[Problem]:
    """The rule that no inline note is left, except in a file that a line of STATE.md names as having one. Director's
    message, DIRECTOR_ANSWER.md, holds none: it is read whole, and a mark in it, such as a quoted note, is Director's
    text."""
    listed = [line for line in texts.get(common.STATE, "").split("\n") if "note" in line]
    return [
        Problem(path, "an inline note left, and STATE.md does not list the file as having one")
        for path, text in texts.items()
        if path != "DIRECTOR_ANSWER.md" and NOTE.search(text) and not any(names(line, path) for line in listed)
    ]


def names(line: str, path: str) -> bool:
    """Whether the `line` names the file at `path`, by its whole path, not as a part of a longer path or name."""
    return re.search(rf"(?<![\w./-]){re.escape(path)}(?![\w/-]|\.\w)", line) is not None


COMMENT = re.compile(common.MARK + r"([MR])\|")
"""The opening of a comment of M's or R's, signed by its writer's letter (AGENTS.paired.md, "4. Comments"); one
written in code, after a backtick or a quote, is a mention, not a comment."""


def comment_problems(texts: Mapping[str, str]) -> list[Problem]:
    """The rule that no comment of M's or R's outlives its turn, each one left being reported with its line.
    Director's message and worklog.md, whose past lines are never rewritten, hold none: a mark in them is their
    text."""
    return [
        Problem(path, f"line {text.count('\n', 0, found.start()) + 1}: a comment of {found.group(1)}'s left")
        for path, text in texts.items()
        if path not in ("DIRECTOR_ANSWER.md", common.WORKLOG)
        for found in COMMENT.finditer(text)
    ]


BUDGETS = re.compile(r"Budgets, in characters, [^:]*: (.*?)\.\s")
BUDGET = re.compile(r"(this file|[\w.]+\.md) (\d+(?:\.\d+)?)K and (\d+(?:\.\d+)?)K")


class Moment(enum.Enum):
    """When a file is held to one of its two budgets: at a commit, at the end of a cleanup of the whole project, or
    before the first round of a turn's cold read."""

    COMMIT = enum.auto()
    CLEANUP = enum.auto()
    COLD_READ = enum.auto()


@dataclass(frozen=True, slots=True)
class Budget:
    """The two budgets of the file at `path`, in thousands of characters: the `lower`, which the file is brought within
    when it is reworked as a whole, and the `higher`, which every commit keeps it within."""

    path: str
    lower: float
    higher: float

    @property
    def reworked(self) -> Moment:
        """When the file is reworked as a whole, and so held to its lower budget: the answer, which each turn writes,
        before the cold read, whose fixes lengthen it; any other file at a cleanup."""
        return Moment.COLD_READ if self.path == common.ANSWER else Moment.CLEANUP


def stated_budgets(text: str, paths: Container[str]) -> list[Budget]:
    """The budgets that `text` states in its sentence on budgets, each file's path found among `paths`, the
    repository's files, by budgeted_path; none where `text` has no such sentence."""
    sentence = BUDGETS.search(text)
    found = BUDGET.findall(sentence.group(1)) if sentence else []
    return [Budget(budgeted_path(name, paths), float(lower), float(higher)) for name, lower, higher in found]


def budgets(core: str, paths: Container[str], project: str) -> list[Budget] | None:
    """The budgets of the files that the text `core` of AGENTS.core.md gives budgets, each file's path found among
    `paths`, the repository's files; None where `core` has no sentence on budgets, or one that gives no file two
    budgets. A sentence on budgets in `project`, the text of the project's AGENTS.md, overrides the core's for each
    file it names but AGENTS.core.md, whose budgets only Ouroboros's cleanup raises (AGENTS.recurring.md, "1. The
    cleanup"), and gives its budgets to each file that the core does not name, such as README.md."""
    stated = stated_budgets(core, paths)
    if not stated:
        return None
    own = {budget.path: budget for budget in stated_budgets(project, paths) if budget.path != common.CORE}
    named = {budget.path for budget in stated}
    return [own.get(budget.path, budget) for budget in stated] + [own[path] for path in own if path not in named]


def budget_problems(texts: Mapping[str, str], moment: Moment = Moment.COMMIT) -> list[Problem]:
    """The rule that each file with budgets in AGENTS.core.md, or in the project's AGENTS.md, stays within its higher
    budget at a commit, and within its lower one at the `moment` when it is reworked as a whole. A stamped copy is left
    out of the lower budget, since only Ouroboros's cleanup compacts its source. A project without AGENTS.core.md has
    no budget yet. A copy is measured without its stamp, so that it fits a budget exactly when its source in Ouroboros
    does."""
    core = texts.get(common.CORE)
    if core is None:
        return []
    found = budgets(core, texts, texts.get("AGENTS.md", ""))
    if found is None:
        return [Problem(common.CORE, "no sentence giving files two budgets found, so the budgets go unchecked")]
    problems: list[Problem] = []
    for budget in found:
        text = texts.get(budget.path, "")
        size = budgeted_size(text)
        if moment is Moment.COMMIT and size > budget.higher * 1000:
            over = (
                f"over its higher budget of {budget.higher:g}K: bring it back toward its lower one, {budget.lower:g}K"
            )
            problems.append(Problem(budget.path, f"{size} characters, {over}, as AGENTS.core.md §3 says"))
        elif moment is budget.reworked and size > budget.lower * 1000 and not common.stamped(text):
            problems.append(Problem(budget.path, f"{size} characters, over its lower budget of {budget.lower:g}K"))
    return problems


def budgeted_path(name: str, paths: Container[str]) -> str:
    """The path of the file that the sentence on budgets names `name`: AGENTS.core.md for "this file", the agent's file
    of that name where `paths`, the repository's files, hold it, and otherwise the file of that name at the root, as
    AGENTS.md."""
    if name == "this file":
        return common.CORE
    return common.agent_file(name) if common.agent_file(name) in paths else name


def budgeted_size(text: str) -> int:
    """The size of `text` that its budget limits: the characters of common.own_text, which leaves out Director's inline
    notes, so that no commit of Director's is refused for the notes that it adds."""
    return len(common.own_text(text))


def stamp_digest(body: str) -> str:
    """The digest that a stamp gives of `body`, the copy's text after its stamp: the first 16 hexadecimal digits of
    its SHA-256 in UTF-8, as ouroboros.Sync computes it."""
    return hashlib.sha256(body.encode()).hexdigest()[:16]


def stamp_problems(texts: Mapping[str, str]) -> list[Problem]:
    """The rule that a copy of a shared file is never edited in the project: its text after the stamp still has the
    digest that the stamp states. A copy with an inline note of Director's is left out, so that a commit of Director's
    passes; Lalima's turn deletes the note, and the copy is then checked."""
    problems: list[Problem] = []
    for path, text in texts.items():
        first, _, body = text.partition("\n")
        stamp = common.STAMP.search(first)
        if stamp is not None and stamp_digest(body) != stamp.group(2) and not common.WHOLE_NOTE.search(body):
            problems.append(Problem(path, f"edited by hand: change ouroboros's {stamp.group(1)} instead"))
    return problems


NO_ROLE = "no italic role line after the heading (AGENTS.core.md §3)"
"""The problem of a Markdown file that does not open with its heading and its role line."""

WITHOUT_ROLE = frozenset({"CLAUDE.md", "DIRECTOR_ANSWER.md"})
"""The names of the Markdown files that hold no role line, in whatever folder: Claude Code's file of imports, and
Director's message."""


def role_problems(texts: Mapping[str, str], records: Iterable[str]) -> list[Problem]:
    """The rule that every Markdown file of `texts`, each path with its text, opens with its heading, then its italic
    role line (AGENTS.core.md §3), a stamp on its first line aside. The rule leaves out the files that WITHOUT_ROLE
    names, those in a folder named ignore, which is Director's, those under .claude/, whose files Claude Code reads
    in a form of its own, and the records, matched by the glob patterns `records`."""
    problems: list[Problem] = []
    for path, text in texts.items():
        parts = pathlib.PurePosixPath(path).parts
        exempt = parts[-1] in WITHOUT_ROLE or "ignore" in parts[:-1] or parts[0] == ".claude"
        if not path.endswith(".md") or exempt or common.matches(path, records):
            continue
        lines = text.split("\n")[1:] if common.stamped(text) else text.split("\n")
        heading, role = ([line for line in lines if line.strip()] + ["", ""])[:2]
        if not heading.startswith("# ") or not ROLE_LINE.fullmatch(role):
            problems.append(Problem(path, NO_ROLE))
    return problems


FROZEN = 'CONVENTIONS.md, "All code", "Frozen code"'
"""The rule that a record of code follows."""

NEW_RECORD = f"new code among the records, which only code committed can join ({FROZEN})"
"""The problem of a record of code that the last commit does not hold."""

GROWN_RECORD = f"a record of code that gained lines, where a change may only delete ({FROZEN})"
"""The problem of a record of code that has gained a line since the last commit."""


def frozen_problems(root: pathlib.Path, files: Iterable[str], records: Iterable[str]) -> list[Problem]:
    """The rule that a record of code, among `files` by the glob patterns `records`, stays frozen: against the last
    commit of the repository at `root`, it has gained no line, and the commit holds it. Before the first commit, the
    rule has nothing to compare with."""
    frozen = common.frozen_code(files, records)
    committed = common.committed_paths(root) if frozen else None
    if committed is None:
        return []
    grown = common.grown_paths(root)
    new = [path for path in frozen if path not in committed]
    changed = [path for path in frozen if path in committed and path in grown]
    return [Problem(path, NEW_RECORD) for path in new] + [Problem(path, GROWN_RECORD) for path in changed]


def use_problems(texts: Mapping[str, str], records: Iterable[str]) -> list[Problem]:
    """The rule that a record of code, among the files of `texts` by the glob patterns `records`, is used by tests
    alone: no Python file of `texts` imports it unless the file is a record too or lies in tests/, and none lies in
    src/, which the build compiles. A Python file that does not parse is left to the code checks."""
    frozen = frozenset(common.frozen_code(texts, records))
    if not frozen:
        return []
    built = sorted(path for path in frozen if path.startswith("src/"))
    problems = [Problem(path, f"a record of code in src/, which the build compiles ({FROZEN})") for path in built]
    for path, text in texts.items():
        if not path.endswith(".py") or path in frozen or path.startswith("tests/"):
            continue
        try:
            tree = ast.parse(text)
        except SyntaxError:
            continue
        problems += [
            Problem(path, f"imports {used}, a record of code, which only tests may use ({FROZEN})")
            for used in sorted(imported_files(path, tree) & frozen)
        ]
    return problems


def imported_files(path: str, tree: ast.Module) -> set[str]:
    """The files that the Python file at `path`, whose syntax tree is `tree`, may load by its imports: for each module
    imported, and each name imported from it, which may be a module too, its file and the `__init__.py` of each
    package above it. An absolute import is looked for from the repository's root and from the file's folder, either
    of which Python may search, and a relative one from the package that its dots name."""
    folder = pathlib.PurePosixPath(path).parent.parts
    return {file for node in ast.walk(tree) for file in loaded_by(node, folder)}


def loaded_by(node: ast.AST, folder: Sequence[str]) -> list[str]:
    """The files that the statement `node`, of a Python file in the folder whose path has the parts `folder`, may load
    if it is an import, as imported_files says; none for another statement."""
    match node:
        case ast.Import(names=aliases):
            return [file for alias in aliases for file in module_files(alias.name.split("."), [(), folder])]
        case ast.ImportFrom(module=module, names=aliases, level=level):
            bases = [(), folder] if level == 0 else [folder[: max(len(folder) - level + 1, 0)]]
            parts = module.split(".") if module else []
            return [file for alias in aliases for file in module_files([*parts, alias.name], bases)]
        case _:
            return []


def module_files(parts: Sequence[str], bases: Iterable[Sequence[str]]) -> list[str]:
    """The files that importing the module whose dotted name has the `parts` may load, from each folder of `bases`,
    each a path's parts from the repository's root: the file of each prefix of the name, as a module or as a package's
    `__init__.py`."""
    stems = ["/".join([*base, *parts[:end]]) for base in bases for end in range(1, len(parts) + 1)]
    return [file for stem in stems for file in (f"{stem}.py", f"{stem}/__init__.py")]


def slug(heading: str) -> str:
    """The anchor that GitHub gives the heading `heading`: in lower case, without punctuation, spaces as hyphens."""
    kept = "".join(c for c in heading.strip().lower() if c.isalnum() or c in " -_")
    return kept.replace(" ", "-")


ANCHOR = re.compile(r"<a id=\"([^\"]+)\"></a>")
"""An anchor written in HTML, such as the one that opens a term's row of the glossary, so that a link lands on it."""


def anchors(text: str) -> set[str]:
    """The anchors of the Markdown `text`: those of its headings, a repeated one numbered as GitHub numbers it, and
    those written in HTML outside its fenced code blocks."""
    seen: dict[str, int] = {}
    result: set[str] = set()
    for heading in common.headings(text):
        base = slug(heading.title)
        count = seen.get(base, 0)
        seen[base] = count + 1
        result.add(base if count == 0 else f"{base}-{count}")
    return result | set(ANCHOR.findall(outside_blocks(text)))


LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")


def link_problems(root: pathlib.Path, texts: Mapping[str, str]) -> list[Problem]:
    """The rule that every link of a Markdown file, worklog.md left out as history and Director's message as
    Director's, resolves to a file of the repository, and to one of its headings when the link names one and the file
    is Markdown or a folder."""
    problems: list[Problem] = []
    for path, text in texts.items():
        if not path.endswith(".md") or path in (common.WORKLOG, common.MESSAGE):
            continue
        for target in LINK.findall(outside_code(text)):
            message = unresolved(root, path, target, texts)
            if message is not None:
                problems.append(Problem(path, f"the link {target}: {message}"))
    return problems


def outside_blocks(text: str) -> str:
    """The Markdown `text` with its fenced code blocks left out."""
    return re.sub(r"^```.*?^```", "", text, flags=re.M | re.S)


def outside_code(text: str) -> str:
    """The Markdown `text` with its fenced code blocks and its code spans left out."""
    return re.sub(r"`[^`\n]*`", "", outside_blocks(text))


def linked_path(source: str, target: str) -> str | None:
    """The path, relative to the repository's root, that the link `target` of the file `source` points to, `source`
    itself for a link to one of its headings; None for an address, such as a web page's. A path that leaves the
    repository opens with "..", and one from the root, written with a leading slash, is relative to the root."""
    if re.match(r"[a-z]+:", target):
        return None
    file = target.partition("#")[0]
    relative = (pathlib.PurePosixPath(source).parent / file).as_posix() if file else source
    return posixpath.normpath(relative).lstrip("/")


def unresolved(root: pathlib.Path, source: str, target: str, texts: Mapping[str, str]) -> str | None:
    """Why the link `target` of the file `source` does not resolve, or None if it does."""
    resolved = linked_path(source, target)
    if resolved is None:
        return None
    anchor = target.partition("#")[2]
    if resolved == ".." or resolved.startswith("../"):
        return (
            "it leaves the repository, which a cloud session holds alone: name another repository's file in plain text"
        )
    if not (root / resolved).exists():
        return "no such file"
    headed = resolved.endswith(".md") or (root / resolved).is_dir()
    if anchor and headed and anchor not in anchors(texts.get(resolved, "")):
        return f"no heading {anchor} in {resolved}"
    return None


REFERENCE = re.compile(r"(?<!'s )(?<![\w./-])([\w./-]+\.md)(?:,? §(\d+))?(?:, \"([^\"\n]+)\")?")
"""A reference to a heading of a file of this repository; one after a possessive, such as "Newproject's README.md",
names another repository's file."""


MANIFEST = "vendored.txt"
"""The list of the shared files, which Ouroboros alone holds."""


def sources(texts: Mapping[str, str]) -> set[str]:
    """The paths of the shared files in Ouroboros, which vendored.txt lists; none in a project."""
    lines = texts.get(MANIFEST, "").split("\n")
    return {line.split()[1] for line in lines if len(line.split()) in (2, 3) and not line.startswith("#")}


def shared_paths(texts: Mapping[str, str]) -> set[str]:
    """The paths of the shared files: in a project, the copies, each with its stamp; in Ouroboros, their sources."""
    return {path for path, text in texts.items() if common.stamped(text)} | sources(texts)


def reference_problems(texts: Mapping[str, str]) -> list[Problem]:
    """The rule that a reference resolves: a Markdown file named, then a section number (`§3`), whose heading the
    file must have, a quoted heading or label (`"Levels"`), which the file must hold verbatim, or both. The shared
    files, which name the headings of any project's files, worklog.md, which is history, and Director's message, which
    may quote a heading renamed since, are left out."""
    problems: list[Problem] = []
    skipped = shared_paths(texts) | {common.WORKLOG, common.MESSAGE}
    for path, text in texts.items():
        if not path.endswith(".md") or path in skipped:
            continue
        for match in REFERENCE.finditer(outside_blocks(text)):
            message = missing_heading(match, texts)
            if message is not None:
                problems.append(Problem(path, message))
    return problems


def missing_heading(match: re.Match[str], texts: Mapping[str, str]) -> str | None:
    """What the reference `match` names that its file lacks, or None if the file has it or is not in the repository."""
    file, number, quoted = match.group(1), match.group(2), match.group(3)
    target = next((path for path in texts if path == file or path.endswith("/" + file)), None)
    if target is None or (number is None and quoted is None):
        return None
    found = common.headings(texts[target])
    if number is not None and not any(heading.title.startswith(f"{number}. ") for heading in found):
        return f"{file} has no section {number}"
    if quoted is not None and quoted.replace("`", "") not in texts[target].replace("`", ""):
        return f'{file} holds no "{quoted}"'
    return None


NAMED_FILE = re.compile(r"(?<!'s )(?<!’s )(?<!\bits )(?<!\btheir )(?<![\w./-])([\w./-]*\.[\w-]+)")
"""A word that may name a file, such as "CHECKPOINT.md", "proposals/open/x.md" or ".gitignore"; one after a
possessive, such as "Newproject's AGENTS.md" or "its AGENTS.md", names another repository's file."""
ROLE_LINE = re.compile(r"^\*[^*\n].*\*$", re.M)
"""An italic line, such as a file's role line."""
LINK_WHOLE = re.compile(r"\[[^\]]*\]\([^)\s]+\)")
"""A Markdown link, its text and its target."""
QUOTATION = re.compile(r"\"[^\"\n]*\"|“[^”\n]*”|^>.*$", re.M)
"""A quotation, within quotation marks on one line or as a block quote's line, such as a quotation of Director."""


def answer_link_problems(files: Sequence[str], texts: Mapping[str, str]) -> list[Problem]:
    """The rule that LALIMA_ANSWER.md names a file of the repository only as a link, so that Director reaches it with a
    click: a name in a link's text, in the role line, in code, in a quotation, or after a possessive is left out. A
    name counts as a file's when it is the file's path or ends it, as "AGENTS.md" and "project/AGENTS.md" end
    "templates/project/AGENTS.md"."""
    text = texts.get(common.ANSWER)
    if text is None:
        return []
    prose = QUOTATION.sub("", ROLE_LINE.sub("", LINK_WHOLE.sub("", outside_code(text)), count=1))
    named = {match.group(1) for match in NAMED_FILE.finditer(prose)}
    return [
        Problem(common.ANSWER, f"names {name} outside a link: link it, to the heading meant if there is one")
        for name in sorted(named)
        if any(path == name or path.endswith("/" + name) for path in files)
    ]


EXTENSIONS = r"\.(?:md|py|scala|txt|toml|yaml)"
"""The extensions of the files that an index may name."""
FILE_NAME = re.compile(rf"\"([^\"\n]+{EXTENSIONS})\"|(?<![\w/.-])([\w/.-]+{EXTENSIONS})\b")
"""A file's name in an index, in quotation marks when it holds a space, such as "Structure Before Encoding.md"."""


def index_problems(root: pathlib.Path, files: Sequence[str], texts: Mapping[str, str]) -> list[Problem]:
    """The rule that docs/index.md, proposals/index.md and references/index.md are complete and sound: each names
    every file of its folder, by its path within the folder or by its name, and every file it names exists, in its
    folder, at the root, or by its name anywhere, as a source file that a proposal concerns may."""
    problems: list[Problem] = []
    for folder in ("docs", "proposals", "references"):
        index = f"{folder}/index.md"
        if index not in texts:
            continue
        inside = [path.removeprefix(folder + "/") for path in files if path.startswith(folder + "/") and path != index]
        problems += [Problem(index, f"does not name {path}") for path in unnamed(inside, texts[index])]
        named = [match.group(1) or match.group(2) for match in FILE_NAME.finditer(texts[index])]
        problems += [
            Problem(index, f"names {name}, which does not exist")
            for name in named
            if not exists_for_index(root, folder, files, name)
        ]
    return problems


def unnamed(inside: Iterable[str], index: str) -> list[str]:
    """The paths among `inside` that the text `index` names neither by their path nor by their name."""
    return [path for path in inside if path not in index and pathlib.PurePosixPath(path).name not in index]


def exists_for_index(root: pathlib.Path, folder: str, files: Sequence[str], name: str) -> bool:
    """Whether the file `name`, named by the index of `folder`, exists: in the folder, at the root, or as the name of
    any of the repository's `files`."""
    by_name = any(pathlib.PurePosixPath(path).name == pathlib.PurePosixPath(name).name for path in files)
    return by_name or (root / folder / name).exists() or (root / name).exists()


CLAUDE_SETTINGS = ".claude/settings.json"
"""The settings of Claude Code that a project shares, which hold its hooks."""

EMPTYING = frozenset({"startup", "clear", "compact"})
"""The events that empty Lalima's memory, as a matcher of Claude Code's hook `SessionStart` names them."""

NO_REMINDER = (
    f"no hook `SessionStart` for {', '.join(sorted(EMPTYING))} that names {common.CORE}, whose §2 is then to be read: "
    "copy it from Ouroboros's templates/claude/"
)
"""The problem of a project that receives CLAUDE.md and whose settings lack the reminder to read."""


def reminder_problems(texts: Mapping[str, str]) -> list[Problem]:
    """The rule that a project which receives CLAUDE.md has Claude Code ask for the reading of AGENTS.core.md §2 at
    each event of EMPTYING: hooks `SessionStart` of its shared settings, whose commands name the core, cover them
    all, whatever else the settings hold."""
    if "CLAUDE.md" not in shared_paths(texts):
        return []
    try:
        settings = json.loads(texts.get(CLAUDE_SETTINGS, "{}"))
    except json.JSONDecodeError as error:
        return [Problem(CLAUDE_SETTINGS, f"no valid JSON: {error}")]
    covered: set[str] = set()
    for group in settings.get("hooks", {}).get("SessionStart", []):
        if any(common.CORE in hook.get("command", "") for hook in group.get("hooks", [])):
            covered |= set(group.get("matcher", "|".join(EMPTYING)).split("|"))
    return [] if covered >= EMPTYING else [Problem(CLAUDE_SETTINGS, NO_REMINDER)]


def texts_in(root: pathlib.Path, files: Iterable[str]) -> dict[str, str]:
    """The texts of `files`, paths relative to the repository's root `root`, those that are not UTF-8 text left
    out."""
    return {path: text for path in files if (text := text_of(root / path)) is not None}


def problems_in(root: pathlib.Path, notes: bool) -> list[Problem]:
    """Every problem of the repository at `root`, those of Director's inline notes and of M's and R's comments only
    if `notes`."""
    files = common.listed_files(root)
    data = {path: (root / path).read_bytes() for path in files}
    texts = {path: text for path in files if (text := common.decoded(data[path])) is not None}
    records = common.records(root)
    return (
        newline_problems(texts)
        + line_ending_problems(root, [path for path in texts if b"\r\n" in data[path]])
        + (note_problems(texts) + comment_problems(texts) if notes else [])
        + budget_problems(texts)
        + stamp_problems(texts)
        + role_problems(texts, records)
        + frozen_problems(root, files, records)
        + use_problems(texts, records)
        + link_problems(root, texts)
        + reference_problems(texts)
        + answer_link_problems(files, texts)
        + index_problems(root, files, texts)
        + reminder_problems(texts)
        + public_problems(files, texts, common.public_patterns(root), common.private_words(root))
    )


PRIVATE_PUBLISHED = "on the public list, but private (public.PRIVATE): take it off the list"
"""The problem of a private file that the public list publishes."""

SOURCE_UNPUBLISHED = "a shared file off the public list, which publishes vendored.txt: put it on the list"
"""The problem of a shared file that a published vendored.txt names and the public list leaves out."""


def public_problems(
    files: Sequence[str],
    texts: Mapping[str, str],
    patterns: Sequence[str],
    words: Sequence[str] = (),
) -> list[Problem]:
    """The four rules of the public list's glob `patterns`, in the private repository of a public ouroproject whose
    files are `files` and whose private words are `words`. A project without a public list has no such rules:

    - the list publishes no private file, a source of a shared file, in Ouroboros, being none;
    - a list that publishes vendored.txt publishes every source that it names, since a copy of Ouroboros that lacked
      one could not copy the shared files into a project;
    - no listed Markdown file links to a file of the repository off the list, or to a folder that holds none of the
      listed files, a link that would break in the public repository;
    - no listed file contains one of `words` (public.words_in), in its path or in what the public repository receives
      of its text (common.own_text)."""
    published = [path for path in files if public.publishes(patterns, path)]
    shared = sources(texts)
    private = [path for path in published if common.matches(path, public.PRIVATE) and path not in shared]
    missing = sorted(shared - set(published)) if MANIFEST in published else []
    return [
        *(Problem(path, PRIVATE_PUBLISHED) for path in private),
        *(Problem(path, SOURCE_UNPUBLISHED) for path in missing),
        *broken_public_links(files, texts, published),
        *(
            Problem(path, f'contains "{word}", a private word of {common.PUBLIC}, which no public file may contain')
            for path in published
            for word in public.words_in(f"{path}\n{common.own_text(texts.get(path, ''))}", words)
        ),
    ]


def broken_public_links(files: Sequence[str], texts: Mapping[str, str], published: Sequence[str]) -> list[Problem]:
    """The third rule of `public_problems`, for the files `published` among `files`."""
    problems: list[Problem] = []
    for path in (path for path in published if path.endswith(".md") and path in texts):
        for target in LINK.findall(outside_code(texts[path])):
            resolved = linked_path(path, target)
            if resolved is None or resolved == path:
                continue
            under = [other for other in files if other.startswith(f"{resolved}/")]
            private = resolved in files and resolved not in published
            empty = bool(under) and not any(other in published for other in under)
            if private or empty:
                problems.append(Problem(path, f"the link {target} leads off the public list, so would break there"))
    return problems


def frozen_listing(root: pathlib.Path) -> int:
    """Prints each record of code of the repository at `root` with its number of lines, then their total, for a
    cleanup's answer (AGENTS.recurring.md, "1. The cleanup"). A listing, it never fails."""
    frozen = common.frozen_code(common.listed_files(root), common.records(root))
    counts = {path: len((root / path).read_bytes().splitlines()) for path in frozen}
    for path, count in counts.items():
        print(f"Frozen: {path}: {count} lines")
    print(f"Frozen: {len(counts)} files of frozen code, {sum(counts.values())} lines in all")
    return 0


READ_AT_EVERY_START = frozenset({"AGENTS.md", "CLAUDE.md", "DIRECTOR_ANSWER.md", common.ANSWER, "open-questions.md"})
"""The files at a repository's root that AGENTS.core.md §2 has every turn read, or that an agent's program loads."""


def reading_order(texts: Mapping[str, str]) -> str:
    """The section "Reading order" of the AGENTS.md among `texts`, empty if there is none."""
    order = re.search(r"^## Reading order\n(.*?)(?=^## |\Z)", texts.get("AGENTS.md", ""), re.MULTILINE | re.DOTALL)
    return order.group(1) if order else ""


def misordered_reading(texts: Mapping[str, str]) -> list[str]:
    """A sentence for each two Markdown files among `texts` of which the section "Reading order" of AGENTS.md names
    first one that cites the other, where the other does not cite it back. A file is named by its path, or by its name
    where no other file has it. The agent's own files are left out, and so is an index, which cites its whole folder."""
    names = [pathlib.PurePosixPath(path).name for path in texts]

    def place(path: str, text: str) -> int | None:
        """Where `text` first names the file at `path`; None if it does not."""
        name = pathlib.PurePosixPath(path).name
        forms = [path, name] if names.count(name) == 1 else [path]
        found = re.search(rf"(?<![\w/.-])(?:{'|'.join(re.escape(form) for form in forms)})(?![\w-])", text)
        return found.start() if found else None

    order = reading_order(texts)
    places = {
        path: at
        for path in texts
        if path.endswith(".md")
        and not path.startswith(f"{common.AGENT_FOLDER}/")
        and pathlib.PurePosixPath(path).name != "index.md"
        and (at := place(path, order)) is not None
    }
    return [
        f"{first} cites {second}, which is read after it"
        for first, second in itertools.combinations(sorted(places, key=lambda path: places[path]), 2)
        if place(second, texts[first]) is not None and place(first, texts[second]) is None
    ]


def unlisted_reading(texts: Mapping[str, str]) -> list[str]:
    """The Markdown files among `texts` that AGENTS.md names by their paths outside its section "Reading order", and
    that this section names neither by their paths nor by their names. A folder that it names does not count for its
    files, since the files of a folder are read as the work needs them. The agent's own files, and those that every
    turn reads, are left out."""
    listed = reading_order(texts)
    others = texts.get("AGENTS.md", "").replace(listed, "")
    return [
        path
        for path in texts
        if path.endswith(".md")
        and path not in READ_AT_EVERY_START
        and not path.startswith(f"{common.AGENT_FOLDER}/")
        and re.search(rf"(?<![\w/.-]){re.escape(path)}(?![\w-])", others)
        and pathlib.PurePosixPath(path).name not in listed
    ]


def reading_listing(root: pathlib.Path) -> int:
    """Prints what unlisted_reading, then misordered_reading, find in the repository at `root`, for a cleanup to
    judge. A listing, it never fails."""
    texts = texts_in(root, common.listed_files(root))
    unlisted, misordered = unlisted_reading(texts), misordered_reading(texts)
    for finding in [*unlisted, *misordered]:
        print(f"Reading: {finding}")
    print(f'Reading: {len(unlisted)} files that AGENTS.md names elsewhere, and its "Reading order" does not')
    print(f"Reading: {len(misordered)} files placed before one that they cite")
    return 0


def main(argv: Sequence[str]) -> int:
    """Checks the repository at the folder that `argv` names, or the current one, and prints the problems; with
    --commit, the notes and the comments are left out; with --frozen or --reading, it prints that listing instead;
    with another option, it prints its usage."""
    invocation = common.folder_and_flags(argv, {"--commit", "--frozen", "--reading"}, __doc__ or "")
    if "--frozen" in invocation.flags:
        return frozen_listing(invocation.root)
    if "--reading" in invocation.flags:
        return reading_listing(invocation.root)
    return report(problems_in(invocation.root, notes="--commit" not in invocation.flags))


def report(problems: Sequence[Problem]) -> int:
    """Prints `problems` as every run of the check prints them, by this command or by turn.py, and returns the exit
    status, 1 if there is any."""
    return common.finish("Hygiene", problems, "problems")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
