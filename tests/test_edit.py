"""Checks edit.py: plans are read literally, applied only when every count and every heading matches, sections are
rewritten whole, and renames replace whole words."""

from __future__ import annotations

import contextlib
import io
import random
import re
import tempfile
import unittest
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from ouroboros import common, edit
from tests.scratch import Run, outcome, repository


def run(argv: list[str]) -> Run:
    """Runs edit.py with `argv`, keeping what it prints."""
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        status = edit.main(argv)
    return Run(status=status, printed=printed.getvalue())


def numbers(text: str) -> list[int]:
    """The whole numbers that `text` states, in order, each with its sign."""
    return [int(number) for number in re.findall(r"-?\d+", text)]


PLAN = """# replaces a line and a fragment
@@@ FILE a.txt
@@@ OLD
first \\n line
@@@ NEW
first line
@@@ END
@@@ OLD 2
x
@@@ NEW
y
@@@ END
"""

TWO_FILES = """@@@ FILE a.txt
@@@ OLD
first
@@@ NEW
one
@@@ END
@@@ FILE b.txt
@@@ OLD 2
x
@@@ NEW
y
@@@ END
"""
"""A plan that changes two files: "first" once in a.txt, and "x" twice in b.txt."""

STRAYS = ["stray", "@@@ OLD", "@@@ NEW", "@@@ END", "@@@ FILE c.txt", "@@@ SECTION ## B"]
"""The lines that a random plan may hold out of place."""

TEXTS = ["x", "y z", "", "# kept", "@@@"]
"""The lines of a random block's text: words, a blank line, a line that would be a comment outside a block, and one
that opens like a marker without being one."""


def random_plan(generator: random.Random) -> list[str]:
    """The lines of a random plan, made of comments, blank lines, FILE lines, and replacements and rewritings of
    sections whose blocks hold up to two lines of text each, half the plans opening with a FILE line, and with, in two
    plans out of three, one line removed or one stray line added."""
    lines: list[str] = []
    for _ in range(generator.randint(0, 5)):
        old = [generator.choice(TEXTS) for _ in range(generator.randint(0, 2))]
        new = [generator.choice(TEXTS) for _ in range(generator.randint(0, 2))]
        replacement = [generator.choice(["@@@ OLD", "@@@ OLD 3"]), *old, "@@@ NEW", *new, "@@@ END"]
        rewriting = ["@@@ SECTION ## A", *new, "@@@ END"]
        pieces = [["# a note"], [""], ["@@@ FILE a.txt"], ["@@@ FILE b.txt"], replacement, replacement, rewriting]
        lines += generator.choice(pieces)
    if generator.randrange(2):
        lines.insert(0, "@@@ FILE a.txt")
    change = generator.randrange(3)
    if change == 0 and lines:
        del lines[generator.randrange(len(lines))]
    elif change == 1:
        lines.insert(generator.randint(0, len(lines)), generator.choice(STRAYS))
    return lines


@dataclass(frozen=True, slots=True)
class Failure:
    """A plan that the model refuses."""

    line: int
    """The number of the line that its error names."""


def made(path: str | None, texts: Sequence[Sequence[str]], count: int | None) -> edit.Edit:
    """The edit of the file at `path` whose two blocks hold the lines `texts`: a replacement of the first text by the
    second, or, without a `count`, a rewriting of the section whose heading is the first."""
    first, new = ("\n".join(text) for text in texts)
    if count is None:
        return edit.Rewriting(path or "", first, new)
    return edit.Replacement(path or "", first, new, count)


