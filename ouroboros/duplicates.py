"""Finds text written twice in code: a run of consecutive lines that occurs again, in one file or in two.

    py -3.15 -m ouroboros.duplicates [--strict] [--min-tokens N] [--min-lines M] [FOLDER]

FOLDER is the repository's root, the current folder by default; the files checked are those that git tracks, or
would track, in the languages of LANGUAGES, but the records that the project's pyproject.toml lists (common.records).
A run that occurs a second time is reported where it occurs again, with where it occurred first, and the run fails
if there is any. A run counts by either of two measures:

- its size in tokens, at least N: a token is a word, a number or a run of marks, so that one long line of logic
  counts as much as several short ones. Every line counts here, comments and docstrings included, since an
  explanation written twice is a point with two homes; only blank lines and lines of imports alone are left out;
- its length in lines of code, at least M: only lines that hold code count here, without their comments and
  multi-line strings, and lines of imports, of closing brackets alone, or that only declare a parameter or a field,
  only name an argument, or only hold a decorator, such as `@dataclass(frozen=True)`, are left out, since lists of
  parameters and calls with named arguments share them by chance. So is a line that holds only the head of a Scala
  definition marked `override`, ending at its `=`, its body on the lines below, since every class that overrides a
  definition restates its head. A field of a Python dataclass or of a Scala class counts, since two classes that
  declare three fields in a row alike share a concept, which a class of its own declares once; a Scala field marked
  `override` is left out, since a supertype requires it. duplicates.py tells a Scala class's fields from a method's
  parameters by reading the class's head.

Each line is compared with its blanks collapsed. The defaults are those of the pre-commit hook, chosen to report no
false repeat in Director's projects. --strict lowers both, for a review from time to time, whose every finding Lalima
judges; 0 turns a measure off. Each finding shows, between brackets, the hash of its repeated lines. A finding of
--strict that Lalima judges acceptable is recorded in JUDGED.md under that hash, as common.JUDGED says, and later runs
of --strict leave it out until those lines change; the hook's findings are never left out.

A run whose two sites both lie in copies of Ouroboros's shared files, each copy known by its stamp line, is not
reported, since Ouroboros checks their sources; one between a copy and the project's own code is.
"""

from __future__ import annotations

import pathlib
import re
import sys
from collections.abc import Callable, Container, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace

from ouroboros import common


@dataclass(frozen=True, slots=True)
class Delimiters:
    """The marks that open and close a span, such as a block comment."""

    opening: str
    """The mark that opens the span."""
    closing: str
    """The mark that closes it."""


@dataclass(frozen=True, slots=True)
class Heads:
    """How a language writes the head of a class whose fields follow on lines of their own: `opening` matches the
    line of code that opens the list of fields, ending at its bracket, and `left_out` each line of code within the list
    that the measure in lines leaves out, both without their blanks around."""

    opening: re.Pattern[str]
    left_out: re.Pattern[str]


@dataclass(frozen=True, slots=True)
class Language:
    """How a language writes what is not code: `line` starts a comment to the end of the line, and each of `spans`,
    a block comment or a multi-line string, may span lines; `left_out` matches each line of code, without its blanks
    around, that the measure in lines leaves out, outside the `heads` of classes, if the language reads them."""

    line: str
    spans: tuple[Delimiters, ...]
    left_out: re.Pattern[str]
    heads: Heads | None = None


TRIPLE_QUOTES = Delimiters('"""', '"""')
BLOCK_COMMENT = Delimiters("/*", "*/")

IMPORT = re.compile(r"(import |from \S+ import |package ).*")
"""A line of imports alone, left out by both measures."""

IMPORT_OPENING = re.compile(r"(import |from \S+ import ).*[{(]")
"""The first line of an import whose names follow on lines of their own, up to a line that closes its bracket, all
left out by both measures."""

CLOSING = r"[)\]}]+[,:;]?( =>)?"
"""A line of closing brackets alone."""

DECORATOR = r"@[\w.]+(\(.*\))?"
"""A line of a decorator or an annotation alone."""

