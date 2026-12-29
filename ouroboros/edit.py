"""Edits files exactly: replacements that a plan lists with their expected counts, sections of Markdown files that it
rewrites whole, or a rename of a whole word.

    py -3.15 -m ouroboros.edit check PLAN          show what PLAN would change, writing nothing
    py -3.15 -m ouroboros.edit apply PLAN          make PLAN's changes, or none if any count differs
    py -3.15 -m ouroboros.edit rename OLD NEW PATH ...
                                         list every site of the word OLD in the files under the PATHs
    py -3.15 -m ouroboros.edit rename --apply OLD NEW PATH ...
                                         replace the word OLD by NEW at every site
    py -3.15 -m ouroboros.edit lf PATH ...  rewrite with LF line endings the files under the PATHs that have CRLF ones

A plan is a text file of blocks, each of literal lines between marker lines, so that no text needs escaping:

    @@@ FILE path/to/file.md
    @@@ OLD 2
    the text to replace, of any number of lines
    @@@ NEW
    its replacement
    @@@ END

The number after OLD is how many times the text occurs in the file, 1 if left out. A block's text is its lines
joined by newlines, without a final one.

A plan may also rewrite a whole section of a Markdown file, named by the line of its heading, so that the old text is
not copied into the plan:

    @@@ SECTION ## The heading, as its line stands in the file
    ## The heading, kept or reworded
    the section's new text
    @@@ END

The section runs from its heading to the next heading of the same level or of a higher one, so its subsections are
rewritten with it. The new text opens with a heading of the same level, and the blank lines that end the section stay.
A block without text deletes the section, with these blank lines.

A plan holds any number of blocks, applied in order, a FILE line applying to the blocks after it. Each file keeps its
line endings, and is written through a temporary file. Before anything is written, every count is checked, and each
SECTION's heading, which must stand once in the file. The run fails, writing nothing, if one differs.

A rename replaces OLD where it stands as a whole word, in code, comments and Markdown alike, so that `[[old]]`
references follow; it lists every site first, and writes only with --apply.

`lf` rewrites a text file whose line endings are CRLF, in whole or in part, with LF ones, which hygiene.py requires,
unless git checks the file out with CRLF ones, as .gitattributes sets for a batch file. Once git has read such a file,
as `git add` does, it counts the file as unchanged, since it stores the file's text as LF, and a checkout leaves it as
it is.
"""

from __future__ import annotations

import difflib
import pathlib
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass

from ouroboros import common

MARKER = "@@@ "


@dataclass(frozen=True, slots=True)
class Replacement:
    """One replacement of a plan: in the file at `path`, `old` occurs `count` times, each to become `new`."""

    path: str
    old: str
    new: str
    count: int


@dataclass(frozen=True, slots=True)
class Rewriting:
    """One rewriting of a plan: in the Markdown file at `path`, the section that the line `heading` opens is to become
    `new`."""

    path: str
    heading: str
    new: str


type Edit = Replacement | Rewriting
"""One change that a plan asks for."""


class PlanError(Exception):
    """A plan that cannot be read, or whose counts or headings do not match the files."""


@dataclass(frozen=True, slots=True)
class Read:
    """An `edit` read from a plan, and the index `next` of the line after it."""

    edit: Edit
    next: int


SECTION = MARKER + "SECTION "
"""What opens the marker line of a section's rewriting, before the line of the section's heading."""


def edit_at(lines: Sequence[str], index: int, path: str) -> Read:
    """The edit of the file at `path` that the marker line at `index` of a plan's `lines` opens."""
    line = lines[index]
    if line.startswith(SECTION):
        new = block(lines, index + 1, "END")
        return Read(Rewriting(path=path, heading=line.removeprefix(SECTION), new=new.text), new.end + 1)
    written = line.removeprefix(MARKER + "OLD").strip() or "1"
    if not written.isdecimal():
        raise PlanError(f"line {index + 1}: {line}: the count is not a number")
    old = block(lines, index + 1, "NEW")
    new = block(lines, old.end + 1, "END")
    return Read(Replacement(path=path, old=old.text, new=new.text, count=int(written)), new.end + 1)


