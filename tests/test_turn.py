"""Checks turn.py: it reads its options, refuses to commit when the checks fail, commits with the worklog's line, runs
the checks alone, and closes the sub-turns of paired mode against the commit that the turn started from; it starts a
turn with what the turn reads first, runs the listings of a cleanup, and prints the brief of each round of the cold
read."""

from __future__ import annotations

import contextlib
import dataclasses
import functools
import io
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from ouroboros import common, hygiene, turn
from tests.scratch import OPEN, Outcome, commit, linked_worktree, outcome, repository

COUNTDOWNS = (
    "# CHECKPOINT\n\n*The state.*\n\n"
    "Turns to the next cleanup of the whole project: {}.\nTurns to the next step-back: {}.\n"
)
"""A CHECKPOINT.md with both countdowns, the cleanup's and then the step-back's, to be filled in by `format`."""

STEP_BACK = "# CHECKPOINT\n\n*The state.*\n\nTurns to the next step-back: {}.\n"
"""A CHECKPOINT.md with the step-back's countdown alone, to be filled in by `format`."""


def close(root: pathlib.Path, options: turn.Options) -> int:
    """The exit status of turn.py's commit on `root`, its output discarded."""
    with contextlib.redirect_stdout(io.StringIO()):
        return turn.commit(root, options)


def checked(root: pathlib.Path) -> bool:
    """Whether the checks of a turn's end pass in the repository at `root`, which has no commit, their output
    discarded."""
    with contextlib.redirect_stdout(io.StringIO()):
        return turn.checks_pass(root, turn.Close.END, "")


def last_message(root: pathlib.Path) -> str:
    """The message of the last commit of the repository at `root`."""
    done = subprocess.run(["git", "log", "-1", "--format=%B"], cwd=root, capture_output=True, check=True)
    return done.stdout.decode()


def listed(printed: str, heading: str, count: int) -> list[str]:
    """The `count` lines that `printed` gives after its first line that holds `heading`."""
    lines = printed.splitlines()
    first = next(index for index, line in enumerate(lines) if heading in line)
    return lines[first + 1 : first + 1 + count]


OPTIONS = turn.Options(
    close=turn.Close.END,
    subject="Lalima's turn: a test",
    trailers=("Co-Authored-By: Someone <a@example.com>",),
    push=False,
)

SUB_TURN = turn.Options(close=turn.Close.SUB_TURN, subject="M's work: a test", trailers=(), push=False)

LONG = " ".join(["word"] * 120) + "\n"
"""A paragraph over prose.py's limit."""

HEAD = "# A\n\n*A file of the scratch repository.*\n\n"
"""The heading and the role line with which a Markdown file of a scratch repository opens, as hygiene.py requires."""

HOOK = """#!/bin/sh
echo run >> .git/hook-runs
read -r text < a.txt
case "$text" in
  unfixed*) echo fixed > a.txt; exit 1 ;;
  broken*) exit 1 ;;
esac
"""
"""A pre-commit hook of git's, in the shell that git runs hooks with: it counts its runs in a file of .git, fixes a.txt
where it reads "unfixed", as a formatter would, and fails at "broken", which it cannot fix."""


def install_hook(root: pathlib.Path) -> None:
    """Installs HOOK as the pre-commit hook of the repository at `root`."""
    hook = root / ".git" / "hooks" / "pre-commit"
    hook.write_text(HOOK, newline="\n")
    hook.chmod(0o755)


STAND_IN = (
    "import pathlib\n\n"
    "with pathlib.Path('.git/pre-commit-runs').open('a') as runs:\n"
    "    runs.write('run\\n')\n"
    "raise SystemExit(1 if pathlib.Path('a.txt').read_text().startswith('broken') else 0)\n"
)
"""The script `run`, which Python runs when it stands in for pre-commit given `run`, as `turn.py check` gives it: it
counts its runs in a file of .git, and fails where a.txt reads "broken"."""


RUN = "import sys\n\nraise SystemExit(0 if sys.argv[1:] == ['codespell', '--all-files'] else 1)\n"
"""The script `run`, which Python runs when it stands in for pre-commit, given `run` and what follows it: it passes for
codespell's hook over every file, and fails otherwise."""

LISTING = (
    "import sys\n\n"
    "sys.stdout.buffer.write(b'  Indented, then a byte that is no UTF-8: \\xff\\n')\n"
    "sys.stdout.flush()\n"
    "sys.stderr.write('An error.\\n\\n')\n"
    "raise SystemExit(3)\n"
)
"""A program that a listing runs: it prints an indented line that holds a byte that is no UTF-8, then an error and a
blank line on its error output, and fails."""


def cold_read(root: pathlib.Path, number: int) -> Outcome:
    """What `turn.py cold-read`, given the round `number` in the repository at `root`, returns and prints."""
    with contextlib.chdir(root):
        return outcome(lambda: turn.main(["cold-read", str(number)]))


