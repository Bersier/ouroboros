"""Checks conventions.py: a tuple of fixed length in a signature is caught, but one of type parameters alone, one of
any length, and one inside a body are not; a class derived from NamedTuple is caught; and a run prints its findings
and fails if there is any."""

from __future__ import annotations

import contextlib
import io
import unittest
from collections.abc import Mapping

from ouroboros import common, conventions
from tests.scratch import Run, repository


def found_in(files: Mapping[str, str]) -> list[common.Violation]:
    """The violations that conventions.py finds in a repository of `files`, each path with its text."""
    with repository(files) as root:
        return conventions.violations(root)


def lines(text: str) -> list[int]:
    """The lines of the violations that conventions.py finds in a Python file of `text`."""
    return [violation.line for violation in found_in({"sample.py": text})]


def printed(text: str) -> list[str]:
    """The violations that conventions.py finds in a Python file of `text`, named sample.py, each as it is printed,
    with its file, its line and its message."""
    return [str(violation) for violation in found_in({"sample.py": text})]


def tuples_at(*numbers: int) -> list[str]:
    """The violations of a tuple in a signature at the lines `numbers` of the file sample.py, as they are printed."""
    return [f"sample.py:{number}: {conventions.TUPLE}" for number in numbers]


class ConventionsTest(unittest.TestCase):
    """One test per rule of the check."""

    def test_signatures(self) -> None:
        """A tuple of fixed length is caught in a parameter, a result, a field, a type alias, a quoted annotation, a
        string within an annotation and a nested type, written `tuple` or `typing.Tuple`, one of a single component
        and one ending with a constant other than `...` included, with one violation per line, which names the
        file."""
        text = """\
import typing
def f(pair: tuple[int, str]) -> None: ...
def g() -> list[tuple[str, int]]: ...
class Box:
    corners: tuple[int, int]
type Pair = tuple[int, int]
def h(pair: "tuple[int, int]") -> None: ...
def k(pairs: dict[str, typing.Tuple[int, int]]) -> None: ...
def m(one: tuple[int], two: tuple[int, int]) -> tuple[int, int]: ...
def n(one: tuple[int]) -> None: ...
def p(one: typing.Tuple[int]) -> None: ...
def q(pairs: list["tuple[int, int]"]) -> None: ...
def r(pair: tuple[int, None]) -> None: ...
"""
        self.assertEqual(printed(text), tuples_at(2, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13))

    def test_nested(self) -> None:
        """A tuple is caught in the signature of a function nested in a function, of a method, of a field declared
        under a condition in a class's body, and of a function defined in an `except` handler or a `match` case,
        each violation naming the file; a type parameter of the outer function counts in the nested one."""
        text = """\
def outer[A](a: A) -> None:
    def inner(pair: tuple[int, int], same: tuple[A, A]) -> None: ...
class Box:
    def corner(self) -> tuple[int, int]: ...
    if True:
        corners: tuple[int, int]
try:
    pass
except ValueError:
    def handled(pair: tuple[int, int]) -> None: ...
match 1:
    case 1:
        def matched(pair: tuple[int, int]) -> None: ...
"""
        self.assertEqual(printed(text), tuples_at(2, 4, 6, 10, 13))

    def test_allowed(self) -> None:
        """A tuple of type parameters alone is allowed, whether the function, a class that holds it, a `type`
        statement or a module-level TypeVar declares them, and written `tuple` or `typing.Tuple`; so are a tuple of
        any length, by either spelling, an empty one, a tuple in a local annotation, in a value or at the module's top
        level, a function's type, and a function without annotations."""
        text = """\
import typing
from collections.abc import Callable
from typing import TypeVar
T = TypeVar("T")
def unzip[A, B](pairs: list[typing.Tuple[A, B]]) -> typing.Tuple[int, ...]: ...
def plain(x): ...
def zip_[A, B](a: list[A], b: list[B]) -> list[tuple[A, B]]: ...
class Pairing[A]:
    def pair[B](self, b: B) -> tuple[A, B]: ...
    def twice(self, a: A) -> tuple[A, A]: ...
type Both[C, D] = tuple[C, D]
def swap(pair: tuple[T, T]) -> tuple[T, T]: ...
def many(numbers: tuple[int, ...], nothing: tuple[()]) -> Callable[[int, str], int]:
    local: tuple[int, int] = (1, 2)
    return lambda a, b: local[0]
TOP: tuple[int, int] = (1, 2)
"""
        self.assertEqual(lines(text), [])

    def test_type_parameter_out_of_scope(self) -> None:
        """A type parameter counts only within the definition that declares it, and a fixed component beside type
        parameters is caught, as in `zipWithIndex`."""
        text = """\
def first[A](a: A) -> A: ...
def second(pair: tuple[A, A]) -> None: ...
def indexed[A](values: list[A]) -> list[tuple[A, int]]: ...
"""
        self.assertEqual(lines(text), [2, 3])

    def test_named_tuple(self) -> None:
        """A class derived from NamedTuple, by either spelling, is caught, the violation naming the file."""
        text = (
            "import typing\nfrom typing import NamedTuple\nclass P(NamedTuple): ...\nclass Q(typing.NamedTuple): ...\n"
        )
        self.assertEqual(printed(text), [f"sample.py:{line}: {conventions.NAMED_TUPLE}" for line in (3, 4)])

    def test_unparsable(self) -> None:
        """A file that does not parse is a violation of that file, at the line where parsing stops."""
        [violation] = found_in({"sample.py": "x = 1\ndef f(:\n"})
        self.assertEqual([violation.path, violation.line], ["sample.py", 2])
        self.assertIn("does not parse", violation.message)

    def test_run(self) -> None:
        """A run reads the Python files that git lists, prints each violation with its file and line, then their
        number, and fails if there is any; a repository without one passes."""
        files = {"a.py": "def f(pair: tuple[int, int]) -> None: ...\n", "b.txt": "tuple[int, int]\n"}
        for given, status, last in ((files, 1, "1 violations"), ({"a.py": "x = 1\n"}, 0, "0 violations")):
            run = conventions_run(given)
            self.assertEqual(run.status, status)
            self.assertTrue(run.printed.endswith(f"Conventions: {last}\n"), run.printed)
        self.assertIn("Conventions: a.py:1: a tuple in a signature", conventions_run(files).printed)


