"""Checks docstrings.py: a missing docstring is caught where the rule requires one, and only there; each docstring on
a Scala override is listed, with the hash that leaves it out once JUDGED.md records it; and a run prints its findings
and fails if there is any."""

from __future__ import annotations

import contextlib
import io
import unittest
import warnings
from collections.abc import Mapping, Sequence

from ouroboros import common, docstrings
from tests.scratch import repository


def found_in(files: Mapping[str, str]) -> list[docstrings.Violation]:
    """The violations that docstrings.py finds in a repository of `files`, each path with its text."""
    with repository(files) as root:
        return docstrings.violations(root)


def messages(text: str) -> list[str]:
    """The messages of the violations that docstrings.py finds in a Python file of `text`."""
    return [violation.message for violation in found_in({"sample.py": text})]


def shown(words: str) -> str:
    """How the listing of a docstring on an override shows its words, `words`, after its place and its hash."""
    return str(docstrings.OverrideDocstring("o.scala", 2, words)).partition("]: ")[2]


def findings(lines: Sequence[str]) -> list[str]:
    """The findings among `lines`, the lines that a run of docstrings.py prints, each without the check's name: all
    but the last, which sums them up."""
    return [line.partition(": ")[2] for line in lines[:-1]]


class DocstringsTest(unittest.TestCase):
    """The rule on Python's docstrings: one test per case, and how a violation is reported."""

    def test_classes(self) -> None:
        """A class without docstring is reported, and one with a docstring is not."""
        self.assertEqual(messages("class C:\n    x = 1\n"), ["the class C has no docstring"])
        self.assertEqual(messages('class C:\n    """A class."""\n'), [])

    def test_fields(self) -> None:
        """A field is documented by a docstring after it or by its name in backticks in the class's docstring, a type
        parameter by the latter alone; one named there without backticks, or whose docstring follows another
        statement, is not. A type parameter forwarded as it is to a base, a `ClassVar`, a value without annotation and
        a method's variable need no documentation."""
        code = (
            "class C[A, B, T, *Ts](Base[T], Other[int, Seq[A]]):\n"
            '    """A class of `B` and `x`, with y and `zed`."""\n\n'
            "    x: int\n    y: int\n    z: int = 1\n"
            '    w: int\n    """A width."""\n'
            '    v: int\n    k = 1\n    """A constant."""\n'
            "    c: ClassVar[int] = 1\n    d: typing.ClassVar = 2\n\n"
            "    def f(self) -> None:\n        n: int = 1\n"
        )
        self.assertEqual(messages(code), ["the class C leaves without documentation: A, Ts, y, z, v"])
        both = ["the class D leaves without documentation: x", "the class D has no docstring"]
        self.assertEqual(messages("class D:\n    x: int\n"), both)

    def test_functions(self) -> None:
        """A function of more than three lines without docstring is reported, nested ones included."""
        long = "def f() -> int:\n    a = 1\n    b = 2\n    c = 3\n    return a + b + c\n"
        self.assertEqual(messages(long), ["f spans more than 3 lines and has no docstring"])
        nested = '"""A module."""\n\n\ndef g() -> None:\n    """G."""\n' + long.replace("\n", "\n    ").rstrip() + "\n"
        self.assertEqual(messages(nested), ["f spans more than 3 lines and has no docstring"])

    def test_short_functions(self) -> None:
        """A function of three lines or fewer needs no docstring: blank lines do not count, nor the code after it."""
        short = "def f() -> int:\n    a = 1\n\n    b = 2\n\n    return a + b\n\n\nx = f()\n"
        self.assertEqual(messages(short), [])

    def test_statements_over_lines(self) -> None:
        """Each line of a statement written over several lines counts, the body's last statement included."""
        spanning = "def f() -> int:\n    a = 1\n    return abs(\n        a,\n    )\n"
        self.assertEqual(messages(spanning), ["f spans more than 3 lines and has no docstring"])

    def test_located(self) -> None:
        """Each violation names its file and its line, and a file's violations come in the order of their lines, a
        nested definition's included."""
        text = (
            "def f() -> int:\n    class Inner:\n        x = 1\n    a = 1\n    return a\n\n\nclass Outer:\n    y = 2\n"
        )
        expected = [
            "sample.py:1: f spans more than 3 lines and has no docstring",
            "sample.py:2: the class Inner has no docstring",
            "sample.py:8: the class Outer has no docstring",
        ]
        self.assertEqual([str(violation) for violation in found_in({"sample.py": text})], expected)

    def test_unparsable(self) -> None:
        """A file that does not parse is one violation, which says so, at the line where Python finds the error, or at
        the file's first line where Python names none, as for a null byte."""
        files = {"null.py": "x = 1\ny = 2\nz = \0\n", "open.py": "x = 1\ny = 2\nz = f(\n"}
        heads = [str(violation).split(": ")[:2] for violation in found_in(files)]
        self.assertEqual(heads, [["null.py:1", "does not parse"], ["open.py:3", "does not parse"]])

    def test_warnings_name_the_file(self) -> None:
        """A warning that Python gives while it reads a file, such as one on an invalid escape sequence, names the
        file."""
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            found_in({"sample.py": 'x = "\\d"\n'})
        named = [warning.filename for warning in caught if issubclass(warning.category, SyntaxWarning)]
        self.assertEqual(named, ["sample.py"])


