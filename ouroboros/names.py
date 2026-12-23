"""Lists the names that a project's code has gained since the last cleanup, for the focus Names of the next one
(AGENTS.recurring.md, "1. The cleanup").

    py -3.15 -m ouroboros.names [FOLDER]

FOLDER is the repository's root, the current folder by default. The code read is the Python and the Scala code that
git tracks, or would track, but the project's records (common.records) and the copies of shared files, whose names
Ouroboros judges. The listing has one line for each definition that has a new name, in one of two forms:

    shapes.py:12: Box.volume, with margin, inner
    shapes.py:30: factor, in Box.scaled

The first is a definition that is itself new, called `volume` in the class `Box`, with the names that it binds: its
parameters, its fields, and the names of its body. The second is a definition that was there, and that binds a new
name.

A name that ends as a plural, in an s, is followed by its type, or by its result's, where the code declares it a
number, as in `passes: Int`. By CONVENTIONS.md, "Scala", "Names", a plural names a collection, and a number of passes is
`passCount`. A number of units, such as `seconds: Double`, is rightly a plural.

A cleanup judges each name once, by CONVENTIONS.md, "All code", "Words", and "Scala", "Names". It then writes in
JUDGED.md the line that the listing prints last, in place of the one of the cleanup before. The line names the last
commit:

    - names.py 0123456789ab: every name in the code of this commit is judged

The next listing leaves out each name that a definition of the same name binds in the code of that commit, whichever
file holds the definition since. Without such a line, or where the repository lacks the commit, every name is listed.

Some names are no one's choice, and are never listed: `self`, `cls` and `_`; a name that Python fixes, such as
`__str__`; and the name and the parameters of a Scala definition marked `override`, which its supertype gives.

Python code is read by its syntax. Scala code is read line by line, its strings and comments left out: a definition
belongs to the one above it that is indented less, a local value counts among the names that its method binds, and so
do the names that a function literal or a `for` binds. A name that a pattern binds is missed.
"""

from __future__ import annotations

import ast
import dataclasses
import pathlib
import re
import subprocess
import sys
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field

from ouroboros import common

TOOL = "names.py"
"""The name under which JUDGED.md records the commit whose names are judged."""

FIXED = re.compile(r"self|cls|_|__\w+__")
"""A name of Python code that its author does not choose."""

NUMBERS = frozenset({"int", "float", "Int", "Long", "Float", "Double"})
"""The types of numbers, in Python and in Scala."""

PLURAL = re.compile(r"\w*[a-hj-rtv-z]s", re.IGNORECASE)
"""A name that ends as a plural, as "passes" does, and "axis", "loss" and "radius" do not."""


def doubtful(types: Mapping[str, str]) -> dict[str, str]:
    """The names of `types`, each given with the type that the code declares, that end as a plural and are numbers."""
    return {name: kind for name, kind in types.items() if kind in NUMBERS and PLURAL.fullmatch(name)}


@dataclass(frozen=True, slots=True)
class Definition:
    """A definition of the file `path`, at the line `line`: its name, `qualified` by those of the definitions around
    it; whether that name was `chosen` by its author; the names that it `binds`, in order, each once; and, of these
    names and its own, the `plurals` that are numbers, each with its type."""

    path: str
    line: int
    qualified: str
    chosen: bool
    binds: tuple[str, ...]
    plurals: Mapping[str, str] = field(default_factory=dict[str, str], hash=False)

    def shown(self, name: str) -> str:
        """`name`, one of the definition's names, as the listing shows it."""
        kind = self.plurals.get(name.rpartition(".")[2])
        return f"{name}: {kind}" if kind else name


@dataclass(frozen=True, slots=True)
class Gain:
    """What a `definition` has that was not judged: whether it is `new` itself, and the `names` that it binds."""

    definition: Definition
    new: bool
    names: tuple[str, ...]

    def __str__(self) -> str:
        """The gain's line of the listing, in one of the two forms that the module's docstring shows."""
        place = f"{self.definition.path}:{self.definition.line}"
        names = ", ".join(map(self.definition.shown, self.names))
        if not self.new:
            return f"{place}: {names}, in {self.definition.qualified}"
        return f"{place}: {self.definition.shown(self.definition.qualified)}{', with ' if names else ''}{names}"


