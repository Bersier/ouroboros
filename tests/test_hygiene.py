"""Checks hygiene.py: on a scratch repository for each case, every rule is caught when broken, and passes when kept."""

from __future__ import annotations

import contextlib
import io
import json
import pathlib
import unittest
from collections.abc import Mapping

from ouroboros import common, hygiene
from tests.scratch import commit, repository

DIGEST_OF_SAMPLE = "470d41330b741a15"
"""The digest of the text "a shared file\\n" in a stamp; ouroboros.SyncCheck checks that Sync gives the same."""

NOTE_LINE = "text " + "<" + "| a note |>\n"
"""A line that holds an inline note, built so that this file holds none for hygiene.py to find."""

BUDGETED_CORE = "Budgets, in characters, the lower at a cleanup's end: this file 2K and 2K, STATE.md 1K and 2K. More.\n"
"""An AGENTS.core.md that gives itself and STATE.md two budgets each, in its sentence on budgets."""


def problems(files: Mapping[str, str], notes: bool = True) -> list[str]:
    """The problems that hygiene.py finds in a scratch git repository holding `files`, each path with its text, those
    of inline notes only if `notes`. Those of the rule on role lines are left out, so that each test's files need no
    role line: test_roles checks that rule."""
    with repository(files) as root:
        found = hygiene.problems_in(root, notes=notes)
        return [str(problem) for problem in found if problem.message != hygiene.NO_ROLE]


def link_problems_of(files: Mapping[str, str]) -> list[hygiene.Problem]:
    """The problems of the links of `files`, each path with its text, in a scratch git repository holding them."""
    with repository(files) as root:
        return hygiene.link_problems(root, files)


def said(found: object) -> str:
    """What `found`, a problem or a tool's output, says, in lower case: a test reads what a message says, while its
    wording, the case of its letters included, is free."""
    return str(found).lower()


def stamped(path: str, body: str, digest: str) -> str:
    """A copy of the shared file at `path` whose text after the stamp is `body` and whose stamp gives `digest`."""
    return f"<!-- copy of ouroboros's {path}; edit it there. sha256:{digest} -->\n{body}"


