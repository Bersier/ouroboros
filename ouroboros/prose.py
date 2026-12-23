"""Finds the passages of Markdown prose that may be too long to read whole, the sentences of Lalima's answer and of
open-questions.md that may restate a file they point to, the sections of the answer that may say too much of the files
they link to, the glossary terms that the answer uses without a link, and the entries of open-questions.md longer than
their reference to their question's place, for Lalima to judge.

    py -3.15 -m ouroboros.prose [FOLDER]           list the long passages among those changed since the last commit
    py -3.15 -m ouroboros.prose --check [FOLDER]   fail if a passage changed since the last commit is over the limit
    py -3.15 -m ouroboros.prose --all [FOLDER]     list the long passages and the long sentences of every file

FOLDER is the repository's root, the current folder by default. A passage is a paragraph or a list item, an item
without the items nested in it; headings, tables and code blocks are left out. A passage's length counts the
characters that a reader sees: its lines joined by spaces, without Director's inline notes, the comments of M and R
in paired mode, HTML comments, anchors written in HTML, such as a glossary's term's, and the targets of links. A
passage counts as changed when no Markdown file of the last commit holds a passage of the same text, so that a
passage moved to another file is not counted.

- By default, for the review pass (AGENTS.core.md §1), the run lists each changed passage over 400 characters, about
  three lines of a wide window. Lalima restructures each, or keeps it where its length is right, such as a
  derivation.
- The default run then lists the sentences of the answer, LALIMA_ANSWER.md, that may restate a file it links to,
  which the answer is to conclude from and link, never to explain again (AGENTS.core.md §6, "The review pass"). It
  lists likewise those of open-questions.md, whose entries are a reference to the place that develops the question,
  or else say only what is open and what stands meanwhile. A sentence is listed when it has at least 6 distinct
  words and 70 % of them or more occur in one passage, or in one row of a table, of a Markdown file that its file
  links to or names by its path. A word counts by its stem, so that "lists" and "listed" are one word; the commonest
  words, such as "the", and the texts of links are left out. Lalima cuts a listed sentence to its conclusion, or
  keeps it where it is one already, or gives Director's words.
- The default run then lists each section of the answer that has more than 3 sentences for each Markdown file that it
  links to, the glossaries aside, a section running from one heading to the next. Such a section may explain what a
  linked file explains, so that Director reads it twice (AGENTS.core.md §1, "The answer"). Lalima cuts it to what
  the file concludes, or keeps it where it says what no linked file does, such as the answer to a question of
  Director's. A table's rows count as no sentence, and a section that links to no file is not listed.
- The default run also lists each changed passage over 300 characters that points to a decision: a passage of the
  answer or of open-questions.md that links to a decision that awaits Director. Such a link leads to a heading that
  names a decision in a file of proposals/open/, as "3. Decision K1. The threshold" does, or to the section
  "Decisions that await Director" of open-questions.md. The place that the link leads to develops the decision, so
  the passage only says that the decision is asked for (AGENTS.core.md §1, "The answer"). Lalima cuts it to that.
- The default run then lists each term of the glossaries, docs/glossary.md and ouroproject.glossary.md, that the
  answer uses without ever linking to its entry, at its first use, since a term of the project's own is linked
  (AGENTS.core.md §1, "The answer"). A glossary's terms are its headings of the deepest level. Where the answer uses
  the term in the glossary's sense, Lalima links that first use alone; it never rewords a sentence to fit the
  glossary. A use inside the text of a link to another place, such as a heading quoted there, is no use, since it
  cannot be linked. A term that reads in its plain sense wherever it is used, such as "turn", is recorded in JUDGED.md
  under the hash that the listing prints, and later runs leave it out.
- With --check, the run fails if a changed passage is over 500 characters, or if one that points to a decision is
  over 300. turn.py runs this check at the end of every turn, and in paired mode at the end of every sub-turn, there
  against the commit that the turn started from in place of the last commit.
- The check also fails on an entry of open-questions.md that refers to its question's place, whether or not it
  changed, when it has over 20 characters apart from its references, room for a word such as "See". Such an entry
  has a heading that opens with a label, as "### Decision K1. The threshold" does. A link of the entry or a
  reference in plain text, such as `proposals/open/k.md, "5. Decision K1. The threshold"`, carries the label's
  identifier, "K1". That place develops the question and says what stands meanwhile, so the entry is the reference
  alone. The default run lists such entries too.
- With --all, for the cleanup, the run lists every passage over 400 characters, and every sentence over 40 words.
  A long sentence is often right, and splitting one can leave the prose denser or choppier, so a long sentence is
  rewritten only where it is hard to follow, such as one that strings clauses that a list would separate. The run
  fails if a passage of the whole project is over 500 characters; turn.py runs this check when a cleanup ends.
- Each finding of --all shows, between brackets, the hash of its text. A finding that Lalima judges acceptable is
  recorded in JUDGED.md under that hash, as common.JUDGED says, and later runs of --all leave it out until its text
  changes. The limit of 500 characters is never left out.

The files read are the Markdown files that git tracks or would track, except five kinds:

- those in ignore/, which Lalima does not read;
- Director's message, any file named DIRECTOR_ANSWER.md;
- the bookkeeping that every project holds, any file named worklog.md, CHECKPOINT.md, STATE.md, JUDGED.md or
  REVIEW.md, templates included, which Director does not read;
- the copies of Ouroboros's shared files, whose text is checked in Ouroboros;
- the project's records, the files that it keeps as they are, such as the transcript of a conversation, since
  restructuring a record would falsify it. The project's pyproject.toml lists them by glob patterns of whole paths,
  as common.records says: `records = ["conversations/*/original.md"]`, under `[tool.ouroboros]`.

The last commit is read the same way, with the records that the project lists now.
"""