def parsed_by_model(lines: Sequence[str]) -> list[edit.Edit] | Failure:
    """`edit.parse_plan` computed one line at a time. Outside a block, a FILE line names the file. Once a file is
    named, an OLD line opens the OLD block, its count being the number after OLD, 1 if none, and a SECTION line opens
    the block of a section's new text. A blank line or a comment is skipped, and any other line fails. In the OLD
    block, NEW closes it and opens the NEW block, which END closes, as it closes a section's. In any block, another
    marker fails, and any other line is text. A block left open at the end fails at the marker that opened it."""
    edits: list[edit.Edit] = []
    path: str | None = None
    texts: list[list[str]] = []
    count: int | None = None
    opening = 0
    for number, line in enumerate(lines, start=1):
        if not texts and line.startswith("@@@ FILE "):
            path = line.removeprefix("@@@ FILE ")
        elif not texts and path is not None and line.startswith("@@@ OLD"):
            texts, count, opening = [list[str]()], int(line.removeprefix("@@@ OLD") or "1"), number
        elif not texts and path is not None and line.startswith("@@@ SECTION "):
            texts, count, opening = [[line.removeprefix("@@@ SECTION ")], list[str]()], None, number
        elif not texts and line.strip() and not line.startswith("#"):
            return Failure(number)
        elif len(texts) == 1 and line == "@@@ NEW":
            texts, opening = [*texts, list[str]()], number
        elif len(texts) > 1 and line == "@@@ END":
            edits.append(made(path, texts, count))
            texts = []
        elif texts and line.startswith("@@@ "):
            return Failure(number)
        elif texts:
            texts[-1].append(line)
    return Failure(opening) if texts else edits


INSIDE = "### Inside\n\n```text\n## Not a heading\n```\n"
"""A subsection of a Markdown file, with a code block in which a line opens as a heading does."""

ONE = f"## One\n\nOld text.\n\n{INSIDE}"
"""A section of a Markdown file, which holds the subsection INSIDE."""

NOTES = f"# Notes\n\n{ONE}\n## Two\n"
"""A Markdown file whose first section is ONE."""


def section_by_model(lines: Sequence[str], start: int) -> list[str]:
    """The lines of the section whose heading is at the index `start` of `lines`, without the blank lines that end it:
    those up to the next line outside a code block that opens with as many `#` or fewer, and a space."""
    level = len(lines[start].split(" ")[0])
    fenced = False
    held = [lines[start]]
    for line in lines[start + 1 :]:
        marks = line.split(" ")[0]
        if not fenced and " " in line and marks == "#" * len(marks) and 0 < len(marks) <= level:
            break
        fenced ^= line == "```"
        held.append(line)
    while not held[-1]:
        held.pop()
    return held