MEASURED = '''\
def outer(values: list[int]) -> int:
    """A docstring, which does not count."""
    total = sum(
        values,
    )
    if total > 1:
        total += 1
    elif total < 0:
        total -= 1
    else:
        if total == 0:
            total = 1
    if total > 5:
        total -= 5
    elif total > 3:
        total -= 3
    try:
        total //= 2
    except ZeroDivisionError:
        pass
    else:
        total += 2
    finally:
        total += 0
    for value in values:
        total += value
    else:
        total += 1
    with open("f") as file:
        total += len(file.read())

    def inner() -> int:
        return 1

    match total:
        case 0:
            return inner()
        case _:
            total += 1
            return total
'''
"""A function whose logical lines a reader counts, each block's opening line and statements: 1 for the call over
three lines; 7 for the first `if`, its `elif` and its `else`, with their 3 statements and the `if` nested in the
`else`; 4 for the second `if` and its `elif`, with their 2 statements; 8 for the `try`, the `except`, the `else` and
the `finally`, with their 4 statements; 4 for the `for` and its `else`, with their 2 statements; 2 for the `with` and
its statement; 1 for the nested function; and 1 for the `match`: 28 in all. The nested function has 1, and the cases
1 and 2."""


def plain(count: int) -> str:
    """A function of `count` statements of one line each."""
    return "def f() -> None:\n" + "".join(f"    x{n} = {n}\n" for n in range(count))


class LengthTest(unittest.TestCase):
    """The hard cap on a body's logical lines, and the listing of the bodies over the soft cap."""

    def test_measure(self) -> None:
        """Each body is measured as a reader counts its logical lines, a nested function and each case apart."""
        with repository({"sample.py": MEASURED}) as root:
            tree = conventions.parsed(root, "sample.py")
            assert not isinstance(tree, common.Violation)
            found = conventions.bodies_in("sample.py", MEASURED, tree)
        counts = [(body.line, body.name, body.count) for body in found]
        cases = [(36, "a case of a match", 1), (38, "a case of a match", 2)]
        self.assertEqual(counts, [(1, "outer", 28), (32, "inner", 1), *cases])

    def test_hard_cap(self) -> None:
        """A body of 26 logical lines is refused at its first line, and one of 25 is not."""
        self.assertEqual(lines(plain(25)), [])
        self.assertEqual(printed(plain(26)), [f"sample.py:1: {conventions.long_message(26)}"])

    def test_long(self) -> None:
        """A body over the soft cap is listed with the hash of its text, until JUDGED.md lists that hash under
        conventions.py; one at the soft cap is not listed, nor one over it in a copy of a shared file."""
        copy = "# copy of ouroboros's c.py; edit it there. sha256:0123456789abcdef\n" + plain(16)
        files = {"a.py": plain(16), "b.py": plain(15), "c.py": copy}
        with repository(files) as root:
            [body] = conventions.long_bodies(root)
            text = plain(16).rstrip("\n")
            self.assertEqual(str(body), f"a.py:1 [{common.exact_digest(text)}]: f, 16 logical lines")
            (root / "lalima/JUDGED.md").write_text(
                f"- conventions.py {common.exact_digest(text)}: a list of steps\n", newline="\n"
            )
            self.assertEqual(conventions.unjudged(root, conventions.long_bodies(root)), [])
            numbers = {common.digest(line.text) for line in conventions.numbers(root)}
            self.assertEqual(conventions.hashes(root), {common.exact_digest(text), *numbers})
        run = conventions_run(files, "--long")
        self.assertEqual(run.status, 1)
        self.assertTrue(run.printed.endswith("Conventions: 1 long bodies not judged acceptable\n"))