from __future__ import annotations

import pathlib
import re
import subprocess
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from ouroboros import common, hygiene

LISTED = 400
"""The length, in characters, over which a passage is listed: about three lines of a wide window."""

LIMIT = 500
"""The length, in characters, over which a changed passage fails the check."""

LONG_SENTENCE = 40
"""The number of words over which a sentence is listed at the cleanup."""

SKIPPED = frozenset(
    {
        "DIRECTOR_ANSWER.md",
        *(
            pathlib.PurePosixPath(path).name
            for path in (common.WORKLOG, common.CHECKPOINT, common.STATE, common.JUDGED, common.REVIEW)
        ),
    }
)
"""The Markdown files never read: Director's message, and the bookkeeping, which Director does not read."""

HIDDEN = re.compile(common.MARK + r"[MR]?\|.*?\|>|<!--.*?-->|<a id=\"[^\"]*\"></a>", re.DOTALL)
"""What a reader of a passage does not count as its text: Director's inline notes and, in paired mode, the comments
of M and R, signed in their opening marks, but for a mark written in code or quotes, which hygiene.py also takes for
a mention; HTML comments; and anchors written in HTML, which a reader does not see."""

MARK = "\0"
"""What stands for hidden text on each line it held, so that a line holding nothing else still continues its
paragraph rather than ending it, as a blank line would."""

LINK = re.compile(r"\[([^\]]*)\]\(([^)]*)\)")
"""A Markdown link: its text, which alone a reader sees, the first group, and its target the second."""

ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*)$")
"""The first line of a list item, its text after the marker."""


SENTENCE_END = re.compile(
    r"(?<=[.!?])(?<![A-Za-z]\.[A-Za-z]\.)(?<!\bal\.)(?<!\bcf\.)(?<!\betc\.)(?<!\bvs\.)\s+(?=[A-Za-z`\"(\[*]|[\w-]+[./_]\w)"
)
"""The space after a sentence's final mark, before the next sentence's first letter, of either case, as in a name
such as mutmut's, its opening mark, or a path such as 2026/notes.md; but not after an abbreviation, such as e.g.,
w.r.t., et al., cf., etc. or vs., which a word in lower case often follows within one sentence."""


@dataclass(frozen=True, slots=True)
class Passage(common.Located):
    """A paragraph or a list item of the file `path`, opening at the line `line`, whose text, as a reader sees it,
    is `text`, and whose links lead to `targets`, in order."""

    targets: tuple[str, ...] = ()

    def __str__(self) -> str:
        found = f"{len(self.text)} characters [{common.digest(self.text)}]"
        return f"{self.path}:{self.line}: {found}: {excerpt(self.text)}"


@dataclass(frozen=True, slots=True)
class Sentence:
    """A sentence of `words` words in the passage `passage`, whose text is `text`."""

    passage: Passage
    words: int
    text: str

    def __str__(self) -> str:
        found = f"a sentence of {self.words} words [{common.digest(self.text)}]"
        return f"{self.passage.path}:{self.passage.line}: {found}: {excerpt(self.text)}"


def excerpt(text: str) -> str:
    """The opening of `text`, enough to find it in its file."""
    return text if len(text) <= 70 else text[:70] + "…"


def joined(lines: Sequence[str]) -> str:
    """The `lines` of a passage as one line: joined by spaces, without the marks of a quotation and of hidden text."""
    return " ".join(line.strip().removeprefix(">").strip() for line in lines).replace(MARK, " ")