class OverridesTest(unittest.TestCase):
    """The docstrings on Scala definitions marked `override`, listed for a cleanup to judge."""

    def test_override_docstrings(self) -> None:
        """A docstring on a Scala definition marked `override`, annotations aside, is listed by its words alone; one on
        another definition is not, and one whose hash JUDGED.md lists is left out."""
        scala = (
            "trait T:\n  /**\n    * The contract.\n    */\n  def f: Int\n"
            "object O extends T:\n  /**\n    * One case,\n    * narrowed.\n    */\n"
            "  @inline\n  override def f: Int = 1\n"
            "  /** Not an override. */\n  def g: Int = 2\n"
        )
        with repository({"o.scala": scala}) as root:
            found = docstrings.override_docstrings(root)
            self.assertEqual([(docstring.line, docstring.text) for docstring in found], [(7, "One case, narrowed.")])
            judgment = f"- docstrings.py {common.digest('One case, narrowed.')}: it narrows the contract\n"
            (root / common.JUDGED).write_text(judgment, newline="\n")
            self.assertEqual(docstrings.unjudged(root, found), [])
            self.assertEqual(docstrings.hashes(root), {common.digest("One case, narrowed.")})

    def test_bounds(self) -> None:
        """A docstring opens at a line that starts with `/**`, a comment opened by `/*` alone being none, and closes
        at the first line that ends with `*/`, maybe the same, whose docstring is listed by its words alone. It is on
        an override if the line of code right after it opens one, and on none if no code follows it."""
        scala = (
            "object O extends T:\n"
            "  /** One case. */\n"
            "  override def a: Int = 1\n"
            "  def b: Int = 2\n"
            "  /* A comment, not a docstring. */\n"
            "  override def c: Int = 3\n"
            "  /** Before no code. */\n"
        )
        listed = docstrings.override_docstrings_in("o.scala", scala)
        self.assertEqual(listed, [docstrings.OverrideDocstring("o.scala", 2, "One case.")])

    def test_excerpt(self) -> None:
        """A docstring on an override is listed by its words, whole up to `EXCERPT` characters, and beyond, by their
        first `EXCERPT` characters and a mark of the cut, whose wording is free."""
        words = "a" * docstrings.EXCERPT
        self.assertEqual(shown(words), words)
        cut = shown(words + "z")
        self.assertTrue(cut.startswith(words))
        self.assertNotIn("z", cut)
        self.assertNotEqual(cut, words)


class MainTest(unittest.TestCase):
    """A run of docstrings.py: what it prints, and its exit status."""

    def printed(self, argv: Sequence[str], status: int) -> list[str]:
        """The lines that docstrings.py prints when run with `argv`, checked to end with the exit status `status`."""
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(docstrings.main(argv), status)
        return output.getvalue().splitlines()

    def assert_summary(self, lines: Sequence[str], count: int, noun: str) -> None:
        """Checks that each of `lines` opens with the check's name, and that the last counts `count` findings, which
        it calls `noun`, the wording and the case of the letters being free."""
        for line in lines:
            self.assertIn("docstrings", line.partition(": ")[0].lower())
        number, _, called = lines[-1].partition(": ")[2].partition(" ")
        self.assertEqual(number, str(count))
        self.assertIn(noun, called.lower())

    def test_main(self) -> None:
        """A run prints each violation, then their number, and fails if there is any; with --overrides, it lists
        instead each docstring on an override, with the hash that, recorded in JUDGED.md, leaves it out."""
        scala = "object O extends T:\n  /** One case. */\n  override def f: Int = 1\n"
        with repository({"a.py": "class C:\n    x = 1\n", "o.scala": scala}) as root:
            checked = self.printed([str(root)], status=1)
            self.assert_summary(checked, 1, "violations")
            self.assertEqual(findings(checked), ["a.py:1: the class C has no docstring"])
            listing = self.printed(["--overrides", str(root)], status=1)
            self.assert_summary(listing, 1, "docstrings on overrides")
            place, _, rest = findings(listing)[0].partition(" [")
            digest, _, words = rest.partition("]: ")
            self.assertEqual([place, words], ["o.scala:2", "One case."])
            (root / common.JUDGED).write_text(f"- docstrings.py {digest}: it narrows the contract\n", newline="\n")
            self.assert_summary(self.printed(["--overrides", str(root)], status=0), 0, "docstrings on overrides")


if __name__ == "__main__":
    unittest.main()