INCIDENTAL = rf"{CLOSING}|((override )?(val|var) )?\w+: [^=]*,|\w+ ?= ?.*,|([\w\[\]]+ )*override .* =|{DECORATOR}"
"""A line of code left out of the measure in lines, in every language: closing brackets alone, a parameter or a
field declared with a comma after it, an argument named, a decorator or an annotation alone, or the head of a
definition marked `override`, its body on the lines below. A field in Scala may be marked `override`, as one that
implements a member of a supertype is."""

PARAMETER = r"(?!(else|try|finally|lambda)\b)\w+: [\w.\[\], |]+( = [\w.+\-\"']+)?"
"""A parameter or a field declared without a comma after it, by its name and its type, with a default that is a name
or a literal or with none."""

FIELD = rf"((override )?(val|var) )?{PARAMETER}"
"""A field declared without a comma after it, as PARAMETER, or marked `val` or `var`, left out of the measure in
lines in the languages whose fields duplicates.py cannot tell from a method's parameters."""

LEFT_OUT = re.compile(f"{INCIDENTAL}|{FIELD}")
"""The lines left out of the measure in lines, in every language but Python and Scala."""

LEFT_OUT_IN_PYTHON = re.compile(INCIDENTAL)
"""The lines left out of the measure in lines, in Python: a dataclass's fields count, since two dataclasses that share
three fields in a row share a concept, which a class of its own declares once (CONVENTIONS.md, "All code", "Written
once"). A parameter has a comma after it, in code that ruff formats."""

LEFT_OUT_IN_SCALA = re.compile(f"{INCIDENTAL}|(override (val|var) )?{PARAMETER}")
"""The lines left out of the measure in lines in Scala, outside the heads of classes: a field marked `val` or `var`
counts, as a Python dataclass's does, unless it is marked `override`, since a supertype then requires it. A parameter
without a comma, the last of a method's list, is left out."""

SCALA_HEADS = Heads(
    opening=re.compile(r"([\w\[\]]+ )*(class|case|enum|trait) \w+(\[.*\])?( [\w\[\]]+)* ?\("),
    left_out=re.compile(rf"{CLOSING}|{DECORATOR}|override .*"),
)
"""The heads of Scala's classes, enums' cases and traits whose fields follow on lines of their own, as in
`final case class Duct(`: within one, a line of fields counts, unless it is marked `override`."""

LANGUAGES: dict[str, Language] = {
    ".py": Language(line="#", spans=(TRIPLE_QUOTES, Delimiters("'''", "'''")), left_out=LEFT_OUT_IN_PYTHON),
    ".scala": Language(line="//", spans=(BLOCK_COMMENT, TRIPLE_QUOTES), left_out=LEFT_OUT_IN_SCALA, heads=SCALA_HEADS),
    ".java": Language(line="//", spans=(BLOCK_COMMENT, TRIPLE_QUOTES), left_out=LEFT_OUT),
    ".js": Language(line="//", spans=(BLOCK_COMMENT,), left_out=LEFT_OUT),
    ".ts": Language(line="//", spans=(BLOCK_COMMENT,), left_out=LEFT_OUT),
    ".sh": Language(line="#", spans=(), left_out=LEFT_OUT),
}
"""The languages checked, by the extension of their files."""

TOKEN = re.compile(r"\w+|[^\w\s]+")
"""A token: a word or a number, or a run of marks, such as `==` or a line of dashes."""


@dataclass(frozen=True, slots=True)
class Thresholds:
    """The least size of a run reported, by each of two measures; 0 turns a measure off."""

    tokens: int
    """The least number of tokens."""
    lines: int
    """The least number of lines of code."""


HOOK = Thresholds(tokens=40, lines=3)
"""The thresholds of the pre-commit hook, the defaults."""

STRICT = Thresholds(tokens=25, lines=2)
"""The thresholds of a review from time to time, whose findings Lalima judges one by one."""


@dataclass(frozen=True, slots=True)
class Line:
    """A line compared: its `number` in its file, from 1, its `text` with its blanks collapsed, and its `size` in
    tokens."""

    number: int
    text: str
    size: int