def visible(lines: Sequence[str]) -> str:
    """The text that a reader sees of a passage made of `lines`: joined by spaces, each link reduced to its text."""
    return " ".join(LINK.sub(r"\1", joined(lines)).split())


def targets(lines: Sequence[str]) -> tuple[str, ...]:
    """The targets of the links of a passage made of `lines`, in order, a link broken over two lines included."""
    return tuple(target for _, target in LINK.findall(joined(lines)))


def marked(text: str) -> str:
    """`text` with each hidden span replaced by a mark on each line it held, the line breaks kept."""
    return HIDDEN.sub(lambda found: MARK + ("\n" + MARK) * found.group().count("\n"), text)


def passages(path: str, text: str) -> list[Passage]:
    """The passages of the Markdown file at `path`, whose text is `text`, in order."""
    found: list[Passage] = []
    lines: list[tuple[int, str]] = []

    def close() -> None:
        """Ends the passage that `lines` holds, if any, and keeps it unless a reader sees nothing of it."""
        texts = [line for _, line in lines]
        if lines and (shown := visible(texts)):
            found.append(Passage(path, lines[0][0], shown, targets(texts)))
        lines.clear()

    fenced = False
    for number, line in enumerate(marked(text.replace("\r\n", "\n")).split("\n"), start=1):
        if common.FENCE.match(line):
            close()
            fenced = not fenced
        elif fenced or line.strip() in ("", ">") or line.lstrip().startswith(("#", "|")):
            close()
        elif item := ITEM.match(line):
            close()
            lines.append((number, item.group(1)))
        else:
            lines.append((number, line))
    close()
    return found


def sentences(passage: Passage) -> list[Sentence]:
    """The sentences of `passage` that are over the long sentence's number of words."""
    split = SENTENCE_END.split(passage.text)
    return [Sentence(passage, len(s.split()), s) for s in split if len(s.split()) > LONG_SENTENCE]


POINTER = 300
"""The length, in characters, over which a changed passage that points to a decision fails the check: about a
sentence and the text of its link."""

POINTING = frozenset({common.ANSWER, "open-questions.md"})
"""The files whose passages point to a decision that another place develops: Lalima's answer, which asks for it, and
the index of what is open, by their names."""

DECISION = re.compile(r"open-questions\.md#decisions-that-await-director|proposals/open/[^#\s]+\.md#\S*decision\S*")
"""The target of a link to a decision that awaits Director: the section of open-questions.md that lists them, or a
heading of an open proposal that names a decision, as "3. Decision K1. The threshold" does."""

RESTATED = 0.7
"""The share of a sentence's words, found in one passage of a linked file, from which the sentence is listed. At this
share, the listing of an answer in which a cold read had reported three passages as restatements held a sentence of
each, among 10 sentences listed of 26; on ten other answers, of four projects, it listed 0 to 10 sentences."""

FEWEST = 6
"""The number of distinct words under which a sentence is too short to be listed as a restatement."""

COMMON = frozenset({
    "the", "and", "but", "nor", "for", "with", "from", "into", "onto", "over", "under", "after", "before", "since",
    "until", "while", "about", "against", "between", "through", "during", "without", "within", "than", "then",
    "there", "here", "that", "this", "these", "those", "which", "who", "whom", "whose", "what", "when", "where",
    "how", "why", "not", "are", "was", "were", "been", "being", "its", "his", "her", "their", "our", "your", "you",
    "she", "they", "them", "does", "did", "done", "has", "have", "had", "will", "would", "can", "could", "may",
    "might", "must", "shall", "should", "each", "every", "any", "some", "all", "one", "two", "both", "more", "most",
    "less", "such", "only", "also", "still", "now", "once", "per", "out",
})  # fmt: skip
"""The commonest words of three letters or more, which count toward no restatement."""

WORD = re.compile(r"[a-z]+(?:['’-][a-z]+)*")
"""A word of a text in lower case, an apostrophe or a hyphen joining its parts."""

ENDINGS = ("ing", "ed", "es", "s")
"""The endings that a word's stem leaves out, the longest first."""

TARGET = re.compile(r"\]\(([^)#\s]+\.md)(?:#[^)]*)?\)")
"""A link to a Markdown file, its path the group, the anchor of a heading left out."""

NAMED_PATH = re.compile(r"(?<![\w./-])([\w-]+(?:/[\w.-]+)*\.md)\b")
"""A Markdown file named by its path in plain text, as open-questions.md names the proposal that develops a
decision: "proposals/open/example.md"."""

RESTATING = (common.ANSWER, "open-questions.md")
"""The files whose sentences are compared with the files that they link to or name: Lalima's answer, which concludes
from them, and the index of what is open, which points to where each question is developed."""

