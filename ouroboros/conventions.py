"""Checks the rules of CONVENTIONS.md, "Python", that a program can decide and that neither ruff, pyright nor
docstrings.py checks, and lists for a cleanup to judge the casts of the Scala code, the long bodies of the Python code
and the numbers in the code of both languages.

    py -3.15 -m ouroboros.conventions [FOLDER]
    py -3.15 -m ouroboros.conventions --casts [FOLDER]
    py -3.15 -m ouroboros.conventions --long [FOLDER]
    py -3.15 -m ouroboros.conventions --numbers [FOLDER]

FOLDER is the repository's root, the current folder by default; the files read are the Python files that git tracks,
or would track, but the records that the project's pyproject.toml lists (common.records). The rules are those of
"Python", "Types", on values that belong together, and the hard cap of "All code", "Length":

- no tuple of fixed length, such as `tuple[str, int]`, in a signature: the annotation of a function's parameter or
  result, of a class's field, or a type alias of a `type` statement. A tuple whose every component is a type
  parameter is allowed, as the result `list[tuple[A, B]]` of a generic `zip[A, B]`, since it means no more than its
  positions. So is a tuple of any length, `tuple[int, ...]`, which is a sequence, and a tuple inside a body, as in a
  local variable's annotation or in a value;
- no class derived from `NamedTuple`;
- no body of more than `HARD_CAP` logical lines, a function's or a case's of a `match`.

A type parameter is one that the function, or a class or function that holds it, declares in brackets, as in
`def zip[A, B]`, or a name that the module binds to a `TypeVar` at its top level. An annotation written as a string
is read as the expression that it holds. Each violation is printed with its file and line, and the run fails if
there is any; a file that does not parse is one.

A body's logical lines are its statements, at every depth, each counted once however many lines it spans, with each
`else`, `except` and `finally` that opens a block; a function's docstring does not count. A function or class
defined in the body, and a `match`, count as one statement each, since each nested function and each case of a
`match` is measured as a body of its own.

With --casts, it lists instead each line of the Scala code that casts, by `asInstanceOf` outside strings and
comments, that JUDGED.md does not list as judged acceptable, with the hash to record there. CONVENTIONS.md, "Scala",
"Types", makes a cast rare, with a `//` comment on its line saying why it holds, which the scanner requires. Whether
the comment shows that the cast holds, and that no pattern could replace it, a program cannot tell, so each line is
judged once, until its text changes.

With --long, it lists instead each body of the Python code of more than `SOFT_CAP` logical lines that JUDGED.md
does not list, with the hash of its text, every character counting, to record there. A body in a copy of a shared
file, known by its stamp line, is not listed, since Ouroboros checks its source. The Scala code's long bodies are
listed by the scanner, `ouroboros.ConventionsCheck --long`.

With --numbers, it lists instead each line of the Python and Scala code that has a number other than 0, 1, 2 and 3
outside strings and comments, and that JUDGED.md does not list, with the hash to record there. By CONVENTIONS.md, "All
code", "Constants", such a number has a name, and a reader can find out why it has its value, unless its line shows why
it is there. A program cannot tell whether a reason is given, so each line is judged once, until its text changes. The
tests, which lie under a folder `test` or `tests`, are left out, since their numbers are settings, and so are the
copies of shared files, as for --long.
"""

from __future__ import annotations

import ast
import pathlib
import re
import sys
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass

from ouroboros import common

TUPLE = "a tuple in a signature: give its values a frozen dataclass of their own, unless they are type parameters"
"""The message of a tuple in a signature."""

NAMED_TUPLE = "a NamedTuple: make it a frozen dataclass with slots"
"""The message of a class derived from `NamedTuple`."""

VARIABLES = frozenset({"TypeVar", "ParamSpec", "TypeVarTuple"})
"""The calls that make a type parameter at a module's top level."""

CAST = re.compile(r"\basInstanceOf\b")
"""A cast in a line of Scala."""

ASIDE = re.compile(
    r'""".*?"""+|'  # a string between triple quotes, which may span lines
    r'"(?:\\.|[^"\\\n])*"|'
    r"'(?:\\.|[^'\\\n])'|"  # a character, such as a quotation mark
    r"/\*.*?\*/|"
    r"//[^\n]*",
    re.DOTALL,
)
"""A string, a character or a comment of Scala, whichever opens first, in which no cast and no number is searched. So
the `/**` in a string such as "src/**" opens no comment."""

NUMBER = re.compile(r"(?<![\w.])(0[xX][\da-fA-F_]+|\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?)[lLfFdD]?\b")
"""A number of Scala, its first group without the letter of its type, as in `2L`. A digit of a name is none."""

