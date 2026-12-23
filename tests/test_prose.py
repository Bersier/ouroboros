"""Checks prose.py: what a passage is, how long a reader finds it, which passages count as changed, and which fail."""

from __future__ import annotations

import contextlib
import io
import itertools
import pathlib
import random
import re
import subprocess
import unittest
from collections.abc import Callable, Iterable, Sequence
from unittest import mock

from ouroboros import common, prose
from tests.scratch import OPEN, commit, linked_worktree, repository, written_on_output

LONG = " ".join(["word"] * 120)
"""A paragraph of 599 characters, over the limit."""

SHORT = "A short paragraph."

STAMP = "<!-- copy of ouroboros's x.md; edit it there. sha256:0123456789abcdef -->"
"""The stamp that a copy of a shared file holds on its first line."""


def passes(root: pathlib.Path) -> bool:
    """Whether prose.py's check passes on `root`, its output discarded."""
    with contextlib.redirect_stdout(io.StringIO()):
        return prose.check(root)


def printed_lines(call: Callable[[], object]) -> list[str]:
    """The lines that `call` prints."""
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        call()
    return printed.getvalue().splitlines()


def named(line: str) -> bool:
    """Whether `line` names the check, Prose, before its first colon, whatever the case of the letters."""
    return "prose" in line.partition(":")[0].lower()


def shown(lines: Iterable[str], *words: str) -> bool:
    """Whether one of `lines` holds each of `words` whole, as a finding names its place and a summary its limit."""
    return any(set(words) <= set(line.split()) for line in lines)