@dataclass(frozen=True, slots=True)
class Scanned:
    """A line scanned."""

    code: str
    """Its code, without comments and multi-line strings."""
    open_span: Delimiters | None
    """The span still open after it, which the next line starts in, if any."""


@dataclass(frozen=True, slots=True)
class Opening:
    """Where in a text something that is not code opens: its `start`, its `width`, and the `span` it opens, or None
    for a line comment."""

    start: int
    width: int
    span: Delimiters | None


def first_opening(text: str, language: Language) -> Opening | None:
    """The first line comment, block comment or multi-line string that opens in `text`, if any."""
    candidates = [Opening(start=text.find(language.line), width=len(language.line), span=None)]
    candidates += [Opening(start=text.find(s.opening), width=len(s.opening), span=s) for s in language.spans]
    found = [candidate for candidate in candidates if candidate.start >= 0]
    return min(found, key=lambda candidate: candidate.start) if found else None


def scanned(line: str, language: Language, open_span: Delimiters | None) -> Scanned:
    """The `line` scanned, in `language`, starting within `open_span` if it is not None."""
    kept = ""
    rest = line
    span = open_span
    while rest:
        if span is not None:
            end = rest.find(span.closing)
            if end < 0:
                return Scanned(code=kept, open_span=span)
            rest = rest[end + len(span.closing) :]
            span = None
            continue
        opening = first_opening(rest, language)
        if opening is None:
            return Scanned(code=kept + rest, open_span=None)
        kept += rest[: opening.start]
        if opening.span is None:
            return Scanned(code=kept, open_span=None)
        span = opening.span
        rest = rest[opening.start + opening.width :]
    return Scanned(code=kept, open_span=span)


def collapsed(text: str) -> str:
    """The `text` with its blanks collapsed: none at its ends, and each run of them inside it made one space."""
    return " ".join(text.split())


def line_of(number: int, text: str) -> Line:
    """The line numbered `number` whose text, its blanks collapsed, is `text`."""
    return Line(number=number, text=text, size=len(TOKEN.findall(text)))


@dataclass(frozen=True, slots=True)
class Lines:
    """The lines of a file that each measure compares: `every` line for the measure in tokens, and the lines of
    `code` alone, without their comments, for the measure in lines."""

    every: list[Line]
    code: list[Line]


def head_depth(part: str, depth: int, heads: Heads | None) -> int:
    """The number of brackets left open, after the line of code `part`, in a class's head whose fields follow on lines
    of their own, `depth` being that number before it; 0 outside such a head."""
    if heads is None:
        return 0
    if depth > 0:
        return max(depth + part.count("(") - part.count(")"), 0)
    return 1 if heads.opening.fullmatch(part) else 0


def outside_imports(text: str) -> dict[int, str]:
    """The lines of the file `text`, by their numbers, from 1, but the lines of an import whose names follow on lines
    of their own, from its opening line to the line that closes its bracket."""
    kept: dict[int, str] = {}
    in_import = False
    for number, raw in enumerate(text.split("\n"), start=1):
        whole = collapsed(raw)
        if in_import or IMPORT_OPENING.fullmatch(whole):
            in_import = not whole.startswith(("}", ")"))
        else:
            kept[number] = raw
    return kept


def code_parts(lines: Mapping[int, str], language: Language) -> dict[int, str]:
    """The code of each of `lines`, by its number, in `language`: the line without its comments and multi-line
    strings, its blanks collapsed, empty where it holds no code."""
    parts: dict[int, str] = {}
    span: Delimiters | None = None
    for number, raw in lines.items():
        line = scanned(raw.strip(), language, span)
        span = line.open_span
        parts[number] = collapsed(line.code)
    return parts


