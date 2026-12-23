"""Checks names.py: the names that it reads in Python and in Scala code, which of them it lists after a cleanup, and
the line that records a cleanup's judgment."""

from __future__ import annotations

import ast
import pathlib
import subprocess
import symtable
import unittest
from collections.abc import Iterable, Iterator

from ouroboros import common, names
from tests.scratch import commit, outcome, repository

TESTS = pathlib.Path(__file__).parent
"""The folder of the tests, whose code the test against a model reads: it holds every way of binding a name that the
tools' code has, and mutmut, which rewrites the tools, leaves it as it is."""

SCALA = """\
package shapes

object Shapes:
  val margin = 1 // val hidden = 2
  /** def hidden(x: Int): Int */
  final case class Box[T](
    width: Int,
    private val inner: Map[String, (Int, Int)],
  )(using scale: Scale[T]):
    def volume(depth: Int, by: (x: Int) => Int = y => y): Int =
      val total = width * depth
      var text = "val hidden = 3"
      def grown(more: Int) = total + more
      items.map: item =>
        item.fold(0)((sum, next) => sum + next)
    override def toString: String =
      val shown = s"$width"
      shown
  enum Side:
    case Low, High
    case Turned(angle: Int)
  def name(side: Side): String = side match
    case Side.Low => "low"
    case other => for part <- other.parts yield part
"""
"""Scala code with each kind of definition that names.py reads, and with what it leaves out."""


def bare(qualified: str, binds: Iterable[str]) -> names.Definition:
    """A definition of which only its name, `qualified`, and the names that it `binds`, in no order, are compared."""
    return names.Definition("", 0, qualified, True, tuple(sorted(binds)))


NAMELESS = ("<lambda>", "<genexpr>", "<listcomp>", "<setcomp>", "<dictcomp>")
"""The names that Python gives the scopes of function literals and of comprehensions."""


def symbols(table: symtable.SymbolTable) -> set[str]:
    """The names that the scope `table` binds by Python's own symbol table, those of its comprehensions and of its
    function literals included, and those of the functions and classes defined in it left out."""
    own = {
        symbol.get_name()
        for symbol in table.get_symbols()
        if symbol.is_type_parameter() or ((symbol.is_parameter() or symbol.is_assigned()) and not symbol.is_namespace())
    }
    for child in table.get_children():
        if child.get_name() in NAMELESS:
            own |= symbols(child)
    return {name for name in own if not name.startswith(".") and not names.FIXED.fullmatch(name)}


def modeled(table: symtable.SymbolTable, around: tuple[str, ...] = ()) -> Iterator[names.Definition]:
    """Each function and class within `table`, its name qualified by `around`, with the names that it binds by Python's
    own symbol table; the scope of a definition's type parameters is one with the definition's."""
    for child in table.get_children():
        inside = (*around, child.get_name())
        match child.get_type().value:
            case "type parameters":
                [definition] = [inner for inner in child.get_children() if inner.get_name() == child.get_name()]
                yield bare(".".join(inside), symbols(definition) | symbols(child))
                yield from modeled(definition, inside)
            case "function" | "class" if child.get_name() not in NAMELESS:
                yield bare(".".join(inside), symbols(child))
                yield from modeled(child, inside)
            case _:
                yield from modeled(child, around)


