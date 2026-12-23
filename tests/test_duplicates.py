"""Checks duplicates.py: runs written twice are found, once each, by their size in tokens or their length in lines."""

from __future__ import annotations

import contextlib
import io
import random
import unittest
from collections.abc import Mapping

from ouroboros import common, duplicates
from ouroboros.duplicates import Thresholds
from tests.scratch import repository

BODY = "a = first(1, 2)\nb = second(a, 3)\nc = third(b, a)\nreturn a + b + c\n"
"""Four lines of code of 30 tokens."""

TOKENS_ONLY = Thresholds(tokens=30, lines=0)
LINES_ONLY = Thresholds(tokens=0, lines=3)

LONG_ONE = "total = alpha(1) + beta(2) + gamma(3) + delta(4) + epsilon(5) + zeta(6) + eta(7)\n"
"""A line of 36 tokens, a run of the measure in tokens by itself."""

LONG_TWO = "count = theta(1) + iota(2) + kappa(3) + lambda_(4) + mu(5) + nu(6) + xi(7)\n"
"""Another line of 36 tokens."""


def found(files: Mapping[str, str], thresholds: Thresholds = TOKENS_ONLY) -> list[str]:
    """The duplicates that duplicates.py finds in `files`, each path with its text, in the order of the paths."""
    with repository(files) as root:
        return [str(duplicate) for duplicate in duplicates.duplicates(root, sorted(files), thresholds)]


class JudgedTest(unittest.TestCase):
    """The findings that JUDGED.md lists as judged acceptable."""

    def test_strict_leaves_judged_out(self) -> None:
        """--strict leaves out a repeated run that JUDGED.md lists by its hash; the hook's thresholds never do."""
        listed = f"- duplicates.py {common.digest(BODY)}: an idiom\n"
        files = {"a.py": "def f():\n" + BODY, "b.py": "def g():\n" + BODY, "lalima/JUDGED.md": listed}
        with repository(files) as root, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(duplicates.main(["--strict", str(root)]), 0)
            self.assertEqual(duplicates.main(["--min-tokens", "30", "--min-lines", "0", str(root)]), 1)


class CopiesTest(unittest.TestCase):
    """The runs in copies of shared files, each known by its stamp line."""

    def test_copies_left_out(self) -> None:
        """A run in two copies, or twice in one, is not reported; one between a copy and the project's own code is."""
        copy = "# copy of ouroboros's {}; edit it there. sha256:0123456789abcdef\n"
        first = copy.format("a.py") + "def f():\n" + BODY
        self.assertEqual(found({"a.py": first, "b.py": copy.format("b.py") + "def g():\n" + BODY}), [])
        self.assertEqual(found({"a.py": first + "def h():\n" + BODY}), [])
        reported = f"c.py:2: repeats the code at a.py:3 [{common.digest(BODY)}]: write it once, in one definition"
        self.assertEqual(found({"a.py": first, "c.py": "def g():\n" + BODY}), [reported])

    def test_colon_in_path(self) -> None:
        """A site is read as a path and a line number split at the last colon, since a path may hold a colon on
        POSIX systems."""
        copies = {"a:b.py", "c.py"}
        self.assertTrue(duplicates.copied(duplicates.Duplicate("c.py", 2, 4, "a:b.py:3"), copies))
        self.assertFalse(duplicates.copied(duplicates.Duplicate("c.py", 2, 4, "a:d.py:3"), copies))

    def test_languages_are_the_code(self) -> None:
        """The languages that duplicates.py reads are those whose files common.CODE counts as code, the two sources of
        that fact agreeing."""
        self.assertEqual(frozenset(duplicates.LANGUAGES), common.CODE)