SMALL = frozenset({"0", "1", "2", "3", "0.0", "1.0", "2.0", "3.0"})
"""The numbers that --numbers leaves out, as they are written, since their lines usually show why they are there
(CONVENTIONS.md, "All code", "Constants")."""

TESTS = frozenset({"test", "tests"})
"""The names of the folders that hold a project's tests."""

HARD_CAP = 25
"""The most logical lines that a body may hold (CONVENTIONS.md, "All code", "Length")."""

SOFT_CAP = 15
"""The most logical lines that a body holds without being listed at a cleanup, for a judgment."""


@dataclass(frozen=True, slots=True)
class Body(common.Located):
    """The body of a function, or of a case of a `match`, called `name`, of the Python file `path`, opening at the
    line `line`, whose text is `text`, with `count` logical lines."""

    name: str
    count: int

    def __str__(self) -> str:
        return f"{self.path}:{self.line} [{key_of(self)}]: {self.name}, {self.count} logical lines"


@dataclass(frozen=True, slots=True)
class Line(common.Located):
    """A line of code to judge, the line `line` of the file `path`, such as one that casts, whose text, trimmed, is
    `text`."""

    def __str__(self) -> str:
        return f"{self.path}:{self.line} [{key_of(self)}]: {self.text}"


def key_of(finding: Body | Line) -> str:
    """The hash that names `finding` in JUDGED.md, exact for a body, whose indentation is syntax."""
    return common.exact_digest(finding.text) if isinstance(finding, Body) else common.digest(finding.text)


def lines_at(path: str, text: str, numbers: Iterable[int]) -> list[Line]:
    """The lines of the file `path`, whose text is `text`, that `numbers` counts from 1, in order."""
    lines = text.split("\n")
    return [Line(path, number, lines[number - 1].strip()) for number in sorted(numbers)]


def scala_lines(text: str, wanted: Callable[[str], bool]) -> set[int]:
    """The lines, counted from 1, of the Scala code `text` that are `wanted`, each read without its strings and its
    comments, which are blanked with their line breaks kept."""
    blanked = ASIDE.sub(lambda aside: " " + "\n" * aside[0].count("\n"), text)
    return {number for number, code in enumerate(blanked.split("\n"), start=1) if wanted(code)}


def casts(root: pathlib.Path) -> list[Line]:
    """The lines of the Scala code of the repository at `root` that cast."""
    found: list[Line] = []
    for path in common.checked_code(root, {".scala"}):
        text = (root / path).read_text()
        found += lines_at(path, text, scala_lines(text, lambda code: CAST.search(code) is not None))
    return found


def numbered(code: str) -> bool:
    """Whether the line `code` of Scala has a number that is not SMALL."""
    return any(literal not in SMALL for literal in NUMBER.findall(code))


def python_numbers(tree: ast.Module) -> set[int]:
    """The lines, counted from 1, of the Python code whose syntax is `tree` that have a number that is not SMALL."""
    return {
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and type(node.value) in (int, float, complex) and str(node.value) not in SMALL
    }


def numbers(root: pathlib.Path) -> list[Line]:
    """The lines of the code of the repository at `root` that have a number that is not SMALL, but those of the tests,
    of files that do not parse, which the check reports, and of copies of shared files, which Ouroboros checks."""
    found: list[Line] = []
    for path in common.checked_code(root, {".py", ".scala"}):
        text = (root / path).read_text()
        if common.stamped(text) or not TESTS.isdisjoint(pathlib.PurePosixPath(path).parts):
            continue
        if path.endswith(".scala"):
            found += lines_at(path, text, scala_lines(text, numbered))
        elif not isinstance(tree := parsed(root, path), common.Violation):
            found += lines_at(path, text, python_numbers(tree))
    return found


def named(node: ast.AST) -> str:
    """The name that `node` gives: a name's, an attribute's, as `Tuple` for both `Tuple` and `typing.Tuple`, or a
    type parameter's, of whichever kind; none for another node."""
    match node:
        case ast.Name(id=name) | ast.Attribute(attr=name):
            return name
        case ast.TypeVar(name=name) | ast.ParamSpec(name=name) | ast.TypeVarTuple(name=name):
            return name
        case _:
            return ""


def type_variables(tree: ast.Module) -> frozenset[str]:
    """The names that the module of `tree` binds at its top level to a `TypeVar`, a `ParamSpec` or a
    `TypeVarTuple`."""
    found: set[str] = set()
    for statement in tree.body:
        match statement:
            case ast.Assign(targets=[ast.Name(id=name)], value=ast.Call(func=call)) if named(call) in VARIABLES:
                found.add(name)
            case _:
                pass
    return frozenset(found)


def declared(parameters: Sequence[ast.type_param]) -> frozenset[str]:
    """The names of the type `parameters` that a definition declares in brackets."""
    return frozenset(named(parameter) for parameter in parameters)