class TurnTest(unittest.TestCase):
    """One test per behavior of turn.py."""

    def test_parse(self) -> None:
        """The options of `turn.py end` and `turn.py sub-turn` are read, in any order, and wrong ones refused, an
        option in the subject's place among them."""
        options = turn.parse(["end", "A subject", "--trailer", "T: 1", "--push"])
        expected = turn.Options(close=turn.Close.END, subject="A subject", trailers=("T: 1",), push=True)
        self.assertEqual(options, expected)
        self.assertEqual(turn.parse(["end", "A subject", "--push", "--trailer", "T: 1"]), expected)
        self.assertEqual(turn.parse(["sub-turn", "M's work: a test"]), SUB_TURN)
        self.assertIsNone(turn.parse(["end"]))
        self.assertIsNone(turn.parse(["end", "--push"]))
        self.assertIsNone(turn.parse(["end", "A subject", "--unknown"]))
        self.assertIsNone(turn.parse(["finish", "A subject"]))

    def test_main(self) -> None:
        """`turn.py start`, `turn.py cleanup` and `turn.py check` run in the current folder, the cleanup with the
        listings of that folder, `cold-read` prints the brief of its round, a number, and `cleanup-read` that of its
        focus, with its files, and `end` and `sub-turn` commit the folder with their options, each returning its run's
        status; anything else prints the usage and returns 2."""
        wrongs = (["start", "now"], ["check", "now"], ["cold-read"], ["cold-read", "two"], ["cold-read", "2", "3"])
        for wrong in (*wrongs, ["cleanup-read"], ["cleanup-read", "names"]):
            self.assertEqual(outcome(functools.partial(turn.main, wrong)), Outcome(2, f"{turn.__doc__}\n"), wrong)
        here = pathlib.Path.cwd()
        wanted = [turn.Listing("a listing", ("a", "program"))]
        with (
            mock.patch.object(turn, "start", return_value=3) as starting,
            mock.patch.object(turn, "listings", return_value=wanted) as listing,
            mock.patch.object(turn, "cleanup", return_value=4) as cleaning,
            mock.patch.object(turn, "commit", return_value=5) as committing,
            mock.patch.object(turn, "cold_read_brief", return_value="A round.\n") as reading,
            mock.patch.object(turn, "cleanup_read_brief", return_value="A focus.\n") as judging,
            mock.patch.object(turn, "check", return_value=7) as checking,
        ):
            self.assertEqual(turn.main(["start"]), 3)
            self.assertEqual(turn.main(["cleanup"]), 4)
            self.assertEqual(turn.main(["end", "A subject", "--push"]), 5)
            self.assertEqual(outcome(lambda: turn.main(["cold-read", "2"])), Outcome(0, "A round.\n"))
            judged = outcome(lambda: turn.main(["cleanup-read", "soundness", "a.md", "b.md"]))
            self.assertEqual(judged, Outcome(0, "A focus.\n"))
            self.assertEqual(turn.main(["check"]), 7)
        starting.assert_called_once_with(here)
        listing.assert_called_once_with(here)
        cleaning.assert_called_once_with(here, wanted)
        options = turn.Options(close=turn.Close.END, subject="A subject", trailers=(), push=True)
        committing.assert_called_once_with(here, options)
        reading.assert_called_once_with(here, 2)
        judging.assert_called_once_with(here, "soundness", ["a.md", "b.md"])
        checking.assert_called_once_with(here)

    def test_cold_read_brief(self) -> None:
        """The brief of a round is the text under "The task", then that under the round's own heading, then that
        under "The report", each without the blanks around it; a round whose number only begins another's, or that
        the file lacks, has none, and neither has a file without one of the two common parts, or no file. The command
        prints the brief and passes, or prints a notice and fails."""

        def lacking(root: pathlib.Path, number: int) -> None:
            """Checks that round `number` has no brief in the repository at `root`, for want of a part of it."""
            with self.assertRaisesRegex(turn.NoBrief, f"the brief of round {number} needs"):
                turn.cold_read_brief(root, number)

        task, report = "## The task\n\nRead.\n\n", "## The report\n\nReport.\n"
        rounds = "## Round 1. Words\n\nThe words.\n\n## Round 12. Late\n\nLate.\n\n"
        with repository({common.COLD_READ: HEAD + task + rounds + report}) as root:
            self.assertEqual(turn.cold_read_brief(root, 1), "Read.\n\nThe words.\n\nReport.\n")
            self.assertEqual(turn.cold_read_brief(root, 12), "Read.\n\nLate.\n\nReport.\n")
            lacking(root, 2)
            self.assertEqual(cold_read(root, 1), Outcome(0, "Read.\n\nThe words.\n\nReport.\n"))
            failed = cold_read(root, 2)
            self.assertEqual(failed.result, 1)
            self.assertIn(common.COLD_READ, failed.printed)
            for partial in (HEAD + task + rounds, HEAD + rounds + report):
                (root / common.COLD_READ).write_text(partial, newline="\n")
                lacking(root, 1)
            (root / common.COLD_READ).unlink()
            lacking(root, 1)

    def test_long_answer(self) -> None:
        """The first round of the cold read has no brief while the answer is over its lower budget, and the command
        says so and fails; the later rounds, whose fixes may take the answer over it, have theirs."""
        parts = "## The task\n\nRead.\n\n## Round 1. A\n\nA.\n\n## Round 2. B\n\nB.\n\n## The report\n\nReport.\n"
        core = "Budgets, in characters, about: this file 1K and 1K, LALIMA_ANSWER.md 1K and 2K. More.\n"
        with repository({common.COLD_READ: HEAD + parts, common.CORE: core, common.ANSWER: "x" * 1001}) as root:
            refused = cold_read(root, 1)
            self.assertEqual(refused.result, 1)
            self.assertIn("turn.py: LALIMA_ANSWER.md: 1001 characters, over its lower budget of 1K", refused.printed)
            self.assertEqual(cold_read(root, 2), Outcome(0, "Read.\n\nB.\n\nReport.\n"))
            (root / common.ANSWER).write_text("x" * 1000)
            self.assertEqual(cold_read(root, 1), Outcome(0, "Read.\n\nA.\n\nReport.\n"))

    def test_shared_cold_read_brief(self) -> None:
        """Ouroboros's own lalima/COLD_READ.md gives a brief to each of the cold read's three rounds, each different,
        and none to a fourth; each opens with the task and ends with the report's last sentence."""
        text = (pathlib.Path(__file__).resolve().parent.parent / common.COLD_READ).read_text()
        with repository({common.COLD_READ: text}) as root:
            briefs = [turn.cold_read_brief(root, number) for number in (1, 2, 3)]
            with self.assertRaises(turn.NoBrief):
                turn.cold_read_brief(root, 4)
        self.assertEqual(len(set(briefs)), 3)
        ending = "wherever the passage does not show that sense.\n"
        self.assertTrue(all(brief.startswith("You do a cold read") for brief in briefs))
        self.assertTrue(all(brief.endswith(ending) for brief in briefs))

    def test_cleanup_read_brief(self) -> None:
        """The brief of a cleanup's reading is the text under "The task", then that under the reading's heading, then
        the files given, then that under "The report". Soundness needs files, all there, Consistency takes none, and a
        file of briefs without one of the three parts gives none."""
        parts = (
            "## The task\n\nRead.\n\n## Consistency\n\nCompare.\n\n## Soundness\n\nWeigh.\n\n## The report\n\nReport.\n"
        )
        with repository({common.CLEANUP_READ: HEAD + parts, "a.md": "a\n", "b.md": "b\n"}) as root:
            self.assertEqual(turn.cleanup_read_brief(root, "consistency", []), "Read.\n\nCompare.\n\nReport.\n")
            sound = "Read.\n\nWeigh.\n\nThe files to read:\n\n- a.md\n- b.md\n\nReport.\n"
            self.assertEqual(turn.cleanup_read_brief(root, "soundness", ["a.md", "b.md"]), sound)
            wrong = {"no such file: c.md": ("soundness", ["a.md", "c.md"]), "are given": ("soundness", list[str]())}
            for reason, (focus, files) in {**wrong, "they alone": ("consistency", ["a.md"])}.items():
                with self.assertRaisesRegex(turn.NoBrief, reason):
                    turn.cleanup_read_brief(root, focus, files)
            with contextlib.chdir(root):
                shown = outcome(lambda: turn.main(["cleanup-read", "soundness", "a.md", "b.md"]))
                refused = outcome(lambda: turn.main(["cleanup-read", "soundness"]))
            self.assertEqual(shown, Outcome(0, sound))
            self.assertEqual(refused.result, 1)
            (root / common.CLEANUP_READ).write_text(HEAD + parts.replace("The report", "The end"), newline="\n")
            with self.assertRaisesRegex(turn.NoBrief, common.CLEANUP_READ):
                turn.cleanup_read_brief(root, "consistency", [])

    def test_shared_cleanup_read_briefs(self) -> None:
        """Ouroboros's own lalima/CLEANUP_READ.md gives each reading a brief, each with its own question alone."""
        text = (pathlib.Path(__file__).resolve().parent.parent / common.CLEANUP_READ).read_text()
        questions = {
            "consistency": "contradict each other?",
            "soundness": "follow from what is stated for it?",
            "repetition": "that another file already says",
        }
        self.assertEqual(questions.keys(), turn.CLEANUP_READS.keys())
        with repository({common.CLEANUP_READ: text, "a.md": "a\n"}) as root:
            for focus, is_given in turn.CLEANUP_READS.items():
                brief = turn.cleanup_read_brief(root, focus, ["a.md"] if is_given else [])
                asked = [name for name, question in questions.items() if question in brief]
                self.assertEqual(asked, [focus])

    def test_no_commit(self) -> None:
        """In a repository without a commit, git's text is empty where git fails, though `git rev-parse HEAD` prints
        the name back there; and there is no last commit, even where a file named HEAD lets git read the name as a
        path."""
        with repository({}) as root:
            self.assertEqual(turn.git_text(root, "rev-parse", "HEAD"), "")
            (root / "HEAD").write_text("A file.\n", newline="\n")
            self.assertEqual(turn.last_commit(root), "")

    def test_commit(self) -> None:
        """A commit's message holds the subject and the trailers, the worklog's last line staying out of it, and a
        rerun finds nothing, which it says."""
        log = "# Worklog\n\n*The turns.*\n\n- 2026-11-29: An earlier turn.\n- 2026-11-30: This turn changed §1.\n"
        with repository({"lalima/worklog.md": log}) as root:
            self.assertEqual(close(root, OPTIONS), 0)
            expected = "Lalima's turn: a test\n\nCo-Authored-By: Someone <a@example.com>\n"
            self.assertEqual(last_message(root).strip(), expected.strip())
            ended = turn.last_commit(root)
            rerun = outcome(lambda: turn.commit(root, OPTIONS))
            self.assertEqual(rerun.result, 0)
            self.assertIn("nothing to commit", rerun.printed)
            self.assertEqual(turn.last_commit(root), ended)

    def test_message(self) -> None:
        """A sub-turn's message holds its subject, then its trailers, the last naming the commit that the turn
        started from, none where the repository has no commit. A turn's end gives its subject and trailers alone."""
        sub_turn = turn.Options(close=turn.Close.SUB_TURN, subject="M's work", trailers=("T: 1",), push=False)
        self.assertEqual(turn.message(sub_turn, "abc"), f"M's work\n\nT: 1\n{turn.TURN_FROM}: abc\n")
        self.assertEqual(turn.message(SUB_TURN, ""), "M's work: a test\n")
        self.assertEqual(turn.message(OPTIONS, "abc"), f"Lalima's turn: a test\n\n{OPTIONS.trailers[0]}\n")

    def test_message_limits(self) -> None:
        """A subject over 72 characters is refused, and so, at a turn's end, is a worklog line over 400 characters
        before its sentence on the cold read, which does not count, or whole where it has none; the refusal names
        what is over, each on its line, and nothing is committed. A sub-turn's commit adds no worklog line, so its
        length does not stop it, and each at its limit passes."""
        work = "x" * 399 + "."
        log = "# Worklog\n\n*The turns.*\n\n- 2026-11-30: {} Cold read: " + "y" * 300 + ".\n"
        with repository({"lalima/worklog.md": log.format(work)}) as root:
            subject = outcome(lambda: turn.commit(root, dataclasses.replace(OPTIONS, subject="s" * 73)))
            (root / "lalima/worklog.md").write_text(log.format("x" + work), newline="\n")
            worklog = outcome(lambda: turn.commit(root, OPTIONS))
            for refused, named in ((subject, "subject"), (worklog, "worklog")):
                self.assertEqual(refused.result, 1)
                self.assertIn(named, refused.printed)
                self.assertIn("nothing is committed", refused.printed)
            self.assertEqual(turn.last_commit(root), "")
            (root / "lalima/worklog.md").write_text(
                f"# Worklog\n\n*The turns.*\n\n- 2026-11-30: x{work}\n", newline="\n"
            )
            both = outcome(lambda: turn.commit(root, dataclasses.replace(OPTIONS, subject="s" * 73)))
            self.assertEqual([line.startswith("turn.py: ") for line in both.printed.splitlines()], [True, True])
            self.assertEqual(close(root, SUB_TURN), 0)
            (root / "lalima/worklog.md").write_text(log.format(work), newline="\n")
            self.assertEqual(close(root, dataclasses.replace(OPTIONS, subject="s" * 72)), 0)

    def test_countdown(self) -> None:
        """A new project's first commit leaves the countdowns as they are, since no commit counted before; each later
        turn lowers each of them by one, a rerun of one turn's end lowering it only once, and never below 0, saying
        how many turns are left, or that the task is due next turn. CHECKPOINT.md keeps its line ends."""
        checkpoint = COUNTDOWNS
        with repository({"lalima/CHECKPOINT.md": checkpoint.format(2, 1), "a.txt": "a\n"}) as root:
            path = root / "lalima/CHECKPOINT.md"
            turn.count_down(root, turn.turn_start(root))
            self.assertEqual(close(root, OPTIONS), 0)
            self.assertEqual(path.read_bytes(), checkpoint.format(2, 1).encode())
            said = outcome(lambda: turn.count_down(root, turn.turn_start(root))).printed
            self.assertRegex(said, r"\b1 .*cleanup of the whole project")
            self.assertRegex(said, r"step-back.* due")
            turn.count_down(root, turn.turn_start(root))
            self.assertEqual(path.read_bytes(), checkpoint.format(1, 0).encode())
            commit(root)
            outcome(lambda: turn.count_down(root, turn.turn_start(root)))
            self.assertEqual(path.read_bytes(), checkpoint.format(0, 0).encode())

    def test_paused_during_cleanup(self) -> None:
        """While the cleanup's count stays at 0, the cleanup is said to be under way, and the step-back's countdown is
        paused, which is said too; it moves again once the cleanup's count is reset."""
        with repository({"lalima/CHECKPOINT.md": COUNTDOWNS.format(0, 3), "a.txt": "a\n"}) as root:
            commit(root)
            said = outcome(lambda: turn.count_down(root, turn.turn_start(root))).printed
            self.assertRegex(said, r"cleanup of the whole project.* under way")
            self.assertRegex(said, r"step-back.* paused")
            self.assertIn("step-back: 3.", (root / "lalima/CHECKPOINT.md").read_text())
            (root / "lalima/CHECKPOINT.md").write_text(COUNTDOWNS.format(20, 3), newline="\n")
            with contextlib.redirect_stdout(io.StringIO()):
                turn.count_down(root, turn.turn_start(root))
            self.assertIn("step-back: 2.", (root / "lalima/CHECKPOINT.md").read_text())

    def test_cleanup_end(self) -> None:
        """A turn that raises the cleanup's count, from 0 or, for a cleanup held early, from a count above it, ends the
        cleanup, which it says: it is refused while an old passage of the project is over prose.py's limit, and commits
        once the passage is shortened, codespell's run over the repository stubbed."""
        checkpoint = "# CHECKPOINT\n\n*The state.*\n\nTurns to the next cleanup of the whole project: {}.\n"
        with repository({"lalima/CHECKPOINT.md": checkpoint.format(0), "a.md": HEAD + LONG}) as root:
            commit(root)
            self.assertFalse(turn.cleanup_ends(root, turn.turn_start(root)))
            for count in (1, 20):
                (root / "lalima/CHECKPOINT.md").write_text(checkpoint.format(count), newline="\n")
                self.assertTrue(turn.cleanup_ends(root, turn.turn_start(root)))
            counted = {"cleanup of the whole project": 4}
            with mock.patch.object(turn, "committed_counts", return_value=counted):
                self.assertTrue(turn.cleanup_ends(root, turn.turn_start(root)))
                (root / "lalima/CHECKPOINT.md").write_text(checkpoint.format(3), newline="\n")
                self.assertFalse(turn.cleanup_ends(root, turn.turn_start(root)))
                (root / "lalima/CHECKPOINT.md").write_text(checkpoint.format(20), newline="\n")
            with mock.patch.object(turn, "spelled", return_value=True) as spelled:
                refused = outcome(lambda: turn.commit(root, OPTIONS))
                self.assertEqual(refused.result, 1)
                self.assertIn("cleanup ends", refused.printed)
                spelled.assert_called_once_with(root)
                (root / "a.md").write_text(HEAD + "Short.\n", newline="\n")
                self.assertEqual(close(root, OPTIONS), 0)

    def test_failing_checks(self) -> None:
        """A failing check leaves the repository without a commit, which is said; the problems of hygiene are printed
        as hygiene.py prints them."""
        with repository({"a.md": "no final newline"}) as root:
            report = outcome(lambda: hygiene.main([str(root)])).printed
            refused = outcome(lambda: turn.commit(root, OPTIONS))
            self.assertEqual(refused.result, 1)
            self.assertIn(report, refused.printed)
            self.assertIn("nothing is committed", refused.printed)
            self.assertEqual(turn.last_commit(root), "")

    def test_build_check(self) -> None:
        """Where the project has both build.py, in the package `ouroboros`, and build.sbt, the checks run `build.py
        check` in its root, and fail when it fails; with build.py alone, they leave it out, and so they do where git
        runs a pre-commit hook, which runs it."""
        with repository({"a.txt": "a\n", "ouroboros/build.py": "raise SystemExit(1)\n"}) as root:
            self.assertTrue(checked(root))
            (root / "build.sbt").write_text("// The build.\n", newline="\n")
            self.assertFalse(checked(root))
            install_hook(root)
            self.assertTrue(checked(root))
            (root / ".git" / "hooks" / "pre-commit").unlink()
            passing = "import sys\n\nraise SystemExit(0 if sys.argv[1:] == ['check'] else 1)\n"
            (root / "ouroboros" / "build.py").write_text(passing, newline="\n")
            self.assertTrue(checked(root))

    def test_codespell(self) -> None:
        """Where the repository has hooks, codespell's hook runs through the pre-commit that common.program finds,
        over every file, in the repository's root: as a check, which fails when the hook fails, and as a listing of
        the cleanup. Without hooks, a notice says that it cannot run, the check fails and the listing is left out."""
        with (
            repository({"a.txt": "a\n", "run": RUN}) as root,
            mock.patch.object(common, "program", return_value=sys.executable) as program,
        ):
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed):
                self.assertIsNone(turn.pre_commit(root))
                self.assertFalse(turn.spelled(root))
                self.assertEqual(len(turn.listings(root)), len(turn.TOOL_LISTINGS))
            self.assertEqual(printed.getvalue(), f"{turn.NO_CODESPELL}\n" * 2)
            (root / ".pre-commit-config.yaml").write_text("repos: []\n", newline="\n")
            self.assertEqual(turn.pre_commit(root), sys.executable)
            program.assert_called_once_with(root, "pre-commit")
            self.assertTrue(turn.spelled(root))
            hook = turn.Listing("codespell", (sys.executable, "run", "codespell", "--all-files"))
            self.assertEqual(turn.listings(root)[-1], hook)
            (root / "run").write_text("raise SystemExit(1)\n", newline="\n")
            self.assertFalse(turn.spelled(root))

    def test_cleanup_end_budgets(self) -> None:
        """The turn that ends a cleanup is refused while a budgeted file is over its lower budget, which every other
        commit allows, and commits once the file is compacted, codespell's run stubbed."""
        checkpoint = "# CHECKPOINT\n\n*The state.*\n\nTurns to the next cleanup of the whole project: {}.\n"
        budgets = "Budgets, in characters, the lower at a cleanup's end: STATE.md 1K and 2K."
        files = {
            "lalima/AGENTS.core.md": f"# Core\n\n*The core.*\n\n{budgets}\n",
            "lalima/STATE.md": "# STATE\n\n*Notes.*\n",
        }
        with repository({**files, "lalima/CHECKPOINT.md": checkpoint.format(0)}) as root:
            (root / "lalima/STATE.md").write_text(files["lalima/STATE.md"] + "- a note.\n" * 150, newline="\n")
            commit(root)
            (root / "lalima/CHECKPOINT.md").write_text(checkpoint.format(20), newline="\n")
            with mock.patch.object(turn, "spelled", return_value=True):
                refused = outcome(lambda: turn.commit(root, OPTIONS))
                self.assertEqual(refused.result, 1)
                self.assertIn("over its lower budget of 1K", refused.printed)
                (root / "lalima/STATE.md").write_text(files["lalima/STATE.md"], newline="\n")
                self.assertEqual(outcome(lambda: turn.commit(root, OPTIONS)).result, 0)

    def test_budgets(self) -> None:
        """The end shows the size of each file that AGENTS.core.md gives budgets, beside its two budgets, as hygiene.py
        measures it, and when each applies: a line's end of two characters counts as one, and a missing file counts
        0."""
        budgets = "this file 30K and 34K, AGENTS.md 5K and 7K, STATE.md 4K and 8K, LALIMA_ANSWER.md 3.5K and 5K"
        core = f"# Core\n\nBudgets, in characters, the lower at a cleanup's end: {budgets}. More.\n"
        with repository({"lalima/AGENTS.core.md": core, "AGENTS.md": b"# Rules\r\n\r\nOne.\r\n"}) as root:
            shown = outcome(lambda: turn.show_budgets(root)).printed
        expected = [
            f"turn.py: AGENTS.core.md: {len(core)} characters, of 30K at a cleanup's end, 34K always",
            "turn.py: AGENTS.md: 14 characters, of 5K at a cleanup's end, 7K always",
            "turn.py: STATE.md: 0 characters, of 4K at a cleanup's end, 8K always",
            "turn.py: LALIMA_ANSWER.md: 0 characters, of 3.5K before the cold read, 5K always",
        ]
        self.assertEqual(shown.splitlines(), expected)
        raised = "# Rules\n\nBudgets, in characters, raised: STATE.md 5K and 10K.\n"
        with repository({"lalima/AGENTS.core.md": core, "AGENTS.md": raised}) as root:
            shown = outcome(lambda: turn.show_budgets(root)).printed
        self.assertEqual(shown.splitlines()[2], "turn.py: STATE.md: 0 characters, of 5K at a cleanup's end, 10K always")

    def test_sub_turns(self) -> None:
        """Each sub-turn's commit names the commit that the turn started from, without the worklog's line, and
        leaves the countdowns; the turn's end then lowers them once and commits every change, and its commit names
        no start."""
        checkpoint = "# CHECKPOINT\n\n*The state.*\n\nTurns to the next step-back: 5.\n"
        log = "# Worklog\n\n*The turns.*\n\n- 2026-11-30: This turn.\n"
        with repository({"lalima/CHECKPOINT.md": checkpoint, "lalima/worklog.md": log, "a.txt": "a\n"}) as root:
            commit(root)
            started = turn.last_commit(root)
            for text in ("b\n", "c\n"):
                (root / "a.txt").write_text(text, newline="\n")
                self.assertEqual(close(root, SUB_TURN), 0)
                self.assertEqual(last_message(root).strip(), f"M's work: a test\n\n{turn.TURN_FROM}: {started}")
                self.assertEqual(turn.turn_start(root), started)
            self.assertIn("step-back: 5.", (root / "lalima/CHECKPOINT.md").read_text())
            (root / "a.txt").write_text("d\n", newline="\n")
            self.assertEqual(close(root, OPTIONS), 0)
            self.assertNotIn(turn.TURN_FROM, last_message(root))
            self.assertIn("step-back: 4.", (root / "lalima/CHECKPOINT.md").read_text())
            self.assertEqual(turn.git_text(root, "status", "--porcelain"), "")
            self.assertEqual(turn.turn_start(root), turn.last_commit(root))

    def test_end_without_a_change(self) -> None:
        """After a sub-turn, the turn's end commits even when nothing changed, so that the next turn starts from that
        commit, its message without a body where the worklog has no line; a sub-turn without a change commits
        nothing."""
        with repository({"a.txt": "a\n"}) as root:
            commit(root)
            (root / "a.txt").write_text("b\n", newline="\n")
            self.assertEqual(close(root, SUB_TURN), 0)
            closed = turn.last_commit(root)
            self.assertEqual(close(root, SUB_TURN), 0)
            self.assertEqual(turn.last_commit(root), closed)
            self.assertEqual(close(root, OPTIONS), 0)
            self.assertNotEqual(turn.last_commit(root), closed)
            self.assertEqual(last_message(root).strip(), "Lalima's turn: a test\n\n" + OPTIONS.trailers[0])
            self.assertEqual(turn.turn_start(root), turn.last_commit(root))

    def test_hooks(self) -> None:
        """A hook that fixes files, and so stops the commit, gets them committed at the second try; a hook that fails
        without changing a file stops the turn's end at once, run once, with the status 1 and nothing committed, as a
        git that cannot stage the changes does. The checks, which come first, are stubbed."""
        with repository({"a.txt": "a\n"}) as root, mock.patch.object(turn, "checks_pass", return_value=True):
            commit(root)
            install_hook(root)
            (root / "a.txt").write_text("unfixed\n", newline="\n")
            self.assertEqual(close(root, OPTIONS), 0)
            self.assertEqual(turn.git_text(root, "show", "HEAD:a.txt"), "fixed")
            self.assertEqual(turn.git_text(root, "status", "--porcelain"), "")
            fixed = turn.last_commit(root)
            (root / "a.txt").write_text("broken\n", newline="\n")
            self.assertEqual(close(root, OPTIONS), 1)
            self.assertEqual((root / ".git" / "hook-runs").read_text().split(), ["run"] * 3)
            (root / ".git" / "index.lock").write_text("", newline="\n")
            self.assertEqual(close(root, OPTIONS), 1)
            self.assertEqual(turn.last_commit(root), fixed)

    def test_check(self) -> None:
        """`check` runs the checks of a turn's end and commits nothing. Where git runs a pre-commit hook, it also has
        pre-commit, as common.program finds it, run the hooks over every change, staged for them, and fails when they
        fail; elsewhere it leaves them out."""
        files = {"a.txt": "a\n", "run": STAND_IN, ".pre-commit-config.yaml": "repos: []\n"}
        with repository(files) as root, mock.patch.object(common, "program", return_value=sys.executable):
            commit(root)
            started = turn.last_commit(root)
            (root / "a.txt").write_text("b\n", newline="\n")
            passed = outcome(lambda: turn.check(root))
            self.assertEqual(passed.result, 0)
            self.assertTrue(passed.printed.endswith("turn.py: the checks pass\n"), passed.printed)
            runs = root / ".git" / "pre-commit-runs"
            self.assertFalse(runs.exists())
            install_hook(root)
            self.assertEqual(outcome(lambda: turn.check(root)).result, 0)
            self.assertEqual(runs.read_text(), "run\n")
            self.assertEqual(turn.git_text(root, "diff", "--cached", "--name-only"), "a.txt")
            (root / "a.txt").write_text("broken\n", newline="\n")
            failed = outcome(lambda: turn.check(root))
            self.assertEqual(failed.result, 1)
            self.assertTrue(failed.printed.endswith("turn.py: the checks fail\n"), failed.printed)
            self.assertEqual(turn.last_commit(root), started)

    def test_countdown_after_a_failed_commit(self) -> None:
        """A turn that resets a countdown above the count of the commit it started from, and whose commit a hook then
        stops, gets CHECKPOINT.md back as it was, so that its end, run again once the hook passes, lowers the count
        once. The checks, which come first, are stubbed."""
        checkpoint = STEP_BACK
        with (
            repository({"lalima/CHECKPOINT.md": checkpoint.format(0), "a.txt": "a\n"}) as root,
            mock.patch.object(turn, "checks_pass", return_value=True),
        ):
            commit(root)
            install_hook(root)
            (root / "lalima/CHECKPOINT.md").write_text(checkpoint.format(5), newline="\n")
            (root / "a.txt").write_text("broken\n", newline="\n")
            self.assertEqual(close(root, OPTIONS), 1)
            self.assertEqual((root / "lalima/CHECKPOINT.md").read_text(), checkpoint.format(5))
            (root / "a.txt").write_text("a\n", newline="\n")
            self.assertEqual(close(root, OPTIONS), 0)
            self.assertEqual(turn.git_text(root, "show", "HEAD:lalima/CHECKPOINT.md"), checkpoint.format(4).strip())

    def test_push(self) -> None:
        """With --push, the turn's end pushes its commit to the branch's upstream. The checks, which come first, are
        stubbed."""
        with (
            repository({"a.txt": "a\n"}) as root,
            tempfile.TemporaryDirectory() as remote,
            mock.patch.object(turn, "checks_pass", return_value=True),
        ):
            commit(root)
            for command in (["init", "-q", "--bare", remote], ["remote", "add", "origin", remote]):
                subprocess.run(["git", *command], cwd=root, check=True)
            subprocess.run(["git", "push", "-q", "-u", "origin", "HEAD"], cwd=root, check=True, capture_output=True)
            (root / "a.txt").write_text("b\n", newline="\n")
            self.assertEqual(close(root, dataclasses.replace(OPTIONS, push=True)), 0)
            self.assertEqual(turn.git_text(root, "rev-parse", "@{upstream}"), turn.last_commit(root))

    def test_checks_from_the_turn_start(self) -> None:
        """A long passage that a commit made with git alone slipped in after a sub-turn, unchanged since the last
        commit, still fails the turn's end, whose checks start from the commit that the turn started from."""
        with repository({"a.md": HEAD + "Short.\n"}) as root:
            commit(root)
            started = turn.last_commit(root)
            (root / "b.md").write_text(HEAD + "Short too.\n", newline="\n")
            self.assertEqual(close(root, SUB_TURN), 0)
            (root / "b.md").write_text(HEAD + LONG, newline="\n")
            subprocess.run(["git", "add", "--all"], cwd=root, check=True)
            slipped = f"R's review\n\n{turn.TURN_FROM}: {started}\n"
            subprocess.run(["git", "commit", "-q", "-m", slipped], cwd=root, check=True)
            (root / "a.md").write_text(HEAD + "Shorter.\n", newline="\n")
            self.assertEqual(close(root, OPTIONS), 1)
            (root / "b.md").write_text(HEAD + "Short again.\n", newline="\n")
            self.assertEqual(close(root, OPTIONS), 0)

    def test_comments(self) -> None:
        """A comment of R's passes a sub-turn, which hands it to M, and fails the turn's end until it is deleted."""
        with repository({"a.md": HEAD + "A claim.\n"}) as root:
            commit(root)
            (root / "a.md").write_text(HEAD + "A claim. <R" + "| Is it so? |>\n", newline="\n")
            self.assertEqual(close(root, SUB_TURN), 0)
            (root / "b.md").write_text(HEAD + "A reply.\n", newline="\n")
            self.assertEqual(close(root, OPTIONS), 1)
            (root / "a.md").write_text(HEAD + "A claim, and so it is.\n", newline="\n")
            self.assertEqual(close(root, OPTIONS), 0)

    def test_notes(self) -> None:
        """A note is found with the line where it opens, over several lines, the file's first line counted even when
        it is empty; a mention in code, and Director's message, are left out."""
        files = {
            "a.md": f"One.\n{OPEN}a note\nover two lines|> and more.\n",
            "b.md": "The mark `<|` alone.\n",
            "c.md": f"\n{OPEN}After a blank line.|>\n",
            "DIRECTOR_ANSWER.md": f"A quoted {OPEN}note|>.\n",
        }
        with repository(files) as root:
            expected = [f"a.md:2: {OPEN}a note\nover two lines|>", f"c.md:2: {OPEN}After a blank line.|>"]
            self.assertEqual(turn.notes(root), expected)

    def test_start(self) -> None:
        """The start prints Director's message, then the inline notes under a heading, and, under another, each other
        project's requests after its name, then a notice for each instruction left for no project; it returns 0.
        Without a message, it names the file that it lacks."""
        files = {
            "ouroboros/vendored.txt": "core a.md\n",
            "ouroboros/DIRECTOR_ANSWER.md": "Go on.\n",
            "ouroboros/a.md": f"{OPEN}A note.|>\n",
            "ouroboros/lalima/INSTRUCTIONS.md": "# Instructions\n\n- s: Lost.\n",
            "p/ouroboros.txt": "templates 0\n",
            "p/lalima/CHECKPOINT.md": "# CHECKPOINT\n\n## Awaiting Ouroboros\n\n- A shared rule.\n",
        }
        with repository(files) as folder:
            commit(folder)
            started = outcome(lambda: turn.start(folder / "ouroboros"))
            self.assertEqual(started.result, 0)
            self.assertEqual(started.printed.splitlines()[0], "Go on.")
            self.assertEqual(listed(started.printed, "Inline notes", 1), [f"a.md:1: {OPEN}A note.|>"])
            requested = ["p:", "- A shared rule.", *turn.strays(folder / "ouroboros")]
            self.assertEqual(listed(started.printed, "Awaiting Ouroboros", 3), requested)
            lacking = outcome(lambda: turn.start(folder / "p")).printed
            self.assertIn("DIRECTOR_ANSWER.md", lacking.splitlines()[0])

    def test_step_back_counts(self) -> None:
        """At a turn whose step-back is due, the start prints the cold read's counts of the worklog's lines since the
        commit that last reset the step-back's count, a line without counts left out, and a line's cost too. That
        commit is read from the
        history alone, the working copy's CHECKPOINT.md aside: a later change of the file that keeps the count is no
        reset, and a history without a reset gives none."""
        checkpoint = "# CHECKPOINT\n\n*The state.*\n\nTurns to the next step-back: {}.\n{}"
        lines = [
            "- 2026-11-01: Work. Cold read: 3 problems, 3 reported: 3 fragments.",
            "- 2026-11-02: The step-back. Cold read: 5 problems, 5 reported: 5 fragments.\n  - First round, §2: old.",
            "- 2026-11-03: Work. Cold read: 12 problems: 10 §6 Claims; 2 §6 Words. Cost: 4 points of the 5-hour limit."
            "\n  - First round, §6 Words: a label alone.\n  - Second round, §6 Claims: a limit left out; declined.",
            "- 2026-11-04: From another session: a rule changed.\n  - A detail.",
        ]
        with repository({"a.txt": "a\n"}) as root:

            def record(count: int, held: int, queue: str) -> None:
                """Commits a CHECKPOINT.md that counts `count` turns to the step-back, followed by `queue`, and a
                worklog.md of the first `held` lines."""
                (root / "lalima/CHECKPOINT.md").write_text(checkpoint.format(count, queue), newline="\n")
                (root / "lalima/worklog.md").write_text("# Worklog\n\n" + "\n".join(lines[:held]) + "\n", newline="\n")
                commit(root)

            record(1, 1, "")
            record(0, 1, "")
            self.assertEqual(turn.last_step_back(root), "")
            record(4, 2, "")
            record(4, 3, "\n- A task.\n")
            record(0, 4, "\n- A task.\n")
            reset = turn.git_text(root, "rev-parse", "HEAD~2")
            self.assertEqual(turn.last_step_back(root), reset)
            reported = (
                "  - First round, §6 Words: a label alone.\n  - Second round, §6 Claims: a limit left out; declined."
            )
            since = [f"2026-11-03: Cold read: 12 problems: 10 §6 Claims; 2 §6 Words.\n{reported}"]
            self.assertEqual(turn.cold_reads_since(root, reset), since)
            self.assertEqual(len(turn.cold_reads_since(root, "")), 3)
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed):
                turn.start(root)
            self.assertIn("since the last step-back:\n2026-11-03: Cold read: 12 problems", printed.getvalue())
            totals = "totals by label since the last step-back:\n10 §6 Claims\n2 §6 Words\n"
            self.assertIn(totals, printed.getvalue())
            (root / "lalima/CHECKPOINT.md").unlink()
            self.assertEqual(turn.last_step_back(root), reset)

    def test_written_since(self) -> None:
        """Director's messages and notes are read from the commits since a date, or from all of them. Of a message
        committed twice before a turn ends, the last version alone is given, and a turn without a new message gives
        none again; one that awaits its turn is given too. A note is given though it was deleted since, once, even
        where it moved to another file; one of the message, one quoted in code, one in a file that is not text and one
        in ignore/ are not notes."""
        note = f"{OPEN}Why?|>"
        steps: list[tuple[int, dict[str, str | bytes]]] = [
            (1, {common.MESSAGE: "Before.\n", "a.md": f"{OPEN}Old.|>\n", "b.md": "b\n"}),
            (2, {common.WORKLOG: "One.\n"}),
            (3, {common.MESSAGE: "Go.\n", "a.md": f"A claim. {note}\n", "c.bin": b"\0" + note.encode()}),
            (
                4,
                {common.MESSAGE: f"Go on. {OPEN}Mine.|>\n", "ignore/a.md": f"{OPEN}Hidden.|>\n", "d.md": f"`{note}`\n"},
            ),
            (5, {"a.md": "A claim.\n", "b.md": f"b\n{note}\n"}),
            (6, {common.WORKLOG: "Two.\n", "b.md": "b\n"}),
            (7, {common.WORKLOG: "Three.\n"}),
            (8, {common.MESSAGE: "Next.\n"}),
        ]
        with repository({}) as root:
            for day, files in steps:
                for path, content in files.items():
                    (root / path).parent.mkdir(exist_ok=True)
                    (root / path).write_bytes(content if isinstance(content, bytes) else content.encode())
                date = f"2026-11-0{day}T12:00:00Z"
                with mock.patch.dict(os.environ, GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date):
                    commit(root)
            since = [f"2026-11-04: Go on. {OPEN}Mine.|>", "2026-11-08: Next.", f"2026-11-03: a.md: {note}"]
            self.assertEqual(turn.written_since(root, "2026-11-02T18:00:00Z"), since)
            before = ["2026-11-01: Before.", *since[:2], f"2026-11-01: a.md: {OPEN}Old.|>", since[2]]
            self.assertEqual(turn.written_since(root, ""), before)

    def test_step_back_reading(self) -> None:
        """At a step-back, Ouroboros's start prints what Director wrote in each project, and an ouroproject's what
        Director wrote in it alone."""
        marks = {"ouroboros": "vendored.txt", "p": "ouroboros.txt", "q": "ouroboros.txt"}
        files = {
            f"{name}/{path}": text
            for name, mark in marks.items()
            for path, text in ((mark, ""), (common.CHECKPOINT, STEP_BACK.format(0)), (common.MESSAGE, f"For {name}.\n"))
        }
        with repository(files) as folder:
            for name in marks:
                for command in (
                    ["init", "-q"],
                    ["config", "user.name", "T"],
                    ["config", "user.email", "t@example.com"],
                ):
                    subprocess.run(["git", *command], cwd=folder / name, check=True)
                commit(folder / name)
            heading = "Director's messages and notes in {} since the last step-back:"
            printed = outcome(lambda: turn.start(folder / "ouroboros")).printed
            for name in ("Ouroboros", "p", "q"):
                self.assertIn(f": For {name.lower()}.", listed(printed, heading.format(name), 1)[0])
            alone = outcome(lambda: turn.start(folder / "p")).printed
            self.assertIn(heading.format("p"), alone)
            self.assertNotIn(heading.format("q"), alone)

    def test_step_back_due(self) -> None:
        """The step-back is due when its count reaches 0, unless a cleanup that is due too puts it off."""
        self.assertTrue(turn.step_back_due({"step-back": 0, "cleanup of the whole project": 3}))
        self.assertFalse(turn.step_back_due({"step-back": 0, "cleanup of the whole project": 0}))
        self.assertFalse(turn.step_back_due({"step-back": 2, "cleanup of the whole project": 3}))

    def test_totals_by_label(self) -> None:
        """The cold read's counts are summed by label, over both rounds and every line, the largest total first and
        equal totals by their labels. A label ends at a semicolon, a period or the sentence's end, so a comma may be
        in it, and a count without a label adds to none."""
        counts = [
            "2026-12-01: Cold read: 11 problems: 2 §6 Words; 5 §6 Claims; 4 §1 End of turn, in order. "
            "Second round: 2 problems: 1 §6 Claims; 1 §2.",
            "2026-12-02: Cold read: 12 problems, 10 reported: 10 fragments. Second round: 4 problems: 4 §6 Words",
        ]
        expected = ["6 §6 Claims", "6 §6 Words", "4 §1 End of turn, in order", "1 §2"]
        self.assertEqual(turn.totals_by_label(counts), expected)
        self.assertEqual(turn.totals_by_label([]), [])

    def test_step_back_after_a_merge(self) -> None:
        """The commit that last reset the step-back's count is read along the changes of CHECKPOINT.md, so that a
        branch merged since, whose commits left the file as it was, counts for nothing, though git lists its last
        commit between the merge and the reset by their dates."""
        checkpoint = STEP_BACK
        with repository({"lalima/CHECKPOINT.md": checkpoint.format(0), "a.txt": "a\n"}) as root:

            def at(hour: int, *command: str) -> None:
                """Runs git with `command` in the repository, as at `hour` o'clock on one day."""
                date = f"2026-11-01T{hour:02}:00:00"
                dated = dict(os.environ, GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
                subprocess.run(["git", *command], cwd=root, env=dated, check=True, capture_output=True)

            at(9, "add", "--all")
            at(9, "commit", "-q", "-m", "The step-back is due.")
            at(9, "checkout", "-q", "-b", "side")
            (root / "a.txt").write_text("b\n", newline="\n")
            at(12, "commit", "-q", "-a", "-m", "A change on a branch.")
            at(12, "checkout", "-q", "-")
            (root / "lalima/CHECKPOINT.md").write_text(checkpoint.format(4), newline="\n")
            at(11, "commit", "-q", "-a", "-m", "The step-back, which resets its count.")
            reset = turn.last_commit(root)
            at(13, "merge", "-q", "--no-edit", "side")
            self.assertEqual(turn.last_step_back(root), reset)

    def test_step_back_before_the_move(self) -> None:
        """A reset of the step-back's count made while CHECKPOINT.md was at the root, before the agent's files moved
        into lalima/, is found across the move."""
        checkpoint = STEP_BACK
        with repository({"CHECKPOINT.md": checkpoint.format(0), "a.txt": "a\n"}) as root:
            commit(root)
            (root / "CHECKPOINT.md").write_text(checkpoint.format(4), newline="\n")
            commit(root)
            reset = turn.last_commit(root)
            (root / "lalima").mkdir(exist_ok=True)
            (root / "CHECKPOINT.md").rename(root / "lalima/CHECKPOINT.md")
            commit(root)
            self.assertEqual(turn.last_step_back(root), reset)

    def test_scanner_listing(self) -> None:
        """A project with build.py and build.sbt gets the scanner's listing of long bodies, after conventions.py's,
        run by its own build.py; one with build.py alone does not."""
        with repository({"ouroboros/build.py": "", "a.txt": "a\n"}) as root:
            names = [listing.name for listing in turn.listings(root)]
            self.assertNotIn("build.py run ouroboros.ConventionsCheck --long", names)
            (root / "build.sbt").write_text("", newline="\n")
            listings = turn.listings(root)
            names = [listing.name for listing in listings]
            at = names.index("conventions.py --long") + 1
            self.assertEqual(names[at], "build.py run ouroboros.ConventionsCheck --long")
            command = (sys.executable, "-m", "ouroboros.build", "run", "ouroboros.ConventionsCheck", "--long")
            self.assertEqual(listings[at].command, command)

    def test_no_mutation_listing(self) -> None:
        """The cleanup's listings leave out mutation.py, which runs on its own once the code is cleaned up."""
        with repository({"a.txt": "a\n"}) as root:
            names = [listing.name for listing in turn.listings(root)]
            self.assertFalse([name for name in names if name.startswith("mutation.py")])
            self.assertIn("versions.py", names)

    def test_cleanup_listings(self) -> None:
        """The cleanup's run prints a summary of its listings, then each listing under its name, as its program
        printed it on both outputs in the repository's root, a byte that is no UTF-8 replaced and the blanks at its
        end left out: here prose.py's, which lists a long passage, the listings that need the network or the hooks
        left out, and a failing program's. prose.py runs from the repository's copy of the package `ouroboros`."""
        package = pathlib.Path(turn.__file__).resolve().parent
        names = ("prose.py", "hygiene.py", "public.py", "common.py")
        tools = {f"ouroboros/{name}": (package / name).read_text() for name in names}
        with repository({"a.md": LONG, "listing.py": LISTING} | tools) as root:
            commit(root)
            with contextlib.redirect_stdout(io.StringIO()):
                wanted = [listing for listing in turn.listings(root) if listing.name == "prose.py --all"]
            wanted.append(turn.Listing("a program", (sys.executable, "listing.py")))
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed):
                self.assertEqual(turn.cleanup(root, wanted), 0)
            summary, _, listings = printed.getvalue().partition("\n=== prose.py --all ===\n")
            expected = (
                r"^turn\.py: prose\.py --all: \d+ lines, exit status 1\n"
                r"turn\.py: a program: 3 lines, exit status 3\n$"
            )
            self.assertRegex(summary, expected)
            self.assertIn("a.md", listings)
            program = "\n=== a program ===\n  Indented, then a byte that is no UTF-8: \ufffd\nAn error.\n"
            self.assertTrue(listings.endswith(program))

    def test_requests(self) -> None:
        """Each other project's items under "Awaiting" and a project's name in its last commit are listed for that
        project after the other's name, whatever the case of the name's letters, an item not yet committed left out; a
        sibling that is no ouroproject, an empty section, a missing one and an ouroproject without a CHECKPOINT.md
        give none. An ouroproject's start prints them under that heading, and no heading where there is none."""
        checkpoint = "# CHECKPOINT\n\n## Awaiting Ouroboros\n\n- A shared rule.\n\n## Awaiting Director\n\n- Other.\n"
        files = {
            "ouroboros/vendored.txt": "core a.md\n",
            "p/ouroboros.txt": "templates 0\n",
            "p/lalima/CHECKPOINT.md": checkpoint,
            "q/lalima/CHECKPOINT.md": checkpoint,
            "r/ouroboros.txt": "templates 0\n",
            "r/lalima/CHECKPOINT.md": "# CHECKPOINT\n\n## Awaiting Ouroboros\n\n## Awaiting P\n\n- A figure.\n",
            "s/ouroboros.txt": "templates 0\n",
            "s/lalima/CHECKPOINT.md": "# CHECKPOINT\n\n## Awaiting Director\n\n- Other.\n",
            "t/ouroboros.txt": "templates 0\n",
        }
        with repository(files) as folder:
            commit(folder)
            (folder / "p" / "lalima/CHECKPOINT.md").write_text(
                checkpoint.replace("rule.\n", "rule.\n- Not committed.\n"),
                newline="\n",
            )
            self.assertEqual(turn.requests(folder / "ouroboros"), ["p:\n- A shared rule."])
            self.assertEqual(turn.requests(folder / "p"), ["r:\n- A figure."])
            self.assertEqual(turn.requests(folder / "q"), [])
            asked = outcome(lambda: turn.start(folder / "p")).printed
            self.assertEqual(listed(asked, "Awaiting p", 2), ["r:", "- A figure."])
            self.assertNotIn("Awaiting", outcome(lambda: turn.start(folder / "t")).printed)

    def test_instructions(self) -> None:
        """A project's start prints the instructions that the last commit of each other project leaves for it, each
        with the items nested under it, whatever the case of the folder's letters; an instruction not yet committed,
        another project's instruction and an item of CHECKPOINT.md are left out. A project that leaves none is not
        named, but for Ouroboros. A folder that is no ouroproject has no instructions to read, and neither has an
        Ouroboros or an ouroproject for which none is left. An instruction for several projects reaches each. One for
        no project gets a notice."""
        left = "- p: Delete a rule.\n  - Keep the rest.\n- q, P: List the records.\n- q: Nothing.\n- s: Lost.\n"
        instructions = f"# Instructions\n\n{left}"
        files = {
            "ouroboros/vendored.txt": "core a.md\n",
            "ouroboros/lalima/INSTRUCTIONS.md": instructions,
            "ouroboros/lalima/CHECKPOINT.md": "# CHECKPOINT\n\n## Awaiting Director\n\n- p: Other.\n",
            "p/ouroboros.txt": "templates 0\n",
            "q/a.md": "a\n",
            "r/ouroboros.txt": "templates 0\n",
            "r/lalima/INSTRUCTIONS.md": "# Instructions\n\n- p: Correct a figure.\n",
        }
        with repository(files) as folder:
            commit(folder)
            later = f"{instructions}- p: Not committed.\n"
            (folder / "ouroboros" / "lalima/INSTRUCTIONS.md").write_text(later, newline="\n")
            expected = {
                "Ouroboros": ["Delete a rule.\n  - Keep the rest.", "List the records."],
                "r": ["Correct a figure."],
            }
            self.assertEqual(turn.instructions_for(folder / "p"), expected)
            self.assertEqual(turn.instructions_for(folder / "r"), {"Ouroboros": []})
            self.assertEqual(turn.instructions_for(folder / "q"), {})
            self.assertEqual(turn.instructions_for(folder / "ouroboros"), {})
            notice = "turn.py: an instruction is left for {}, which is no project beside this one"
            self.assertEqual(turn.strays(folder / "ouroboros"), [notice.format(name) for name in ("q", "q", "s")])
            self.assertEqual(turn.strays(folder / "r"), [])
            for project, said in (
                ("p", "From Ouroboros:\n- Delete a rule.\n"),
                ("p", "From r:\n- Correct a figure.\n"),
                ("r", "From Ouroboros:\nnone\n"),
            ):
                printed = io.StringIO()
                with contextlib.redirect_stdout(printed):
                    turn.start(folder / project)
                self.assertIn(said, printed.getvalue())
        left_by_ouroboros = {"ouroboros/lalima/INSTRUCTIONS.md": instructions}
        with repository({"p/ouroboros.txt": "templates 0\n", **left_by_ouroboros}) as folder:
            self.assertEqual(turn.instructions_for(folder / "p"), {})
        with repository({"ouroboros/vendored.txt": "core a.md\n", **left_by_ouroboros}) as folder:
            self.assertEqual(turn.strays(folder / "ouroboros"), [])

    def test_linked_worktree(self) -> None:
        """In a linked worktree, such as one that Claude Code makes for a session, the last commit is the worktree's
        own, not that of the repository's main worktree; so are the commits from which Ouroboros reads the requests
        of an ouroproject's CHECKPOINT.md, and an ouroproject the instructions of Ouroboros's INSTRUCTIONS.md."""
        ouroboros, project = "ouroboros/lalima/INSTRUCTIONS.md", "p/lalima/CHECKPOINT.md"
        marks = {"ouroboros/vendored.txt": "core a.md\n", "p/ouroboros.txt": "templates 0\n"}
        with repository({**marks, ouroboros: "", project: ""}) as root:
            for rule in ("First.", "Later."):
                (root / ouroboros).write_text(f"# Instructions\n\n- p: {rule}\n", newline="\n")
                (root / project).write_text(f"# CHECKPOINT\n\n## Awaiting Ouroboros\n\n- {rule}\n", newline="\n")
                commit(root)
            with linked_worktree(root) as linked:
                self.assertEqual(turn.last_commit(linked), turn.git_text(linked, "rev-parse", "HEAD"))
                self.assertNotEqual(turn.last_commit(linked), turn.last_commit(root))
                self.assertEqual(turn.requests(linked / "ouroboros"), ["p:\n- First."])
                self.assertEqual(turn.instructions_for(linked / "p"), {"Ouroboros": ["First."]})


if __name__ == "__main__":
    unittest.main()