def counted(parts: Mapping[int, str], language: Language) -> Iterator[Line]:
    """The lines of code `parts`, by their numbers, in `language`, that the measure in lines counts: those that the
    language's `left_out` does not match, or, between the opening line and the closing line of a class's head whose
    fields follow on lines of their own, those that the heads' `left_out` does not match."""
    heads = language.heads
    depth = 0
    for number, part in parts.items():
        before, depth = depth, head_depth(part, depth, heads)
        left_out = heads.left_out if heads is not None and before > 0 and depth > 0 else language.left_out
        if not left_out.fullmatch(part):
            yield line_of(number, part)


def compared(text: str) -> bool:
    """Whether the line whose text, its blanks collapsed, is `text` is compared: it is neither blank nor a line of
    imports alone."""
    return bool(text) and not IMPORT.fullmatch(text)


def lines_of(text: str, language: Language) -> Lines:
    """The lines of the file `text`, in `language`, that each measure compares."""
    numbered = outside_imports(text)
    wholes = {number: collapsed(raw) for number, raw in numbered.items()}
    every = [line_of(number, whole) for number, whole in wholes.items() if compared(whole)]
    parts = {number: part for number, part in code_parts(numbered, language).items() if compared(part)}
    return Lines(every=every, code=list(counted(parts, language)))


@dataclass(frozen=True, slots=True)
class Run:
    """A run of lines: its `text`, its lines joined, and the index of the line after its last, `end`."""

    text: str
    end: int


def runs_by_tokens(lines: Sequence[Line], least: int) -> list[Run | None]:
    """For each start among `lines`, the shortest run from it that holds `least` tokens, or None where the lines
    left hold fewer."""
    result: list[Run | None] = []
    end = 0
    total = 0
    for start in range(len(lines)):
        while end < len(lines) and total < least:
            total += lines[end].size
            end += 1
        text = "\n".join(line.text for line in lines[start:end])
        result.append(Run(text=text, end=end) if total >= least else None)
        total -= lines[start].size
    return result


def runs_by_lines(lines: Sequence[Line], least: int) -> list[Run | None]:
    """For each start among `lines`, the run of `least` lines from it, or None where fewer lines are left."""
    return [
        Run(text="\n".join(line.text for line in lines[start : start + least]), end=start + least)
        if start + least <= len(lines)
        else None
        for start in range(len(lines))
    ]


@dataclass(frozen=True, slots=True)
class Duplicate:
    """A run that occurs again: in the file `path`, from the line `line` to the line `last`, first seen at `first`;
    `key` is the hash of those lines, which names the finding in JUDGED.md."""

    path: str
    line: int
    last: int
    first: str
    key: str = ""

    def __str__(self) -> str:
        found = f"{self.path}:{self.line}: repeats the code at {self.first} [{self.key}]"
        return f"{found}: write it once, in one definition"


@dataclass(frozen=True, slots=True)
class File:
    """A file's `path`, relative to the repository's root, and the `lines` that a measure compares."""

    path: str
    lines: list[Line]


def repeats(files: Sequence[File], runs: Callable[[Sequence[Line]], list[Run | None]]) -> list[Duplicate]:
    """The runs that `runs` makes of the lines of the `files` that occur again, a stretch of overlapping runs that
    repeat reported once, at its start."""
    first_seen: dict[str, str] = {}
    found: list[Duplicate] = []
    for file in files:
        covered = 0
        previous = False
        for start, run in enumerate(runs(file.lines)):
            repeated = run is not None and run.text in first_seen
            if run is not None and repeated:
                if not previous and start >= covered:
                    last = file.lines[run.end - 1].number
                    found.append(Duplicate(file.path, file.lines[start].number, last, first_seen[run.text]))
                covered = max(covered, run.end)
            if run is not None:
                first_seen.setdefault(run.text, f"{file.path}:{file.lines[start].number}")
            previous = repeated
    return found


def merged(found: Sequence[Duplicate]) -> list[Duplicate]:
    """The duplicates `found`, those that overlap in one file reported once, by the earliest."""
    result: list[Duplicate] = []
    for duplicate in sorted(found, key=lambda d: (d.path, d.line)):
        previous = result[-1] if result else None
        if previous is not None and previous.path == duplicate.path and duplicate.line <= previous.last:
            if duplicate.last > previous.last:
                result[-1] = Duplicate(previous.path, previous.line, duplicate.last, previous.first)
        else:
            result.append(duplicate)
    return result


