"""Checks review.py: the model's setting, how each task's agent is started, what it may do and its brief, the report
read from the agent's output, the usage, and how a run ends, a function standing in for the agent and acting as R
would."""

from __future__ import annotations

import contextlib
import io
import itertools
import pathlib
import sys
import tempfile
import unittest
from collections.abc import Callable, Generator, Sequence
from dataclasses import replace
from unittest import mock

from ouroboros import common, review, turn
from tests.scratch import Run, commit, repository

SUB_TURN = turn.Options(close=turn.Close.SUB_TURN, subject="A sub-turn", trailers=(), push=False)

REPORT = review.Report(text="The agent's last message.", failed=False, rounds=37, seconds=41.0, cached=4093, other=577)
"""The report of an agent that ended well, its numbers distinct, so that each shows in what the run prints."""

PROGRAM = "tools/claude"
"""The path at which the stand-in for `shutil.which` finds the `claude` command."""

SWITCHES = ("-p", "--strict-mcp-config")
"""The options of the `claude` command, among those that review.py gives, that take no value."""

COLD_READ = {
    common.COLD_READ: (
        "# The brief\n\n*A brief.*\n\n## The task\n\nRead.\n\n## Round 1. Words\n\nThe words.\n\n"
        "## The report\n\nReport.\n"
    )
}
"""A lalima/COLD_READ.md that gives the brief of round 1 alone."""


def round_of(argv: Sequence[str]) -> int:
    """The round of the cold read that `argv` names after the task, or 0 where it names none, as for R's review."""
    return int(argv[1]) if len(argv) > 1 else 0


def close_sub_turn(root: pathlib.Path) -> None:
    """Closes a sub-turn of the repository at `root` with turn.py, its output discarded."""
    with contextlib.redirect_stdout(io.StringIO()):
        turn.commit(root, SUB_TURN)


@contextlib.contextmanager
def handed_over() -> Generator[pathlib.Path]:
    """A scratch repository whose turn M has handed to R: a first commit, then M's work, its sub-turn closed."""
    with repository({"a.txt": "One.\n"}) as root:
        commit(root)
        (root / "a.txt").write_text("One, and two.\n", newline="\n")
        close_sub_turn(root)
        yield root


def options(command_line: Sequence[str]) -> dict[str, str]:
    """The options of `command_line` as the `claude` command reads them after its path: each switch of SWITCHES with
    an empty text, and each other option with the value that follows it. Any other argument, which the command would
    refuse or take for a prompt, fails the test."""
    read: dict[str, str] = {}
    rest = list(command_line[1:])
    while rest:
        match rest:
            case [switch, *more] if switch in SWITCHES:
                read[switch] = ""
                rest = more
            case [option, value, *more] if option.startswith("--"):
                read[option] = value
                rest = more
            case _:
                raise AssertionError(f"not an option of the `claude` command: {rest[0]}")
    return read


def commands_allowed(command_line: Sequence[str]) -> list[str]:
    """The commands that the agent started by `command_line` may run without asking, with any arguments: each COMMAND
    of a rule `Bash(COMMAND:*)` among its allowed tools."""
    rules = options(command_line)["--allowedTools"].split(",")
    return [rule.removeprefix("Bash(").removesuffix(":*)") for rule in rules if rule.startswith("Bash(")]


def printing(stdout: str, stderr: str = "", status: int = 0) -> list[str]:
    """A command that prints `stdout` and `stderr`, then exits with `status`."""
    script = f"import sys; sys.stdout.write({stdout!r}); sys.stderr.write({stderr!r}); sys.exit({status})"
    return [sys.executable, "-c", script]


def idle(_: pathlib.Path) -> None:
    """Does nothing, as an agent that changes no file."""


def never(_: pathlib.Path) -> None:
    """Fails the test: the agent was started."""
    raise AssertionError("the agent was started")


