"""Lists what nothing in a project uses any more, where the focus Removal of a cleanup starts (AGENTS.recurring.md,
"1. The cleanup").

    py -3.15 -m ouroboros.unused [FOLDER]

FOLDER is the repository's root, the current folder by default. The listing has four kinds of lines:

- a line of JUDGED.md whose finding no tool makes any more, since the text that it judged has changed or is gone. The
  tools are prose.py, duplicates.py, docstrings.py, conventions.py and mutation.py. mutation.py's findings are those
  of its last run, and its lines are left out, with a notice, where no run left any. The lines of the Scala scanner,
  `ouroboros.ConventionsCheck`, and the line of names.py, which records a commit, are left out;
- a term of a glossary that no other file has, the project's proposals aside, since each defines the terms that it
  coins. The glossaries are docs/glossary.md and ouroproject.glossary.md, the latter in Ouroboros alone, which checks
  what it shares;
- a proposal that no file names but the index of proposals/ and other proposals;
- a file of references/ that no file names but its index.

Each is a candidate, for Lalima to judge by asking what would be lost if it were gone. An adopted proposal, for one,
may hold the only account of why a rule stands.
"""

from __future__ import annotations

import pathlib
import re
import sys
from collections.abc import Mapping, Sequence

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


def unused_terms(texts: Mapping[str, str]) -> list[str]:
    """The terms of the glossaries among `texts`, a project's texts by their paths, that no other of its texts has, as
    a whole word, singular or plural, the proposals and the copies of shared glossaries aside. A term such as "label
    of an item" is used by its part before `of` or `for`, "label"."""
    found: list[str] = []
    for glossary in prose.GLOSSARIES:
        own = texts.get(glossary, "")
        others = [text for path, text in texts.items() if path != glossary and not path.startswith("proposals/")]
        for term in prose.entries(own) if own and not common.stamped(own) else ():
            pattern = prose.term_pattern(re.split(r" (?:of|for) ", term)[0])
            opening = term.partition(" ")[0][:4].lower()
            if not any(opening in text.lower() and pattern.search(text) for text in others):
                found.append(f'{glossary}: the term "{term}", which no other file has')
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
    return [*dead_judgments(root, current_hashes(root)), *unused_terms(texts), *unnamed_files(texts)]


def main(argv: Sequence[str]) -> int:
    """Lists what nothing uses in the repository that `argv` names, or the current folder; with an option, it prints
    its usage."""
    root = common.folder_and_flags(argv, frozenset(), __doc__ or "").root
    return common.finish("Unused", unused(root), "things that nothing uses")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