class TokensTest(unittest.TestCase):
    """The measure in tokens."""

    def test_sizes(self) -> None:
        """A line's size counts words and runs of marks, and its blanks are collapsed."""
        lines = duplicates.lines_of(BODY, duplicates.LANGUAGES[".py"]).every
        self.assertEqual(sum(line.size for line in lines), 30)
        self.assertEqual(duplicates.collapsed("  x  =   1 "), "x = 1")
        self.assertEqual(duplicates.line_of(1, "# ------------------------").size, 2)

    def test_across_files(self) -> None:
        """A run written in two files is reported where it occurs again."""
        self.assertEqual(
            found({"a.py": "def f():\n" + BODY, "b.py": "def g():\n" + BODY}),
            [f"b.py:2: repeats the code at a.py:2 [{common.digest(BODY)}]: write it once, in one definition"],
        )

    def test_within_a_file(self) -> None:
        self.assertEqual(len(found({"a.py": "def f():\n" + BODY + "def g():\n" + BODY})), 1)

    def test_one_report_per_stretch(self) -> None:
        longer = BODY + "d = fourth(c, b, a)\ne = fifth(d, c, b)\n"
        self.assertEqual(len(found({"a.py": "def f():\n" + longer, "b.py": "def g():\n" + longer})), 1)

    def test_small_runs(self) -> None:
        self.assertEqual(found({"a.py": BODY, "b.py": BODY}, Thresholds(tokens=40, lines=0)), [])

    def test_one_long_line(self) -> None:
        self.assertEqual(len(found({"a.py": LONG_ONE, "b.py": "x = 0\n" + LONG_ONE})), 1)

    def test_adjacent_long_lines(self) -> None:
        """Two long lines, each a run by itself, repeated one after the other, are one stretch, reported once."""
        self.assertEqual(len(found({"a.py": LONG_ONE + LONG_TWO, "b.py": "x = 0\n" + LONG_ONE + LONG_TWO})), 1)

    def test_long_lines_apart(self) -> None:
        """Two long lines repeated with another line between them are two stretches, each reported."""
        self.assertEqual(len(found({"a.py": LONG_ONE + LONG_TWO, "b.py": LONG_ONE + "x = 0\n" + LONG_TWO})), 2)

    def test_comments_count_and_imports_do_not(self) -> None:
        """Comments count toward a run's size, and imports are left out."""
        comment = "# a long explanation, of the kind that should live in one place only, written twice by mistake\n"
        self.assertEqual(len(found({"a.py": comment, "b.py": comment}, Thresholds(tokens=15, lines=0))), 1)
        imports = "import os\nimport re\nimport sys\nfrom collections.abc import Mapping, Sequence, Iterable\n"
        self.assertEqual(found({"a.py": imports, "b.py": imports}, Thresholds(tokens=5, lines=0)), [])