def language_of(path: str) -> Language:
    """The language of the file at `path`, by its extension."""
    return LANGUAGES[pathlib.PurePosixPath(path).suffix]


def duplicates(root: pathlib.Path, paths: Sequence[str], thresholds: Thresholds) -> list[Duplicate]:
    """The runs that occur again in the files at `paths` under `root`, by either measure that `thresholds` turns
    on."""
    texts = {path: (root / path).read_text() for path in paths}
    read = {path: lines_of(text, language_of(path)) for path, text in texts.items()}
    found: list[Duplicate] = []
    if thresholds.tokens > 0:
        every = [File(path, lines.every) for path, lines in read.items()]
        found += repeats(every, lambda lines: runs_by_tokens(lines, thresholds.tokens))
    if thresholds.lines > 0:
        code = [File(path, lines.code) for path, lines in read.items()]
        found += repeats(code, lambda lines: runs_by_lines(lines, thresholds.lines))
    copies = {path for path, text in texts.items() if common.stamped(text)}
    own = [duplicate for duplicate in merged(found) if not copied(duplicate, copies)]
    return [keyed(duplicate, texts[duplicate.path]) for duplicate in own]


def copied(duplicate: Duplicate, copies: Container[str]) -> bool:
    """Whether both sites of `duplicate` lie in `copies`, the paths of copies of shared files, which their source in
    Ouroboros checks."""
    return duplicate.path in copies and duplicate.first.rpartition(":")[0] in copies


def keyed(duplicate: Duplicate, text: str) -> Duplicate:
    """`duplicate`, with the hash of its lines in `text`, the text of its file."""
    lines = text.split("\n")[duplicate.line - 1 : duplicate.last]
    return replace(duplicate, key=common.digest("\n".join(lines)))


def code_files(root: pathlib.Path) -> list[str]:
    """The files under `root`, relative to it, that git tracks or would track, in the languages of LANGUAGES, but the
    project's records."""
    return common.checked_code(root, LANGUAGES)


def hashes(root: pathlib.Path) -> frozenset[str]:
    """The hashes of every finding that the JUDGED.md of the repository at `root` may list for duplicates.py, judged
    or not: the runs that --strict finds."""
    return frozenset(duplicate.key for duplicate in duplicates(root, code_files(root), STRICT))


def option(arguments: list[str], name: str) -> int | None:
    """The value of the option `name` among `arguments`, removed from them with its value, or None if absent. An
    option without a whole number after it prints the usage, the module's docstring, and exits with the status 2."""
    if name not in arguments:
        return None
    index = arguments.index(name)
    if index + 1 == len(arguments) or not arguments[index + 1].isdigit():
        print(__doc__)
        raise SystemExit(2)
    value = int(arguments[index + 1])
    del arguments[index : index + 2]
    return value


def thresholds_of(arguments: list[str]) -> Thresholds:
    """The thresholds that the options among `arguments` set, the options removed from `arguments`."""
    chosen = STRICT if "--strict" in arguments else HOOK
    arguments[:] = [argument for argument in arguments if argument != "--strict"]
    tokens = option(arguments, "--min-tokens")
    lines = option(arguments, "--min-lines")
    return Thresholds(
        tokens=chosen.tokens if tokens is None else tokens,
        lines=chosen.lines if lines is None else lines,
    )


def main(argv: Sequence[str]) -> int:
    """Checks the repository that `argv` names, or the current folder, and prints each duplicate; with an option it
    does not know, it prints its usage."""
    arguments = list(argv)
    strict = "--strict" in arguments
    thresholds = thresholds_of(arguments)
    root = common.folder_and_flags(arguments, frozenset(), __doc__ or "").root
    found = duplicates(root, code_files(root), thresholds)
    if strict:
        found = common.unjudged(root, "duplicates.py", found, lambda duplicate: duplicate.key)
    return common.finish("Duplicates", found, "runs repeated")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