def started(
    root: pathlib.Path,
    argv: Sequence[str],
    act: Callable[[pathlib.Path], None] = idle,
    report: review.Report = REPORT,
    installed: bool = True,
) -> Run:
    """The run of review.py with `argv` from `root`, the project's folder, where `shutil.which` finds one program, the
    `claude` command, at PROGRAM if it is `installed`, by that name alone, in small letters. A stand-in for the agent
    acts as `act` does, then reports `report`."""

    def agent(folder: pathlib.Path, command_line: Sequence[str], brief_text: str) -> review.Report:
        """Acts as the agent on `folder`, having checked that it was started there as the task that `argv` names
        requires: by the task's command, on the project's model, with the task's brief, of the round that `argv`
        names for the cold read."""
        task = review.Task(argv[0])
        assert folder.samefile(root), folder
        assert list(command_line) == review.command(task, review.model_of(root), PROGRAM), command_line
        assert brief_text == review.brief(root, task, round_of(argv)), brief_text
        act(folder)
        return report

    programs: dict[str, str] = {"claude": PROGRAM} if installed else {}
    output = io.StringIO()
    with (
        mock.patch.object(review, "ask", side_effect=agent),
        mock.patch("shutil.which", side_effect=programs.get),
        contextlib.redirect_stdout(output),
        contextlib.chdir(root),
    ):
        status = review.main(argv)
    return Run(status, output.getvalue())


def beside(root: pathlib.Path, argv: Sequence[str], act: Callable[[pathlib.Path], None] = idle) -> Run:
    """The run that `started` gives, started from another folder than the project's, an empty one outside any
    repository: `review.run` is given the project's folder there, as `review.main` gives it the current one."""

    def run_given(arguments: Sequence[str]) -> int:
        """Runs the task that `arguments` name on the project at `root`, from an empty folder."""
        with tempfile.TemporaryDirectory() as empty, contextlib.chdir(empty):
            return review.run(root, review.Task(arguments[0]), round_of(arguments))

    with mock.patch.object(review, "main", side_effect=run_given):
        return started(root, argv, act)


def edit(root: pathlib.Path) -> None:
    """R's edit of the repository at `root`."""
    (root / "a.txt").write_text("One, then two.\n", newline="\n")


def edit_and_close(root: pathlib.Path) -> None:
    """R's edit of the repository at `root`, its sub-turn closed with turn.py."""
    edit(root)
    close_sub_turn(root)


def edit_and_commit(root: pathlib.Path) -> None:
    """R's edit of the repository at `root`, committed with git alone."""
    edit(root)
    commit(root)