class LinesTest(unittest.TestCase):
    """The measure in lines of code."""

    SCALA = "val a = f(1)\nval b = g(a)\nval c = h(b)\n"
    """Three short lines of Scala code, too few tokens for the measure in tokens."""

    def test_three_lines(self) -> None:
        self.assertEqual(len(found({"a.scala": self.SCALA, "b.scala": self.SCALA}, LINES_ONLY)), 1)
        self.assertEqual(found({"a.scala": self.SCALA, "b.scala": self.SCALA}), [])

    def test_comments_left_out(self) -> None:
        commented = "/* a comment\nspanning lines */\n" + self.SCALA.replace("\n", " // a remark\n", 2)
        self.assertEqual(len(found({"a.scala": self.SCALA, "b.scala": commented}, LINES_ONLY)), 1)
        self.assertEqual(found({"a.scala": self.SCALA, "b.scala": "/*\n" + self.SCALA + "*/\n"}, LINES_ONLY), [])

    def test_incidental_lines_left_out(self) -> None:
        """A method's parameters, fields marked `override`, and the names of a multi-line import are left out of the
        measure in lines."""
        parameters = "def p(\n  x: Int,\n  y: Int,\n  z: Int\n): Int = x\n"
        self.assertEqual(found({"a.scala": parameters, "b.scala": parameters.replace("p(", "q(")}, LINES_ONLY), [])
        marked = "case class P(\n  override val x: Int,\n  override val y: Int,\n  override val z: Int\n)\n"
        self.assertEqual(found({"a.scala": marked, "b.scala": marked.replace("P(", "Q(")}, LINES_ONLY), [])
        body = "trait P:\n  override val x: Int\n  override val y: Int\n  override val z: Int = 0\n"
        self.assertEqual(found({"a.scala": body, "b.scala": body.replace("P:", "Q:")}, LINES_ONLY), [])
        imports = "import a.{\n  B,\n  C,\n  D,\n}\n"
        self.assertEqual(found({"a.scala": imports, "b.scala": imports}, LINES_ONLY), [])

    def test_scala_heads(self) -> None:
        """The fields of a Scala class's head count in the measure in lines, so that two case classes that share three
        fields in a row are one run, whether the fields are on lines of their own or share a line, written with
        `val` or not, with or without a comma after the last, and with a default that spans lines. The head ends at
        the bracket that closes it, past the brackets that a default opens and closes within it, and a method's
        parameters after it are left out again."""
        heads = {
            "case class P(\n  x: Int,\n  y: Int,\n  z: Int,\n)\n": 1,
            "final class P[S] private[core] (\n  val x: Int,\n  val y: Int,\n  val z: Int\n) extends T:\n": 1,
            "enum E:\n  case P(\n    a: Int, b: Int,\n    c: Int,\n    d: Int,\n  )\n": 1,
            "case class P(\n  x: Int,\n  y: Seq[Int] = Seq(\n    1,\n  ),\n  z: Int,\n)\n": 1,
            "case class P(\n  x: Int,\n  y: Int,\n  override val z: Int,\n)\n": 0,
        }
        for text, runs in heads.items():
            with self.subTest(text=text):
                other = text.replace("P(", "Q(").replace("P[", "Q[")
                self.assertEqual(len(found({"a.scala": text, "b.scala": other}, LINES_ONLY)), runs)
        text = "case class P(\n  w: Seq[Int] = Seq(\n    1,\n  ),\n  x: Int,\n)\ndef f(\n  y: Int,\n): Int = y\n"
        code = [line.text for line in duplicates.lines_of(text, duplicates.LANGUAGES[".scala"]).code]
        self.assertEqual(code, ["case class P(", "w: Seq[Int] = Seq(", "1,", "x: Int,", "def f(", "): Int = y"])

    def test_fields_without_commas(self) -> None:
        """Fields declared without a comma after them, with a default that is a name or a literal or with none, count
        in the measure in lines in Python, so that two dataclasses that share three fields in a row are one run, but
        not two that share two. In Scala they count where marked `val`, as a trait's abstract fields. Decorators are
        left out in both languages, and a line of logic after a keyword and a colon is never left out."""
        decorator = "@dataclass(frozen=True)\n"
        fields = "    x: int\n    y: dict[str, int] | None = None\n    z: float = -0.5\n"
        dataclass = decorator + "class P:\n" + fields
        self.assertEqual(len(found({"a.py": dataclass, "b.py": dataclass.replace("P:", "Q:")}, LINES_ONLY)), 1)
        two = decorator + "class Q:\n" + fields.replace("z: float", "w: float")
        self.assertEqual(found({"a.py": dataclass, "b.py": two}, LINES_ONLY), [])
        other = decorator + "class P:\n    w: str\n"
        self.assertEqual(found({"a.py": dataclass + other, "b.py": other + decorator + other}, LINES_ONLY), [])
        scala = "trait P:\n  val x: Int\n  val y: Int\n  val z: List[Int]\n"
        self.assertEqual(len(found({"a.scala": scala, "b.scala": scala.replace("P:", "Q:")}, LINES_ONLY)), 1)
        logic = "try: first\nfinally: second\nelse: third\n"
        self.assertEqual(len(found({"a.py": logic, "b.py": logic}, LINES_ONLY)), 1)
        computed = "x: int = first(1)\ny: int = second(2)\nz: int = third(3)\n"
        self.assertEqual(len(found({"a.py": computed, "b.py": computed}, LINES_ONLY)), 1)

    def test_override_heads_left_out(self) -> None:
        """The head of an override, its body below, is left out of the measure in lines, but not another head, nor
        an override written on one line."""
        head = '  protected override def fields: Map[String, Int] =\n    Map(\n      "name" -> 1,\n'
        two = {"a.scala": head + '      "a" -> 2,\n', "b.scala": head + '      "b" -> 3,\n'}
        self.assertEqual(found(two, LINES_ONLY), [])
        plain = head.replace("protected override ", "")
        self.assertEqual(len(found({"a.scala": plain + '      "a" -> 2,\n', "b.scala": plain}, LINES_ONLY)), 1)
        line = "  override def size: Int = 1\n  val a = 2\n  val b = 3\n"
        self.assertEqual(len(found({"a.scala": line, "b.scala": line}, LINES_ONLY)), 1)

    def test_short_tail(self) -> None:
        """The lines left at a file's end, fewer than the measure's least, make no run."""
        tail = "val p = f(1)\nval q = g(2)\n"
        self.assertEqual(found({"a.scala": tail, "b.scala": "val r = h(0)\n" + tail}, LINES_ONLY), [])

    def test_import_ends(self) -> None:
        """An import whose names take several lines ends at the line that closes its bracket, in Python and in
        Scala, and the lines after it count."""
        python = duplicates.lines_of("from a import (\n    b,\n)\nx = 1\n", duplicates.LANGUAGES[".py"])
        scala = duplicates.lines_of("import a.{\n  B,\n}\nval x = 1\n", duplicates.LANGUAGES[".scala"])
        self.assertEqual([line.text for line in python.every], ["x = 1"])
        self.assertEqual([line.text for line in scala.every], ["val x = 1"])

    def test_both_measures_reported_once(self) -> None:
        both = Thresholds(tokens=30, lines=3)
        self.assertEqual(len(found({"a.py": "def f():\n" + BODY, "b.py": "def g():\n" + BODY}, both)), 1)