def written(annotation: ast.expr) -> ast.expr:
    """`annotation`, or the expression that it holds where it is a string, as a quoted annotation is."""
    match annotation:
        case ast.Constant(value=str() as text):
            try:
                return ast.parse(text, mode="eval").body
            except SyntaxError:
                return annotation
        case _:
            return annotation


def components(annotation: ast.expr) -> Iterator[list[ast.expr]]:
    """The components of each tuple of fixed length in `annotation`, nested ones and those of strings included."""
    for node in ast.walk(written(annotation)):
        match node:
            case ast.Subscript(value=value, slice=ast.Tuple(elts=[*_, ast.Constant(value=last)])) if (
                named(value) in ("tuple", "Tuple") and last is Ellipsis
            ):
                pass
            case ast.Subscript(value=value, slice=ast.Tuple(elts=parts)) if named(value) in ("tuple", "Tuple"):
                yield parts
            case ast.Subscript(value=value, slice=part) if named(value) in ("tuple", "Tuple"):
                yield [part]
            case ast.Constant(value=str()) if node is not annotation:
                yield from components(node)
            case _:
                pass


def tupled(annotation: ast.expr, allowed: frozenset[str]) -> bool:
    """Whether `annotation` holds a tuple of fixed length with a component that is not a type parameter among
    `allowed`."""
    return any(not all(named(part) in allowed for part in parts) for parts in components(annotation))


def annotations_of(function: ast.FunctionDef | ast.AsyncFunctionDef) -> list[ast.expr]:
    """The annotations of `function`'s parameters and of its result."""
    arguments = function.args
    every = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs, arguments.vararg, arguments.kwarg]
    found = [argument.annotation for argument in every if argument is not None and argument.annotation is not None]
    return found if function.returns is None else [*found, function.returns]


def found_in(path: str, node: ast.AST, allowed: frozenset[str], fields: bool) -> Iterator[common.Violation]:
    """The violations in `node`, of the file `path`, where `allowed` names the type parameters in scope and `fields`
    says whether an annotated name there is a class's field."""
    match node:
        case ast.FunctionDef() | ast.AsyncFunctionDef():
            inner = allowed | declared(node.type_params)
            for annotation in annotations_of(node):
                if tupled(annotation, inner):
                    yield common.Violation(path, annotation.lineno, TUPLE)
            for statement in node.body:
                yield from found_in(path, statement, inner, fields=False)
        case ast.ClassDef():
            if any(named(base) == "NamedTuple" for base in node.bases):
                yield common.Violation(path, node.lineno, NAMED_TUPLE)
            for statement in node.body:
                yield from found_in(path, statement, allowed | declared(node.type_params), fields=True)
        case ast.AnnAssign(annotation=annotation) if fields and tupled(annotation, allowed):
            yield common.Violation(path, annotation.lineno, TUPLE)
        case ast.TypeAlias(value=value) if tupled(value, allowed | declared(node.type_params)):
            yield common.Violation(path, node.lineno, TUPLE)
        case _:
            for child in ast.iter_child_nodes(node):
                if isinstance(child, ast.stmt | ast.ExceptHandler | ast.match_case):
                    yield from found_in(path, child, allowed, fields)


def logical_lines(statements: Sequence[ast.stmt]) -> int:
    """The logical lines of the block of `statements`."""
    return sum(logical(statement) for statement in statements)


def opened(block: Sequence[ast.stmt]) -> int:
    """The logical lines of `block` with the `else` or `finally` that opens it, none where it is empty."""
    return 1 + logical_lines(block) if block else 0


def logical(statement: ast.stmt) -> int:
    """The logical lines of `statement`, with those of the blocks that it holds, but a nested definition's and a
    `match`'s cases', each measured apart. An `elif` is a statement of its own, the `if` in its `else`."""
    match statement:
        case ast.If(body=body, orelse=[ast.If() as chained]) if chained.col_offset == statement.col_offset:
            return 1 + logical_lines(body) + logical(chained)
        case (
            ast.If(body=body, orelse=rest)
            | ast.For(body=body, orelse=rest)
            | ast.AsyncFor(body=body, orelse=rest)
            | ast.While(body=body, orelse=rest)
        ):
            return 1 + logical_lines(body) + opened(rest)
        case ast.With(body=body) | ast.AsyncWith(body=body):
            return 1 + logical_lines(body)
        case (
            ast.Try(body=body, handlers=handlers, orelse=rest, finalbody=last)
            | ast.TryStar(body=body, handlers=handlers, orelse=rest, finalbody=last)
        ):
            caught = sum(1 + logical_lines(handler.body) for handler in handlers)
            return 1 + logical_lines(body) + caught + opened(rest) + opened(last)
        case _:  # a statement without blocks, or a definition or a `match`, whose bodies are measured apart
            return 1