class ReviewTest(unittest.TestCase):
    """One test per behavior of review.py."""

    def test_model(self) -> None:
        """The model is the one that the project's pyproject.toml names under [tool.review], and otherwise the default,
        as where the file names none there, where it has no [tool] table, and where there is no such file."""
        with repository({}) as root:
            self.assertEqual(review.model_of(root), review.MODEL)
            other_settings = "[tool.ruff]\nline-length = 120\n"
            settings = {
                other_settings + '\n[tool.review]\nmodel = "another"\n': "another",
                other_settings: review.MODEL,
                '[project]\nname = "a-project"\n': review.MODEL,
            }
            for text, model in settings.items():
                (root / "pyproject.toml").write_text(text, newline="\n")
                self.assertEqual(review.model_of(root), model, text)

    def test_how_each_agent_is_started(self) -> None:
        """Each agent is started through the `claude` command at the path given and on the model given, without its
        interactive interface, printing its report as the JSON that `ask` reads, and with no MCP server."""
        for task in review.Task:
            with self.subTest(task=task):
                command_line = review.command(task, "a-model", PROGRAM)
                self.assertEqual(command_line[0], PROGRAM)
                read = options(command_line)
                self.assertEqual(read["--model"], "a-model")
                self.assertIn("-p", read)
                self.assertEqual(read["--output-format"], "json")
                self.assertIn("--strict-mcp-config", read)
                self.assertNotIn("--mcp-config", read)

    def test_what_each_agent_may_do(self) -> None:
        """The cold read's agent has only tools that read, and loads no settings; R has tools that read, edit and run
        commands, loads the project's settings alone, and may run a command only if it reads git's state or is one of
        the project's tools, so that it commits through turn.py alone."""
        cold = options(review.command(review.Task.COLD_READ, "a-model", PROGRAM))
        self.assertEqual(cold["--tools"], "Read,Glob,Grep")
        self.assertEqual(cold["--allowedTools"], "Read,Glob,Grep")
        self.assertEqual(cold["--setting-sources"], "")
        reviewing = review.command(review.Task.REVIEW, "a-model", PROGRAM)
        read = options(reviewing)
        self.assertEqual(read["--tools"], "Read,Glob,Grep,Edit,Write,Bash")
        self.assertEqual(read["--setting-sources"], "project")
        runs = commands_allowed(reviewing)
        self.assertTrue(runs)
        reading = ("git status", "git diff", "git log", "git show")
        self.assertTrue(all(run in reading or run.startswith("py -3.15 ") for run in runs), runs)
        self.assertEqual([run for run in runs if "ouroboros.turn" in run], ["py -3.15 -m ouroboros.turn sub-turn"])

    def test_briefs(self) -> None:
        """R's brief names the commit that the turn started from, and each command that its command line lets it run,
        in backticks; the cold read's brief is its round's, as `turn.py cold-read` prints it, and there is none for a
        round that lalima/COLD_READ.md lacks."""
        with handed_over() as root:
            (root / common.COLD_READ).write_text(COLD_READ[common.COLD_READ], newline="\n")
            reviewing = review.brief(root, review.Task.REVIEW, 0) or ""
            self.assertIn(turn.turn_start(root), reviewing)
            runs = commands_allowed(review.command(review.Task.REVIEW, "a-model", PROGRAM))
            self.assertTrue(all(f"`{run}`" in reviewing for run in runs), reviewing)
            self.assertEqual(review.brief(root, review.Task.COLD_READ, 1), "Read.\n\nThe words.\n\nReport.\n")
            with self.assertRaises(turn.NoBrief):
                review.brief(root, review.Task.COLD_READ, 2)

    def test_ask(self) -> None:
        """The agent's report is read from the JSON that its command prints, the command running in the project's
        folder with the brief through its input."""
        printed = {
            "result": "PLACEHOLDER",
            "is_error": False,
            "num_turns": 4,
            "duration_ms": 2500,
            "usage": {
                "input_tokens": 2,
                "cache_creation_input_tokens": 30,
                "cache_read_input_tokens": 500,
                "output_tokens": 7,
            },
        }
        script = (
            f"import json, sys; out = {printed!r}; "
            "out['result'] = sys.stdin.read() + open('here.md').read(); print(json.dumps(out))"
        )
        with repository({"here.md": " Read in the project's folder."}) as root:
            report = review.ask(root, [sys.executable, "-c", script], "The brief, with §.")
            expected = review.Report(
                text="The brief, with §. Read in the project's folder.",
                failed=False,
                rounds=4,
                seconds=2.5,
                cached=500,
                other=39,
            )
            self.assertEqual(report, expected)

    def test_failed_reports(self) -> None:
        """A report is failed where its command exits with an error or its JSON says so, a field that the JSON lacks
        giving an empty text or a count of 0; a command that prints no JSON gives a failed report that counts nothing,
        whose text is its error output, or its output where it printed no error."""
        nothing = review.Report(text="", failed=True, rounds=0, seconds=0.0, cached=0, other=0)
        with repository({}) as root:
            self.assertEqual(review.ask(root, printing('{"is_error": true}'), ""), nothing)
            self.assertEqual(review.ask(root, printing("{}", status=1), ""), nothing)
            erring = review.ask(root, printing("", "An error.", status=1), "")
            self.assertEqual(erring, replace(nothing, text="An error."))
            self.assertEqual(review.ask(root, printing("No report."), ""), replace(nothing, text="No report."))

    def test_endings(self) -> None:
        """A review that changes nothing, or whose commit closes its sub-turn, passes; one that leaves a change
        uncommitted, or commits without turn.py, fails, and so does one whose agent failed, which the run says. The
        run reads the project that it is given, whether it starts in the project's folder or in another."""
        cases: list[tuple[Callable[[pathlib.Path], None], review.Ending, int]] = [
            (idle, review.Ending.UNCHANGED, 0),
            (edit_and_close, review.Ending.CLOSED, 0),
            (edit, review.Ending.UNCOMMITTED, 1),
            (edit_and_commit, review.Ending.UNCHECKED, 1),
        ]
        for (act, how, expected), start in itertools.product(cases, (started, beside)):
            with self.subTest(how=how, start=start.__name__), handed_over() as root:
                run = start(root, ["review"], act)
                self.assertEqual(run.status, expected)
                self.assertIn(how.value, run.printed)
        with handed_over() as root:
            failed = review.Report(text="An error.", failed=True, rounds=0, seconds=0.0, cached=0, other=0)
            run = started(root, ["review"], edit_and_close, failed)
            self.assertEqual(run.status, 1)
            self.assertIn("failed", run.printed)

    def test_refusals(self) -> None:
        """R is not started before M's sub-turn is closed, by a commit of turn.py and with no change left in the
        project, whatever folder the run starts in, the run saying to close it with `turn.py sub-turn`; nor where no
        `claude` command is found, the run naming the command and the section of AGENTS.paired.md on a turn without
        R."""
        with repository({"a.txt": "One.\n"}) as root:
            unclosed = [start(root, ["review"], never) for start in (started, beside)]
            commit(root)
            unclosed += [start(root, ["review"], never) for start in (started, beside)]
        with handed_over() as root:
            missing = started(root, ["review"], never, installed=False)
            self.assertEqual(missing.status, 1)
            self.assertIn("`claude`", missing.printed)
            self.assertIn('AGENTS.paired.md, "8. Without R"', missing.printed)
            (root / "a.txt").write_text("One, two and three.\n", newline="\n")
            unclosed += [start(root, ["review"], never) for start in (started, beside)]
        for run in unclosed:
            self.assertEqual(run.status, 1)
            self.assertIn("`turn.py sub-turn`", run.printed)

    def test_cold_read(self) -> None:
        """The cold read's agent is started on the project's model even where M's work is left uncommitted, as it is
        at the cold read; the run prints the agent's last message with what it used, and passes. Where
        lalima/COLD_READ.md lacks the round's brief, no agent is started, and the run names the file and fails."""
        with repository({"pyproject.toml": '[tool.review]\nmodel = "a-model"\n', **COLD_READ}) as root:
            commit(root)
            (root / "a.txt").write_text("M's work.\n", newline="\n")
            run = started(root, ["cold-read", "1"])
            self.assertEqual(run.status, 0)
            used = (REPORT.rounds, round(REPORT.seconds), REPORT.cached, REPORT.other)
            for part in (REPORT.text, *map(str, used)):
                self.assertIn(part, run.printed)
            missing = started(root, ["cold-read", "2"], never)
            self.assertEqual(missing.status, 1)
            self.assertIn(common.COLD_READ, missing.printed)

    def test_usage(self) -> None:
        """Given anything but the name of R's review, or the cold read's with a number for its round, review.py prints
        its usage, which names both tasks, and gives the status 2."""
        with repository({}) as root:
            wrong = (
                ["review", "cold-read"],
                ["cold-read"],
                ["cold-read", "one"],
                ["review", "1"],
                ["cold-read", "1", "2"],
            )
            for argv in ([], ["--help"], *wrong):
                with self.subTest(argv=argv):
                    run = started(root, argv, never)
                    self.assertEqual(run.status, 2)
                    for task in review.Task:
                        self.assertIn(f"-m ouroboros.review {task.value}", run.printed)


if __name__ == "__main__":
    unittest.main()