def parse_plan(text: str) -> list[Edit]:
    """The edits of the plan `text`, whose lines end with `\\n`, as Python reads a text file, whatever its line endings
    on disk."""
    edits: list[Edit] = []
    path: str | None = None
    lines = text.split("\n")
    index = 0
    while index < len(lines):
        line = lines[index]
        if line.startswith(MARKER + "FILE "):
            path = line.removeprefix(MARKER + "FILE ").strip()
            index += 1
        elif line.startswith((MARKER + "OLD", SECTION)):
            if path is None:
                raise PlanError(f"line {index + 1}: a block before any FILE line")
            read = edit_at(lines, index, path)
            edits.append(read.edit)
            index = read.next
        elif line.strip() and not line.startswith("#"):
            raise PlanError(f"line {index + 1}: text outside a block: {line}")
        else:
            index += 1
    return edits


@dataclass(frozen=True, slots=True)
class Block:
    """A block of a plan."""

    text: str
    """Its text, without its markers."""
    end: int
    """The index of the marker line that ends it."""


def block(lines: Sequence[str], start: int, closer: str) -> Block:
    """The block that starts at the line `start` of `lines`, ended by the marker `closer`."""
    end = start
    while end < len(lines) and lines[end] != MARKER + closer:
        if lines[end].startswith(MARKER):
            raise PlanError(f"line {end + 1}: {lines[end]} where {MARKER}{closer} was expected")
        end += 1
    if end == len(lines):
        raise PlanError(f"no {MARKER}{closer} after line {start}")
    return Block(text="\n".join(lines[start:end]), end=end)


@dataclass(frozen=True, slots=True)
class FileText:
    """What a text file holds."""

    text: str
    """Its text, the line endings made `\\n`."""
    crlf: bool
    """Whether its line endings are `\\r\\n` on disk."""


def read_text(file: pathlib.Path) -> FileText:
    """The text of `file`, as FileText."""
    raw = file.read_bytes().decode()
    return FileText(text=raw.replace("\r\n", "\n"), crlf="\r\n" in raw)


def write_text(file: pathlib.Path, content: FileText) -> None:
    """Writes `content` to `file` through a temporary file, with the line endings it had."""
    text = content.text.replace("\n", "\r\n") if content.crlf else content.text
    common.write_through(file, text.encode())


@dataclass(frozen=True, slots=True)
class Change:
    """A file's change: its `current` text, and its `text` once replaced."""

    current: FileText
    text: str


def replaced(text: str, replacement: Replacement) -> str:
    """`text`, that of the replacement's file, once `replacement` is made; a count that differs raises PlanError."""
    found = text.count(replacement.old)
    if found != replacement.count:
        raise PlanError(
            f"{replacement.path}: {found} occurrences, where the plan expects {replacement.count}, of:"
            f"\n{replacement.old}"
        )
    return text.replace(replacement.old, replacement.new)


def section_of(text: str, rewriting: Rewriting) -> common.Heading:
    """The heading in `text` of the section that `rewriting` rewrites; a heading that does not stand there once, or a
    new text that opens with none of its level, raises PlanError."""
    lines = text.split("\n")
    found = [heading for heading in common.headings(text) if lines[heading.line - 1] == rewriting.heading]
    if len(found) != 1:
        raise PlanError(
            f"{rewriting.path}: {len(found)} sections, where the plan expects 1, under:\n{rewriting.heading}"
        )
    opening = next((heading for heading in common.headings(rewriting.new) if heading.line == 1), None)
    if rewriting.new and (opening is None or opening.level != found[0].level):
        raise PlanError(f"{rewriting.path}: a new text without a heading of the same level for:\n{rewriting.heading}")
    return found[0]


def rewritten(text: str, rewriting: Rewriting) -> str:
    """`text`, that of the rewriting's file, once `rewriting` is made, as the module's docstring says."""
    section = section_of(text, rewriting)
    lines = text.split("\n")
    after = (heading for heading in common.headings(text) if heading.line > section.line)
    end = next((heading.line - 1 for heading in after if heading.level <= section.level), len(lines))
    while rewriting.new and not lines[end - 1].strip():
        end -= 1
    new = rewriting.new.split("\n") if rewriting.new else []
    return "\n".join([*lines[: section.line - 1], *new, *lines[end:]])