def undocumented(body: Sequence[ast.stmt]) -> Sequence[ast.stmt]:
    """A function's `body` without its docstring."""
    match body:
        case [ast.Expr(value=ast.Constant(value=str())), *rest]:
            return rest
        case _:
            return body


def bodies_in(path: str, text: str, tree: ast.Module) -> list[Body]:
    """The bodies of the Python file `path`, whose text is `text` and whose syntax is `tree`: each function's and
    each case's of a `match`, in the order of their lines."""
    lines = text.split("\n")

    def measured(start: int, name: str, body: Sequence[ast.stmt], statements: Sequence[ast.stmt]) -> Body:
        """The body `body`, whose first line is `start`, called `name`, its logical lines being `statements`'."""
        own = "\n".join(lines[start - 1 : body[-1].end_lineno])
        return Body(path, start, own, name, logical_lines(statements))

    found: list[Body] = []
    for node in ast.walk(tree):
        match node:
            case ast.FunctionDef(name=name, body=body) | ast.AsyncFunctionDef(name=name, body=body):
                found.append(measured(node.lineno, name, body, undocumented(body)))
            case ast.match_case(pattern=pattern, body=body):
                found.append(measured(pattern.lineno, "a case of a match", body, body))
            case _:
                pass
    return sorted(found, key=lambda body: body.line)


def parsed(root: pathlib.Path, path: str) -> ast.Module | common.Violation:
    """The syntax of the Python file at `path` under `root`, or the violation of a file that does not parse."""
    try:
        return ast.parse((root / path).read_text(), filename=path)
    except SyntaxError as error:
        return common.Violation(path, error.lineno or 1, f"does not parse: {error.msg}")


def violations_in(root: pathlib.Path, path: str) -> list[common.Violation]:
    """The violations in the Python file at `path` under `root`, one per line; a file that does not parse is one."""
    tree = parsed(root, path)
    if isinstance(tree, common.Violation):
        return [tree]
    found = list(found_in(path, tree, type_variables(tree), fields=False))
    for body in bodies_in(path, (root / path).read_text(), tree):
        if body.count > HARD_CAP:
            found.append(common.Violation(path, body.line, long_message(body.count)))
    return sorted(dict.fromkeys(found), key=lambda violation: violation.line)


def long_message(count: int) -> str:
    """The message of a body of `count` logical lines, over the hard cap."""
    return f"a body of {count} logical lines, over {HARD_CAP}: split it into named definitions"


def long_bodies(root: pathlib.Path) -> list[Body]:
    """The bodies of the Python code of the repository at `root` over the soft cap, but those of files that do not
    parse, which the check reports, and those of copies of shared files, which Ouroboros checks."""
    found: list[Body] = []
    for path in common.checked_code(root, {".py"}):
        text = (root / path).read_text()
        tree = parsed(root, path)
        if not isinstance(tree, common.Violation) and not common.stamped(text):
            found += bodies_in(path, text, tree)
    return [body for body in found if body.count > SOFT_CAP]


def unjudged[F: (Body, Line)](root: pathlib.Path, findings: Sequence[F]) -> list[F]:
    """The `findings` that the JUDGED.md of the repository at `root` does not list as judged acceptable."""
    return common.unjudged(root, "conventions.py", findings, key_of)


def hashes(root: pathlib.Path) -> frozenset[str]:
    """The hashes of every finding that the JUDGED.md of the repository at `root` may list for conventions.py, judged
    or not: the casts, the long bodies and the numbers."""
    return frozenset(map(key_of, (*casts(root), *long_bodies(root), *numbers(root))))


def violations(root: pathlib.Path) -> list[common.Violation]:
    """The violations in the Python files of the repository at `root`."""
    return common.in_python_files(root, violations_in)


def main(argv: Sequence[str]) -> int:
    """Checks the repository that `argv` names, or the current folder, and prints each violation, or, with --casts,
    each cast of its Scala code not yet judged, or, with --long, each long body of its Python code not yet judged, or,
    with --numbers, each line of its code with a number not yet judged; with another option, it prints its usage."""
    invocation = common.folder_and_flags(argv, frozenset({"--casts", "--long", "--numbers"}), __doc__ or "")
    root = invocation.root
    if "--casts" in invocation.flags:
        return common.finish("Conventions", unjudged(root, casts(root)), "casts not judged acceptable")
    if "--long" in invocation.flags:
        return common.finish("Conventions", unjudged(root, long_bodies(root)), "long bodies not judged acceptable")
    if "--numbers" in invocation.flags:
        return common.finish("Conventions", unjudged(root, numbers(root)), "lines with a number not judged acceptable")
    return common.finish("Conventions", violations(root), "violations")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