ROW = re.compile(r"^\s*\|(.*)\|\s*$")
"""A row of a table, its cells the group."""


@dataclass(frozen=True, slots=True)
class Restated:
    """A `sentence` of a file of RESTATING, found at the line where its passage opens: the share `share` of its words
    occurs in `source`, a passage of a file that the file links to or names."""

    sentence: common.Located
    share: float
    source: Passage

    def __str__(self) -> str:
        where = f"{self.source.path}:{self.source.line}"
        found = f"{self.sentence.path}:{self.sentence.line}"
        return f"{found}: {self.share:.0%} of its words are in {where}: {excerpt(self.sentence.text)}"


def stem(word: str) -> str:
    """`word` without its ending, where it has one of the commonest after three letters or more, so that "lists" and
    "listed" count as one word."""
    ending = next((ending for ending in ENDINGS if word.endswith(ending) and len(word) - len(ending) >= 3), "")
    return word.removesuffix(ending)


def words(text: str) -> frozenset[str]:
    """The distinct words of `text` that count toward a restatement, by their stems: those of three letters or more
    that are not among the commonest."""
    return frozenset(stem(word) for word in WORD.findall(text.lower()) if len(word) > 2 and word not in COMMON)


def rows(path: str, text: str) -> list[Passage]:
    """The rows of the tables of the Markdown file at `path`, whose text is `text`, each as a passage of what a reader
    sees of it, such as an entry of a glossary; a row without a word, such as the dashes under a table's head, is left
    out."""
    numbered = enumerate(marked(text).split("\n"), start=1)
    matched = ((number, ROW.match(line)) for number, line in numbered)
    shown = ((number, visible([row.group(1).replace("|", " ")])) for number, row in matched if row)
    return [Passage(path, number, cells) for number, cells in shown if words(cells)]


def restated_in(path: str, text: str, linked: Mapping[str, str]) -> list[Restated]:
    """The sentences of the file at `path`, of text `text`, that may restate one of `linked`, the texts of the
    Markdown files that it links to or names, by their paths, as the module's docstring says: each with the passage
    or the row that holds the largest share of its words."""
    units = [
        unit
        for source, linked_text in linked.items()
        for unit in passages(source, linked_text) + rows(source, linked_text)
    ]
    sources = {unit: words(unit.text) for unit in units}
    found: list[Restated] = []
    for passage in passages(path, blanked(LINK, text)) if sources else []:
        for sentence in SENTENCE_END.split(passage.text):
            mine = words(sentence)
            source = max(sources, key=lambda unit, mine=mine: shared(mine, sources[unit]))
            share = shared(mine, sources[source])
            if len(mine) >= FEWEST and share >= RESTATED:
                found.append(Restated(common.Located(path, passage.line, sentence), share, source))
    return found


def shared(mine: frozenset[str], theirs: frozenset[str]) -> float:
    """The share of the words `mine`, those of a sentence, that `theirs`, those of a passage, holds too."""
    return len(mine & theirs) / max(len(mine), 1)


def restated(root: pathlib.Path) -> list[Restated]:
    """The sentences of the files of RESTATING in the repository at `root` that may restate a Markdown file of the
    repository that they link to or name by its path; none for a file that the repository lacks."""
    found: list[Restated] = []
    for name in RESTATING:
        if not (root / name).is_file():
            continue
        text = (root / name).read_text()
        named = {*TARGET.findall(text), *NAMED_PATH.findall(LINK.sub(" ", text))}
        targets = sorted(target for target in named if "://" not in target and target != name)
        found += restated_in(name, text, {t: (root / t).read_text() for t in targets if (root / t).is_file()})
    return found


GLOSSARIES = ("docs/glossary.md", "ouroproject.glossary.md")
"""The glossaries whose terms the answer links to: the project's own, and the working agreement's."""


QUALIFIER = re.compile(r"(?:in|of|for|at|on) \S")
"""A part of a heading, after a comma, that qualifies the term before it rather than naming another, as in "model,
in a test"."""


@dataclass(frozen=True, slots=True)
class Unlinked:
    """A term `term` of the glossary `glossary` that the answer uses at the line `line`, its first use, and never
    links to its entry."""

    line: int
    term: str
    glossary: str

    @property
    def text(self) -> str:
        """The finding's text, under whose hash JUDGED.md lists a term judged to read in its plain sense: the term."""
        return self.term

    def __str__(self) -> str:
        found = f'"{self.term}" [{common.digest(self.term)}]'
        return f"{common.ANSWER}:{self.line}: {found} is not linked to its entry in {self.glossary}"