class PythonNamesTest(unittest.TestCase):
    """The names read in Python code."""

    def test_against_symbol_tables(self) -> None:
        """On every file of the tests, the functions and classes read, with the names that each binds, are
        those of Python's own symbol tables, and so are the names that the module itself binds. An import without `as`
        binds a name of another module's choice, which the symbol table counts as imported, not as assigned."""
        for path in TESTS.glob("*.py"):
            text = path.read_text()
            table = symtable.symtable(text, path.name, "exec")
            constants = symbols(table)
            read = list(names.python_definitions(path.name, ast.parse(text)))
            self.assertEqual({one.qualified for one in read if one.qualified in constants}, constants, path.name)
            found = {bare(one.qualified, one.binds) for one in read if one.qualified not in constants}
            self.assertEqual(found, set(modeled(table)), path.name)

    def test_bindings(self) -> None:
        """Each way of binding a name counts, once each, in order; a name that Python or its custom fixes does not, and
        neither does a method's fixed name, whose own names do; a constant of the module is a definition."""
        text = (
            "import numpy as np\n"
            "MARGIN: int = 1\n"
            "class Box[T]:\n"
            "    width: int\n"
            "    def __str__(self) -> str:\n"
            "        shown = self.width\n"
            "        return str(shown)\n"
            "def read(path, *lines, depth=0, **options):\n"
            "    with open(path) as file:\n"
            "        for number, _ in enumerate(file):\n"
            "            if (size := number) and [one for one in lines]:\n"
            "                number = size\n"
            "    match options:\n"
            "        case {'a': [first, *others], **rest} as whole:\n"
            "            pass\n"
            "    try:\n"
            "        return lambda cut: cut\n"
            "    except OSError as error:\n"
            "        raise error\n"
        )
        found = [(one.qualified, one.chosen, one.binds) for one in names.definitions("a.py", text)]
        read = (
            *("path", "lines", "depth", "options", "file", "number", "size", "one", "whole", "first", "others", "rest"),
            *("cut", "error"),
        )
        self.assertEqual(sorted(found[-1][2]), sorted(read))
        self.assertEqual(
            found[:-1],
            [("MARGIN", True, ()), ("Box", True, ("width", "T")), ("Box.__str__", False, ("shown",))],
        )

    def test_unreadable(self) -> None:
        """A file that does not parse, and a copy of a shared file, have no name to judge."""
        self.assertEqual(names.definitions("a.py", "def f(:\n"), [])
        stamp = "# copy of ouroboros's a.py; edit it there. sha256:0123456789abcdef\n"
        self.assertEqual(names.definitions("a.py", stamp + "def f(x): pass\n"), [])


class ScalaNamesTest(unittest.TestCase):
    """The names read in Scala code."""

    def test_definitions(self) -> None:
        """Each definition is read with its line, its name in those around it, and the names that it binds: its
        parameters, in one list or several, on one line or several, its local values, and the names of its function
        literals and of its `for`, even after a pattern's arrow. A name in a comment, in a string, in a type or in a
        pattern is not read, and neither are the name and the parameters of an override."""
        expected = [
            (3, "Shapes", True, ()),
            (4, "Shapes.margin", True, ()),
            (6, "Shapes.Box", True, ("width", "inner", "scale")),
            (10, "Shapes.Box.volume", True, ("depth", "by", "y", "total", "text", "item", "sum", "next")),
            (13, "Shapes.Box.volume.grown", True, ("more",)),
            (16, "Shapes.Box.toString", False, ("shown",)),
            (19, "Shapes.Side", True, ()),
            (20, "Shapes.Side.Low", True, ()),
            (20, "Shapes.Side.High", True, ()),
            (21, "Shapes.Side.Turned", True, ("angle",)),
            (22, "Shapes.name", True, ("side", "part")),
        ]
        found = names.definitions("shapes.scala", SCALA)
        self.assertEqual(found, [names.Definition("shapes.scala", *one) for one in expected])


