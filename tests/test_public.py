"""Checks public.py, on a scratch folder of repositories that holds a public ouroproject's two repositories: the export
makes the public repository hold exactly the listed files, no private word reaches it, the import brings back the
public repository's own commits, and each refusal writes nothing; checks also its command line, the lookups of the
folder of repositories, and hygiene.py's rules on the public list."""

from __future__ import annotations

import contextlib
import functools
import pathlib
import subprocess
import tempfile
import unittest
from collections.abc import Generator, Mapping
from dataclasses import dataclass
from unittest import mock

from ouroboros import common, hygiene, public, turn
from tests.scratch import OPEN, Outcome, outcome

HEADED = "# A file\n\n*Its role.*\n"
"""A Markdown file that hygiene.py accepts: a heading, then a role line."""

STAMP = "# copy of ouroboros's .gitignore; edit it there. sha256:0123456789abcdef"
"""The stamp line of a copy of a shared file, as ouroboros.Sync writes it; public.py does not check its digest."""

SETTINGS = 'public_repository = "../proj"\npublic = {}\n'
"""The private repository's lalima/public.toml, to be filled in with the public list by `format`."""

WORDED = SETTINGS.format('["README.md", "src/**"]') + 'private_words = ["Secretproject"]\n'
"""The private repository's lalima/public.toml, with the public list of `project` and a private word."""


@dataclass(frozen=True, slots=True)
class Pair:
    """A scratch public ouroproject: its folder of repositories, `repositories`, and its `private` and `public`
    repositories, in the project's folder, proj."""

    repositories: pathlib.Path
    private: pathlib.Path
    public: pathlib.Path


def git(folder: pathlib.Path, *arguments: str) -> str:
    """What git prints when run in `folder` with `arguments`, which must succeed."""
    return subprocess.run(["git", *arguments], cwd=folder, capture_output=True, check=True).stdout.decode().strip()


def write(folder: pathlib.Path, files: Mapping[str, str]) -> None:
    """Writes `files`, each path with its text, under `folder`."""
    for path, text in files.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_bytes(text.encode())


def committed(folder: pathlib.Path, files: Mapping[str, str], message: str = "A commit") -> None:
    """Writes `files` under the repository at `folder`, and commits every change under `message`."""
    write(folder, files)
    git(folder, "add", "--all")
    git(folder, "commit", "-q", "-m", message)


def identified(folder: pathlib.Path) -> None:
    """Gives the repository at `folder` an author for its commits."""
    git(folder, "config", "user.name", "Test")
    git(folder, "config", "user.email", "test@example.com")


@contextlib.contextmanager
def project(patterns: str = '["README.md", "src/**"]') -> Generator[Pair]:
    """A scratch public ouroproject, whose public list is `patterns`, in TOML: a public repository of three files, one
    off the list, and its clone, the private repository, without the clone's remote, which received the machinery."""
    with tempfile.TemporaryDirectory() as folder:
        repositories = pathlib.Path(folder).resolve()
        found = Pair(repositories, repositories / "proj" / "proj-private", repositories / "proj" / "proj")
        found.public.mkdir(parents=True)
        git(found.public, "init", "-q")
        identified(found.public)
        committed(found.public, {"README.md": HEADED, "src/a.txt": "a\n", "notes.txt": "n\n"})
        git(found.public.parent, "clone", "-q", str(found.public), str(found.private))
        identified(found.private)
        git(found.private, "remote", "remove", "origin")
        machinery = {"AGENTS.md": HEADED, "lalima/x.md": HEADED, "ouroboros.txt": "templates 0\n"}
        committed(found.private, {**machinery, common.PUBLIC: SETTINGS.format(patterns)})
        yield found


def numbered(changes: Mapping[int, str]) -> str:
    """A listed file's text of nine lines, each its number, but for the lines that `changes` gives, each with its
    text: the file on which the import's patches meet the private repository's own changes."""
    return "".join(f"{changes.get(number, number)}\n" for number in range(1, 10))