class EditTest(unittest.TestCase):
    """One test per behavior of edit.py."""

    def applied(self, files: Mapping[str, str | bytes], path: str) -> bytes:
        """The contents of the file at `path` once the plan that `files` holds, as "plan", is applied in a repository
        that holds `files`."""
        with repository(files) as root, contextlib.chdir(root):
            self.assertEqual(run(["apply", "plan"]).status, 0)
            return (root / path).read_bytes()

    def test_plan_literal(self) -> None:
        """The blocks of a plan are read literally, each replacement with its count."""
        expected = [
            edit.Replacement("a.txt", "first \\n line", "first line", 1),
            edit.Replacement("a.txt", "x", "y", 2),
        ]
        self.assertEqual(edit.parse_plan(PLAN), expected)

    def test_plan_model(self) -> None:
        """`parse_plan` agrees with a model that reads one line at a time, on random plans made of comments, FILE
        lines, replacements and rewritings of sections, some with a line removed or a stray line added: it gives the
        same edits, or an error that names the same line."""
        generator = random.Random(0)
        for _ in range(1000):
            lines = random_plan(generator)
            text = "\n".join(lines)
            match parsed_by_model(lines):
                case Failure(line=number):
                    with self.assertRaisesRegex(edit.PlanError, rf"\bline {number}\b", msg=text):
                        edit.parse_plan(text)
                case expected:
                    self.assertEqual(edit.parse_plan(text), expected, text)

    def test_apply(self) -> None:
        """A plan whose counts match is applied, keeping each file's line endings, and the plan is read alike whether
        its own lines end with CRLF, as here, or with LF."""
        files: dict[str, str | bytes] = {"a.txt": b"first \\n line\r\nx and x\r\n", "plan": PLAN.replace("\n", "\r\n")}
        self.assertEqual(self.applied(files, "a.txt"), b"first line\r\ny and y\r\n")

    def test_section(self) -> None:
        """A SECTION block rewrites the section under its heading, its subsections with it, up to the next heading of
        its level outside a code block, and keeps the blank lines that end it. The last section runs to the file's
        end, a block without text deletes its section with these lines, and a file keeps its line endings."""
        old_by_new = {
            "## First\n\nNew text.\n": ONE,
            "### In\n": INSIDE,
            "## Second\nEnd.\n": "## Two\n",
            "": f"{ONE}\n",
        }
        for new, old in old_by_new.items():
            plan = f"@@@ FILE a.md\n@@@ SECTION {old.partition('\n')[0]}\n{new}@@@ END\n"
            with self.subTest(old=old):
                rewritten = self.applied({"a.md": NOTES.replace("\n", "\r\n"), "plan": plan}, "a.md")
                self.assertEqual(rewritten.decode(), NOTES.replace(old, new).replace("\n", "\r\n"))

    def test_section_law(self) -> None:
        """A section rewritten by its own text, as a model finds it, leaves the file as it was, on random texts."""
        generator = random.Random(2)
        kinds = ["Words.", "# A", "## B", "## C", "### D", "#none", "```", ""]
        rewritten = 0
        for _ in range(500):
            lines = [generator.choice(kinds) for _ in range(generator.randint(1, 12))]
            text = "\n".join(lines)
            found = [heading.line - 1 for heading in common.headings(text)]
            for start in found:
                if [lines[index] for index in found].count(lines[start]) == 1:
                    own = edit.Rewriting("a.md", lines[start], "\n".join(section_by_model(lines, start)))
                    self.assertEqual(edit.rewritten(text, own), text, own)
                    rewritten += 1
        self.assertGreater(rewritten, 500)

    def test_section_refused(self) -> None:
        """A heading that the file does not have once outside its code blocks, and a new text that opens with no
        heading of the same level, are reported with the file and the heading, and nothing is written."""
        blocks = ["## Three\n## Third\n", "## Not a heading\n## Found\n", "## One\nNew text.\n", "## One\n### One\n"]
        files = {"a.md": NOTES, "b.md": "## One\n\n## One\n"}
        plans = [f"@@@ FILE a.md\n@@@ SECTION {block}@@@ END\n" for block in blocks]
        for plan in [*plans, "@@@ FILE b.md\n@@@ SECTION ## One\n## One\n@@@ END\n"]:
            with self.subTest(plan=plan), repository({**files, "plan": plan}) as root, contextlib.chdir(root):
                done = run(["apply", "plan"])
                self.assertEqual(done.status, 1)
                self.assertIn(plan.split("\n")[1].removeprefix("@@@ SECTION "), done.printed)
                self.assertEqual({path: (root / path).read_text() for path in files}, files)

    def test_count_mismatch_writes_nothing(self) -> None:
        with repository({"a.txt": b"first \\n line\nx\n", "plan": PLAN.encode()}) as root, contextlib.chdir(root):
            self.assertEqual(run(["apply", "plan"]).status, 1)
            self.assertEqual((root / "a.txt").read_bytes(), b"first \\n line\nx\n")

    def test_count_mismatch_reported(self) -> None:
        """A count that differs from the file's is reported with the file's path, both counts and the text."""
        plan = "@@@ FILE notes.md\n@@@ OLD 2\nthe old line\n@@@ NEW\nthe new line\n@@@ END\n"
        with repository({"notes.md": "the old line\n" * 3, "plan": plan}) as root, contextlib.chdir(root):
            printed = run(["check", "plan"]).printed
        self.assertIn("notes.md", printed)
        self.assertIn("the old line", printed)
        self.assertCountEqual(numbers(printed), [3, 2])

    def test_missing_file_reported(self) -> None:
        """A plan that names a file that does not exist is reported with the file's path and the status 1, without a
        traceback."""
        plan = "@@@ FILE nope.md\n@@@ OLD 1\nx\n@@@ NEW\ny\n@@@ END\n"
        with repository({"plan": plan}) as root, contextlib.chdir(root):
            done = run(["check", "plan"])
        self.assertEqual(done.status, 1)
        self.assertIn("nope.md", done.printed)

    def test_check_writes_nothing(self) -> None:
        with repository({"a.txt": b"first \\n line\nx x\n", "plan": PLAN.encode()}) as root, contextlib.chdir(root):
            self.assertEqual(run(["check", "plan"]).status, 0)
            self.assertEqual((root / "a.txt").read_bytes(), b"first \\n line\nx x\n")

    def test_diffs_and_summary(self) -> None:
        """check and apply show the unified diff of each file that the plan changes, then the number of files, in a
        summary that says whether they were changed."""
        diffs = [
            "--- a.txt\n+++ a.txt\n@@ -1,2 +1,2 @@\n-first\n+one\n second\n",
            "--- b.txt\n+++ b.txt\n@@ -1 +1 @@\n-x x\n+y y\n",
        ]
        with (
            repository({"a.txt": "first\nsecond\n", "b.txt": "x x\n", "plan": TWO_FILES}) as root,
            contextlib.chdir(root),
        ):
            checked = run(["check", "plan"]).printed
            applied = run(["apply", "plan"]).printed
        for printed in (checked, applied):
            for diff in diffs:
                self.assertIn(diff, printed)
            self.assertEqual(numbers(printed.splitlines()[-1]), [2])
        self.assertNotEqual(checked.splitlines()[-1], applied.splitlines()[-1])

    def test_diff_without_final_newline(self) -> None:
        """A last line without its newline is marked in the diff, as git marks it, rather than joined to the next."""
        marked = "--- a\n+++ a\n@@ -1 +1 @@\n-x\n\\ No newline at end of file\n+y\n\\ No newline at end of file\n"
        self.assertEqual(edit.diff("a", "x", "y"), marked)

    def test_malformed_plan(self) -> None:
        """A plan with a block out of place, or with a count that is not a number, is refused, naming the line."""
        with self.assertRaises(edit.PlanError):
            edit.parse_plan("@@@ OLD\nx\n@@@ NEW\ny\n@@@ END\n")
        with self.assertRaises(edit.PlanError):
            edit.parse_plan("@@@ FILE a\n@@@ OLD\nx\n@@@ END\n")
        with self.assertRaisesRegex(edit.PlanError, r"\bline 2\b"):
            edit.parse_plan("@@@ FILE a\n@@@ OLD x\nx\n@@@ NEW\ny\n@@@ END\n")

    def test_rename(self) -> None:
        """A rename lists its sites first, then replaces the whole word in code and in references, keeping each
        file's line endings."""
        source = b"val check = 1\n/** [[check]] */\nval checks = check + rechecked\n"
        renamed = b"val checkName = 1\n/** [[checkName]] */\nval checks = checkName + rechecked\n"
        with (
            repository({"a.scala": source, "b.scala": source.replace(b"\n", b"\r\n")}) as root,
            contextlib.chdir(root),
        ):
            self.assertEqual(run(["rename", "check", "checkName", "."]).status, 0)
            self.assertEqual((root / "a.scala").read_bytes(), source)
            self.assertEqual(run(["rename", "--apply", "check", "checkName", "."]).status, 0)
            self.assertEqual((root / "a.scala").read_bytes(), renamed)
            self.assertEqual((root / "b.scala").read_bytes(), renamed.replace(b"\n", b"\r\n"))

    def test_lf(self) -> None:
        """`lf` rewrites with LF line endings each text file under its PATHs that has CRLF ones, in whole or in part,
        and lists it, then the number of files rewritten; it leaves alone a file with LF ones, one for which
        .gitattributes sets CRLF ones, one that is not UTF-8, and one outside the PATHs."""
        files = {
            ".gitattributes": b"*.bat text eol=crlf\n",
            "src/whole.py": b"a = 1\r\nb = 2\r\n",
            "src/part.md": b"# A\r\n\nB\n",
            "src/lf.md": b"# A\n",
            "src/run.bat": b"@echo off\r\n",
            "src/latin.txt": b"caf\xe9\r\n",
            "out.md": b"# Out\r\n",
        }
        with repository(files) as root, contextlib.chdir(root):
            done = run(["lf", "src"])
            after = {path: (root / path).read_bytes() for path in files}
        self.assertEqual(done.status, 0)
        self.assertEqual(done.printed.splitlines()[:-1], ["src/part.md", "src/whole.py"])
        self.assertEqual(numbers(done.printed.splitlines()[-1]), [2])
        rewritten = {"src/whole.py", "src/part.md"}
        self.assertEqual(
            after,
            {
                path: content.replace(b"\r\n", b"\n") if path in rewritten else content
                for path, content in files.items()
            },
        )

    def test_lf_from_elsewhere(self) -> None:
        """`to_lf`, which `lf` runs, reads which files keep CRLF line endings in the .gitattributes of the repository
        whose files it rewrites, wherever the run's current folder is."""
        files = {".gitattributes": b"*.bat text eol=crlf\n", "run.bat": b"@echo off\r\n", "a.md": b"# A\r\n"}
        with repository(files) as root, tempfile.TemporaryDirectory() as elsewhere, contextlib.chdir(elsewhere):
            done = outcome(lambda: edit.to_lf(root, ["."]))
            after = {path: (root / path).read_bytes() for path in files}
        self.assertEqual(done.printed.splitlines()[:-1], ["a.md"])
        self.assertEqual(after, files | {"a.md": b"# A\n"})

    def test_rename_listing(self) -> None:
        """A rename lists each site of the word in the text files under its PATHs, by file and line, then the number
        of sites, in a summary that says whether they were renamed. It skips a file that is not UTF-8 and goes on
        with the next, and leaves alone a file outside the PATHs."""
        files = {
            "src/a.md": b"caf\xe9 check\n",
            "src/a.scala": b"val check = 1\nval other = 2\nval sum = check + rechecked\n",
            "c.scala": b"val check = 3\n",
        }
        sites = ["src/a.scala:1: val check = 1", "src/a.scala:3: val sum = check + rechecked"]
        with repository(files) as root, contextlib.chdir(root):
            listed = run(["rename", "check", "checkName", "src"]).printed.splitlines()
            renamed = run(["rename", "--apply", "check", "checkName", "src"]).printed.splitlines()
            self.assertEqual((root / "c.scala").read_bytes(), files["c.scala"])
        for printed in (listed, renamed):
            self.assertEqual(printed[:-1], sites)
            self.assertEqual(numbers(printed[-1]), [2])
        self.assertNotEqual(listed[-1], renamed[-1])

    def test_usage(self) -> None:
        """A command that edit.py does not know, or one that lacks an argument, prints the usage, the module's
        docstring, with the status 2."""
        commands: list[list[str]] = [
            [],
            ["check"],
            ["rename", "check", "checkName"],
            ["rename", "--apply", "check", "checkName"],
            ["undo", "plan"],
        ]
        for argv in commands:
            with self.subTest(argv=argv):
                self.assertEqual(run(argv), Run(status=2, printed=f"{edit.__doc__}\n"))


if __name__ == "__main__":
    unittest.main()