class ListingTest(unittest.TestCase):
    """What the listing holds, and what it leaves out."""

    def test_plurals(self) -> None:
        """A name that ends as a plural is shown with its type where the code declares it a number: a parameter, a
        field, a local value, a constant, or a definition by its result. It is shown alone where the type is another,
        or is not declared, and so is a singular that ends in s."""
        python = (
            "LINES: int = 3\n"
            "class Box:\n"
            "    sides: int\n"
            "    names: list[int]\n"
            "def f(passes: int, seconds: float, axis: int, loss: float, radius: float, items: str, rounds=1):\n"
            "    steps: int = 2\n"
            "def turns() -> int:\n"
            "    def names() -> str: pass\n"
            "    async def loops() -> float: pass\n"
        )
        scala = (
            "final case class Grid(levels: Int, cells: Map[Int, Int], axis: Int)(using rounds: Long):\n"
            "  val loops: Int = 2\n"
            "  def tiers(parts: Double, by: (steps: Int) => Int): Int =\n"
            "    val branches: Int = 3\n"
            "    val leaves = 4\n"
            "    branches\n"
        )
        listed = [
            str(gain)
            for path, text in {"a.py": python, "b.scala": scala}.items()
            for gain in names.gains(names.definitions(path, text), [])
        ]
        expected = [
            "a.py:1: LINES: int",
            "a.py:2: Box, with sides: int, names",
            "a.py:5: f, with passes: int, seconds: float, axis, loss, radius, items, rounds, steps: int",
            "a.py:7: turns: int",
            "a.py:8: turns.names",
            "a.py:9: turns.loops: float",
            "b.scala:1: Grid, with levels: Int, cells, axis, rounds: Long",
            "b.scala:2: Grid.loops: Int",
            "b.scala:3: Grid.tiers: Int, with parts: Double, by, branches: Int, leaves",
        ]
        self.assertEqual(listed, expected)

    def test_gains(self) -> None:
        """A definition whose name is new is listed with every name that it binds, and one that was there with its new
        names alone. One moved to another file or line, or that lost a name, is not listed, nor is a new definition
        whose own name is not chosen and that binds nothing."""
        judged = [names.Definition("a.py", 1, "f", True, ("x", "y")), names.Definition("a.py", 5, "g", True, ())]
        now = [
            names.Definition("b.py", 9, "f", True, ("y", "z")),
            names.Definition("a.py", 5, "g", True, ()),
            names.Definition("a.py", 7, "h", True, ("x",)),
            names.Definition("a.py", 8, "k", True, ()),
            names.Definition("a.py", 9, "A.__str__", False, ()),
            names.Definition("a.py", 9, "B.__str__", False, ("shown",)),
        ]
        listed = [str(gain) for gain in names.gains(now, judged)]
        self.assertEqual(listed, ["b.py:9: z, in f", "a.py:7: h, with x", "a.py:8: k", "a.py:9: shown, in B.__str__"])
        self.assertEqual(names.gains(judged, judged), [])

    def test_judged_commit(self) -> None:
        """Without a record, every name is listed, and the run ends with the line that records the last commit. Once
        JUDGED.md has it, only what the code gained since that commit is listed, records and copies of shared files
        aside; and once it names a commit that the repository lacks, every name again."""
        settings = '[tool.ouroboros]\nrecords = ["old/**"]\n'
        files = {"a.py": "def f(x): pass\n", "old/b.py": "def g(y): pass\n", "pyproject.toml": settings}
        with repository(files) as root:
            before = outcome(lambda: names.main([str(root)]))
            self.assertEqual((before.result, len(before.printed.splitlines())), (1, 2), "no commit to record yet")
            commit(root)
            printed = outcome(lambda: names.main([str(root)])).printed.splitlines()
            self.assertEqual(printed[0], "Names: a.py:1: f, with x")
            head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, check=True).stdout
            self.assertEqual(
                printed[-1], f"- names.py {head.decode()[:12]}: every name in the code of this commit is judged"
            )
            (root / common.JUDGED).write_text(f"# JUDGED\n\n{printed[-1]}\n", newline="\n")
            self.assertEqual(outcome(lambda: names.main([str(root)])).result, 0)
            (root / "a.py").write_text("def f(x, z): pass\n", newline="\n")
            (root / "c.scala").write_text("def h(w: Int) = w\n", newline="\n")
            commit(root)
            self.assertEqual([str(gain) for gain in names.listing(root)], ["a.py:1: z, in f", "c.scala:1: h, with w"])
            (root / common.JUDGED).write_text("- names.py 0123456789ab: gone\n", newline="\n")
            self.assertEqual(
                [str(gain) for gain in names.listing(root)], ["a.py:1: f, with x, z", "c.scala:1: h, with w"]
            )


if __name__ == "__main__":
    unittest.main()