def scanned_by_model(
    line: str,
    language: duplicates.Language,
    open_span: duplicates.Delimiters | None,
) -> duplicates.Scanned:
    """`duplicates.scanned` computed one character at a time: outside a span, a line comment ends the code and a
    span's opening enters the span; inside a span, its closing leaves it; every other character outside a span is
    code."""
    kept = ""
    span = open_span
    position = 0
    while position < len(line):
        rest = line[position:]
        opened = next((each for each in language.spans if rest.startswith(each.opening)), None)
        if span is not None:
            leaving = rest.startswith(span.closing)
            position += len(span.closing) if leaving else 1
            span = None if leaving else span
        elif rest.startswith(language.line):
            break
        elif opened is not None:
            span = opened
            position += len(opened.opening)
        else:
            kept += line[position]
            position += 1
    return duplicates.Scanned(code=kept, open_span=span)


class ScannedTest(unittest.TestCase):
    """A line without its comments and multi-line strings."""

    def test_model(self) -> None:
        """`scanned` agrees with a model that reads one character at a time, on random lines of Python and of Scala
        made of code and of the marks that open and close comments and strings, whole or in part."""
        generator = random.Random(0)
        pieces = {".py": ["a", " ", "#", '"', '"""', "'''"], ".scala": ["a", " ", "/", "*", "//", "/*", "*/", '"""']}
        for extension, marks in pieces.items():
            language = duplicates.LANGUAGES[extension]
            for _ in range(500):
                line = "".join(generator.choice(marks) for _ in range(generator.randint(0, 8)))
                span = generator.choice([None, *language.spans])
                expected = scanned_by_model(line, language, span)
                self.assertEqual(duplicates.scanned(line, language, span), expected, f"{line!r} in {span}")


class MergedTest(unittest.TestCase):
    """The duplicates that overlap in one file, reported once."""

    def test_overlapping(self) -> None:
        """Two duplicates of one file that share a line are reported once, from the earlier one's start to the later
        one's end."""
        first = duplicates.Duplicate("a.py", 1, 3, "c.py:1")
        second = duplicates.Duplicate("a.py", 3, 5, "c.py:9")
        self.assertEqual(duplicates.merged([second, first]), [duplicates.Duplicate("a.py", 1, 5, "c.py:1")])


class OptionsTest(unittest.TestCase):
    """The options of the command line."""

    def test_options(self) -> None:
        """The options set the thresholds, and are removed from the arguments."""
        self.assertEqual(duplicates.thresholds_of([]), duplicates.HOOK)
        self.assertEqual(duplicates.thresholds_of(["--strict"]), duplicates.STRICT)
        arguments = ["--min-lines", "0", "folder"]
        self.assertEqual(duplicates.thresholds_of(arguments), Thresholds(tokens=duplicates.HOOK.tokens, lines=0))
        self.assertEqual(arguments, ["folder"])

    def test_option_without_number(self) -> None:
        """An option without a whole number after it prints the usage and exits with the status 2."""
        for arguments in (["--min-tokens"], ["--min-lines", "many"]):
            with contextlib.redirect_stdout(io.StringIO()) as printed, self.assertRaises(SystemExit) as stop:
                duplicates.thresholds_of(arguments)
            self.assertEqual(stop.exception.code, 2)
            self.assertEqual(printed.getvalue(), f"{duplicates.__doc__}\n")

    def test_threshold_of_one(self) -> None:
        """A threshold of 1 keeps its measure on: only 0 turns a measure off."""
        self.assertEqual(len(found({"a.py": "x\n", "b.py": "x\n"}, Thresholds(tokens=1, lines=0))), 1)
        line = "val a = f(1)\n"
        self.assertEqual(len(found({"a.scala": line, "b.scala": line}, Thresholds(tokens=0, lines=1))), 1)

    def test_summary(self) -> None:
        """The run ends with a summary that names the check and counts the runs repeated, its wording being a free
        choice."""
        with repository({"a.py": "x = 1\n"}) as root, contextlib.redirect_stdout(io.StringIO()) as printed:
            self.assertEqual(duplicates.main([str(root)]), 0)
        summary = printed.getvalue().splitlines()[-1].lower()
        for part in ("duplicates", ": 0 ", "runs repeated"):
            self.assertIn(part, summary)


if __name__ == "__main__":
    unittest.main()
