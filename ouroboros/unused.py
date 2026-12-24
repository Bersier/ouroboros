"""Lists what nothing in a project uses any more, where the focus Removal of a cleanup starts (AGENTS.recurring.md,
"1. The cleanup").

    py -3.15 -m ouroboros.unused [FOLDER]

FOLDER is the repository's root, the current folder by default. The listing has four kinds of lines:

- a line of JUDGED.md whose finding no tool makes any more, since the text that it judged has changed or is gone. The
  tools are prose.py, duplicates.py, docstrings.py, conventions.py and mutation.py. mutation.py's findings are those
  of its last run, and its lines are left out, with a notice, where no run left any. The lines of the Scala scanner,
  `ouroboros.ConventionsCheck`, and the line of names.py, which records a commit, are left out;
- an entry of a glossary that the rule on glossaries may exclude (AGENTS.core.md §6, "Words"): one of a single word in
  lower case, most often a common word, or one whose term fewer than three other files have. The project's proposals
  are left out, since each defines the terms that it coins, and so is the bookkeeping, which Director does not read.
  The glossaries are docs/glossary.md and ouroproject.glossary.md, the latter in Ouroboros alone, which checks what it
  shares;
- a proposal that no file names but the index of proposals/ and other proposals;
- a file of references/ that no file names but its index.

Each is a candidate, for Lalima to judge by asking what would be lost if it were gone. An adopted proposal, for one,
may hold the only account of why a rule stands.
"""

from __future__ import annotations

import pathlib
import re
import sys
from collections.abc import Iterable, Mapping, Sequence

from ouroboros import common, conventions, docstrings, duplicates, hygiene, mutation, prose


def current_hashes(root: pathlib.Path) -> dict[str, frozenset[str]]:
    """The hashes of every finding that each tool of the repository at `root` makes now, judged or not, by the tool's
    name; mutation.py is left out where it has no run to read, with a notice if it has judgments."""
    found = {
        "prose.py": prose.hashes(root),
        "conventions.py": conventions.hashes(root),
        "docstrings.py": docstrings.hashes(root),
        "duplicates.py": duplicates.hashes(root),
    }
    mutants = mutation.hashes(root)
    if mutants is not None:
        return found | {"mutation.py": mutants}
    if common.judged(root, "mutation.py"):
        print("Unused: mutation.py has no run here, so its lines of JUDGED.md are not checked")
    return found


def dead_judgments(root: pathlib.Path, hashes: Mapping[str, frozenset[str]]) -> list[str]:
    """The lines of the JUDGED.md of the repository at `root` that judge a finding none of whose `hashes`, those of
    the findings that each tool makes now, is theirs."""
    return [
        f"{common.JUDGED}: {tool} {key}, whose finding is gone: {reason}"
        for tool, current in hashes.items()
        for key, reason in common.judgments(root, tool).items()
        if key not in current
    ]


FEWEST_FILES = 3
"""The number of files that use a term from which it may have a glossary entry, set by AGENTS.core.md §6, "Words"."""

OPENING_LENGTH = 4
"""The number of a term's first letters that a text is searched for first, a quick search that spares the slow one, for
the whole word, where it finds nothing. Any small number serves."""

ONE_WORD = re.compile(r"[a-z]+")
"""A term of a single word in lower case, such as "window"."""


def uses(term: str, texts: Iterable[str]) -> int:
    """The number of `texts` that have the `term` of a glossary as a whole word, singular or plural. A term such as
    "label of an item" is used by its part before `of` or `for`, "label"."""
    pattern = prose.term_pattern(re.split(r" (?:of|for) ", term)[0])
    opening = term.partition(" ")[0][:OPENING_LENGTH].lower()
    return sum(1 for text in texts if opening in text.lower() and pattern.search(text))


def doubtful_entries(texts: Mapping[str, str]) -> list[str]:
    """The entries of the glossaries among `texts`, a project's texts by their paths, that the rule on glossaries may
    exclude, as the module's docstring says, the copies of shared glossaries aside."""
    found: list[str] = []
    for glossary in prose.GLOSSARIES:
        own = texts.get(glossary, "")
        aside = {path for path in texts if pathlib.PurePosixPath(path).name in prose.SKIPPED}
        aside |= {glossary, *(path for path in texts if path.startswith("proposals/"))}
        others = [text for path, text in texts.items() if path not in aside]
        for term in prose.entries(own) if own and not common.stamped(own) else ():
            if ONE_WORD.fullmatch(term):
                found.append(f'{glossary}: the term "{term}", a single word')
            elif (count := uses(term, others)) < FEWEST_FILES:
                found.append(f'{glossary}: the term "{term}", in fewer than {FEWEST_FILES} other files: {count}')
    return found


def unnamed_files(texts: Mapping[str, str]) -> list[str]:
    """The files of proposals/ and of references/ among `texts`, a project's texts by their paths, that no text names
    but the folder's index and, for a proposal, other proposals."""
    found: list[str] = []
    for path in texts:
        folder, _, name = path.partition("/")
        if folder not in ("proposals", "references") or name == "index.md" or not path.endswith(".md"):
            continue
        named = re.compile(rf"(?<![\w.-]){re.escape(pathlib.PurePosixPath(path).name)}(?![\w-])")
        apart = "proposals/" if folder == "proposals" else "references/index.md"
        others = (text for other, text in texts.items() if other != path and not other.startswith(apart))
        if not any(named.search(text) for text in others):
            found.append(
                f"{path}, which no file names but the index{' and proposals' if folder == 'proposals' else ''}"
            )
    return found


def unused(root: pathlib.Path) -> list[str]:
    """What nothing in the repository at `root` uses any more, as the module's docstring says."""
    texts = hygiene.texts_in(root, common.listed_files(root))
    return [*dead_judgments(root, current_hashes(root)), *doubtful_entries(texts), *unnamed_files(texts)]


def main(argv: Sequence[str]) -> int:
    """Lists what nothing uses in the repository that `argv` names, or the current folder; with an option, it prints
    its usage."""
    root = common.folder_and_flags(argv, frozenset(), __doc__ or "").root
    return common.finish("Unused", unused(root), "things that nothing uses")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