def diverged(found: Pair, line: int) -> None:
    """Commits in the private repository a listed file, src/n.txt, of nine numbered lines, exports it, then commits
    in the private repository a change of its line numbered `line`, which the public repository lacks."""
    committed(found.private, {"src/n.txt": numbered({})})
    outcome(lambda: public.export(found.private, "Results"))
    committed(found.private, {"src/n.txt": numbered({line: "private"})})


def public_files(found: Pair) -> dict[str, str]:
    """The files of the public repository's last commit, by path, each with its text."""
    paths = git(found.public, "ls-tree", "-r", "--name-only", "HEAD").splitlines()
    return {path: git(found.public, "show", f"HEAD:{path}") for path in paths}


def unstamped_hash(found: Pair, blob: str) -> str:
    """The hash of the contents of the private repository's `blob`, by git, those of a copy of a shared file taken
    without their first line."""
    data = subprocess.run(["git", "cat-file", "blob", blob], cwd=found.private, capture_output=True, check=True).stdout
    kept = data.partition(b"\n")[2] if data.startswith(b"# copy of ouroboros's ") else data
    done = subprocess.run(
        ["git", "hash-object", "--stdin"], cwd=found.private, input=kept, capture_output=True, check=True
    )
    return done.stdout.decode().strip()


def law_holds(found: Pair) -> bool:
    """Whether the public repository's last commit holds exactly the listed files of the private repository's, each
    with the same contents, but for a copy of a shared file, without its stamp line; compared by git's hashes of the
    contents rather than by public.py's own reading."""
    patterns = common.public_patterns(found.private)
    expected: list[str] = []
    for line in git(found.private, "ls-tree", "-r", "HEAD").splitlines():
        head, _, path = line.partition("\t")
        mode, kind, blob = head.split()
        if common.matches(path, patterns):
            expected.append(f"{mode} {kind} {unstamped_hash(found, blob)}\t{path}")
    return bool(expected) and sorted(git(found.public, "ls-tree", "-r", "HEAD").splitlines()) == sorted(expected)