def planned(root: pathlib.Path, edits: Sequence[Edit]) -> dict[str, Change]:
    """The change of each file of the `edits`; a file that cannot be read, or an edit that does not fit its file's
    text, raises PlanError."""
    result: dict[str, Change] = {}
    for one in edits:
        if one.path not in result:
            try:
                current = read_text(root / one.path)
            except OSError as error:
                raise PlanError(f"{one.path}: cannot be read: {error.strerror}") from error
            result[one.path] = Change(current=current, text=current.text)
        change = result[one.path]
        match one:
            case Replacement():
                result[one.path] = Change(change.current, replaced(change.text, one))
            case Rewriting():
                result[one.path] = Change(change.current, rewritten(change.text, one))
    return result


def diff(path: str, before: str, after: str) -> str:
    """The unified diff of the file at `path` from `before` to `after`, a last line without its newline marked as git
    marks it."""
    lines = difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True), path, path)
    return "".join(line if line.endswith("\n") else f"{line}\n\\ No newline at end of file\n" for line in lines)


def run_plan(root: pathlib.Path, plan: pathlib.Path, write: bool) -> int:
    """Shows the changes of the plan file `plan`, and makes them if `write`, the files' paths being relative to
    `root`."""
    try:
        changes = planned(root, parse_plan(plan.read_text()))
    except PlanError as error:
        print(f"edit.py: {error}")
        return 1
    for path, change in changes.items():
        print(diff(path, change.current.text, change.text), end="")
        if write:
            write_text(root / path, FileText(text=change.text, crlf=change.current.crlf))
    print(f"edit.py: {len(changes)} files {'changed' if write else 'to change'}")
    return 0


def texts_under(root: pathlib.Path, paths: Sequence[str]) -> dict[str, FileText]:
    """The text of each file that git tracks, or would track, under the `paths`, by its path relative to `root`; a
    file that is not UTF-8 is left out."""
    texts: dict[str, FileText] = {}
    for name in common.listed_files(root, under=paths):
        try:
            texts[name] = read_text(root / name)
        except UnicodeDecodeError:
            continue
    return texts


def rename(root: pathlib.Path, old: str, new: str, paths: Sequence[str], write: bool) -> int:
    """Lists every site of the whole word `old` in the text files under the `paths`, and replaces it by `new` if
    `write`."""
    word = re.compile(rf"(?<![\w$]){re.escape(old)}(?![\w$])")
    site_count = 0
    for name, current in texts_under(root, paths).items():
        for number, line in enumerate(current.text.split("\n"), start=1):
            if word.search(line):
                site_count += 1
                print(f"{name}:{number}: {line.strip()}")
        if write and word.search(current.text):
            write_text(root / name, FileText(text=word.sub(new, current.text), crlf=current.crlf))
    print(f"edit.py: {site_count} sites {'renamed' if write else 'found'}")
    return 0


def to_lf(root: pathlib.Path, paths: Sequence[str]) -> int:
    """Rewrites with LF line endings each text file under the `paths` whose line endings are CRLF, unless git checks
    it out with CRLF ones (common.crlf_kept), and prints each file rewritten."""
    found = {name: current for name, current in texts_under(root, paths).items() if current.crlf}
    kept = common.crlf_kept(root, list(found))
    rewritten = [path for path in found if path not in kept]
    for path in rewritten:
        write_text(root / path, FileText(text=found[path].text, crlf=False))
        print(path)
    print(f"edit.py: {len(rewritten)} files rewritten with LF line endings")
    return 0


def main(argv: Sequence[str]) -> int:
    """Runs the command that `argv` gives, from the current folder."""
    root = pathlib.Path.cwd()
    match list(argv):
        case ["check", plan]:
            return run_plan(root, pathlib.Path(plan), write=False)
        case ["apply", plan]:
            return run_plan(root, pathlib.Path(plan), write=True)
        case ["rename", "--apply", old, new, *paths] if paths:
            return rename(root, old, new, paths, write=True)
        case ["rename", old, new, *paths] if paths and old != "--apply":
            return rename(root, old, new, paths, write=False)
        case ["lf", *paths] if paths:
            return to_lf(root, paths)
        case _:
            return common.usage(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
