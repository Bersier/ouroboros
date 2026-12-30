"""The export and the import of a public ouroproject, a project whose results Director publishes in a public
repository while its machinery and its discussions stay in a private one.

    py -3.15 -m ouroboros.public export MESSAGE
    py -3.15 -m ouroboros.public import

The two repositories are folders of one folder, the project's, which lies in Director's folder of repositories beside
Ouroboros. The private repository is an ordinary ouroproject, which holds everything, the results included, and in
which the sessions work; the public one holds the files of the public list alone. The private repository's
lalima/public.toml (common.PUBLIC), which no list publishes, names both: the public repository by its path from the
private one's root, and the list by glob patterns of whole paths, matched as the records' are (common.matches). A
folder named `independent`, which holds the code of an independent design, stays private unless a pattern names it
(publishes). The file may also list private words, such as the name of a private project, which nothing public may
contain (words_in):

    public_repository = "../project"
    public = ["README.md", "build.sbt", "src/main/**"]
    private_words = ["Secretproject"]

`export`, from the private repository's root, makes the public repository hold exactly the listed files of the
private repository's last commit:

1. it refuses, writing nothing, where the public repository is not the private one's sibling, where it has changes
   not committed or commits not yet imported, where a remote of the private repository has the address of one of the
   public repository's, since a push there would publish everything, and where MESSAGE contains a private word or a
   line that names a co-author, as an AI agent's program may require of every commit, since Director
   wants none in a public message;
2. it copies the listed files' contents from the private repository's objects into the public repository's, so that
   each file keeps its bytes, but for two things that are not the file's own (common.own_text): the stamp line of a
   copy of a shared file, which names Ouroboros and which only the private repository's checks read, and an inline note
   of Director's that a turn left for a later one. It builds their tree there, and refuses a list that matches no
   file, and a listed submodule;
3. it checks that tree out in the public repository, which deletes the files off the list, and commits it under
   MESSAGE alone, written for the public; where the commit fails, as when a hook refuses it, it puts the public
   repository's files back as they were;
4. it records the export in the private repository, by an empty commit there with the trailer `Exported-as:` and the
   public commit's hash. So the private repository names the public one's commits, and nothing in the public one shows
   that a private one exists;
5. it checks that the public commit holds exactly the files of step 2, and prints each file that it added, changed or
   deleted, for Director to see before pushing the public repository.

It commits nothing where the public repository already holds exactly the files of step 2. It does nothing, with a
notice, where the public repository's folder is missing, as in a cloud session, whose work the next local turn
exports. Nothing reaches the public before Director pushes.

`import`, from the private repository's root, applies to it each public commit not yet imported, such as an outside
contributor's, oldest first, by `git am -3`, which merges a conflicting change by a three-way merge where it can. Each
imported commit gets the trailer `Imported-from:` and the public commit's hash; where the private repository already
has the commit's changes, an empty commit carries the trailer. It refuses, applying nothing, where
the private repository has changes not committed, where a commit changes a path off the list, which the next export
would delete, or a copy of a shared file, which only Ouroboros edits (AGENTS.core.md §3), and where a commit is a
merge, which a pull request merged by squashing or rebasing avoids. Where
`git am` fails on a commit, it stops, puts the private repository back as it was before that commit, and names it, the
commits before it staying imported.

The public commits not yet imported are found from the newest commit of the public repository's first line of history
that the private repository knows: one that a trailer of its own commits names, as an export or as an imported commit,
or a commit of its own history, which holds the public repository's commits from where it started as a clone. They
are the commits made after it, those already imported left out. A public repository none of whose commits the private
repository knows is refused.

`turn.py end` runs the export after the turn's commit, under the message of its option `--public`, and hygiene.py
checks the rules of the list at every commit: that it publishes no private file (PRIVATE), that no listed Markdown
file links to a file off the list, a link that would break in the public repository, and that no listed file contains
a private word; and in Ouroboros, that a list which publishes vendored.txt publishes every shared file that it names.
"""

from __future__ import annotations

import os
import pathlib
import re
import subprocess
import sys
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from ouroboros import common