def within(node: ast.AST) -> Iterator[ast.AST]:
    """The nodes inside `node`, in order, a function or a class nested in it among them, but not what these hold."""
    for child in ast.iter_child_nodes(node):
        yield child
        if not isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            yield from within(child)


def bound_by(node: ast.AST) -> str | None:
    """The name that `node` itself binds, if any: that of an assigned name, a parameter, a type parameter, a pattern's
    capture, an exception caught, or an import's `as`."""
    match node:
        case ast.Name(id=name, ctx=ast.Store()) | ast.arg(arg=name):
            return name
        case ast.MatchAs(name=str(name)) | ast.MatchStar(name=str(name)) | ast.MatchMapping(rest=str(name)):
            return name
        case ast.ExceptHandler(name=str(name)) | ast.alias(asname=str(name)):
            return name
        case ast.TypeVar() | ast.ParamSpec() | ast.TypeVarTuple():
            return node.name
        case _:
            return None


def declared_by(node: ast.AST) -> dict[str, str]:
    """The name of the parameter, the annotated assignment or the function that `node` itself is, if it is one, with
    its type, or its result's, where the code declares that by a single name, such as `int`."""
    match node:
        case (
            ast.arg(arg=name, annotation=ast.Name(id=kind))
            | ast.AnnAssign(target=ast.Name(id=name), annotation=ast.Name(id=kind))
            | ast.FunctionDef(name=name, returns=ast.Name(id=kind))
            | ast.AsyncFunctionDef(name=name, returns=ast.Name(id=kind))
        ):
            return {name: kind}
        case _:
            return {}


def declared_types(node: ast.AST) -> dict[str, str]:
    """The names that `node` and what is inside it declare with a type, each with this type, by `declared_by`."""
    return {name: kind for part in (node, *within(node)) for name, kind in declared_by(part).items()}


def python_definitions(path: str, node: ast.AST, around: tuple[str, ...] = ()) -> Iterator[Definition]:
    """The definitions of the Python file `path` inside `node`, its syntax or a definition of it, which the names
    `around` qualify; a constant or a type alias of the module is a definition that binds nothing."""
    constants = {} if around else doubtful(declared_types(node))
    for inner in within(node):
        match inner:
            case ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name) | ast.ClassDef(name=name):
                qualified = (*around, name)
                bound = (found for part in within(inner) if (found := bound_by(part)))
                binds = tuple(dict.fromkeys(found for found in bound if not FIXED.fullmatch(found)))
                plurals = doubtful(declared_types(inner))
                yield Definition(path, inner.lineno, ".".join(qualified), not FIXED.fullmatch(name), binds, plurals)
                yield from python_definitions(path, inner, qualified)
            case ast.Name(id=name, ctx=ast.Store()) if not around:
                yield Definition(path, inner.lineno, name, not FIXED.fullmatch(name), (), constants)
            case _:
                pass


UNREAD = re.compile(r'""".*?"""|"(?:\\.|[^"\\\n])*"|/\*.*?\*/|//[^\n]*', re.DOTALL)
"""What a Scala file holds beside its code: a string, on one line or several, or a comment."""

OPENING = re.compile(
    r"^(?P<indent> *)(?P<marks>(?:(?:private|protected|final|sealed|abstract|override|inline|lazy|implicit|opaque|"
    r"open|transparent|infix|case)(?:\[\w+\])? +)*)"
    r"(?P<kind>def|val|var|class|trait|object|enum|type|given|case) +(?P<name>[A-Za-z]\w*)(?P<more>(?:, \w+)*)"
)
"""The opening of a Scala definition on its line, `more` holding the other names of an enum's cases on one line. A
`case` of a pattern match, which holds an arrow, opens none (`scala_definitions`)."""

PARAMETER = re.compile(
    r"(?:^|,)\s*(?:(?:using|val|var|private|protected|final|override|inline|implicit)\s+)*(\w+)\s*:\s*(\w*)"
)
"""A parameter in a list of a Scala definition whose nested brackets are blanked: its name the first group, and its
type the second, without its arguments and empty where it opens with a bracket."""

DECLARED = re.compile(r"\s*:\s*(\w+)")
"""The type that a Scala definition declares after its name and its parameters, without its arguments."""