def entries(text: str) -> dict[str, str]:
    """The terms of a glossary of text `text`, each with the anchor of its entry: the headings of the deepest level
    that the glossary uses, its title aside, a heading that names several terms, separated by commas, giving each of
    them."""
    found = [heading for heading in common.headings(text) if heading.level > 1]
    deepest = max((heading.level for heading in found), default=0)
    terms: dict[str, str] = {}
    for heading in found:
        if heading.level == deepest:
            named = [part for part in heading.title.split(", ") if not QUALIFIER.match(part)]
            terms |= dict.fromkeys(named, hygiene.slug(heading.title))
    return terms


def term_pattern(term: str) -> re.Pattern[str]:
    """What a use of `term` looks like: the term as a whole word, singular or plural, in any case where the term has
    no capital letter, so that "ouroproject" matches "Ouroprojects", but "M" never matches "m". A term of over three
    letters that ends in "s" may be a plural, as "docs" is, or a singular, as "loss" is, so it also matches the word
    without its "s": "docs" matches "doc", and "loss" matches "losses" but not "loses"."""
    singular = term.removesuffix("s") if len(term) > 3 else term
    flags = re.IGNORECASE if term == term.lower() else 0
    return re.compile(rf"(?<![\w./-])(?:{re.escape(term)}(?:s|es)?|{re.escape(singular)})(?![\w-]|\.\w)", flags)


CODE = re.compile(r"`[^`]*`")
"""A span of code, in which a word names code rather than a term."""


def blanked(pattern: re.Pattern[str], text: str) -> str:
    """`text` with each match of `pattern` replaced by a space and by the line ends that the match holds, as a fenced
    block of code or a link over two lines does, so that every line keeps its number."""
    return pattern.sub(lambda found: " " + "\n" * found[0].count("\n"), text)


@dataclass(frozen=True, slots=True)
class Term:
    """A glossary's `term`, the `path` of its glossary, the `pattern` that finds its uses (term_pattern), and whether
    the answer links to its entry, `linked`."""

    term: str
    path: str
    pattern: re.Pattern[str]
    linked: bool


def answer_terms(answer: str, glossaries: Mapping[str, str]) -> list[Term]:
    """The terms of `glossaries`, the texts of the glossaries by their paths, the longest first, each marked as linked
    where an answer of text `answer` links to its entry. A term that names a path by a dot or a slash, such as
    "open-questions.md" or "lalima/", also counts as linked where a link of the answer leads to that path or within
    it, as to a heading of the file or to a file of the folder."""
    terms = [(term, path, anchor) for path, text in glossaries.items() for term, anchor in entries(text).items()]
    linked = set(LINK_TARGET.findall(answer))
    found: list[Term] = []
    for term, path, anchor in sorted(terms, key=lambda entry: -len(entry[0])):
        names_path = ("." in term or "/" in term) and any(target.startswith(term) for target in linked)
        found.append(Term(term, path, term_pattern(term), f"{path}#{anchor}" in linked or names_path))
    return found


def unlinked_in(answer: str, glossaries: Mapping[str, str]) -> list[Unlinked]:
    """The terms of `glossaries`, the texts of the glossaries by their paths, that an answer of text `answer` uses but
    never links to (answer_terms), each at its first use, in the order of the answer's lines. A use inside a longer
    term's use belongs to the longer term, so that "round of the cold read" holds no use of "cold read". Spans of code
    are left out, and so are links, whose text can hold no second link, so that a linked "public ouroproject" holds
    no use of "ouroproject"."""
    terms = answer_terms(answer, glossaries)
    first: dict[tuple[str, str], int] = {}
    seen = blanked(LINK, blanked(CODE, answer))
    units = passages(common.ANSWER, seen) + rows(common.ANSWER, seen)
    for unit in sorted(units, key=lambda unit: unit.line):
        claimed: list[range] = []
        for found in terms:
            for use in found.pattern.finditer(unit.text):
                span = range(use.start(), use.end())
                if any(span.start < other.stop and other.start < span.stop for other in claimed):
                    continue
                claimed.append(span)
                if not found.linked:
                    first.setdefault((found.term, found.path), unit.line)
    return sorted((Unlinked(line, term, path) for (term, path), line in first.items()), key=lambda u: (u.line, u.term))


LINK_TARGET = re.compile(r"\]\(([^)\s]+)\)")
"""The target of a Markdown link."""


def glossaries_of(root: pathlib.Path) -> dict[str, str]:
    """The texts of the glossaries that the repository at `root` has, by their paths."""
    return {name: (root / name).read_text() for name in GLOSSARIES if (root / name).is_file()}