EXPORTED_AS = "Exported-as"
"""The trailer of an export's record in the private repository, which names the public commit made."""

RECORD = "Record of an export to the public repository"
"""The subject of an export's record, an empty commit of the private repository on the commit exported."""

ALREADY_MADE = "Record of a public commit whose changes were already made"
"""The subject of the record of an imported commit that changes nothing, an empty commit of the private repository."""

IMPORTED_FROM = "Imported-from"
"""The trailer of an imported commit in the private repository, which names the public commit imported."""

PRIVATE = (
    f"{common.AGENT_FOLDER}/**",
    "AGENTS.md",
    "CLAUDE.md",
    "DIRECTOR_ANSWER.md",
    "LALIMA_ANSWER.md",
    "open-questions.md",
    "proposals/**",
    "ouroboros.txt",
)
"""The files that no public list may publish, by glob patterns: the agent's files, the working agreement's files that
an agent reads at its start, the two answers, the open questions, the proposals, and ouroboros.txt, the record of the
templates received, which no public repository holds, so that the tools tell the private repository by it. In
Ouroboros, the shared files among them may be published, being its product, those that its vendored.txt names."""

SUBMODULE = "160000"
"""The mode of a submodule in a git tree, a commit of another repository, whose contents the export cannot copy."""


class Refused(Exception):
    """A refusal of the export or of the import, with its reason."""


@dataclass(frozen=True, slots=True)
class Entry:
    """A file of a git tree: its `mode`, such as 100644, and the hash of its contents, `blob`."""

    mode: str
    blob: str


@dataclass(frozen=True, slots=True)
class Pair:
    """A public ouroproject's two repositories, `private` and `public`, the glob `patterns` of the public list, and
    the private `words`."""

    private: pathlib.Path
    public: pathlib.Path
    patterns: tuple[str, ...]
    words: tuple[str, ...]


def pair(root: pathlib.Path) -> Pair | None:
    """The public ouroproject whose private repository is at `root`, as its settings name it (common.PUBLIC); None
    where they name no public repository."""
    public = common.public_repository(root)
    if public is None:
        return None
    return Pair(root.resolve(), public, common.public_patterns(root), common.private_words(root))


def present(root: pathlib.Path) -> Pair | None:
    """The public ouroproject whose private repository is at `root`, as `pair` gives it, where its public repository
    is at the path named; None where none is named or none is there, as in a cloud session."""
    found = pair(root)
    return found if found is not None and (found.public / ".git").exists() else None