class ProseTest(unittest.TestCase):
    """One test per behavior of prose.py."""

    def test_passages(self) -> None:
        """Paragraphs and list items are passages, each item without its nested items; the rest is left out, a table
        indented in an item included."""
        text = "\n".join(
            [
                "# A heading",
                "",
                "A paragraph",
                "over two lines.",
                "",
                "- An item",
                "  continued.",
                "  - A nested item.",
                "1. A numbered item.",
                "   | a | table in the item |",
                "",
                "| a | table |",
                "```",
                "code",
                "```",
            ]
        )
        found = [(p.line, p.text) for p in prose.passages("a.md", text)]
        expected = [
            (3, "A paragraph over two lines."),
            (6, "An item continued."),
            (8, "A nested item."),
            (9, "A numbered item."),
        ]
        self.assertEqual(found, expected)

    def test_what_a_reader_sees(self) -> None:
        """A passage's text leaves out notes, HTML comments, anchors written in HTML and the targets of links, and
        keeps the line numbers."""
        text = (
            f'Before {OPEN}a note\nover two lines|> after <!-- hidden --> a <a id="x"></a>[link](https://a.com/b).'
            "\n\nNext."
        )
        found = [(p.line, p.text) for p in prose.passages("a.md", text)]
        self.assertEqual(found, [(1, "Before after a link."), (4, "Next.")])

    def test_hidden_lines(self) -> None:
        """A note on a line of its own continues its paragraph, a `<|` in code hides nothing, and a bare `>` line
        separates two quoted paragraphs."""
        text = f"One\n{OPEN}a note|>\ntwo.\n\nThe mark `<|` alone.\n\nThree.\n\n> Four.\n>\n> Five."
        found = [p.text for p in prose.passages("a.md", text)]
        self.assertEqual(found, ["One two.", "The mark `<|` alone.", "Three.", "Four.", "Five."])

    def test_hidden_comments(self) -> None:
        """A comment of M's or R's, signed in its opening mark, is hidden as a note is, and a mark in code is not."""
        text = "Before <R" + "| a flag\nover two lines |> after <M" + "| a doubt |>.\n\nSigned `<M|` or `<R|`."
        found = [p.text for p in prose.passages("a.md", text)]
        self.assertEqual(found, ["Before after .", "Signed `<M|` or `<R|`."])

    def test_line_ends(self) -> None:
        """A text with Windows line ends has the passages, the rows and the labeled entries of the same text with Unix
        line ends, on random texts made of the lines that Markdown tells apart, a list marker alone on its line among
        them."""
        generator = random.Random(0)
        kinds = [
            "Some words.",
            "- An item",
            "-",
            "1.",
            "  - A nested item",
            "# A heading",
            "### Decision K1. The threshold",
            "See proposals/open/k.md, Decision K1.",
            "| a | b |",
            "> Quoted.",
            ">",
            "```",
            "",
            f"A note {OPEN}opens",
            "and closes|> here.",
        ]
        for _ in range(200):
            text = "\n".join(generator.choice(kinds) for _ in range(generator.randint(0, 8)))
            windows = text.replace("\n", "\r\n")
            self.assertEqual(prose.passages("a.md", windows), prose.passages("a.md", text), repr(text))
            self.assertEqual(prose.rows("a.md", windows), prose.rows("a.md", text), repr(text))
            self.assertEqual(prose.labeled_entries(windows), prose.labeled_entries(text), repr(text))

    def test_targets(self) -> None:
        """A passage holds the targets of its links, in order, that of a link broken over two lines included; a
        passage without a link holds none, and neither does a row of a table."""
        text = "See [one](a.md#h), then [the\nsecond](b/c.md).\n\nNo link here.\n\n| [some](d.md) | words |\n"
        self.assertEqual([p.targets for p in prose.passages("a.md", text)], [("a.md#h", "b/c.md"), ()])
        self.assertEqual([row.targets for row in prose.rows("a.md", text)], [()])

    def test_points(self) -> None:
        """A passage points to a decision when it lies in the answer or in open-questions.md, in any folder, and one
        of its links leads to the section of the decisions that await Director, or to a heading that names a
        decision in an open proposal. A link to another heading or section, to an adopted proposal, to a longer
        target that only holds such a target, or from another file does not count."""
        decision = "proposals/open/k.md#5-decision-k1-the-threshold"
        section = "open-questions.md#decisions-that-await-director"
        pointing = [
            ("LALIMA_ANSWER.md", (decision,)),
            ("LALIMA_ANSWER.md", ("a.md", section)),
            ("open-questions.md", (decision,)),
            ("templates/project/open-questions.md", ("a.md#decision", decision)),
        ]
        others = [
            ("docs/index.md", (decision,)),
            ("LALIMA_ANSWER.md", ()),
            ("LALIMA_ANSWER.md", ("proposals/open/k.md#2-the-trial", "proposals/open/k.md")),
            ("LALIMA_ANSWER.md", ("proposals/shelved/k.md#5-decision-k1-the-threshold",)),
            ("LALIMA_ANSWER.md", ("open-questions.md#queued-for-a-later-answer", section + "-2", "x" + section)),
            ("open-questions.md", ("old/" + decision, decision + " title")),
        ]
        for expected, cases in ((True, pointing), (False, others)):
            for path, targets in cases:
                self.assertEqual(prose.points(prose.Passage(path, 1, SHORT, targets)), expected, (path, targets))

    def test_pointers(self) -> None:
        """A changed passage that points to a decision is listed and refused when over 300 characters, not at exactly
        300, and not once the last commit holds it; a longer passage that points to none passes."""
        link = "[the decision](proposals/open/k.md#decision-k1)"
        with repository({"a.md": SHORT + "\n"}) as root:
            commit(root)
            for more in (0, 1):
                words = "a" * (prose.POINTER + more - len(" the decision"))
                (root / "LALIMA_ANSWER.md").write_text(f"{words} {link}\n", newline="\n")
                (root / "b.md").write_text(f"{words}bb {link}\n", newline="\n")
                listed = printed_lines(lambda: prose.main([str(root)]))
                self.assertEqual(shown(listed, "LALIMA_ANSWER.md:1:", str(prose.POINTER + 1)), more == 1, listed)
                self.assertTrue(shown(listed, str(more), str(prose.POINTER), "decision"), listed)
                self.assertFalse(shown(listed, "b.md:1:"), listed)
                self.assertEqual(passes(root), more == 0)
            commit(root)
            self.assertTrue(passes(root), "unchanged since the last commit")

    def test_referring_entries(self) -> None:
        """An entry whose heading opens with a label refers to its question's place when a link or a plain reference
        carries the label's identifier, by the link's text or anchor, a quoted heading or the label. Apart from the
        references, a reader sees the rest of the entry up to the next heading outside a code block, Director's notes
        left out, and a link that carries another identifier counts in that rest. An entry whose references carry
        another identifier, a longer one, or lead to the web refers to none, and so does an entry without a label, or
        a heading in a code block; the text before the first heading belongs to no entry."""
        place = "proposals/open/k.md"
        heading = '"5. Decision K1. The threshold"'
        anchor = f"{place}#5-decision-k1-the-threshold"
        referring = [
            f"See {place}, {heading}.",
            f"See {place} {heading}.",
            f"See {place}, Decision K1.",
            f"See [{place}, {heading}]({anchor}).",
            f"See [the threshold]({anchor}).",
            f"See [Decision K1]({place}).",
            f"See {place}, Decision K1. {OPEN}a note of Director's|>",
            f"See\n{place}, Decision K1.\n\n# Another title",
            f"```\n# a comment in code\n```\n\nSee {place}, Decision K1.",
        ]
        for body in referring:
            text = f"# Open questions\n\n### Decision K1. The threshold\n\n{body}\n\n## Next\n\nMore words.\n"
            found = [(entry.line, entry.identifier, entry.rest) for entry in prose.referring(text)]
            self.assertEqual(found, [(3, "K1", "See .")], body)
        others = [
            f"### Decision K1. The threshold\n\nSee {place}, Decision K2.",
            f"### Decision K1. The threshold\n\nSee {place}, Decision K12.",
            f"### Decision K1. The threshold\n\nSee [the threshold]({place}#5-decision-k12-the-threshold).",
            "### Decision K1. The threshold\n\nSee [Decision K1](https://a.com/k.md#decision-k1).",
            "### Decision K1. The threshold\n\nSee [Decision K1](notes.txt#decision-k1).",
            f"### The threshold\n\nSee {place}, Decision K1.",
            f"## Decisions\n\n```\n### Decision K1. The threshold\n```\n\nSee {place}, Decision K1.",
        ]
        for text in others:
            self.assertEqual(prose.referring(text), [], text)
        text = f"Words before any heading.\n\n### Decision K1. The threshold\n\nSee [K1]({place}), not [K2]({place}).\n"
        self.assertEqual([(entry.line, entry.rest) for entry in prose.referring(text)], [(3, "See , not K2.")])

    def test_long_entries(self) -> None:
        """An entry that refers to its question's place is listed and refused when it has over 20 characters beside
        its references, not at exactly 20, and still once the last commit holds it, since the whole file counts."""
        for more in (0, 1):
            words = "a" * (prose.BESIDE + more - len(" ."))
            entry = f"### Decision K1. The threshold\n\n{words} proposals/open/k.md, Decision K1.\n"
            with repository({"open-questions.md": f"# Open questions\n\n{entry}"}) as root:
                commit(root)
                self.assertEqual(passes(root), more == 0, "unchanged since the last commit")
                listed = printed_lines(lambda: prose.main([str(root)]))
            self.assertEqual(shown(listed, "open-questions.md:3:", str(prose.BESIDE + 1)), more == 1, listed)
            self.assertTrue(shown(listed, str(more), "entries", str(prose.BESIDE)), listed)

    def test_since_a_commit(self) -> None:
        """Against an earlier commit, a long passage that a later commit holds still counts as changed."""
        with repository({"a.md": SHORT + "\n"}) as root:
            commit(root)
            (root / "a.md").write_text(LONG + "\n", newline="\n")
            commit(root)
            self.assertTrue(passes(root), "unchanged since the last commit")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertFalse(prose.check(root, "HEAD~1"))

    def test_linked_worktree(self) -> None:
        """In a linked worktree, such as one that Claude Code makes for a session, the last commit is the worktree's
        own, not the one of the repository's main worktree: by default, the listing and the check count as changed
        only a passage that the worktree's own last commit lacks."""
        with repository({"a.md": LONG + "\n"}) as root:
            commit(root)
            (root / "a.md").write_text(SHORT + "\n", newline="\n")
            commit(root)
            with linked_worktree(root) as linked:
                self.assertEqual(prose.changed(linked), [])
                self.assertTrue(passes(linked), "unchanged since the worktree's last commit")

    def test_sentences(self) -> None:
        """Only a sentence over 40 words is listed; a sentence may open with a word or a path in lower case, but a word
        after an abbreviation continues the sentence."""
        passage = prose.Passage("a.md", 1, " ".join(["word"] * 41) + ". " + " ".join(["Word"] * 40) + ".")
        self.assertEqual([s.words for s in prose.sentences(passage)], [41])
        for opener in ("templates/project", "2026/notes.md", "mutmut's", "codespell"):
            passage = prose.Passage("a.md", 1, " ".join(["word"] * 30) + f". {opener} " + " ".join(["w"] * 30))
            self.assertEqual(prose.sentences(passage), [], opener)
        for abbreviation in ("e.g.", "E.g.", "w.r.t.", "et al.", "cf.", "etc.", "vs."):
            passage = prose.Passage("a.md", 1, " ".join(["word"] * 20) + f" {abbreviation} " + " ".join(["w"] * 30))
            self.assertEqual(len(prose.sentences(passage)), 1, abbreviation)

    def test_excerpt(self) -> None:
        """A finding shows the opening of its text: a short text whole, and of a long one an opening followed by a
        mark of the cut, a mark that never follows a text shown whole."""
        self.assertEqual(prose.excerpt(SHORT), SHORT)
        cut = prose.excerpt(LONG)
        self.assertTrue(len(cut) < len(LONG) and cut[:20] == LONG[:20], cut)
        for length in range(150):
            text = "x" * length
            opening = prose.excerpt(text)
            self.assertTrue(opening == text or not opening.startswith(text), (length, opening))

    def test_check(self) -> None:
        """A long passage fails the check once changed, not before, and not when moved or given a note."""
        with repository({"a.md": LONG + "\n"}) as root:
            self.assertFalse(passes(root), "no commit yet: every passage counts")
            commit(root)
            self.assertTrue(passes(root), "an old long passage, unchanged")
            (root / "a.md").rename(root / "b.md")
            (root / "b.md").write_text(LONG + f" {OPEN}a note of Director's|>\n\n" + SHORT + "\n", newline="\n")
            self.assertTrue(passes(root), "moved, given a note, and followed by a short passage")
            (root / "c.md").write_text(LONG + " more.\n", newline="\n")
            self.assertFalse(passes(root), "a new long passage")

    def test_limits(self) -> None:
        """A passage is listed when over 400 characters and refused when over 500, not at exactly 400 or 500: by the
        default listing and the check, as by the cleanup's listing and check."""
        with repository({}) as root:
            for more in (0, 1):
                text = "a" * (prose.LISTED + more) + "\n\n" + "b" * (prose.LIMIT + more) + "\n"
                (root / "a.md").write_text(text, newline="\n")
                by_default = printed_lines(lambda: prose.listing(root, every=False))
                at_cleanup = printed_lines(lambda: prose.listing(root, every=True))
                for lines in (by_default, at_cleanup):
                    self.assertEqual(shown(lines, "a.md:1:"), more == 1, lines)
                    self.assertTrue(shown(lines, "a.md:3:"), lines)
                self.assertEqual(passes(root), more == 0)
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(prose.check_whole(root), more == 0)

    def test_before_first_commit(self) -> None:
        """Before the first commit, a long passage of a staged file counts as changed, even where the current folder
        lies in another repository, one with a commit."""
        with repository({"a.md": SHORT + "\n"}) as elsewhere, repository({"a.md": LONG + "\n"}) as root:
            commit(elsewhere)
            subprocess.run(["git", "add", "a.md"], cwd=root, check=True)
            with contextlib.chdir(elsewhere):
                self.assertFalse(passes(root))

    def test_edited_tracked_file(self) -> None:
        """A long passage written into a file of the last commit counts as changed, beside a file not tracked yet."""
        with repository({"a.md": SHORT + "\n"}) as root:
            commit(root)
            (root / "b.md").write_text(SHORT + "\n", newline="\n")
            (root / "a.md").write_text(SHORT + "\n\n" + LONG + "\n", newline="\n")
            self.assertFalse(passes(root))

    def test_text_from_unread_files(self) -> None:
        """A passage that the last commit held only in a file that prose.py does not read counts as changed."""
        with repository({"ignore/a.md": LONG + "\n", "DIRECTOR_ANSWER.md": LONG + "\n"}) as root:
            commit(root)
            (root / "b.md").write_text(LONG + "\n", newline="\n")
            self.assertFalse(passes(root))

    def test_committed_texts(self) -> None:
        """The passages of a commit are those of each of its files read whole, in a folder or not, on files that end
        in every way: a paragraph of the file's own, a Unix or a Windows line end, one of the lines that Markdown
        tells apart, then a line end of either kind, a carriage return alone, or nothing."""
        kinds = ["Some words.", "- An item", "-", "1.", "# A heading", "| a | b |", "```", ">", ""]
        folders = ["", "docs/", "docs/old/"]
        shapes = itertools.product(["\n", "\r\n"], kinds, ["\n", "\r\n", "\r", ""])
        files = {
            f"{folders[number % 3]}{number}.md": f"Words of file {number}.{separator}{kind}{ending}"
            for number, (separator, kind, ending) in enumerate(shapes)
        }
        with repository(files) as root:
            subprocess.run(["git", "config", "core.autocrlf", "false"], cwd=root, check=True)
            commit(root)
            expected = {passage.text for path, text in files.items() for passage in prose.passages(path, text)}
            self.assertEqual(prose.committed_texts(root, "HEAD"), expected)

    def test_commit_with_invalid_bytes(self) -> None:
        """A file of the last commit whose bytes are not all UTF-8, as one written in Latin-1, does not stop the
        check, and its other passages count as unchanged."""
        with repository({"a.md": LONG.encode() + b"\n\nA caf\xe9.\n"}) as root:
            commit(root)
            (root / "a.md").write_text(LONG + "\n\nA café.\n", newline="\n")
            self.assertTrue(passes(root))

    def test_files_left_out(self) -> None:
        """Director's message, the bookkeeping, the copies of shared files and the files that git ignores are not
        read, before the first commit and after."""
        files = {
            "DIRECTOR_ANSWER.md": LONG,
            "lalima/CHECKPOINT.md": LONG,
            "lalima/JUDGED.md": LONG,
            "templates/project/STATE.md": LONG,
            "ignore/notes.md": LONG,
            "x.md": f"{STAMP}\n{LONG}",
            "a.txt": LONG,
            ".gitignore": "private.md\n",
            "private.md": " ".join(["private"] * 80),
        }
        with repository(files) as root:
            self.assertTrue(passes(root), "before the first commit")
            commit(root)
            self.assertTrue(passes(root), "after it, the file that git ignores left untracked")

    def test_stamp_on_first_line(self) -> None:
        """Only a stamp on its first line makes a file a copy of a shared file: a file that quotes a stamp lower down
        is read."""
        with repository({"a.md": f"{LONG}\n\nA copy opens with a stamp, such as `{STAMP}`.\n"}) as root:
            self.assertFalse(passes(root))

    def test_records(self) -> None:
        """A long passage passes in a file that the project's pyproject.toml lists among its records, at the check
        and at the cleanup's listing; the same passage fails in a file beside it that no pattern matches."""
        files = {
            "pyproject.toml": '[tool.ouroboros]\nrecords = ["conversations/*/run-*/answer.md", "originals/**"]\n',
            "conversations/a/run-1/answer.md": LONG + "\n",
            "originals/b/c.md": LONG + "\n",
        }
        with repository(files) as root:
            self.assertTrue(passes(root))
            commit(root)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(prose.main(["--all", str(root)]), 0)
            (root / "conversations/a/run-1/notes.md").write_text(LONG + "\n", newline="\n")
            self.assertFalse(passes(root))

    def test_options(self) -> None:
        """Wrong options are refused with the usage; the listing of changed passages never fails, and that of every
        file fails on a passage over the limit, even an old one."""
        with repository({"a.md": LONG + "\n"}) as root, contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as stopped:
                prose.main(["--wrong"])
            self.assertEqual(stopped.exception.code, 2)
            with contextlib.redirect_stdout(io.StringIO()) as printed:
                self.assertEqual(prose.main(["--check", "--all", str(root)]), 2)
            self.assertIn("-m ouroboros.prose --check", printed.getvalue())
            self.assertEqual(prose.main([str(root)]), 0)
            self.assertEqual(prose.main(["--check", str(root)]), 1)
            commit(root)
            self.assertEqual(prose.main(["--check", str(root)]), 0)
            self.assertEqual(prose.main(["--all", str(root)]), 1)

    def test_failed_git_command(self) -> None:
        """A git command that fails gives no path, whatever it printed before failing."""
        failed = subprocess.CompletedProcess(["git"], 128, stdout=b"a.md\0b.md\0")
        with mock.patch("subprocess.run", return_value=failed):
            self.assertEqual(prose.git_paths(pathlib.Path("."), "ls-files", "-z"), [])

    def test_failed_reading_of_a_commit(self) -> None:
        """A git that fails while it gives a commit's files stops the run with its failure, so that the check never
        reads what git printed before failing."""

        def git(command: Sequence[str], **options: object) -> subprocess.CompletedProcess[bytes]:
            """Stands in for `subprocess.run`: git lists one file of the commit, then fails to give it, which raises
            where `check` is true, as `subprocess.run` does."""
            if "cat-file" not in command:
                return subprocess.CompletedProcess(command, 0, stdout=b"a.md\0")
            if options.get("check"):
                raise subprocess.CalledProcessError(128, command)
            return subprocess.CompletedProcess(command, 128, stdout=b"")

        with (
            repository({}) as root,
            mock.patch("subprocess.run", side_effect=git),
            self.assertRaises(subprocess.CalledProcessError),
        ):
            prose.committed_texts(root, "HEAD")

    def test_changed_quiet(self) -> None:
        """Listing the changed passages writes nothing of git's on the run's output, where the hash that git prints
        of the commit asked for would join the listing."""
        with repository({"a.md": SHORT + "\n"}) as root:
            commit(root)
            self.assertEqual(written_on_output(lambda: prose.changed(root)), b"")

    def test_changed_listing(self) -> None:
        """The default listing and the check print each finding with its file and line, and a summary of the number
        found with the limit, every line naming the check; a long passage unchanged since the last commit is not
        listed, and a sentence of the answer that restates a linked file is listed with the passage it restates."""
        rule = "Each project lists its records in pyproject.toml, and the tool skips every listed record.\n"
        old = " ".join(["Old words."] * 40)
        new = " ".join(["New words."] * 40)
        over = " ".join(["Too many words."] * 34)
        answer = "Each project lists its records in pyproject.toml, as [the rule](c.md) says.\n"
        with repository({"a.md": old + "\n", "c.md": rule}) as root:
            commit(root)
            (root / "b.md").write_text(f"{new}\n\n{over}\n", newline="\n")
            (root / "LALIMA_ANSWER.md").write_text(answer, newline="\n")
            listed = printed_lines(lambda: prose.main([str(root)]))
            checked = printed_lines(lambda: prose.check(root))
        self.assertEqual([line for line in listed + checked if not named(line)], [])
        self.assertTrue(shown(listed, "b.md:1:", str(len(new))) and shown(listed, "b.md:3:", str(len(over))), listed)
        self.assertFalse(shown(listed, "a.md:1:"), listed)
        self.assertTrue(shown(listed, "LALIMA_ANSWER.md:1:", "c.md:1:"), listed)
        self.assertTrue(shown(listed, "2", str(prose.LISTED)), listed)
        self.assertTrue(shown(checked, "b.md:3:", str(len(over))) and shown(checked, "1", str(prose.LIMIT)), checked)

    def test_every_file_listing(self) -> None:
        """The cleanup's listing prints each finding with its file, its line, its length or its number of words, and
        between brackets the hash under which JUDGED.md leaves it out of later runs, but for the limit; a summary
        gives the number found with the limit, and every line names the check."""
        listed = " ".join(["Some words."] * 40)
        sentence = " ".join(["word"] * 41) + "."
        over = " ".join(["More words."] * 46)
        with repository({"a.md": f"# Title\n\n{listed}\n\n{sentence}\n\n{over}\n"}) as root:
            lines = printed_lines(lambda: prose.main(["--all", str(root)]))
            hashes = re.findall(r"\[([0-9a-f]{12})\]", "\n".join(lines))
            judged = "".join(f"- prose.py {found}: judged\n" for found in hashes)
            (root / common.JUDGED).write_text(judged, newline="\n")
            later = printed_lines(lambda: prose.main(["--all", str(root)]))
        self.assertEqual([line for line in lines if not named(line)], [])
        for place, measure in (("a.md:3:", len(listed)), ("a.md:5:", 41), ("a.md:7:", len(over))):
            self.assertTrue(shown(lines, place, str(measure)), place)
        for count, limit in ((2, prose.LISTED), (1, prose.LONG_SENTENCE), (1, prose.LIMIT)):
            self.assertTrue(shown(lines, str(count), str(limit)), limit)
        self.assertEqual([word for line in later for word in line.split() if word.startswith("a.md:")], ["a.md:7:"])

    def test_words(self) -> None:
        """The words that count toward a restatement have three letters or more and are not among the commonest;
        each counts by its stem, an ending being cut only where three letters or more stay before it."""
        self.assertEqual(prose.words("The cat is on a mat."), {"cat", "mat"})
        self.assertEqual(prose.words("Lists, listed, listing: a list."), {"list"})
        self.assertEqual(prose.words("Acts and acted."), {"act"})
        self.assertEqual(prose.words("A bed, a bus and red."), {"bed", "bus", "red"})

    def test_rows(self) -> None:
        """Each row of a table is a passage of its cells' texts, as a reader sees them, at its line, without its
        anchors written in HTML; a row without a word, as the dashes under a table's head, is left out."""
        row = '| <a id="stamp"></a>[stamp](a.md) | The first line of a copy. |\n'
        text = "A paragraph.\n\n| Term | Meaning |\n| --- | --- |\n" + row
        expected = [
            prose.Passage("a.md", 3, "Term Meaning"),
            prose.Passage("a.md", 5, "stamp The first line of a copy."),
        ]
        self.assertEqual(prose.rows("a.md", text), expected)

    def test_restated(self) -> None:
        """The default listing shows a sentence of the answer most of whose words, by their stems, are in one passage
        or one table's row of a file that the answer links to. A sentence under six words, a sentence found only in a
        file not linked, the words of a link's text, and the answer's own text, which a link to its heading names,
        are left out."""
        rule = "Each project lists its records in pyproject.toml, and the tool skips every listed record.\n"
        row = "| stamp | The first line of a copy, a comment naming its source in Ouroboros. |\n"
        apples = "The harvest of apples and pears came late this autumn, after long rain.\n"
        answer = (
            "# Answer\n\n"
            "A project listed its record in pyproject.toml, so the tool skipped each listed record. It does.\n\n"
            "A stamp is the first line of a copy: a comment that names its source.\n\n"
            f"{apples}\n"
            f"[{rule.strip()}](a.md) holds it, and so does [the glossary](docs/glossary.md#glossary).\n\n"
            "[This answer](LALIMA_ANSWER.md#answer) links to its own heading.\n"
        )
        files = {
            "LALIMA_ANSWER.md": answer,
            "a.md": rule,
            "b.md": apples,
            "docs/glossary.md": f"# Glossary\n\n| Term | Meaning |\n| --- | --- |\n{row}",
        }
        with repository(files) as root:
            found = [(one.sentence.line, one.source.path, one.source.line) for one in prose.restated(root)]
            self.assertEqual(found, [(3, "a.md", 1), (5, "docs/glossary.md", 5)])
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed):
                self.assertEqual(prose.main([str(root)]), 0)
            self.assertIn("2 sentences of LALIMA_ANSWER.md or open-questions.md that may", printed.getvalue())
            (root / "LALIMA_ANSWER.md").unlink()
            self.assertEqual(prose.restated(root), [])

    def test_restated_entries(self) -> None:
        """The listing shows likewise a sentence of open-questions.md most of whose words are in a passage of a file
        that the sentence's entry names by its path in plain text, such as a proposal that develops a decision, after
        those of the answer; a path of a file that the repository lacks names nothing."""
        decision = "Recommendation: B, which rereads every record once a month and reports the stale ones.\n"
        entry = (
            "# Open questions\n\n### Decision X1. The records\n\n"
            'Whether records are reread. proposals/open/x.md, "Decision X1", develops it; so might missing/y.md.\n\n'
            "- Recommendation: B, by which every record is reread once a month, and the stale ones reported.\n"
        )
        answer = f"See [the proposal](proposals/open/x.md).\n\n{decision}"
        files = {
            "open-questions.md": entry,
            "LALIMA_ANSWER.md": answer,
            "proposals/open/x.md": f"# X\n\n## Decision X1\n\n{decision}",
        }
        with repository(files) as root:
            found = [(one.sentence.path, one.sentence.line, one.source.path) for one in prose.restated(root)]
        expected = [("LALIMA_ANSWER.md", 3, "proposals/open/x.md"), ("open-questions.md", 7, "proposals/open/x.md")]
        self.assertEqual(found, expected)

    def test_sections(self) -> None:
        """The sections of a text are its headings outside code blocks, each with the lines up to the next one: on
        random texts, the sections put end to end give back the text from its first heading on, and each section's
        line is its heading's."""
        generator = random.Random(1)
        kinds = ["Some words.", "# A title", "## A heading", "###### Deep", "####### No heading", "#none", "```", ""]
        for _ in range(300):
            lines = [generator.choice(kinds) for _ in range(generator.randint(1, 9))]
            found = prose.sections("\n".join(lines))
            joined = "\n".join(f"{one.heading}\n{one.body}" if one.body else one.heading for one in found)
            start = found[0].line - 1 if found else len(lines)
            self.assertEqual(joined.replace("\n", ""), "".join(lines[start:]), lines)
            self.assertEqual([one.heading for one in found], [lines[one.line - 1] for one in found], lines)
            headings = [
                number
                for number, line in enumerate(lines, start=1)
                if line in kinds[1:4] and lines[:number].count("```") % 2 == 0
            ]
            self.assertEqual([one.line for one in found], headings, lines)

    def test_long_sections(self) -> None:
        """A section of the answer is listed, with its line and its numbers of sentences and of files, when it has more
        than three sentences for each file that it links to, counted once however often it is linked, and not at
        exactly three. The glossaries, the answer itself, a page of the web and a file that is no Markdown count as no
        file, a table's rows as no sentence, and a section that links to no file is left out."""
        one, two = "[a rule](a.md#rule)", "[a table](docs/b.md)"
        sentence = "It says so."
        others = "[a term](ouroproject.glossary.md#x) [mine](docs/glossary.md) [this](LALIMA_ANSWER.md#x) [web](https://a.com/c.md)"
        cases = [
            (f"See {one}. {sentence} {sentence}", None),
            (f"See {one}. {sentence}\n\n- {sentence}\n- {sentence}", (4, 1)),
            (f"See {one}. {one} again. {sentence} {sentence}", (4, 1)),
            (f"See {one}. {two}. {' '.join([sentence] * 4)}", None),
            (f"See {one}. {two}. {' '.join([sentence] * 5)}", (7, 2)),
            (f"{others} [code](a.py). {' '.join([sentence] * 9)}", None),
            (f"See {one}. {others}. {' '.join([sentence] * 2)}", (4, 1)),
            (f"See {one}. {sentence} {sentence}\n\n| {sentence} {sentence} | {sentence} |\n| --- | --- |", None),
            (f"See {one}.\n\n### A part\n\n{' '.join([sentence] * 9)}", None),
            (f'See [a.md, "4. Decision K1. The threshold"](a.md#x). {sentence} {sentence}', None),
        ]
        for body, expected in cases:
            answer = f"# Lalima's answer\n\n*Its role.*\n\n## A section\n\n{body}\n\n## Next\n\n{sentence}\n"
            found = [(long.section.line, long.sentences, long.files) for long in prose.long_sections_in(answer)]
            self.assertEqual(found, [] if expected is None else [(5, *expected)], body)
        with repository({common.ANSWER: f"## The rule\n\nSee {one}. {' '.join([sentence] * 3)}\n"}) as root:
            lines = printed_lines(lambda: prose.main([str(root)]))
            self.assertTrue(shown(lines, f"{common.ANSWER}:1:", "4", "The", "rule"), lines)
            self.assertTrue(shown(lines, "1", "sections", str(prose.CONCLUSION)), lines)
            (root / common.ANSWER).unlink()
            self.assertEqual(prose.long_sections(root), [])

    def test_entries(self) -> None:
        """A glossary's terms are its headings of the deepest level, outside code blocks; a heading of several terms
        gives each, but for a part that qualifies the term before it."""
        text = (
            "# Glossary\n\n## Terms\n\n### stamp\n\nThe first line.\n\n### M, R\n\nThe agents.\n\n"
            "### model, in a test\n\nA model.\n\n```\n### not a term\n```\n"
        )
        expected = {"stamp": "stamp", "M": "m-r", "R": "m-r", "model": "model-in-a-test"}
        self.assertEqual(prose.entries(text), expected)
        self.assertEqual(prose.entries("# Glossary\n\n## placeholder\n\nA mark.\n"), {"placeholder": "placeholder"})
        self.assertEqual(prose.entries("# Glossary\n"), {})

    def test_term_pattern(self) -> None:
        """A term matches as a whole word, singular or plural, in any case unless it holds a capital letter. A term of
        over three letters that ends in "s", a plural or a singular, matches the word without its "s" too, beside its
        own plural; a shorter one is a singular, which matches its plural."""
        self.assertTrue(prose.term_pattern("ouroproject").search("Ouroprojects receive it."))
        self.assertTrue(prose.term_pattern("full-price tokens").search("one full-price token"))
        self.assertFalse(prose.term_pattern("M").search("5 m away"))
        self.assertFalse(prose.term_pattern("turn").search("a turnstile, a re-turn, turn.py"))
        self.assertTrue(prose.term_pattern("docs").search("one doc"))
        self.assertTrue(prose.term_pattern("loss").search("two losses"))
        self.assertFalse(prose.term_pattern("loss").search("it loses heat"))
        self.assertTrue(prose.term_pattern("bus").search("two buses"))

    def test_unlinked(self) -> None:
        """The listing names each glossary term at its first use in the answer, tables included, with its glossary,
        unless the answer links to its entry, or to the path that it names; a use inside a longer term's use, inside
        code, or inside the text of a link to another place is not the term's, though a later use in the same passage
        is; a term that JUDGED.md lists is left out."""
        terms = ("cleanup", "step-back", "round", "round of review", "open-questions.md", "ouroproject")
        glossary = "".join(f"### {term}\n\nIts meaning.\n\n" for term in (*terms, "public ouroproject"))
        public = "A [public ouroproject](ouroproject.glossary.md#public-ouroproject) exports."
        answer = (
            "# Answer\n\n"
            'By [a.md, "The cleanup and its stamp"](a.md#the-cleanup-and-its-stamp), it is due.\n\n'
            "The cleanup ran, and a [step-back](ouroproject.glossary.md#step-back) followed. Another cleanup. "
            f"{public}\n\n"
            "A round of review ended, and `round` is code. See [open-questions.md](open-questions.md#queued).\n\n"
            "Each round of review comes before the next round.\n\n"
            "| Term | Meaning |\n| --- | --- |\n| a stamp | here |\n"
        )
        agreement, own = "ouroproject.glossary.md", "docs/glossary.md"
        glossaries = {
            agreement: f"# Glossary\n\n## Terms\n\n{glossary}",
            own: "# Glossary\n\n## stamp\n\nThe first line of a copy.\n",
        }
        found = [(term.line, term.term, term.glossary) for term in prose.unlinked_in(answer, glossaries)]
        expected = [(5, "cleanup", agreement), (7, "round of review", agreement), (9, "round", agreement)]
        self.assertEqual(found, [*expected, (13, "stamp", own)])
        judged = f"- prose.py {common.digest('cleanup')}: read in its plain sense\n"
        with repository({**glossaries, common.ANSWER: answer, common.JUDGED: judged}) as root:
            self.assertEqual([term.term for term in prose.unlinked(root)], ["round of review", "round", "stamp"])
            lines = printed_lines(lambda: prose.main([str(root)]))
            self.assertTrue(shown(lines, "3", "glossary", "terms"), lines)
            self.assertTrue(shown(lines, "LALIMA_ANSWER.md:13:", '"stamp"', own), lines)
            (root / common.ANSWER).unlink()
            self.assertEqual(prose.unlinked(root), [])

    def test_unlinked_after_code(self) -> None:
        """A term's use after a fenced block of code is listed at its own line, the block's lines counted, as every
        text is blanked: each match replaced by a space and the line ends that it holds."""
        glossaries = {"ouroproject.glossary.md": "# Glossary\n\n## cleanup\n\nIts meaning.\n"}
        answer = "# Answer\n\n```text\nA line.\nAnother.\n```\n\nThe cleanup ran.\n"
        found = prose.unlinked_in(answer, glossaries)
        self.assertEqual(found, [prose.Unlinked(8, "cleanup", "ouroproject.glossary.md")])
        self.assertEqual(prose.blanked(prose.LINK, "See [the\nindex](a.md) now.\nNext."), "See  \n now.\nNext.")

    def test_linked_paths(self) -> None:
        """A term that names a path, by a dot or a slash, counts as linked where a link of the answer leads to that
        path or within it, with an anchor or without; a term that names a path that no link leads to does not, nor
        does a term without a dot or a slash, even where a link's path opens with it."""
        terms = ("open-questions.md", "lalima/", "README.md", "proposal")
        glossary = "# Glossary\n\n" + "".join(f"## {term}\n\nIts meaning.\n\n" for term in terms)
        links = "[the index](open-questions.md), [the notes](lalima/notes/index.md#notes), [one](proposals/open/x.md)"
        found = prose.answer_terms(f"See {links}.\n", {"ouroproject.glossary.md": glossary})
        expected = {"open-questions.md": True, "lalima/": True, "README.md": False, "proposal": False}
        self.assertEqual({term.term: term.linked for term in found}, expected)

    def test_abutting_uses(self) -> None:
        """Uses that abut without overlapping are each their own term's, a longer term's use claiming only its own
        characters, as where terms that end or open with a mark, such as "exchange number (X)", are glued together:
        in "(a)(long)(b)", each of "(a)", "(long)" and "(b)" is used."""
        terms = ("(a)", "(long)", "(b)")
        glossary = "# Glossary\n\n" + "".join(f"## {term}\n\nIts meaning.\n\n" for term in terms)
        found = prose.unlinked_in("# Answer\n\nSee (a)(long)(b).\n", {"docs/glossary.md": glossary})
        self.assertEqual(sorted(term.term for term in found), sorted(terms))

    def test_restated_share(self) -> None:
        """A sentence of the answer is listed, with the share of its words found in one passage of a linked file,
        when it has six words or more and that share is 70 % or more; a link adds no word, even before a possessive,
        and an answer that links to no file lists nothing."""
        source = "Alpha bravo charlie delta echo foxtrot golf hotel india juliet."
        sentences = [
            "Alpha bravo charlie delta echo foxtrot.",
            "Alpha bravo charlie delta echo.",
            "Alpha bravo charlie delta echo foxtrot golf kilo lima mike.",
            "Alpha bravo charlie delta echo foxtrot kilo lima mike november.",
            "[The list](a.md)'s alpha bravo charlie delta echo foxtrot.",
        ]
        answer = "\n\n".join(sentences) + "\n"
        passage = prose.Passage("a.md", 1, source)
        expected = [
            prose.Restated(common.Located(common.ANSWER, 1, sentences[0]), 1.0, passage),
            prose.Restated(common.Located(common.ANSWER, 5, sentences[2]), 0.7, passage),
            prose.Restated(
                common.Located(common.ANSWER, 9, "'s alpha bravo charlie delta echo foxtrot."), 1.0, passage
            ),
        ]
        self.assertEqual(prose.restated_in(common.ANSWER, answer, {"a.md": source + "\n"}), expected)
        self.assertEqual(prose.restated_in(common.ANSWER, answer, {}), [])

    def test_shared(self) -> None:
        """The share of a sentence's words that a passage holds too is their number over the sentence's, and 0 for a
        sentence without words, which shares none; a sentence of one word that the passage holds shares it whole."""
        mine = frozenset({"alpha", "bravo", "charlie", "delta"})
        self.assertEqual(prose.shared(mine, frozenset({"alpha", "charlie", "echo"})), 0.5)
        self.assertEqual(prose.shared(frozenset({"alpha"}), frozenset({"alpha", "echo"})), 1.0)
        self.assertEqual(prose.shared(frozenset(), frozenset({"alpha"})), 0.0)

    def test_judged(self) -> None:
        """--all leaves out a passage over 400 characters that JUDGED.md lists by its hash, until its text changes; a
        passage over the limit still fails, judged or not."""
        medium = " ".join(["word"] * 90)
        listed = f"- prose.py {common.digest(medium)}: a list read best as one passage\n"
        with repository({"a.md": medium + "\n", "lalima/JUDGED.md": listed}) as root:
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed):
                self.assertEqual(prose.main(["--all", str(root)]), 0)
            self.assertIn("0 passages over 400 characters", printed.getvalue())
            (root / "a.md").write_text(medium + " more\n", newline="\n")
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed):
                prose.main(["--all", str(root)])
            self.assertIn("1 passages over 400 characters", printed.getvalue())
            (root / "a.md").write_text(LONG + "\n", newline="\n")
            (root / "lalima/JUDGED.md").write_text(f"- prose.py {common.digest(LONG)}: no\n", newline="\n")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(prose.main(["--all", str(root)]), 1)


if __name__ == "__main__":
    unittest.main()