def unlinked(root: pathlib.Path) -> list[Unlinked]:
    """The glossary terms that the answer of the repository at `root` uses but never links to, as `unlinked_in` says,
    but for those that its JUDGED.md lists as read in their plain sense, such as "turn"; none where the repository has
    no answer."""
    path = root / common.ANSWER
    return unjudged(root, unlinked_in(path.read_text(), glossaries_of(root)) if path.is_file() else [])


def git_paths(root: pathlib.Path, *arguments: str) -> list[str]:
    """The paths that the git command of `arguments` lists, separated by NUL characters; none if the command fails,
    as `git diff HEAD` does in a repository without a commit."""
    done = subprocess.run(["git", *arguments], cwd=root, capture_output=True, check=False)
    return [path for path in done.stdout.decode().split("\0") if path] if done.returncode == 0 else []


def readable(path: str) -> bool:
    """Whether prose.py reads the file at `path`, as far as its path tells: a Markdown file, outside ignore/, and
    neither Director's message nor bookkeeping."""
    return path.endswith(".md") and pathlib.PurePosixPath(path).name not in SKIPPED and not path.startswith("ignore/")


def readable_paths(root: pathlib.Path, paths: Iterable[str]) -> list[str]:
    """Those of `paths` that prose.py reads, as far as a path tells: the readable ones that are no record of the
    repository at `root`."""
    records = common.records(root)
    return [path for path in paths if readable(path) and not common.matches(path, records)]


def read(root: pathlib.Path, paths: Iterable[str]) -> dict[str, str]:
    """The texts of the files at `paths` under `root` that prose.py reads, by their paths; a copy of a shared file,
    which its stamp shows, is not read."""
    texts: dict[str, str] = {}
    for path in readable_paths(root, paths):
        if (root / path).is_file():
            text = (root / path).read_text()
            if not common.stamped(text):
                texts[path] = text
    return texts


def committed_texts(root: pathlib.Path, commit: str) -> set[str]:
    """The texts of the passages of the files of `commit` that prose.py reads."""
    paths = readable_paths(root, git_paths(root, "ls-tree", "-r", "-z", "--name-only", commit))
    texts = common.texts_at(root, commit, paths)
    return {passage.text for path, text in texts.items() for passage in passages(path, text)}


def changed(root: pathlib.Path, since: str = "HEAD") -> list[Passage]:
    """The passages, in the files that prose.py reads, that differ from every passage of the commit `since`, the last
    one by default; in a repository without that commit, every passage."""
    found = subprocess.run(["git", "rev-parse", "--verify", "-q", since], cwd=root, capture_output=True, check=False)
    if found.returncode == 0:
        paths = git_paths(root, "diff", "-z", "--name-only", since)
        paths += git_paths(root, "ls-files", "-z", "--others", "--exclude-standard")
    else:
        paths = common.listed_files(root)
    texts = read(root, sorted(set(paths)))
    if not texts:
        return []
    old = committed_texts(root, since)
    return [p for path, text in texts.items() for p in passages(path, text) if p.text not in old]


def every_passage(root: pathlib.Path) -> list[Passage]:
    """Every passage of the files of the repository at `root` that prose.py reads."""
    return [p for path, text in read(root, common.listed_files(root)).items() for p in passages(path, text)]


def points(passage: Passage) -> bool:
    """Whether `passage` points to a decision that awaits Director: a passage of the answer or of open-questions.md
    that links to one."""
    name = pathlib.PurePosixPath(passage.path).name
    return name in POINTING and any(DECISION.fullmatch(target) for target in passage.targets)


def long_pointers(found: Iterable[Passage]) -> bool:
    """Whether some of the passages `found` point to a decision and are over the pointer's length, each such passage
    being printed."""
    long = [passage for passage in found if points(passage) and len(passage.text) > POINTER]
    return common.finish("Prose", long, f"passages over {POINTER} characters that point to a decision") != 0


QUESTIONS = "open-questions.md"
"""The index of what is open, at the repository's root, whose entries that refer to their question's place are
checked whole."""


LABELED = re.compile(r"^#{2,6} [A-Z][a-z]+ ([A-Z]+\d+)\. ")
"""The heading of an entry that a label opens, as "### Decision K1. The threshold" does: the label's identifier, such
as "K1", the group."""

BESIDE = 20
"""The length, in characters, over which the text apart from the references of an entry that refers to its question's
place fails the check: room for a word such as "See"."""


@dataclass(frozen=True, slots=True)
class Section:
    """A section of a Markdown text: its `heading`, a whole line with its marks, at the line `line`, and its `body`, up
    to the next heading of any level."""

    line: int
    heading: str
    body: str


