"""Checks the rule of CONVENTIONS.md, "Python", on docstrings, which ruff and pyright do not check, and lists the
docstrings on Scala definitions marked `override`, for a cleanup to judge.

    py -3.15 -m ouroboros.docstrings [FOLDER]
    py -3.15 -m ouroboros.docstrings --overrides [FOLDER]

FOLDER is the repository's root, the current folder by default; the files read are those that git tracks, or would
track, but the records that the project's pyproject.toml lists (common.records) and the copies of shared files, known by
their stamp line, which Ouroboros checks at their source. Every Python class needs a docstring, and so does every
Python function whose body spans more than three lines of code, nested ones included.
Every field of a class needs words of its own, in a docstring on the line after it or, in backticks, in the class's
docstring, and so does every type parameter, in the class's docstring: but not a type parameter that the class
forwards as it is to a class that it extends, nor a `ClassVar`, which is no part of an instance.
Each violation is printed with its file and line, and the run fails if there is any. The section's other absolute
rules, annotations and the length of lines, are ruff's to check.

With --overrides, it lists instead each docstring on a Scala definition marked `override` that JUDGED.md does not
list as judged acceptable, with the hash to record there. Such a docstring may narrow the contract of the definition
it overrides to its own case, or say how it keeps that contract, but never restate or change it (CONVENTIONS.md,
"Scala", "Docstrings"); a program cannot tell which, so each is judged once, until its text changes.
"""

from __future__ import annotations

import ast
import itertools
import pathlib
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass

from ouroboros import common

LONGEST_UNDOCUMENTED = 3
"""The most lines of code that the body of a function without docstring may span."""

OVERRIDE = re.compile(r"^((private|protected|final|inline|implicit|transparent)(\[\w+\])?\s+)*override\s")
"""The start of a trimmed line of Scala that opens a definition marked `override`."""

EXCERPT = 70
"""The most characters of a docstring's text that its listing shows."""


Violation = common.Violation
"""A docstring missing in a file, at a line, as its message says."""


@dataclass(frozen=True, slots=True)
class OverrideDocstring(common.Located):
    """The docstring on a Scala definition marked `override`, in the file `path`, opening at the line `line`, whose
    words, without its marks, are `text`."""

    def __str__(self) -> str:
        shown = self.text if len(self.text) <= EXCERPT else self.text[:EXCERPT] + "…"
        return f"{self.path}:{self.line} [{common.digest(self.text)}]: {shown}"


def code_lines(body: Sequence[ast.stmt], text_lines: Sequence[str]) -> int:
    """The number of lines of `body`, among `text_lines`, that hold something other than blanks."""
    start = body[0].lineno
    end = max(statement.end_lineno or statement.lineno for statement in body)
    return sum(1 for line in text_lines[start - 1 : end] if line.strip())


def class_variable(annotation: ast.expr) -> bool:
    """Whether `annotation` is a `ClassVar`, alone or of a type, whatever the module that names it."""
    named = annotation.value if isinstance(annotation, ast.Subscript) else annotation
    return ast.unparse(named).split(".")[-1] == "ClassVar"


def undocumented(node: ast.ClassDef) -> list[str]:
    """The names of the type parameters and of the fields of the class `node` that lack documentation, as the module's
    docstring says, in their order: a field is a name that the class's body annotates."""
    arguments = [base.slice for base in node.bases if isinstance(base, ast.Subscript)]
    parts = [
        part for argument in arguments for part in (argument.elts if isinstance(argument, ast.Tuple) else [argument])
    ]
    forwarded = {part.id for part in parts if isinstance(part, ast.Name)}
    parameters = (each for each in node.type_params if isinstance(each, (ast.TypeVar, ast.TypeVarTuple, ast.ParamSpec)))
    needing = [parameter.name for parameter in parameters if parameter.name not in forwarded]
    for statement, following in itertools.zip_longest(node.body, node.body[1:]):
        match statement, following:
            case ast.AnnAssign(), ast.Expr(value=ast.Constant(value=str())):
                pass
            case ast.AnnAssign(target=ast.Name(id=name), annotation=annotation), _ if not class_variable(annotation):
                needing.append(name)
            case _:
                pass
    words = ast.get_docstring(node) or ""
    return [name for name in needing if f"`{name}`" not in words]