LITERAL = re.compile(r"\b([a-z]\w*) *(?:=>|<-)|\(([a-z]\w*(?:, [a-z]\w*)*)\) *=>")
"""The names that a function literal or a `for` binds: a single one the first group, a list of them the second."""


@dataclass(slots=True)
class Scope:
    """A Scala `definition` as its file is read, still without the names that it binds: its `indent`, the `kind` of its
    keyword, those names, `binds`, which the lines below it add to, and the `types` that the code declares for some of
    them and for its own name."""

    definition: Definition
    indent: int
    kind: str
    binds: list[str] = field(default_factory=list[str])
    types: dict[str, str] = field(default_factory=dict[str, str])

    @property
    def local(self) -> bool:
        """Whether a value defined inside is local to this definition, rather than a member of it."""
        return self.kind in ("def", "val", "var", "given")


@dataclass(slots=True)
class ScalaReading:
    """The reading of the Scala file `path`, line by line: the definitions `found` so far, in order, and those that the
    line read lies in, `around`, each inside the one before it."""

    path: str
    found: list[Scope] = field(default_factory=list[Scope])
    around: list[Scope] = field(default_factory=list[Scope])

    def leave(self, indent: int) -> None:
        """Leaves each definition that a line indented by `indent` lies outside of."""
        while self.around and self.around[-1].indent >= indent:
            self.around.pop()

    def enter(self, opening: re.Match[str], line: int, head: Head) -> None:
        """Enters the definition that `opening` matched on the line `line`, whose `head` follows its name; a value local
        to the definition around it only adds its name, with its type, to those that this one binds."""
        outer = self.around[-1] if self.around else None
        if outer and outer.local and opening["kind"] in ("val", "var"):
            outer.binds.append(opening["name"])
            outer.types[opening["name"]] = head.declared
            return
        chosen = "override " not in opening["marks"]
        prefix = f"{outer.definition.qualified}." if outer else ""
        for name in f"{opening['name']}{opening['more']}".split(", "):
            one = Definition(self.path, line, prefix + name, chosen, ())
            self.found.append(Scope(one, len(opening["indent"]), opening["kind"]))
        self.around.append(self.found[-1])
        if chosen:
            self.found[-1].binds += head.parameters
            self.found[-1].types |= {**head.parameters, opening["name"]: head.declared}

    def bind(self, code: str) -> None:
        """Adds the names that the function literals and the `for` of `code`, on the line read, bind to those of the
        innermost definition around it, if any."""
        if self.around:
            for single, several in LITERAL.findall(code):
                self.around[-1].binds += (single or several).split(", ")

    def definitions(self) -> list[Definition]:
        """The definitions found, each with the names that it binds, each name once, and its plurals."""
        return [
            dataclasses.replace(one.definition, binds=tuple(dict.fromkeys(one.binds)), plurals=doubtful(one.types))
            for one in self.found
        ]


def blanked(pattern: re.Pattern[str], text: str) -> str:
    """`text` with each character that `pattern` matches replaced by a space, but for line ends, so that every other
    character keeps its place."""
    return pattern.sub(lambda found: re.sub(r"[^\n]", " ", found[0]), text)


@dataclass(frozen=True, slots=True)
class Head:
    """What follows the name of a Scala definition: its `parameters`, each name with its type; the `end` of their
    lists, a position in the file's code; and the type `declared` after them. A type is without its arguments, and
    empty where the code gives none by a name."""

    parameters: Mapping[str, str]
    end: int
    declared: str


def head_from(code: str, start: int) -> Head:
    """The head of the Scala definition whose name ends at `start` in `code`: the lists in parentheses that follow, a
    list of type parameters in brackets among them giving no name."""
    parameters: dict[str, str] = {}
    position = start
    while opening := re.compile(r"\s*([(\[])").match(code, position):
        end, depth = opening.end(), 1
        while depth and end < len(code):
            depth += {"(": 1, "[": 1, "{": 1, ")": -1, "]": -1, "}": -1}.get(code[end], 0)
            end += 1
        if opening[1] == "(":
            inside = code[opening.end() : end - 1]
            while (flat := re.sub(r"[(\[{][^()\[\]{}]*[)\]}]", " ", inside)) != inside:
                inside = flat
            parameters |= {found[1]: found[2] for found in PARAMETER.finditer(inside)}
        position = end
    declared = DECLARED.match(code, position)
    return Head(parameters, position, declared[1] if declared else "")