def sections(text: str) -> list[Section]:
    """The sections of the Markdown text `text`, in order, one under each heading outside a code block; what comes
    before the first heading is in none."""
    lines = text.replace("\r\n", "\n").split("\n")
    starts = [heading.line for heading in common.headings("\n".join(lines))]
    ends = [*starts[1:], len(lines) + 1]
    return [
        Section(start, lines[start - 1], "\n".join(lines[start : end - 1]))
        for start, end in zip(starts, ends, strict=False)
    ]


CONCLUSION = 3
"""The most sentences that a section of the answer has for each file that it links to without being listed."""


@dataclass(frozen=True, slots=True)
class LongSection:
    """A `section` of the answer that has more than CONCLUSION `sentences` for each of the `files` files that it links
    to."""

    section: Section
    sentences: int
    files: int

    def __str__(self) -> str:
        measure = f"{self.sentences} sentences for {self.files} linked files"
        return f"{common.ANSWER}:{self.section.line}: {measure}: {self.section.heading.lstrip('# ')}"


def long_sections_in(answer: str) -> list[LongSection]:
    """The sections of an answer of text `answer` that have more than CONCLUSION sentences for each Markdown file of the
    repository that they link to, the glossaries and the answer itself aside. A link's text, which often quotes a
    heading such as "4. Decision K1. The threshold", ends no sentence."""
    found: list[LongSection] = []
    for section in sections(answer):
        linked = {path for path in TARGET.findall(section.body) if "://" not in path}
        files = len(linked - {*GLOSSARIES, common.ANSWER})
        read = passages(common.ANSWER, LINK.sub("a link", section.body))
        count = sum(len(SENTENCE_END.split(passage.text)) for passage in read)
        if files and count > CONCLUSION * files:
            found.append(LongSection(section, count, files))
    return found


def long_sections(root: pathlib.Path) -> list[LongSection]:
    """The sections of the answer of the repository at `root` that may say too much of the files that they link to, as
    `long_sections_in` finds them; none where the repository has no answer."""
    path = root / common.ANSWER
    return long_sections_in(path.read_text()) if path.is_file() else []


@dataclass(frozen=True, slots=True)
class Entry:
    """An entry of open-questions.md whose heading, at the line `line`, opens with a label of identifier
    `identifier`, and whose body, up to the next heading, is `body`."""

    line: int
    identifier: str
    body: str

    def unlink(self, link: re.Match[str]) -> str:
        """A space in place of `link` if it carries the identifier; else the link as it is."""
        return " " if carries(self.identifier, link.group(1), link.group(2)) else link.group()

    @property
    def shown(self) -> list[str]:
        """What a reader sees of each passage of the body, but for the links that carry the identifier."""
        return [passage.text for passage in passages(QUESTIONS, LINK.sub(self.unlink, self.body))]

    @property
    def refers(self) -> bool:
        """Whether the entry refers to its question's place: a link or a plain reference of its body carries the
        identifier."""
        linked = any(carries(self.identifier, text, target) for text, target in LINK.findall(self.body))
        return linked or any(plain_reference(self.identifier).search(text) for text in self.shown)

    @property
    def rest(self) -> str:
        """What a reader sees of the entry apart from its references, Director's notes left out."""
        plain = plain_reference(self.identifier)
        return " ".join(" ".join(plain.sub(" ", text) for text in self.shown).split())

    def __str__(self) -> str:
        found = f"{len(self.rest)} characters apart from the reference to the place of {self.identifier}"
        return f"{QUESTIONS}:{self.line}: {found}: {excerpt(self.rest)}"


def carries(identifier: str, text: str, target: str) -> bool:
    """Whether a link of text `text` and target `target` leads to the place of the question of `identifier`: a
    Markdown file, not on the web, whose link holds the identifier as a word of its text or of its anchor."""
    path, _, anchor = target.partition("#")
    named = re.search(rf"\b{identifier}\b", text) is not None or identifier.lower() in anchor.split("-")
    return path.endswith(".md") and "://" not in path and named


def plain_reference(identifier: str) -> re.Pattern[str]:
    """A reference in plain text to the place of the question of `identifier`: a Markdown file's path, then a quoted
    heading that holds the identifier or the label, as in `proposals/open/k.md, "5. Decision K1. The threshold"` or
    `proposals/open/k.md, Decision K1`."""
    return re.compile(rf"{NAMED_PATH.pattern},? (?:\"[^\"]*\b{identifier}\b[^\"]*\"|[A-Z][a-z]+ {identifier}\b)")


def labeled_entries(text: str) -> list[Entry]:
    """The entries of an index of what is open, of text `text`: its sections whose heading opens with a label."""
    labeled = ((section, LABELED.match(section.heading)) for section in sections(text))
    return [Entry(section.line, label.group(1), section.body) for section, label in labeled if label]