def git(
    folder: pathlib.Path,
    *arguments: str,
    data: bytes = b"",
    environment: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[bytes]:
    """Git run in `folder` with `arguments`, `data` on its input and the variables `environment` added to this
    process's; a failure does not stop the run."""
    variables = {**os.environ, **(environment or {})}
    return subprocess.run(["git", *arguments], cwd=folder, input=data, capture_output=True, env=variables, check=False)


def succeeded(done: subprocess.CompletedProcess[bytes], folder: pathlib.Path) -> bytes:
    """What the run of git `done`, in `folder`, printed; its failure is a refusal, with git's own message."""
    if done.returncode != 0:
        raise Refused(f"`{' '.join(done.args)}` failed in {folder}: {done.stderr.decode().strip()}")
    return done.stdout


def output(folder: pathlib.Path, *arguments: str, data: bytes = b"") -> bytes:
    """What git prints when run in `folder` with `arguments`, `data` on its input; its failure is a refusal, with
    git's own message."""
    return succeeded(git(folder, *arguments, data=data), folder)


def has_commit(folder: pathlib.Path) -> bool:
    """Whether the repository at `folder` has a commit."""
    return git(folder, "rev-parse", "--verify", "--quiet", "HEAD").returncode == 0


def entries(listing: bytes, blob_field: int) -> dict[str, Entry]:
    """The files of a listing of git's, by path: lines ended by NUL, each its fields, then a tab and the path; the
    mode the first field, and the hash of the contents the field numbered `blob_field`."""
    found: dict[str, Entry] = {}
    for line in listing.decode().split("\0"):
        if line:
            head, _, path = line.partition("\t")
            fields = head.split()
            found[path] = Entry(fields[0], fields[blob_field])
    return found


def committed_tree(folder: pathlib.Path) -> dict[str, Entry]:
    """The files of the last commit of the repository at `folder`, by path; none before its first commit."""
    return entries(output(folder, "ls-tree", "-r", "-z", "--full-tree", "HEAD"), 2) if has_commit(folder) else {}


def staged_tree(folder: pathlib.Path) -> dict[str, Entry]:
    """The files of the index of the repository at `folder`, which its next commit would hold, by path."""
    return entries(output(folder, "ls-files", "--stage", "-z"), 1)


INDEPENDENT = "independent"
"""The name of the folder that holds the code of an independent design (AGENTS.independent.md, "2. The terms")."""


def publishes(patterns: Sequence[str], path: str) -> bool:
    """Whether the public list of glob `patterns` publishes the file at `path`: one of them matches it. The code of an
    independent design is published only by a pattern that names its folder, INDEPENDENT, as Director's decision to
    publish it would add, so that a pattern as wide as `src/**` leaves it out."""
    if INDEPENDENT not in pathlib.PurePosixPath(path).parent.parts:
        return common.matches(path, patterns)
    return common.matches(
        path, [pattern for pattern in patterns if INDEPENDENT in pathlib.PurePosixPath(pattern).parts]
    )


def listed(tree: Mapping[str, Entry], patterns: Sequence[str]) -> dict[str, Entry]:
    """The files of `tree` that the public list of `patterns` publishes."""
    return {path: entry for path, entry in tree.items() if publishes(patterns, path)}


def contents(folder: pathlib.Path, blobs: Iterable[str]) -> dict[str, bytes]:
    """The contents of the `blobs` of the repository at `folder`, by hash, read by one run of git."""
    wanted = sorted(set(blobs))
    printed = output(folder, "cat-file", "--batch", data="".join(f"{blob}\n" for blob in wanted).encode())
    found: dict[str, bytes] = {}
    start = 0
    for blob in wanted:
        size_end = printed.index(b"\n", start)
        size = int(printed[start:size_end].split()[2])
        found[blob] = printed[size_end + 1 : size_end + 1 + size]
        start = size_end + 2 + size
    return found


def contents_by_path(folder: pathlib.Path, tree: Mapping[str, Entry]) -> dict[str, bytes]:
    """The contents of the files of `tree`, a tree of the repository at `folder`, by path, its submodules left out."""
    files = {path: entry for path, entry in tree.items() if entry.mode != SUBMODULE}
    held = contents(folder, (entry.blob for entry in files.values()))
    return {path: held[entry.blob] for path, entry in files.items()}


def public_form(data: bytes) -> bytes:
    """What the public repository receives of a file whose contents are `data`: its own text, as step 2 of the module's
    docstring says, or `data` itself where that is the whole text, or where the file is no text."""
    text = common.decoded(data)
    own = None if text is None else common.own_text(text)
    return data if own is None or own == text else own.encode()


def published(found: Pair, tree: Mapping[str, Entry]) -> dict[str, Entry]:
    """The public tree of `tree`, a tree of the private repository restricted to the list: each file in its public
    form, whose contents are written into the public repository's objects where they differ from the private ones."""
    written = {
        path: output(found.public, "hash-object", "-w", "--stdin", data=form).decode().strip()
        for path, data in contents_by_path(found.private, tree).items()
        if (form := public_form(data)) != data
    }
    return {path: Entry(entry.mode, written.get(path, entry.blob)) for path, entry in tree.items()}


LETTER = r"[^\W\d_]"
"""A letter of any alphabet, as a regular expression."""


def words_in(text: str, words: Iterable[str]) -> list[str]:
    """Those of the private `words` that `text` contains, whatever the case of their letters and the blanks between
    their parts. A word is not found within a longer run of letters: "art" is found in "art_2.md", and not in "part"."""

    def contained(word: str) -> bool:
        """Whether `text` contains `word`."""
        parts = r"\s+".join(re.escape(part) for part in word.split())
        return re.search(rf"(?<!{LETTER}){parts}(?!{LETTER})", text, re.IGNORECASE) is not None

    return [word for word in words if contained(word)]


CO_AUTHOR = re.compile(r"^\s*co-authored-by:", re.IGNORECASE | re.MULTILINE)
"""The opening of a line of a commit's message that names a co-author, as GitHub reads it."""


def refuse_unfit(found: Pair, message: str) -> None:
    """Refuses, with its reason, a `message` for the public that contains a private word or names a co-author."""
    contained = words_in(message, found.words)
    if contained:
        raise Refused(f"the public message contains private words of {common.PUBLIC}: {', '.join(contained)}")
    if CO_AUTHOR.search(message):
        raise Refused("the public message has a line that names a co-author: leave it out")


def lines(folder: pathlib.Path, *arguments: str) -> list[str]:
    """The lines that git prints when run in `folder` with `arguments`, blank ones left out."""
    return [line for line in output(folder, *arguments).decode().splitlines() if line.strip()]


def pending(found: Pair) -> list[str]:
    """The public commits not yet imported into the private repository, oldest first, as the module's docstring says;
    a public repository none of whose commits the private repository knows is refused, and so is a pending merge."""
    if not has_commit(found.public):
        return []
    keys = f"key={EXPORTED_AS},key={IMPORTED_FROM}"
    named = set(lines(found.private, "log", f"--format=%(trailers:{keys},valueonly)"))
    known = named | set(lines(found.private, "rev-list", "HEAD"))
    base = next((commit for commit in lines(found.public, "rev-list", "--first-parent", "HEAD") if commit in known), "")
    if not base:
        raise Refused(f"no commit of {found.public} is known to the private repository, which starts as its clone")
    merges = set(lines(found.public, "rev-list", "--merges", f"{base}..HEAD")) - named
    if merges:
        raise Refused(f"the public commits {', '.join(sorted(merges))} are merges, which the import does not apply")
    return [commit for commit in lines(found.public, "rev-list", "--reverse", f"{base}..HEAD") if commit not in named]


def remote_addresses(folder: pathlib.Path) -> set[str]:
    """The addresses of the remotes of the repository at `folder`, a folder on this machine by its resolved path."""
    found: set[str] = set()
    for address in {line.split()[1] for line in lines(folder, "remote", "-v")}:
        path = folder / address
        found.add(str(path.resolve()) if "://" not in address and path.exists() else address)
    return found


def ready(found: Pair) -> None:
    """Refuses, with its reason, an export that step 1 of the module's docstring refuses."""
    if found.public.parent != found.private.parent:
        raise Refused(f"{found.public} is not beside the private repository, in the project's folder")
    if lines(found.public, "status", "--porcelain"):
        raise Refused(f"{found.public} has changes not committed")
    waiting = pending(found)
    if waiting:
        raise Refused(f"{found.public} has {len(waiting)} commits not yet imported: run `ouroboros.public import`")
    shared = remote_addresses(found.private) & (remote_addresses(found.public) | {str(found.public)})
    if shared:
        raise Refused(f"the private repository has a remote at {', '.join(sorted(shared))}, the public repository")


def exported_tree(found: Pair) -> dict[str, Entry]:
    """The public tree of the private repository's last commit, as step 2 of the module's docstring gives it, refused
    where the list matches no file of it, or matches a submodule."""
    tree = listed(committed_tree(found.private), found.patterns)
    if not tree:
        raise Refused("the public list matches no file of the private repository's last commit")
    submodules = sorted(path for path, entry in tree.items() if entry.mode == SUBMODULE)
    if submodules:
        raise Refused(f"the public list matches the submodules {', '.join(submodules)}, which the export cannot copy")
    return published(found, tree)


def copy_contents(found: Pair, tree: Mapping[str, Entry]) -> None:
    """Copies into the public repository's objects the contents of the files of `tree` that it lacks, packed by the
    private repository from its own objects."""
    blobs = sorted({entry.blob for entry in tree.values()})
    checked = output(found.public, "cat-file", "--batch-check", data="\n".join(blobs).encode() + b"\n")
    missing = [line.split()[0] for line in checked.decode().splitlines() if line.endswith(" missing")]
    if missing:
        pack = output(found.private, "pack-objects", "--stdout", data="\n".join(missing).encode() + b"\n")
        output(found.public, "unpack-objects", "-q", data=pack)


def written_tree(found: Pair, tree: Mapping[str, Entry]) -> str:
    """The hash of the git tree of `tree`'s files, written in the public repository through an index of its own, so
    that the public repository's index stays as it is."""
    with tempfile.TemporaryDirectory() as folder:
        index = {"GIT_INDEX_FILE": str(pathlib.Path(folder) / "index")}
        info = "".join(f"{entry.mode} {entry.blob}\t{path}\0" for path, entry in sorted(tree.items()))
        updated = git(found.public, "update-index", "-z", "--index-info", data=info.encode(), environment=index)
        succeeded(updated, found.public)
        return succeeded(git(found.public, "write-tree", environment=index), found.public).decode().strip()


def committed_export(found: Pair, tree: Mapping[str, Entry], message: str) -> None:
    """Checks the tree of `tree` out in the public repository and commits it under `message`, then records the export
    in the private repository; where the commit fails, puts the public repository back as it was."""
    copy_contents(found, tree)
    written = written_tree(found, tree)
    start = ("-m", "-u", "HEAD") if has_commit(found.public) else ("--reset", "-u")
    output(found.public, "read-tree", *start, written)
    done = git(found.public, "commit", "--quiet", "--file", "-", data=f"{message.strip()}\n".encode())
    if done.returncode != 0:
        git(found.public, "reset", "--quiet", "--hard")
        raise Refused(f"the public commit failed, and its files were put back: {done.stderr.decode().strip()}")
    record(found.private, RECORD, EXPORTED_AS, head(found.public))


def head(folder: pathlib.Path) -> str:
    """The last commit of the repository at `folder`, by its hash."""
    return output(folder, "rev-parse", "HEAD").decode().strip()


def record(private: pathlib.Path, subject: str, key: str, commit: str) -> None:
    """Records in the repository `private` that it knows the public `commit`: a commit under `subject`, on its last one
    and of the same tree, whose trailer `key` names `commit`. It is written by git's plumbing, so that no change staged
    or left in the repository's files enters it; it changes no file for a hook to check."""
    text = f"{subject}\n\n{key}: {commit}\n"
    made = output(private, "commit-tree", "HEAD^{tree}", "-p", "HEAD", data=text.encode()).decode().strip()
    output(private, "update-ref", "-m", subject, "HEAD", made)


def changes(before: Mapping[str, Entry], after: Mapping[str, Entry]) -> list[str]:
    """The files that differ between the trees `before` and `after`, each after the word "added", "changed" or
    "deleted", by path."""
    paths = sorted(before.keys() | after.keys())
    kinds = {path: "added" if path not in before else "deleted" if path not in after else "changed" for path in paths}
    return [f"{kinds[path]} {path}" for path in paths if before.get(path) != after.get(path)]


def export(root: pathlib.Path, message: str) -> int:
    """Exports the private repository at `root` to its public repository, as the module's docstring says."""
    found = pair(root)
    if found is None:
        print(f"public.py: no {common.PUBLIC} names a public repository, so nothing is exported")
        return 1
    if not (found.public / ".git").exists():
        print(f"public.py: no repository at {found.public}, as in a cloud session, so nothing is exported")
        return 0
    ready(found)
    refuse_unfit(found, message)
    tree, before = exported_tree(found), committed_tree(found.public)
    if tree == before:
        print("public.py: the public repository already holds the listed files, so nothing is exported")
        return 0
    committed_export(found, tree, message)
    if committed_tree(found.public) != tree:
        print("public.py: the public commit does not hold exactly the listed files")
        return 1
    print(*(f"public.py: exported: {change}" for change in changes(before, tree)), sep="\n")
    return 0


def prepared(root: pathlib.Path, message: str | None) -> Pair | None:
    """For `turn.py end`, before its commit: the public ouroproject to export once the commit is made, under
    `message`, or None where no export is due: the repository names no public repository, its folder is missing, or
    the public repository already holds the files that step 2 of the module's docstring makes of those that the index
    lists. Refuses, with its reason, an export that step 1 refuses, and a due export without a message, so that
    nothing is committed that could not be exported."""
    found = present(root)
    if found is None:
        return None
    ready(found)
    if published(found, listed(staged_tree(root), found.patterns)) == committed_tree(found.public):
        return None
    if message is None:
        raise Refused("the public repository's files would differ from the listed ones: give `--public MESSAGE`")
    refuse_unfit(found, message)
    return found


def changed_paths(folder: pathlib.Path, commit: str) -> list[str]:
    """The paths that `commit` of the repository at `folder` changes against its parent, renames counted as a deletion
    and an addition, since git's plumbing detects none. `commit` is no root: a root among the pending commits would
    come with a merge, which `pending` refuses."""
    listing = output(folder, "diff-tree", "--no-commit-id", "-r", "-z", "--name-only", commit)
    return [path for path in listing.decode().split("\0") if path]


def imported_commit(found: Pair, commit: str) -> None:
    """Applies the public `commit` to the private repository, with the trailer that names it, or records it where
    `git am` finds its changes already made and so commits nothing; where `git am` fails, puts the private repository
    back as it was before it."""
    before = head(found.private)
    patch = output(found.public, "format-patch", "-1", "--stdout", commit)
    marked = output(found.private, "interpret-trailers", "--trailer", f"{IMPORTED_FROM}: {commit}", data=patch)
    done = git(found.private, "am", "-3", "--quiet", data=marked)
    if done.returncode != 0:
        git(found.private, "am", "--abort")
        said = (done.stdout + done.stderr).decode().strip()
        raise Refused(f"`git am` failed on the public commit {commit}, which is not imported: {said}")
    if head(found.private) == before:
        record(found.private, ALREADY_MADE, IMPORTED_FROM, commit)


def refuse_unimportable(found: Pair, commits: Sequence[str]) -> None:
    """Refuses, with its reason, the first of the public `commits` that changes a path off the list, a path that the
    next export would delete, or a copy of a shared file, which only Ouroboros edits."""
    held = contents_by_path(found.private, listed(committed_tree(found.private), found.patterns))
    shared = {path for path, data in held.items() if common.stamped(common.decoded(data) or "")}
    for commit in commits:
        changed = changed_paths(found.public, commit)
        off = [path for path in changed if not publishes(found.patterns, path)]
        if off:
            raise Refused(f"the public commit {commit} changes paths off the list: {', '.join(off)}")
        edited = ", ".join(path for path in changed if path in shared)
        if edited:
            raise Refused(f"the public commit {commit} changes shared files, which only Ouroboros edits: {edited}")


def import_commits(root: pathlib.Path) -> int:
    """Imports into the private repository at `root` its public repository's commits, as the module's docstring
    says."""
    found = present(root)
    if found is None:
        print("public.py: no public repository is named, or none is at the path named, so nothing is imported")
        return 1
    if lines(found.private, "status", "--porcelain"):
        raise Refused("the private repository has changes not committed")
    commits = pending(found)
    refuse_unimportable(found, commits)
    for commit in commits:
        imported_commit(found, commit)
        print(f"public.py: imported {commit}")
    print(f"public.py: {len(commits)} commits imported")
    return 0


def main(argv: Sequence[str]) -> int:
    """Runs `export` with its message, or `import`, from the current folder, as the module's docstring says."""
    try:
        match list(argv):
            case ["export", message]:
                return export(pathlib.Path.cwd(), message)
            case ["import"]:
                return import_commits(pathlib.Path.cwd())
            case _:
                return common.usage(__doc__)
    except Refused as refusal:
        print(f"public.py: {refusal}")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