class PublicTest(unittest.TestCase):
    """The checks of public.py."""

    def test_layout(self) -> None:
        """The folder of repositories holds the private repository's project folder, and its lookup lists an ordinary
        ouroproject and the private repository, not the public one, even where the public one holds a copy of the
        private repository's settings and of a file looked for; instructions name the project's folder."""
        with project() as found:
            ordinary = found.repositories / "plain"
            write(ordinary, {"ouroboros.txt": "templates 0\n"})
            write(found.public, {common.PUBLIC: SETTINGS.format("[]")})
            self.assertEqual(turn.project_name(found.private), "proj")
            self.assertEqual(turn.projects_beside(ordinary), [found.private])
            for holder in (ordinary, found.public, found.private):
                write(holder, {"vendored.txt": "core a.md\n"})
            self.assertEqual(common.repositories(found.private), found.repositories)
            self.assertEqual(common.repositories(ordinary), found.repositories)
            self.assertEqual(common.full_project(found.private), found.private.parent)
            self.assertIsNone(common.public_repository(found.public))
            for name in ("ouroboros.txt", "vendored.txt"):
                listed = common.repositories_holding(found.repositories, name)
                self.assertEqual(listed, [ordinary, found.private], name)

    def test_export(self) -> None:
        """The export makes the public repository hold exactly the listed files, deleting the one off the list, under
        the message given alone; a second export commits nothing; a file deleted in the private repository is deleted
        in the public one."""
        with project() as found:
            done = outcome(lambda: public.export(found.private, "Results"))
            self.assertEqual(done.result, 0)
            self.assertIn("public.py: exported: deleted notes.txt\n", done.printed)
            self.assertTrue(law_holds(found))
            self.assertEqual(git(found.public, "log", "-1", "--format=%B"), "Results")
            head = git(found.public, "rev-parse", "HEAD")
            self.assertIn("already holds", outcome(lambda: public.export(found.private, "Again")).printed)
            self.assertEqual(git(found.public, "rev-parse", "HEAD"), head)
            git(found.private, "rm", "-q", "src/a.txt")
            committed(found.private, {"src/b.txt": "b\n"})
            done = outcome(lambda: public.export(found.private, "More"))
            self.assertEqual(
                done.printed.splitlines()[-2:],
                ["public.py: exported: deleted src/a.txt", "public.py: exported: added src/b.txt"],
            )
            self.assertEqual(public_files(found), {"README.md": HEADED.strip(), "src/b.txt": "b"})
            self.assertTrue(law_holds(found))

    def test_record(self) -> None:
        """An export is recorded in the private repository alone, by one commit on the commit exported, of the same
        tree, whose trailer names the public commit; a change staged there and one left unstaged stay as they were.
        The next export builds on that record, though no public commit names a private one."""
        with project() as found:
            exported = git(found.private, "rev-parse", "HEAD")
            write(found.private, {"AGENTS.md": HEADED + "\nStaged.\n"})
            git(found.private, "add", "AGENTS.md")
            write(found.private, {"README.md": HEADED + "\nUnstaged.\n"})
            before = git(found.private, "status", "--porcelain")
            outcome(lambda: public.export(found.private, "Results"))
            self.assertEqual(git(found.private, "status", "--porcelain"), before)
            self.assertEqual(git(found.private, "rev-parse", "HEAD~1"), exported)
            self.assertEqual(git(found.private, "diff", "HEAD~1", "HEAD"), "")
            made = git(found.public, "rev-parse", "HEAD")
            self.assertEqual(
                git(found.private, "log", "-1", "--format=%B"), f"{public.RECORD}\n\n{public.EXPORTED_AS}: {made}"
            )
            git(found.private, "commit", "-q", "-a", "-m", "More")
            self.assertEqual(outcome(lambda: public.export(found.private, "News")).result, 0)
            self.assertTrue(law_holds(found))
            private = set(git(found.private, "rev-list", f"{exported}~1..HEAD").splitlines())
            messages = git(found.public, "log", "--format=%B")
            self.assertEqual([commit for commit in private if commit in messages], [])

    def test_import(self) -> None:
        """A public commit made after the export is imported with its trailer, after which the export has nothing to
        do; before the import, the export refuses. A public commit that changes paths off the list is refused, naming
        each, and so is any import into a private repository with changes not committed, nothing being applied."""
        with project() as found:
            outcome(lambda: public.export(found.private, "Results"))
            committed(found.public, {"src/a.txt": "outside\n"}, "An outside fix")
            with self.assertRaisesRegex(public.Refused, "1 commits not yet imported"):
                public.export(found.private, "Refused")
            outside = git(found.public, "rev-parse", "HEAD")
            self.assertEqual(outcome(lambda: public.import_commits(found.private)).result, 0)
            message = git(found.private, "log", "-1", "--format=%B")
            self.assertEqual(message, f"An outside fix\n\n{public.IMPORTED_FROM}: {outside}")
            self.assertEqual((found.private / "src/a.txt").read_text(), "outside\n")
            self.assertIn("already holds", outcome(lambda: public.export(found.private, "None")).printed)
            self.assertIn("0 commits imported", outcome(lambda: public.import_commits(found.private)).printed)
            head = git(found.private, "rev-parse", "HEAD")
            committed(found.public, {".github/ci.yml": "on: push\n", "notes.txt": "More.\n"}, "A workflow")
            with self.assertRaisesRegex(public.Refused, "off the list: .github/ci.yml, notes.txt$"):
                public.import_commits(found.private)
            write(found.private, {"src/a.txt": "local\n"})
            with self.assertRaisesRegex(public.Refused, "the private repository has changes not committed"):
                public.import_commits(found.private)
            self.assertEqual(git(found.private, "rev-parse", "HEAD"), head)

    def test_import_of_a_change_already_made(self) -> None:
        """A public commit whose change the private repository has already made is imported by an empty commit that
        names it, so that it is pending no more, and the next export goes ahead."""
        with project() as found:
            outcome(lambda: public.export(found.private, "Results"))
            committed(found.public, {"src/a.txt": "fixed\n"}, "The same fix")
            outside = git(found.public, "rev-parse", "HEAD")
            committed(found.private, {"src/a.txt": "fixed\n"}, "A fix")
            self.assertEqual(outcome(lambda: public.import_commits(found.private)).result, 0)
            trailer = f"--format=%(trailers:key={public.IMPORTED_FROM},valueonly)"
            self.assertEqual(git(found.private, "log", "-1", trailer), outside)
            self.assertEqual(git(found.private, "diff", "HEAD~1", "HEAD"), "")
            self.assertIn("already holds", outcome(lambda: public.export(found.private, "None")).printed)

    def test_copies(self) -> None:
        """A copy of a shared file is published without its stamp line, which names Ouroboros, and the turn's end then
        finds nothing to export; a public commit that changes copies is refused, naming each, nothing being
        applied."""
        with project('["README.md", "src/**", ".gitignore"]') as found:
            committed(found.private, {".gitignore": f"{STAMP}\ntarget/\n", "src/.gitignore": f"{STAMP}\nout/\n"})
            self.assertEqual(outcome(lambda: public.export(found.private, "Results")).result, 0)
            self.assertEqual(public_files(found)[".gitignore"], "target/")
            self.assertTrue(law_holds(found))
            self.assertIsNone(public.prepared(found.private, None))
            head = git(found.private, "rev-parse", "HEAD")
            committed(found.public, {".gitignore": "target/\nout/\n", "src/.gitignore": "\n"}, "An outside change")
            with self.assertRaisesRegex(public.Refused, "which only Ouroboros edits: .gitignore, src/.gitignore$"):
                public.import_commits(found.private)
            self.assertEqual(git(found.private, "rev-parse", "HEAD"), head)

    def test_unaddressed_note(self) -> None:
        """A note of Director's that a turn left in a listed file stays private: the public repository receives the
        file without it, the turn's end then finds nothing to export, and the private file keeps it. A file that is no
        text keeps its bytes, though they hold a note's marks."""
        note = f"{OPEN}Why?\n\nHere too.|>"
        with project() as found:
            write(found.private, {"README.md": f"{HEADED}\nBefore{note} after.\n"})
            (found.private / "src" / "b.bin").write_bytes(b"\0" + note.encode())
            git(found.private, "add", "--all")
            git(found.private, "commit", "-q", "-m", "A note left")
            self.assertEqual(outcome(lambda: public.export(found.private, "Results")).result, 0)
            self.assertEqual((found.public / "README.md").read_bytes(), f"{HEADED}\nBefore after.\n".encode())
            self.assertEqual((found.public / "src" / "b.bin").read_bytes(), b"\0" + note.encode())
            self.assertIn(note, (found.private / "README.md").read_text())
            self.assertIsNone(public.prepared(found.private, None))

    def test_words_in(self) -> None:
        """A private word is found whatever the case of its letters and the blanks between its parts, next to a digit or
        a mark but not within a longer run of letters, accented ones included; its own marks stand for themselves."""
        held = ["Art", "art_2.md", "3art4", "of art", "a\nART", "(art)"]
        others = ["", "part", "arts", "éart", "arté", "a r t"]
        self.assertEqual([text for text in [*held, *others] if public.words_in(text, ["art"])], held)
        spread = public.words_in("the SECRET\n    plan", ["Secret plan", "secretplan", "plan"])
        self.assertEqual(spread, ["Secret plan", "plan"])
        self.assertEqual(public.words_in("the a_b/c and a.b", ["a.b/c", "a.b", "a+"]), ["a.b"])
        self.assertEqual(public.words_in("any text", []), [])

    def test_private_message(self) -> None:
        """A message for the public that contains a private word is refused by the export, which exports nothing, and
        by the turn's end, which commits nothing."""
        with project() as found:
            committed(found.private, {common.PUBLIC: WORDED, "README.md": HEADED + "\nMore.\n"})
            heads = [git(folder, "rev-parse", "HEAD") for folder in (found.private, found.public)]
            with self.assertRaisesRegex(public.Refused, f"private words of {common.PUBLIC}: Secretproject$"):
                public.export(found.private, "As secretproject needs")
            write(found.private, {"README.md": HEADED + "\nAnd more.\n"})
            options = turn.Options(turn.Close.END, "A turn", trailers=(), push=False, public="For SECRETPROJECT")
            done = outcome(lambda: turn.commit(found.private, options))
            self.assertEqual(done.result, 1)
            self.assertIn("Secretproject; nothing is committed", done.printed)
            self.assertEqual([git(folder, "rev-parse", "HEAD") for folder in (found.private, found.public)], heads)

    def test_co_author(self) -> None:
        """A message for the public with a line that names a co-author, in any case, is refused, and the export makes
        no commit; a message that speaks of co-authors within a line is not."""
        with project() as found:
            committed(found.private, {"README.md": HEADED + "\nMore.\n"})
            before = git(found.public, "rev-parse", "HEAD")
            for line in ("Co-Authored-By: A Model <model@example.com>", "co-authored-by: someone"):
                with self.subTest(line=line), self.assertRaisesRegex(public.Refused, "co-author"):
                    public.export(found.private, f"More\n\n{line}\n")
            self.assertEqual(git(found.public, "rev-parse", "HEAD"), before)
            self.assertEqual(outcome(lambda: public.export(found.private, "A note on Co-Authored-By: lines")).result, 0)

    def test_merge(self) -> None:
        """A merge among the public commits not yet imported is refused, nothing being applied."""
        with project() as found:
            outcome(lambda: public.export(found.private, "Results"))
            git(found.public, "checkout", "-q", "-b", "side")
            committed(found.public, {"src/side.txt": "s\n"})
            git(found.public, "checkout", "-q", "-")
            committed(found.public, {"src/main.txt": "m\n"})
            git(found.public, "merge", "-q", "--no-edit", "side")
            head = git(found.private, "rev-parse", "HEAD")
            with self.assertRaisesRegex(public.Refused, "are merges"):
                public.import_commits(found.private)
            self.assertEqual(git(found.private, "rev-parse", "HEAD"), head)

    def test_three_way_import(self) -> None:
        """A public commit that changes a line near one that the private repository changed since the export, too near
        for the patch's context to match, is imported by a three-way merge, which keeps both changes."""
        with project() as found:
            diverged(found, 2)
            committed(found.public, {"src/n.txt": numbered({5: "public"})}, "An outside fix")
            self.assertEqual(outcome(lambda: public.import_commits(found.private)).result, 0)
            self.assertEqual((found.private / "src/n.txt").read_text(), numbered({2: "private", 5: "public"}))

    def test_failed_import(self) -> None:
        """Where `git am` fails on a public commit, as on a change of a line that the private repository changed too,
        the import stops there, naming the commit and giving git's message; the private repository is put back as it
        was before that commit, no patch left half applied, and the commits before it stay imported."""
        with project() as found:
            diverged(found, 8)
            committed(found.public, {"README.md": HEADED + "\nMore.\n"}, "A first fix")
            first = git(found.public, "rev-parse", "HEAD")
            committed(found.public, {"src/n.txt": numbered({8: "public"})}, "A second fix")
            second = git(found.public, "rev-parse", "HEAD")
            with self.assertRaises(public.Refused) as refused:
                outcome(lambda: public.import_commits(found.private))
            said = str(refused.exception)
            self.assertIn(f"the public commit {second}, which is not imported: ", said)
            self.assertIn("Patch failed at 0001 A second fix", said)
            trailer = f"--format=%(trailers:key={public.IMPORTED_FROM},valueonly)"
            self.assertEqual(git(found.private, "log", "-1", trailer), first)
            self.assertEqual(git(found.private, "status", "--porcelain"), "")
            self.assertFalse((found.private / ".git" / "rebase-apply").exists())
            self.assertEqual((found.private / "src/n.txt").read_text(), numbered({8: "private"}))

    def test_refusals(self) -> None:
        """The export refuses, writing nothing, a public repository with changes not committed, and a private remote
        at the public repository's folder or at one of its addresses."""
        with project() as found:
            head = git(found.public, "rev-parse", "HEAD")
            write(found.public, {"README.md": "changed\n"})
            with self.assertRaisesRegex(public.Refused, "changes not committed"):
                public.export(found.private, "Refused")
            git(found.public, "checkout", "-q", "--", "README.md")
            git(found.private, "remote", "add", "origin", str(found.public))
            with self.assertRaisesRegex(public.Refused, "a remote at"):
                public.export(found.private, "Refused")
            git(found.private, "remote", "set-url", "origin", "https://example.com/proj.git")
            git(found.public, "remote", "add", "origin", "https://example.com/proj.git")
            with self.assertRaisesRegex(public.Refused, "https://example.com/proj.git"):
                public.export(found.private, "Refused")
            self.assertEqual(git(found.public, "rev-parse", "HEAD"), head)

    def test_settings_refused(self) -> None:
        """The export refuses a list that matches no file, and a public repository that is not the private one's
        sibling; it does nothing where the public folder is missing."""
        with project('["nothing/**"]') as found, self.assertRaisesRegex(public.Refused, "matches no file"):
            public.export(found.private, "Refused")
        with project() as found:
            committed(found.private, {common.PUBLIC: SETTINGS.replace("../proj", "../../elsewhere").format("[]")})
            (found.repositories / "elsewhere").mkdir()
            git(found.repositories / "elsewhere", "init", "-q")
            with self.assertRaisesRegex(public.Refused, "not beside"):
                public.export(found.private, "Refused")
        with project() as found:
            committed(found.private, {common.PUBLIC: SETTINGS.replace("../proj", "../gone").format("[]")})
            self.assertEqual(outcome(lambda: public.export(found.private, "None")).result, 0)

    def test_nothing_to_import(self) -> None:
        """The import fails, with a notice, importing nothing, where the settings name no public repository, and
        where the folder that they name is missing, as in a cloud session."""
        for settings in ("public = []\n", SETTINGS.replace("../proj", "../gone").format("[]")):
            with project() as found:
                committed(found.private, {common.PUBLIC: settings})
                head = git(found.private, "rev-parse", "HEAD")
                done = outcome(functools.partial(public.import_commits, found.private))
                self.assertEqual(done.result, 1, settings)
                self.assertIn("so nothing is imported", done.printed)
                self.assertEqual(git(found.private, "rev-parse", "HEAD"), head)

    def test_end(self) -> None:
        """`turn.py end` refuses, committing nothing, a turn that would leave the public files behind without a
        public message; with one, it commits and exports; without a listed change, it exports nothing."""
        with project() as found:
            outcome(lambda: public.export(found.private, "Results"))
            head = git(found.private, "rev-parse", "HEAD")
            write(found.private, {"README.md": HEADED + "\nMore.\n"})
            options = turn.Options(close=turn.Close.END, subject="A turn", trailers=(), push=False)
            done = outcome(lambda: turn.commit(found.private, options))
            self.assertEqual(done.result, 1)
            self.assertIn("give `--public MESSAGE`", done.printed)
            self.assertEqual(git(found.private, "rev-parse", "HEAD"), head)
            exporting = turn.Options(close=turn.Close.END, subject="A turn", trailers=(), push=False, public="News")
            self.assertEqual(outcome(lambda: turn.commit(found.private, exporting)).result, 0)
            self.assertEqual(git(found.public, "log", "-1", "--format=%s"), "News")
            self.assertTrue(law_holds(found))
            write(found.private, {"AGENTS.md": HEADED + "\nPrivate.\n"})
            self.assertEqual(outcome(lambda: turn.commit(found.private, options)).result, 0)
            self.assertEqual(git(found.public, "log", "-1", "--format=%s"), "News")

    def test_public_commit_refused(self) -> None:
        """Where a hook of the public repository refuses the export's commit, the export puts the public repository's
        files back as they were; at `turn.py end`, the turn stays committed, and the end fails with the status 1,
        saying that the export failed and why."""
        with project() as found:
            outcome(lambda: public.export(found.private, "Results"))
            head = git(found.public, "rev-parse", "HEAD")
            hook = found.public / ".git" / "hooks" / "pre-commit"
            hook.write_text("#!/bin/sh\nexit 1\n", newline="\n")
            hook.chmod(0o755)
            write(found.private, {"README.md": HEADED + "\nMore.\n"})
            exporting = turn.Options(close=turn.Close.END, subject="A turn", trailers=(), push=False, public="News")
            done = outcome(lambda: turn.commit(found.private, exporting))
            self.assertEqual(done.result, 1)
            failed = "turn.py: the turn is committed, but its export failed: the public commit failed"
            self.assertIn(failed, done.printed)
            self.assertEqual(git(found.private, "log", "-1", "--format=%s"), "A turn")
            self.assertEqual(git(found.public, "rev-parse", "HEAD"), head)
            self.assertEqual(git(found.public, "status", "--porcelain"), "")

    def test_parse(self) -> None:
        """`--public` takes its message for `end` alone, once."""
        self.assertEqual(
            turn.parse(["end", "A turn", "--public", "News"]), turn.Options(turn.Close.END, "A turn", (), False, "News")
        )
        self.assertIsNone(turn.parse(["sub-turn", "A part", "--public", "News"]))
        self.assertIsNone(turn.parse(["end", "A turn", "--public", "News", "--public", "Again"]))

    def test_main(self) -> None:
        """`public.py export MESSAGE` exports the repository of the current folder under MESSAGE, and
        `public.py import` imports into it, each returning its run's status; a refusal is printed after the tool's
        name, with the status 1, and anything else prints the usage and returns 2."""
        for wrong in ([], ["export"], ["export", "A", "B"], ["import", "now"]):
            self.assertEqual(outcome(functools.partial(public.main, wrong)), Outcome(2, f"{public.__doc__}\n"), wrong)
        here = pathlib.Path.cwd()
        with (
            mock.patch.object(public, "export", return_value=3) as exporting,
            mock.patch.object(public, "import_commits", return_value=4) as importing,
        ):
            self.assertEqual(public.main(["export", "Results"]), 3)
            self.assertEqual(public.main(["import"]), 4)
            importing.side_effect = public.Refused("a reason")
            self.assertEqual(outcome(lambda: public.main(["import"])), Outcome(1, "public.py: a reason\n"))
        exporting.assert_called_once_with(here, "Results")
        self.assertEqual(importing.call_args_list, [mock.call(here), mock.call(here)])

    def test_hygiene(self) -> None:
        """hygiene.py refuses a private file on the public list, and a listed Markdown file's link to a file off the
        list or to a folder that holds none of the listed files; a link to a listed file, one to a heading of its own
        file and one to a web page pass, and a project without a public list has none of these problems."""
        files = ["README.md", "docs/a.md", "lalima/x.md", "proposals/p.md", "src/a.txt"]
        links = "[a](docs/a.md), [h](#a-file), [w](https://example.com), [p](proposals/p.md), [f](proposals/)\n"
        texts = {"README.md": HEADED + links, "docs/a.md": HEADED, "lalima/x.md": HEADED, "proposals/p.md": HEADED}
        found = hygiene.public_problems(files, texts, ("README.md", "docs/**", "lalima/x.md", "src/**"))
        broken = "the link {} leads off the public list, so would break there"
        expected = [
            hygiene.Problem("lalima/x.md", hygiene.PRIVATE_PUBLISHED),
            hygiene.Problem("README.md", broken.format("proposals/p.md")),
            hygiene.Problem("README.md", broken.format("proposals/")),
        ]
        self.assertEqual(found, expected)
        self.assertEqual(hygiene.public_problems(files, texts, ()), [])

    def test_independent_design(self) -> None:
        """The public list publishes the code of an independent design, in a folder named `independent`, by a pattern
        that names the folder alone; a file of that name in another folder is no part of one."""
        design, other = "src/main/independent/rules/a.scala", "src/main/independent.md"
        for patterns, published in (
            (("src/**",), [other]),
            (("src/**", "src/main/independent/**"), [design, other]),
            (("src/main/independent/rules/a.scala",), [design]),
            (("docs/**",), []),
        ):
            self.assertEqual([path for path in (design, other) if public.publishes(patterns, path)], published)

    def test_hygiene_of_shared_files(self) -> None:
        """In Ouroboros, a shared file that vendored.txt names may be published though it lies in lalima/, while the
        bookkeeping beside it may not; and a list that publishes vendored.txt publishes every file that it names. In a
        project, which has no vendored.txt, a copy in lalima/ stays private."""
        texts = {
            "CLAUDE.md": HEADED,
            "lalima/STATE.md": HEADED,
            "lalima/core.md": HEADED,
            "vendored.txt": "# The files.\ncore lalima/core.md\nclaude CLAUDE.md\nscala src/a.scala src/test/a.scala\n",
        }
        files = [*texts, "src/a.scala"]

        def found(*patterns: str) -> list[hygiene.Problem]:
            return hygiene.public_problems(files, texts, patterns)

        self.assertEqual(found("vendored.txt", "CLAUDE.md", "lalima/core.md", "src/**"), [])
        self.assertEqual(found("CLAUDE.md"), [])
        self.assertEqual(
            found("vendored.txt", "lalima/**", "src/**"),
            [
                hygiene.Problem("lalima/STATE.md", hygiene.PRIVATE_PUBLISHED),
                hygiene.Problem("CLAUDE.md", hygiene.SOURCE_UNPUBLISHED),
            ],
        )
        copied = {"lalima/core.md": f"<!-- {STAMP.removeprefix('# ')} -->\n{HEADED}"}
        self.assertEqual(
            hygiene.public_problems(list(copied), copied, ("lalima/core.md",)),
            [hygiene.Problem("lalima/core.md", hygiene.PRIVATE_PUBLISHED)],
        )

    def test_hygiene_of_private_words(self) -> None:
        """hygiene.py refuses a listed file whose text or path contains a private word that lalima/public.toml lists,
        naming the file and the word. A file off the list may contain one, and so may what the public repository never
        receives of a listed file: a copy's stamp line and a note of Director's."""
        with project() as found:
            texts = {
                "README.md": HEADED + "\nAs in secretproject.\n",
                "AGENTS.md": HEADED + "\nAs in Secretproject.\n",
                "src/secretproject.txt": "x\n",
                "src/copy.txt": f"{STAMP.replace('.gitignore', 'secretproject')}\ny\n",
                "src/note.txt": f"z{OPEN}as in Secretproject?|>\n",
            }
            committed(found.private, {common.PUBLIC: WORDED, **texts})
            problems = hygiene.problems_in(found.private, notes=False)
            worded = [problem for problem in problems if "private word" in problem.message]
            self.assertEqual([problem.path for problem in worded], ["README.md", "src/secretproject.txt"])
            self.assertTrue(all('"Secretproject"' in problem.message for problem in worded))
            committed(found.private, {common.PUBLIC: SETTINGS.format('["README.md", "src/**"]')})
            again = hygiene.problems_in(found.private, notes=False)
            self.assertEqual([problem for problem in again if "private word" in problem.message], [])

    def test_one_place_of_the_settings(self) -> None:
        """The settings are read in lalima/public.toml alone: a repository without that file has no public repository,
        no public list and no private words, whatever its pyproject.toml sets."""
        with project() as found:
            git(found.private, "rm", "--quiet", common.PUBLIC)
            elsewhere = f"[tool.ouroboros]\n{SETTINGS.format('["old.md"]')}private_words = ['Secretproject']\n"
            committed(found.private, {"pyproject.toml": elsewhere})
            self.assertIsNone(common.public_repository(found.private))
            self.assertEqual(common.public_patterns(found.private), ())
            self.assertEqual(common.private_words(found.private), ())


if __name__ == "__main__":
    unittest.main()