class HygieneTest(unittest.TestCase):
    """One test per rule of hygiene.py."""

    def test_clean(self) -> None:
        self.assertEqual(problems({"a.md": "# A\n\nSee [b](b.md#b).\n", "b.md": "# B\n"}), [])

    def test_text(self) -> None:
        """A file's text is read as UTF-8, its line endings made `\\n`; a file with a zero byte, the sign of a binary
        file, or one that is not UTF-8, has no text."""
        files = {"lines.md": b"one\r\ntwo\r\n", "zero.bin": b"a\0b\n", "latin.txt": b"caf\xe9\n"}
        with repository(files) as root:
            self.assertEqual(hygiene.text_of(root / "lines.md"), "one\ntwo\n")
            self.assertIsNone(hygiene.text_of(root / "zero.bin"))
            self.assertIsNone(hygiene.text_of(root / "latin.txt"))

    def test_newline(self) -> None:
        self.assertEqual(problems({"a.md": "no newline"}), [f"a.md: {hygiene.NO_NEWLINE}"])
        self.assertEqual(problems({"ignore/a.md": "Director's, unread"}), [])

    def test_line_endings(self) -> None:
        """A text file with CRLF line endings, in whole or in part, is reported, unless .gitattributes sets CRLF
        ones for it; a file with LF ones, or one that is not text, is not. The model: a problem wherever the bytes hold
        CRLF, in a text file whose name does not end with .bat."""
        files: dict[str, str | bytes] = {
            ".gitattributes": "*.bat text eol=crlf\n",
            "whole.py": b"a = 1\r\nb = 2\r\n",
            "part.md": b"# A\r\n\nB\n",
            "lf.md": b"# A\n",
            "run.bat": b"@echo off\r\n",
            "data.bin": b"\0\r\n",
        }
        expected = [
            f"{path}: {hygiene.CRLF}"
            for path, content in files.items()
            if isinstance(content, bytes) and b"\r\n" in content and b"\0" not in content and not path.endswith(".bat")
        ]
        with repository(files) as root:
            found = [
                str(problem) for problem in hygiene.problems_in(root, notes=True) if problem.message == hygiene.CRLF
            ]
        self.assertEqual(sorted(found), sorted(expected))
        self.assertEqual(len(expected), 2)

    def test_notes(self) -> None:
        """An inline note is reported, unless STATE.md lists its file, notes are left out, or it is code."""
        self.assertEqual(len(problems({"a.md": NOTE_LINE})), 1)
        self.assertEqual(problems({"a.md": NOTE_LINE, "lalima/STATE.md": "- a.md has a note.\n"}), [])
        self.assertEqual(len(problems({"a.md": NOTE_LINE, "lalima/STATE.md": "- a.md is long.\n"})), 1)
        self.assertEqual(problems({"a.md": "delimited by `<|` and `|>`\n"}), [])
        self.assertEqual(problems({"a.md": NOTE_LINE}, notes=False), [])
        self.assertEqual(problems({"DIRECTOR_ANSWER.md": NOTE_LINE}), [])

    def test_note_listed(self) -> None:
        """STATE.md lists a file as having a note by one line that both names the file, its whole path, and speaks of
        a note; the problem is in the file, and says that a note is left."""
        state = "- a.md is long.\n- b.md has a note.\n- data.md, sub/c.md and d.md.bak have notes.\n"
        texts = {"a.md": NOTE_LINE, "b.md": NOTE_LINE, "c.md": NOTE_LINE, "d.md": NOTE_LINE, "lalima/STATE.md": state}
        found = hygiene.note_problems(texts)
        self.assertEqual([problem.path for problem in found], ["a.md", "c.md", "d.md"])
        self.assertIn("note", said(found[0]))

    def test_comments(self) -> None:
        """A comment of M's or R's is reported with its line, counted from the file's start, and its writer, whatever
        STATE.md lists, unless the notes are left out, it is code, or it is in Director's message or the worklog."""
        comment = "One.\ntext " + "<R" + "| a flag |>\n"
        found = problems({"a.md": comment, "lalima/STATE.md": "- a.md has a note.\n"})
        self.assertEqual(found, ["a.md: line 2: a comment of R's left"])
        lines = "\n<M" + "| one |>\n\nx <R" + "| two |>\nlast\n"
        found = [str(problem) for problem in hygiene.comment_problems({"a.md": lines})]
        self.assertEqual(found, ["a.md: line 2: a comment of M's left", "a.md: line 4: a comment of R's left"])
        self.assertEqual(len(problems({"a.md": "<M" + "| a doubt |>\n"})), 1)
        self.assertEqual(problems({"a.md": "signed `<M|` or `<R|`\n"}), [])
        self.assertEqual(problems({"a.md": comment}, notes=False), [])
        self.assertEqual(problems({"DIRECTOR_ANSWER.md": comment, "lalima/worklog.md": comment}), [])

    def test_budgets(self) -> None:
        """A file over its higher budget is reported, and so is an AGENTS.core.md without budgets, in that file; a copy
        is measured without its stamp, its first line, and a stamp on a later line is measured as text."""
        core = "Budgets, in characters, the lower at a cleanup's end: this file 1K and 1K, STATE.md 0K and 1K. More.\n"
        self.assertEqual(problems({"lalima/AGENTS.core.md": core, "lalima/STATE.md": "x" * 999 + "\n"}), [])
        over = problems({"lalima/AGENTS.core.md": core, "lalima/STATE.md": "x" * 1000 + "\n"})
        self.assertEqual([line.split(":")[0] for line in over], ["lalima/STATE.md"])
        self.assertIn("1001 characters, over its higher budget of 1K: bring it back toward its lower one, 0K", over[0])
        halves = "Budgets, in characters, two each: this file 1K and 1K, STATE.md 0.2K and 0.5K. More.\n"
        for size, count in ((500, 0), (501, 1)):
            texts = {"lalima/AGENTS.core.md": halves, "lalima/STATE.md": "x" * size}
            self.assertEqual(len(hygiene.budget_problems(texts)), count)
        for text in ("No budgets.\n", "Budgets, in characters, about: this file 1K, STATE.md 1K. More.\n"):
            unbudgeted = hygiene.budget_problems({"lalima/AGENTS.core.md": text})
            self.assertEqual([problem.path for problem in unbudgeted], ["lalima/AGENTS.core.md"])
            self.assertIn("budgets", said(unbudgeted[0]))
        body = core.ljust(999, "x") + "\n"
        copy = stamped("AGENTS.core.md", body, hygiene.stamp_digest(body))
        self.assertGreater(len(copy), 1000)
        self.assertEqual(problems({"lalima/AGENTS.core.md": copy}), [])
        quoting = "# Stamps\n" + copy
        self.assertEqual([hygiene.budgeted_size(copy), hygiene.budgeted_size(quoting)], [len(body), len(quoting)])

    def test_core_budget(self) -> None:
        """In AGENTS.core.md's sentence on budgets, "this file" is AGENTS.core.md, held to its budget as the other
        files are; a file that does not exist is within its budget, even one of 0K."""
        core = "Budgets, in characters, two each: this file 1K and 1K, STATE.md 0K and 0K. More.\n".ljust(1001, "x")
        found = hygiene.budget_problems({"lalima/AGENTS.core.md": core})
        self.assertEqual([problem.path for problem in found], ["lalima/AGENTS.core.md"])

    def test_lower_budgets(self) -> None:
        """At a cleanup's end, a file over its lower budget is reported, but for a stamped copy, which only
        Ouroboros's cleanup compacts; between the two budgets, a file passes every commit."""
        texts = {"lalima/AGENTS.core.md": BUDGETED_CORE, "lalima/STATE.md": "x" * 1500 + "\n"}
        self.assertEqual(hygiene.budget_problems(texts), [])
        found = hygiene.budget_problems(texts, hygiene.Moment.CLEANUP)
        self.assertEqual(
            [str(problem) for problem in found], ["lalima/STATE.md: 1501 characters, over its lower budget of 1K"]
        )
        copy = stamped("STATE.md", texts["lalima/STATE.md"], hygiene.stamp_digest(texts["lalima/STATE.md"]))
        self.assertEqual(hygiene.budget_problems({**texts, "lalima/STATE.md": copy}, hygiene.Moment.CLEANUP), [])

    def test_answer_budgets(self) -> None:
        """The answer is held to its lower budget before the cold read, when no other file is, and not at a cleanup's
        end, and to its higher one at every commit; Director's notes in it, over several lines too, are not counted."""
        core = "Budgets, in characters, about: this file 2K and 2K, STATE.md 0K and 9K, LALIMA_ANSWER.md 1K and 2K.\n"
        note = f"{NOTE_LINE.strip().removeprefix('text ')[:-2]} a second line,\nand a third.|>"
        sizes = {1000: [], 1001: ["COLD_READ"], 2001: ["COMMIT", "COLD_READ"]}
        for size, held in sizes.items():
            for text in ("x" * size, "x" * size + note):
                texts = {"lalima/AGENTS.core.md": core, "lalima/STATE.md": "x", "LALIMA_ANSWER.md": text}
                found = {moment.name: hygiene.budget_problems(texts, moment) for moment in hygiene.Moment}
                over = [name for name, listed in found.items() if any(p.path == common.ANSWER for p in listed)]
                self.assertEqual(over, held, size)
                self.assertEqual([p.path for p in found["CLEANUP"]], ["lalima/STATE.md"])
                self.assertNotIn("lalima/STATE.md", [p.path for p in found["COLD_READ"]])

    def test_project_budgets(self) -> None:
        """A sentence on budgets in the project's AGENTS.md overrides the core's for each file it names but
        AGENTS.core.md, at a cleanup's end and at every commit, and gives its budgets to a file that the core does not
        name, such as README.md."""
        own = "Budgets, in characters, raised: STATE.md 2K and 3K, this file 1K and 1K, README.md 1K and 2K. More.\n"
        texts = {
            "lalima/AGENTS.core.md": BUDGETED_CORE,
            "lalima/STATE.md": "x" * 2500 + "\n",
            "README.md": "y" * 1500 + "\n",
            "AGENTS.md": own,
        }
        self.assertEqual(hygiene.budget_problems(texts), [])
        self.assertEqual(
            [str(problem) for problem in hygiene.budget_problems(texts, hygiene.Moment.CLEANUP)],
            [
                "lalima/STATE.md: 2501 characters, over its lower budget of 2K",
                "README.md: 1501 characters, over its lower budget of 1K",
            ],
        )
        over = hygiene.budget_problems({**texts, "README.md": "y" * 2001})
        self.assertEqual([problem.path for problem in over], ["README.md"])
        self.assertEqual(len(hygiene.budget_problems({**texts, "AGENTS.md": "No budgets.\n"})), 1)

    def test_stamps(self) -> None:
        """A copy edited by hand is reported, and a stamp's digest is Sync's."""
        self.assertEqual(hygiene.stamp_digest("a shared file\n"), DIGEST_OF_SAMPLE)
        intact = stamped("x.md", "a shared file\n", DIGEST_OF_SAMPLE)
        self.assertEqual(problems({"x.md": intact}), [])
        edited = stamped("x.md", "a shared file, edited\n", DIGEST_OF_SAMPLE)
        self.assertEqual(problems({"x.md": edited}), ["x.md: edited by hand: change ouroboros's x.md instead"])
        noted = stamped("x.md", "a shared file\n<" + "|Why?|>\n", DIGEST_OF_SAMPLE)
        self.assertEqual(problems({"x.md": noted}, notes=False), [])
        self.assertEqual(len(problems({"x.md": noted})), 1)

    def test_stamp_on_first_line_only(self) -> None:
        """A file is a copy only if its first line is a stamp: a stamp on a later line, quoted, makes no copy."""
        copy = stamped("x.md", "a shared file\n", DIGEST_OF_SAMPLE)
        self.assertTrue(common.stamped(copy))
        self.assertFalse(common.stamped("# Notes\n" + copy))

    def test_roles(self) -> None:
        """A Markdown file opens with its heading, then its italic role line, blank lines and a stamp aside, a stamp
        quoted lower down being text; a bold line is no role line. The rule leaves out other files, CLAUDE.md and
        Director's message in any folder, a folder named ignore at any depth, .claude/, and the records that
        pyproject.toml lists, and each file is checked whatever files come before it."""
        role = "# A\n\n*Its role.*\n\nText.\n"
        texts = {
            "a.txt": "Text.\n",
            "kept.md": role,
            "quoting.md": role + "A copy opens with " + stamped("x.md", "", "0123456789abcdef"),
            "copy.md": stamped("copy.md", role, hygiene.stamp_digest(role)),
            "untitled.md": "Text.\n",
            "unstated.md": "# B\n\nText.\n",
            "bold.md": "# C\n\n**Bold.**\n",
            "empty.md": "",
            "CLAUDE.md": "@AGENTS.md\n",
            "sub/DIRECTOR_ANSWER.md": "Go on.\n",
            "templates/ignore/notes.md": "",
            ".claude/agents/a.md": "---\nname: a\n---\n",
            "records/talk.md": "Said.\n",
        }
        found = hygiene.role_problems(texts, ["records/*.md"])
        self.assertEqual([problem.path for problem in found], ["untitled.md", "unstated.md", "bold.md", "empty.md"])
        self.assertEqual({problem.message for problem in found}, {hygiene.NO_ROLE})
        settings = '[tool.ouroboros]\nrecords = ["records/*.md"]\n'
        with repository({"pyproject.toml": settings, "records/talk.md": "Said.\n", "b.md": "Text.\n"}) as root:
            found_in_root = [str(problem) for problem in hygiene.problems_in(root, notes=True)]
        self.assertEqual(found_in_root, [f"b.md: {hygiene.NO_ROLE}"])

    def test_frozen(self) -> None:
        """A record of code may lose lines or go, against the last commit, while a record of text and code that is no
        record may change; a record of code that gains a line, or that the last commit lacks, is a problem. Before
        the first commit, nothing is."""
        settings = '[tool.ouroboros]\nrecords = ["old/*.py", "notes/*.md"]\n'
        files = {
            "pyproject.toml": settings,
            "old/a.py": "x = 1\ny = 2\n",
            "old/b.py": "z = 3\n",
            "notes/n.md": "Said.\n",
        }

        def found(root: pathlib.Path) -> list[str]:
            """The problems of the rule on frozen code in the repository at `root`, as printed."""
            problems = hygiene.frozen_problems(root, common.listed_files(root), common.records(root))
            return [str(problem) for problem in problems]

        with repository(files | {"new.py": "w = 4\n"}) as root:
            self.assertEqual(found(root), [])
            commit(root)
            self.assertEqual(found(root), [])
            (root / "old/a.py").write_bytes(b"x = 1\n")
            (root / "old/b.py").unlink()
            (root / "notes/n.md").write_bytes(b"Said again.\n")
            (root / "new.py").write_bytes(b"w = 5\nv = 6\n")
            self.assertEqual(found(root), [])
            commit(root)
            (root / "old/a.py").write_bytes(b"x = 2\n")
            (root / "old/c.py").write_bytes(b"u = 7\n")
            expected = [f"old/c.py: {hygiene.NEW_RECORD}", f"old/a.py: {hygiene.GROWN_RECORD}"]
            self.assertEqual(found(root), expected)

    def test_frozen_listing(self) -> None:
        """With --frozen, the run lists each record of code with its number of lines, then their total, leaves out
        the records of text and the code that is no record, and never fails."""
        settings = '[tool.ouroboros]\nrecords = ["old/*"]\n'
        files = {"pyproject.toml": settings, "old/a.py": "x = 1\ny = 2\n", "old/b.java": "class B {}\n"}
        with repository(files | {"old/n.md": "Said.\n", "new.py": "w = 4\n"}) as root:
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed):
                self.assertEqual(hygiene.main(["--frozen", str(root)]), 0)
        expected = ["old/a.py: 2 lines", "old/b.java: 1 lines", "2 files of frozen code, 3 lines in all"]
        self.assertEqual([line.removeprefix("Frozen: ") for line in printed.getvalue().splitlines()], expected)

    def test_reading_listing(self) -> None:
        """With --reading, the run lists each Markdown file that AGENTS.md names by its path outside its section
        "Reading order", and that this section names neither by its path nor by its name, though it may name its
        folder. The files that every turn reads and the agent's own are left out, and so are a longer path that ends
        with a file's and a file that AGENTS.md names nowhere. The listing never fails."""
        rules = (
            "# Rules\n\n*The rules.*\n\n## The project\n\nChoices are judged by docs/method.md, docs/aims.md and "
            "docs/words.md (open-questions.md, lalima/CONVENTIONS.md, other/docs/far.md, src/a.scala).\n\n"
            "## Reading order\n\ndocs/, docs/aims.md first, then words.md.\n\n## Code\n\nSee docs/runs.md.\n"
        )
        named = ("method", "aims", "words", "far", "runs", "silent")
        paths = [f"docs/{name}.md" for name in named] + ["open-questions.md", "lalima/CONVENTIONS.md", "src/a.scala"]
        printed = io.StringIO()
        texts = {**dict.fromkeys(paths, "# A file\n"), "AGENTS.md": rules}
        with repository(texts) as root, contextlib.redirect_stdout(printed):
            self.assertEqual(hygiene.main(["--reading", str(root)]), 0)
        lines = printed.getvalue().splitlines()
        self.assertEqual(lines[:2], ["Reading: docs/method.md", "Reading: docs/runs.md"])
        self.assertEqual([line.split()[1] for line in lines[2:]], ["2", "0"])
        self.assertEqual(hygiene.unlisted_reading({}), [])

    def test_misordered_reading(self) -> None:
        """The listing gives each file that "Reading order" names before one that it cites, by its path or by a name
        that no other file has. Left out are two files that cite each other, a file that cites an earlier one, an
        index, the agent's own files, a longer name that ends or opens with a file's, a name that two files have, and
        a file that the section does not name."""
        order = (
            "lalima/OWN.md, docs/index.md, docs/method.md, principles.md, docs/first.md, docs/second.md, "
            "docs/late.md, one/guide.md, two/guide.md"
        )
        texts = {
            "AGENTS.md": f"# Rules\n\n## Reading order\n\n{order}.\n\n## Code\n\ndocs/other.md\n",
            "lalima/OWN.md": "See docs/late.md.\n",
            "docs/index.md": "docs/method.md, docs/late.md\n",
            "docs/method.md": "By principles.md and docs/other.md; not by unlate.md, late.md-like or guide.md.\n",
            "docs/principles.md": "Nothing.\n",
            "docs/first.md": "See docs/second.md.\n",
            "docs/second.md": "See docs/first.md, then docs/late.md.\n",
            "docs/late.md": "See docs/method.md.\n",
            "one/guide.md": "",
            "two/guide.md": "",
            "docs/other.md": "",
        }
        expected = [
            "docs/method.md cites docs/principles.md, which is read after it",
            "docs/second.md cites docs/late.md, which is read after it",
        ]
        self.assertEqual(hygiene.misordered_reading(texts), expected)
        self.assertEqual(hygiene.misordered_reading({}), [])

    def test_reminder(self) -> None:
        """A project that receives CLAUDE.md has hooks, in Claude Code's shared settings, that name AGENTS.core.md at
        a session's start, after `/clear` and after a compaction, one hook for all or several, beside any other
        settings. A project without the copy needs none. Ouroboros's template passes, and so do its own settings."""

        def settings(*matchers: str | None, command: str = "echo 'Read lalima/AGENTS.core.md.'") -> str:
            """Settings with a hook `SessionStart` that runs `command` for each of `matchers`, None for every event."""
            groups = [
                {"hooks": [{"type": "command", "command": command}]} | ({"matcher": matcher} if matcher else {})
                for matcher in matchers
            ]
            return json.dumps({"other": True, "hooks": {"SessionStart": groups}})

        def reminded(text: str | None) -> list[str]:
            """The problems of a project that receives CLAUDE.md and whose settings are `text`, None for no file."""
            copy = {"CLAUDE.md": stamped("CLAUDE.md", "a shared file\n", DIGEST_OF_SAMPLE)}
            return [problem.message for problem in hygiene.reminder_problems(copy | ({path: text} if text else {}))]

        path = hygiene.CLAUDE_SETTINGS
        root = pathlib.Path(__file__).parent.parent
        whole = [settings("startup|clear|compact"), settings("startup|resume", "clear", "compact"), settings(None)]
        for text in [*whole, (root / path).read_text(), (root / "templates" / "claude" / path).read_text()]:
            self.assertEqual(reminded(text), [])
        for text in (None, "{}", settings("startup|clear"), settings("startup|clear|compact", command="echo 'Hello'")):
            self.assertEqual(reminded(text), [hygiene.NO_REMINDER])
        self.assertIn("json", said(reminded("<<<<<<< {}")))
        self.assertEqual(hygiene.reminder_problems({"CLAUDE.md": "# Its own\n"}), [])

    def test_use(self) -> None:
        """A record of code may be imported by a test or by another record, however the import names it; an import of
        one by other code is a problem, and so is a record of code in src/. An absolute import, of a dotted name or
        from a module, is looked for from the root and from the file's folder, and a relative one from the package
        that its dots name alone. A module whose name only begins like a record's, one beside the file whose name a
        record has at the root, one that is no record in a package whose `__init__.py` is one, and a file that does
        not parse, are no problem."""
        records = ["old/**/*.py", "legacy/__init__.py", "scripts/helper.py", "src/main/scala/Old.scala"]
        texts = {
            "old/__init__.py": "",
            "old/core.py": "from old import util\n",
            "old/util.py": "",
            "app.py": "from old import core\n",
            "tool/run.py": "import old\n",
            "tool/deep.py": "import old.core\n",
            "tool/use.py": "from old import util\n",
            "pkg/__init__.py": "",
            "pkg/mod.py": "from ..old.util import f\n",
            "pkg/up.py": "from .. import old\n",
            "pkg/near.py": "from .old import util\n",
            "legacy/__init__.py": "",
            "legacy/new.py": "import json\n",
            "scripts/helper.py": "",
            "scripts/run.py": "import helper\n",
            "oldish.py": "import oldish_helper\nfrom collections import abc\n",
            "tests/test_old.py": "import old.core\n",
            "broken.py": "import old\ndef (\n",
            "src/main/scala/Old.scala": "object Old\n",
        }
        found = [(problem.path, problem.message.split(",")[0]) for problem in hygiene.use_problems(texts, records)]
        expected = [
            ("src/main/scala/Old.scala", "a record of code in src/"),
            ("app.py", "imports old/__init__.py"),
            ("app.py", "imports old/core.py"),
            ("tool/run.py", "imports old/__init__.py"),
            ("tool/deep.py", "imports old/__init__.py"),
            ("tool/deep.py", "imports old/core.py"),
            ("tool/use.py", "imports old/__init__.py"),
            ("tool/use.py", "imports old/util.py"),
            ("pkg/mod.py", "imports old/__init__.py"),
            ("pkg/mod.py", "imports old/util.py"),
            ("pkg/up.py", "imports old/__init__.py"),
            ("scripts/run.py", "imports scripts/helper.py"),
        ]
        self.assertEqual(found, expected)
        self.assertEqual(hygiene.use_problems({"app.py": "import old\n"}, []), [])

    def test_headings(self) -> None:
        """A heading is a line that opens with one to six `#` and a space, outside a fenced code block, and a repeated
        heading's anchor is numbered as GitHub numbers it."""
        text = "# A\ntext\n```text\n# Not a heading\n```\n## A\n### A\n"
        self.assertEqual([heading.title for heading in common.headings(text)], ["A", "A", "A"])
        self.assertEqual(hygiene.anchors(text), {"a", "a-1", "a-2"})

    def test_html_anchors(self) -> None:
        """An anchor written in HTML, such as a glossary's term's, is one that a link may name, but not one in a
        fenced code block."""
        glossary = '# G\n\n| <a id="shared-file"></a>shared file | A file. |\n\n```text\n<a id="quoted"></a>\n```\n'
        self.assertEqual(hygiene.anchors(glossary), {"g", "shared-file"})
        files = {"a.md": "[f](g.md#shared-file), [q](g.md#quoted)\n", "g.md": glossary}
        found = link_problems_of(files)
        self.assertEqual([problem.path for problem in found], ["a.md"])
        self.assertIn("#quoted", said(found[0]))

    def test_links(self) -> None:
        """A link to a missing file or heading is reported, but not a link in code or to the web."""
        self.assertEqual(len(problems({"a.md": "[b](b.md)\n"})), 1)
        self.assertEqual(len(problems({"a.md": "[b](b.md#c)\n", "b.md": "# B\n"})), 1)
        self.assertEqual(problems({"a.md": "[b](b.md#1-the-turn)\n", "b.md": "## 1. The turn\n"}), [])
        self.assertEqual(problems({"a.md": "`[b](b.md)` and [web](https://example.com)\n"}), [])

    def test_link_files(self) -> None:
        """The links of every Markdown file but worklog.md, which is history, are checked, and those of no other
        file; a problem is in the link's file, and names the link."""
        files = {"a.txt": "[a](gone.md)\n", "b.md": "[b](gone.md)\n", "lalima/worklog.md": "- [w](gone.md)\n"}
        found = link_problems_of(files)
        self.assertEqual([problem.path for problem in found], ["b.md"])
        self.assertIn("gone.md", said(found[0]))

    def test_link_targets(self) -> None:
        """A link names a file from its own file's folder, a folder above it included, or from the repository's root
        where it opens with a slash, as GitHub reads it, and an anchor alone names a heading of its own file, whose
        path may hold a space; a folder has no heading, the anchor of a file that is not Markdown, such as a PDF's
        page, is not checked, and neither is a link in a fenced code block."""
        links = (
            "[a](#a), [c](c.md#c), [d](/d.md#d), [up](../d.md#d), [docs](/docs#x), [p](/p.pdf#page=2), [x](/X.md#x)\n\n"
            "```\n[e](gone.md)\n```\n"
        )
        files = {
            "docs/a b.md": "# A\n\n" + links,
            "docs/c.md": "# C\n",
            "d.md": "# D\n",
            "p.pdf": "%PDF\n",
            "X.md": "# X\n",
        }
        found = link_problems_of(files)
        self.assertEqual([problem.path for problem in found], ["docs/a b.md"])
        self.assertIn("/docs#x", said(found[0]))

    def test_links_beside(self) -> None:
        """A link that leaves the repository is reported even where its target exists, such as the folder that holds
        the repository, since a cloud session has the repository alone; one that climbs to the root stays inside."""
        files = {"a.md": "[up](..), [x](../x.md), [s](docs/../../a.md)\n", "docs/b.md": "[a](../a.md), [r](/../a.md)\n"}
        found = link_problems_of(files)
        self.assertEqual([problem.path for problem in found], ["a.md"] * 3)
        self.assertTrue(all("leaves the repository" in said(problem) for problem in found))

    def test_references(self) -> None:
        """A reference to a missing section or text is reported, unless it names another repository's."""
        b = "# B\n\n## 2. Writing\n\n## Levels\n"
        self.assertEqual(problems({"a.md": 'b.md §2 and b.md, "Levels"\n', "b.md": b}), [])
        self.assertEqual(problems({"a.md": "b.md §3\n", "b.md": b}), ["a.md: b.md has no section 3"])
        self.assertEqual(len(problems({"a.md": 'b.md, "Code"\n', "b.md": b})), 1)
        self.assertEqual(problems({"a.md": 'newproject\'s b.md, "Code"\n', "b.md": b}), [])
        labeled = "# B\n\n**The `x` rule.** A label, not a heading.\n"
        self.assertEqual(problems({"a.md": 'b.md, "The `x` rule"\n', "b.md": labeled}), [])

    def test_reference_files(self) -> None:
        """References are checked in Markdown files, but for the shared files, worklog.md and Director's message, whose
        links are not checked either; a reference names a file by its path or by its name, and one to a file that the
        repository does not hold is not checked."""
        message = {"DIRECTOR_ANSWER.md": "x.md §9, and [a page](gone.md)\n", "x.md": "# X\n"}
        self.assertEqual(problems(message), [])
        texts = {
            "a.txt": "x.md §9\n",
            "b.md": "c.md §9, and missing.md §1\n",
            "copy.md": stamped("copy.md", "x.md §9\n", hygiene.stamp_digest("x.md §9\n")),
            "docs/c.md": "# C\n",
            "lalima/worklog.md": "x.md §9\n",
            "x.md": "# X\n",
        }
        self.assertEqual([problem.path for problem in hygiene.reference_problems(texts)], ["b.md"])

    def test_shared_paths(self) -> None:
        """The shared files are, in a project, the copies, whose first line is a stamp, and in Ouroboros, the files
        that vendored.txt lists, each line giving a group, a path and perhaps the copy's path, but for a comment,
        which opens with #."""
        texts = {
            "copy.md": stamped("copy.md", "# Copy\n", hygiene.stamp_digest("# Copy\n")),
            "stamps.md": "# Stamps\n\n" + stamped("x.md", "", hygiene.stamp_digest("")),
            "vendored.txt": "# The shared files.\ncore a.md\nscala b.md copies/b.md\n#core c.md\n",
        }
        self.assertEqual(hygiene.shared_paths(texts), {"copy.md", "a.md", "b.md"})

    def test_answer_links(self) -> None:
        """A file that LALIMA_ANSWER.md names outside a link is reported, unless the name is in the role line, the
        first italic line alone, in code, in a quotation, after a possessive, or names no file of the repository."""
        files = {"CHECKPOINT.md": "# C\n", "docs/a.md": "# A\n\n## Levels\n"}
        role = "# Answer\n\n*The answer, beside CHECKPOINT.md.*\n\n"
        linked = role + "See [CHECKPOINT.md](CHECKPOINT.md) and [docs/a.md, Levels](docs/a.md#levels).\n"
        self.assertEqual(problems(files | {"LALIMA_ANSWER.md": linked}), [])
        unlinked = role + 'See CHECKPOINT.md, then a.md, "Levels".\n'
        self.assertEqual(
            [problem.split(" outside")[0] for problem in problems(files | {"LALIMA_ANSWER.md": unlinked})],
            ["LALIMA_ANSWER.md: names CHECKPOINT.md", "LALIMA_ANSWER.md: names a.md"],
        )
        exempt = role + "Run `py hygiene.py CHECKPOINT.md`; Newproject's CHECKPOINT.md and its a.md; b.md is new.\n"
        self.assertEqual(problems(files | {"LALIMA_ANSWER.md": exempt}), [])
        quoted = role + 'You wrote "see CHECKPOINT.md".\n\n> And a.md too.\n'
        self.assertEqual(problems(files | {"LALIMA_ANSWER.md": quoted}), [])
        self.assertEqual(problems(files | {"OTHER.md": unlinked}), [])
        italic = role + "*See CHECKPOINT.md.*\n"
        self.assertEqual(len(hygiene.answer_link_problems(list(files), {"LALIMA_ANSWER.md": italic})), 1)

    def test_index(self) -> None:
        """An index that misses a file of its folder, or names one that does not exist, is reported."""
        index = "# Index\n\n- one.md: a file.\n"
        self.assertEqual(problems({"docs/index.md": index, "docs/one.md": "# One\n"}), [])
        missing = problems({"docs/index.md": index, "docs/one.md": "# One\n", "docs/two.md": "# Two\n"})
        self.assertEqual(missing, ["docs/index.md: does not name two.md"])
        self.assertEqual(problems({"docs/index.md": index}), ["docs/index.md: names one.md, which does not exist"])
        spaced = '# Index\n\n- "one two.md": a file whose name holds a space.\n'
        self.assertEqual(problems({"docs/index.md": spaced, "docs/one two.md": "# One two\n"}), [])
        notes = problems({"references/index.md": index, "references/one.md": "# One\n", "references/two.md": "# 2\n"})
        self.assertEqual(notes, ["references/index.md: does not name two.md"])

    def test_index_folders(self) -> None:
        """The three indexes are checked, each naming a file of a subfolder by its path or by its name alone, and a
        file that git ignores exists where it is in the index's folder."""
        files = {
            ".gitignore": "docs/private.md\n",
            "docs/index.md": "# Docs\n\n- private.md, kept out of git.\n",
            "docs/one.md": "# One\n",
            "docs/private.md": "# Private\n",
            "proposals/index.md": "# Proposals\n\n- x.md, open.\n",
            "proposals/open/x.md": "# X\n",
            "proposals/open/y.md": "# Y\n",
            "references/index.md": "# References\n",
            "references/z.md": "# Z\n",
        }
        expected = [
            "docs/index.md: does not name one.md",
            "proposals/index.md: does not name open/y.md",
            "references/index.md: does not name z.md",
        ]
        self.assertEqual(problems(files), expected)

    def test_main(self) -> None:
        """The command line checks the folder that it names and fails if it finds a problem, printing each problem,
        then their number, after the check's name; --commit leaves the notes out."""
        with repository({"a.md": "# A\n\n*A file with a note.*\n\n" + NOTE_LINE}) as root:
            for argv, count in (([str(root)], 1), (["--commit", str(root)], 0)):
                printed = io.StringIO()
                with contextlib.redirect_stdout(printed):
                    status = hygiene.main(argv)
                lines = said(printed.getvalue()).splitlines()
                self.assertEqual([status, len(lines)], [min(count, 1), count + 1])
                self.assertTrue(all("hygiene" in line for line in lines), lines)
                self.assertIn(str(count), lines[-1])
                self.assertIn("problems", lines[-1])


if __name__ == "__main__":
    unittest.main()