class CastsTest(unittest.TestCase):
    """The listing of the Scala code's casts, for a cleanup."""

    def test_casts(self) -> None:
        """Each line that casts outside its strings and comments is listed, with the hash of its trimmed text, until
        JUDGED.md lists that hash under conventions.py; a cast named in a string or a comment, a comment of a line
        that holds two, or in a Python file, is not listed."""
        scala = """\
object A:
  val a = x.asInstanceOf[Int] // the guard above tested it
  val b = "asInstanceOf" + y // asInstanceOf
  val c = z.asInstanceOf[String] + "//" + w // a string
  /**
    * Never x.asInstanceOf[Int].
    */
  val d = 1 // not x.asInstanceOf[Int] // twice
"""
        files = {"a.scala": scala, "b.py": "x.asInstanceOf[Int]\n"}
        with repository(files) as root:
            found = conventions.casts(root)
            self.assertEqual([cast.line for cast in found], [2, 4])
            line = "val a = x.asInstanceOf[Int] // the guard above tested it"
            self.assertEqual(str(found[0]), f"a.scala:2 [{common.digest(line)}]: {line}")
            (root / "lalima/JUDGED.md").write_text(
                f"- conventions.py {common.digest(line)}: the guard tests it\n", newline="\n"
            )
            self.assertEqual([cast.line for cast in conventions.unjudged(root, conventions.casts(root))], [4])
            self.assertEqual(conventions.hashes(root), {common.digest(cast.text) for cast in found})
        run = conventions_run(files, "--casts")
        self.assertEqual(run.status, 1)
        self.assertTrue(run.printed.endswith("Conventions: 2 casts not judged acceptable\n"))


class NumbersTest(unittest.TestCase):
    """The listing of the numbers in the code, for a cleanup."""

    def test_numbers(self) -> None:
        """Each line of Python or Scala code that has a number other than 0, 1, 2 and 3 is listed once, with the hash
        of its trimmed text, until JUDGED.md lists that hash. A number in a string or a comment, a digit of a name, a
        test, a copy of a shared file and a file that does not parse give none."""
        python = 'a = 1.5 * 40\nb = [0, 1, 2.0, 3, True]\nc = "7" + x8  # 9\nif c:\n    d = -0.5\n'
        scala = '''\
object A:
  val a = 1.5 * 40 // 5
  val b = x7 + 2L * 3.0 - pair._11
  val c = "8" + '"' + 1e-9 + '"'
  val d = "src/**" + 0xFF + s"${y * 6}"
  /**
    * At most 10.
    */
  val e = """
    20 "
  """ + 100_000.toString
'''
        files = {
            "a.py": python,
            "b.scala": scala,
            "c.py": "# copy of ouroboros's c.py; edit it there. sha256:0123456789abcdef\n" + python,
            "d.py": "a = (40\n",
            "src/test/scala/e.scala": scala,
            "tests/f.py": python,
        }
        with repository(files) as root:
            found = conventions.numbers(root)
            places = [("a.py", 1), ("a.py", 5), *(("b.scala", line) for line in (2, 4, 5, 11))]
            self.assertEqual([(line.path, line.line) for line in found], places)
            self.assertEqual(str(found[1]), f"a.py:5 [{common.digest('d = -0.5')}]: d = -0.5")
            judged = f"- conventions.py {common.digest('d = -0.5')}: its line shows why\n"
            (root / "lalima/JUDGED.md").write_text(judged, newline="\n")
            self.assertEqual(len(conventions.unjudged(root, found)), len(found) - 1)
            self.assertLessEqual({common.digest(line.text) for line in found}, conventions.hashes(root))
        run = conventions_run(files, "--numbers")
        self.assertEqual(run.status, 1)
        self.assertTrue(run.printed.endswith("Conventions: 6 lines with a number not judged acceptable\n"))


def conventions_run(files: Mapping[str, str], *flags: str) -> Run:
    """What a run of conventions.py with `flags` returns and prints over a repository of `files`."""
    printed = io.StringIO()
    with repository(files) as root, contextlib.redirect_stdout(printed):
        status = conventions.main([*flags, str(root)])
    return Run(status, printed.getvalue())


if __name__ == "__main__":
    unittest.main()