def scala_definitions(path: str, text: str) -> list[Definition]:
    """The definitions of the Scala file `path`, whose text is `text`, as the module's docstring reads them."""
    code = blanked(UNREAD, text)
    reading = ScalaReading(path)
    start = head_end = 0
    for number, line in enumerate(code.split("\n"), start=1):
        in_head = start < head_end
        if line.strip() and not in_head:
            reading.leave(len(line) - len(line.lstrip()))
        pattern = line.lstrip().startswith("case ") and "=>" in line
        opening = None if pattern or in_head else OPENING.match(line)
        if opening:
            head = head_from(code, start + opening.end())
            head_end = head.end
            reading.enter(opening, number, head)
        reading.bind(line.partition("=>")[2] if pattern else line)
        start += len(line) + 1
    return reading.definitions()


def definitions(path: str, text: str) -> list[Definition]:
    """The definitions of the file of code at `path`, whose text is `text`; none for a copy of a shared file, or for
    Python code that does not parse, which conventions.py refuses."""
    if common.stamped(text):
        return []
    if path.endswith(".scala"):
        return scala_definitions(path, text)
    try:
        return list(python_definitions(path, ast.parse(text)))
    except SyntaxError:
        return []


def gains(now: Iterable[Definition], judged: Iterable[Definition]) -> list[Gain]:
    """What the definitions `now` have that no definition of the same name in `judged` has."""
    known: dict[str, set[str]] = {}
    for definition in judged:
        known.setdefault(definition.qualified, set()).update(definition.binds)
    found: list[Gain] = []
    for definition in now:
        new = definition.chosen and definition.qualified not in known
        names = tuple(name for name in definition.binds if name not in known.get(definition.qualified, set()))
        if new or names:
            found.append(Gain(definition, new, names))
    return found


def commit_named(root: pathlib.Path, name: str) -> str | None:
    """The hash of the commit that `name` names in the repository at `root`, cut to the 12 digits that JUDGED.md
    records; None where it names none."""
    command = ["git", "rev-parse", "--verify", "--quiet", "--short=12", f"{name}^{{commit}}"]
    done = subprocess.run(command, cwd=root, capture_output=True, check=False)
    return done.stdout.decode().strip()[:12] if done.returncode == 0 else None


def code_at(root: pathlib.Path, commit: str) -> Mapping[str, str]:
    """The texts of the Python and Scala files of `commit` in the repository at `root`, by their paths, but its
    records."""
    listed = subprocess.run(
        ["git", "ls-tree", "-r", "-z", "--name-only", commit], cwd=root, capture_output=True, check=True
    )
    patterns = common.records(root)
    paths = [path for path in listed.stdout.decode().split("\0") if path.endswith((".py", ".scala"))]
    return common.texts_at(root, commit, [path for path in paths if not common.matches(path, patterns)])


def listing(root: pathlib.Path) -> list[Gain]:
    """What the code of the repository at `root` has gained since the commit whose names its JUDGED.md records as
    judged; all that it has where the record, or the commit, is missing."""
    now = [
        definition
        for path in common.checked_code(root, {".py", ".scala"})
        for definition in definitions(path, (root / path).read_text())
    ]
    recorded = next((commit for name in common.judged(root, TOOL) if (commit := commit_named(root, name))), None)
    before: Mapping[str, str] = code_at(root, recorded) if recorded else {}
    return gains(now, [definition for path, text in before.items() for definition in definitions(path, text)])


def main(argv: Sequence[str]) -> int:
    """Lists the names to judge in the repository that `argv` names, or the current folder, then the line that
    records them once judged; with an option, it prints its usage."""
    root = common.folder_and_flags(argv, frozenset(), __doc__ or "").root
    status = common.finish("Names", listing(root), "definitions with names to judge")
    if last := commit_named(root, "HEAD"):
        print("Names: once they are judged, the one line of JUDGED.md on names.py is:")
        print(f"- {TOOL} {last}: every name in the code of this commit is judged")
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