def referring(text: str) -> list[Entry]:
    """The entries of an index of what is open, of text `text`, that refer to their question's place: those whose
    heading opens with a label, whose identifier a link or a plain reference of the entry carries."""
    return [entry for entry in labeled_entries(text) if entry.refers]


def short_entries(root: pathlib.Path) -> bool:
    """Whether every entry of the open-questions.md of the repository at `root` that refers to its question's place
    has at most BESIDE characters apart from its references, each one that holds more being printed."""
    path = root / QUESTIONS
    long = [entry for entry in referring(path.read_text()) if len(entry.rest) > BESIDE] if path.is_file() else []
    noun = f"entries of {QUESTIONS} over {BESIDE} characters apart from the reference to their question's place"
    return common.finish("Prose", long, noun) == 0


def check(root: pathlib.Path, since: str = "HEAD") -> bool:
    """Whether no passage of the repository at `root` changed since the commit `since`, the last one by default, is
    over the limit, none that points to a decision is over the pointer's length, and no entry of open-questions.md
    that refers to its question's place has more than BESIDE characters apart from its references, each one that is
    being printed."""
    new = changed(root, since)
    overlong = [passage for passage in new if len(passage.text) > LIMIT]
    passed = common.finish("Prose", overlong, f"changed passages over {LIMIT} characters") == 0
    pointers = not long_pointers(new)
    return short_entries(root) and passed and pointers


def check_whole(root: pathlib.Path) -> bool:
    """Whether no passage of the repository at `root` is over the limit, each one that is being printed: the check
    that ends a cleanup of the whole project."""
    overlong = [passage for passage in every_passage(root) if len(passage.text) > LIMIT]
    return common.finish("Prose", overlong, f"passages over {LIMIT} characters in the whole project") == 0


def listing(root: pathlib.Path, every: bool) -> int:
    """Lists the passages over 400 characters of the repository at `root`: those changed since the last commit, with
    the answer's sentences that may restate a linked file, or, if `every`, those of every file, with every sentence
    over 40 words. A listing of the changed passages never fails; that of every file fails if a passage is over the
    limit."""
    if not every:
        new = changed(root)
        common.finish("Prose", [p for p in new if len(p.text) > LISTED], f"passages over {LISTED} characters")
        long_pointers(new)
        short_entries(root)
        common.finish("Prose", restated(root), f"sentences of {' or '.join(RESTATING)} that may restate a file")
        long = f"sections of {common.ANSWER} over {CONCLUSION} sentences for each file that they link to"
        common.finish("Prose", long_sections(root), long)
        common.finish(
            "Prose", unlinked(root), f"glossary terms that {common.ANSWER} uses without a link to their entry"
        )
        return 0
    all_passages = every_passage(root)
    long_passages = unjudged(root, [p for p in all_passages if len(p.text) > LISTED])
    common.finish("Prose", long_passages, f"passages over {LISTED} characters, not judged acceptable")
    print("Prose: a long sentence is often right; rewrite one only where it is hard to follow")
    long_sentences = unjudged(root, [s for p in all_passages for s in sentences(p)])
    common.finish("Prose", long_sentences, f"sentences over {LONG_SENTENCE} words, not judged acceptable")
    return 0 if check_whole(root) else 1


def unjudged[F: (Passage, Sentence, Unlinked)](root: pathlib.Path, findings: Sequence[F]) -> list[F]:
    """The `findings` that the JUDGED.md of the repository at `root` does not list as judged acceptable."""
    return common.unjudged(root, "prose.py", findings, lambda finding: common.digest(finding.text))


def hashes(root: pathlib.Path) -> frozenset[str]:
    """The hashes of every finding that the JUDGED.md of the repository at `root` may list for prose.py, judged or not:
    the long passages, the long sentences, and the glossaries' terms."""
    every = every_passage(root)
    found = [passage.text for passage in every if len(passage.text) > LISTED]
    found += [sentence.text for passage in every for sentence in sentences(passage)]
    found += [term for glossary in glossaries_of(root).values() for term in entries(glossary)]
    return frozenset(map(common.digest, found))


def main(argv: Sequence[str]) -> int:
    """Runs prose.py with the options and folder of `argv`, as the module's docstring says."""
    invocation = common.folder_and_flags(argv, {"--check", "--all"}, __doc__ or "")
    root, flags = invocation.root, invocation.flags
    if len(flags) > 1:
        print(__doc__)
        return 2
    if "--check" in flags:
        return 0 if check(root) else 1
    return listing(root, every="--all" in flags)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