def violations_in(root: pathlib.Path, path: str) -> list[Violation]:
    """The docstrings missing in the Python file at `path` under `root`; a file that does not parse is a violation."""
    text = (root / path).read_text()
    text_lines = text.split("\n")
    try:
        tree = ast.parse(text, filename=path)
    except SyntaxError as error:
        return [Violation(path, error.lineno or 1, f"does not parse: {error.msg}")]
    found: list[Violation] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and (names := undocumented(node)):
            message = f"the class {node.name} leaves without documentation: {', '.join(names)}"
            found.append(Violation(path, node.lineno, message))
        match node:
            case ast.ClassDef() if ast.get_docstring(node) is None:
                found.append(Violation(path, node.lineno, f"the class {node.name} has no docstring"))
            case ast.FunctionDef() | ast.AsyncFunctionDef() if ast.get_docstring(node) is None:
                if code_lines(node.body, text_lines) > LONGEST_UNDOCUMENTED:
                    message = f"{node.name} spans more than {LONGEST_UNDOCUMENTED} lines and has no docstring"
                    found.append(Violation(path, node.lineno, message))
            case _:
                pass
    return sorted(found, key=lambda violation: violation.line)


def violations(root: pathlib.Path) -> list[Violation]:
    """The docstrings missing in the Python files of the repository at `root`."""
    return common.in_python_files(root, violations_in)


def override_docstrings_in(path: str, text: str) -> list[OverrideDocstring]:
    """The docstrings on definitions marked `override` in the Scala file `path`, whose text is `text`: each docstring
    whose next line of code, annotations aside, opens such a definition."""
    lines = text.split("\n")
    found: list[OverrideDocstring] = []
    start: int | None = None
    for index, line in enumerate(lines):
        trimmed = line.strip()
        if start is None and trimmed.startswith("/**"):
            start = index
        if start is None or not trimmed.endswith("*/"):
            continue
        following = (rest.strip() for rest in lines[index + 1 :] if rest.strip() and not rest.strip().startswith("@"))
        if OVERRIDE.match(next(following, "")):
            marked = (part.strip().removeprefix("/**").removesuffix("*/").strip() for part in lines[start : index + 1])
            words = " ".join(part.removeprefix("*") for part in marked)
            found.append(OverrideDocstring(path, start + 1, " ".join(words.split())))
        start = None
    return found


def unjudged(root: pathlib.Path, found: Sequence[OverrideDocstring]) -> list[OverrideDocstring]:
    """The docstrings among `found` that the JUDGED.md of the repository at `root` does not list as judged
    acceptable."""
    return common.unjudged(root, "docstrings.py", found, lambda docstring: common.digest(docstring.text))


def override_docstrings(root: pathlib.Path) -> list[OverrideDocstring]:
    """The docstrings on Scala definitions marked `override` in the repository at `root`."""
    paths = common.own_code(root, {".scala"})
    return [found for path in paths for found in override_docstrings_in(path, (root / path).read_text())]


def hashes(root: pathlib.Path) -> frozenset[str]:
    """The hashes of every finding that the JUDGED.md of the repository at `root` may list for docstrings.py, judged
    or not."""
    return frozenset(common.digest(docstring.text) for docstring in override_docstrings(root))


def main(argv: Sequence[str]) -> int:
    """Checks the repository that `argv` names, or the current folder, and prints each violation, or, with
    --overrides, each docstring on a Scala override not yet judged; with another option, it prints its usage."""
    invocation = common.folder_and_flags(argv, frozenset({"--overrides"}), __doc__ or "")
    root = invocation.root
    if "--overrides" in invocation.flags:
        left = unjudged(root, override_docstrings(root))
        return common.finish("Docstrings", left, "docstrings on overrides, not judged acceptable")
    return common.finish("Docstrings", violations(root), "violations")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
