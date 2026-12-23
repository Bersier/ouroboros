"""Starts the second agent of paired mode: R for its review of a turn, or a fresh agent of R's type for the turn's
cold read (AGENTS.paired.md, "2. A turn").

    py -3.15 -m ouroboros.review review
    py -3.15 -m ouroboros.review cold-read ROUND

Both run from the project's folder. They start the agent there without its interactive interface, wait for it, and
print its last message with what it used. R's type is Claude Code, started through the `claude` command, logged in.
Its model is `claude-opus-5-5`, unless the project's pyproject.toml names another:

    [tool.review]
    model = "claude-fable-5-2"

`review` hands the turn to R for its review sub-turn. It refuses to start unless M's sub-turn is closed, the last
commit being one of `turn.py sub-turn` and no change left uncommitted, since control passes only at a commit. R
starts as a session of the project does, with the project's CLAUDE.md, and its brief names the commit that the turn
started from, as turn.py reads it. What R may do is limited:

- R reads and edits the project's files, and runs only `git status`, `git diff`, `git log` and `git show`, and the
  tools `turn.py sub-turn`, prose.py, hygiene.py and `build.py check`, each command alone;
- R commits through `turn.py sub-turn` alone, which runs the checks;
- R reaches the project's own repository alone, not another that the turn committed to.

The run then says how the review ended, and fails unless R's sub-turn is closed:

- R changed nothing, so its sub-turn has no commit;
- R's commit closes its sub-turn;
- R left changes without a commit, or committed without `turn.py sub-turn`: both fail the run.

`cold-read` starts a fresh agent that reads files and changes none, for the cold read's round ROUND, a number. It
loads no settings and no CLAUDE.md, and its brief is that round's, which `turn.py cold-read` prints from
lalima/COLD_READ.md. Its last message is the cold read's report. The run fails before it starts the agent where
`turn.py cold-read` would print no brief.

Neither agent loads the user's settings or any MCP server. The tool uses Python's standard library alone, and fails
with a notice where the `claude` command is not found, as in a cloud session (AGENTS.paired.md, "8. Without R").
"""

from __future__ import annotations

import enum
import json
import pathlib
import shutil
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ouroboros import common, turn

MODEL = "claude-opus-5-5"
"""The agent's model, unless the project's pyproject.toml names another under [tool.review]."""

READING = ("Read", "Glob", "Grep")
"""The tools with which an agent reads the project's files."""

EDITING = ("Edit", "Write")
"""The tools with which R changes the project's files."""

COMMANDS = (
    "git status",
    "git diff",
    "git log",
    "git show",
    "py -3.15 -m ouroboros.turn sub-turn",
    "py -3.15 -m ouroboros.prose",
    "py -3.15 -m ouroboros.hygiene",
    "py -3.15 -m ouroboros.build check",
)
"""The commands that R may run, each alone and with any arguments: those that read git's state, and the project's
tools. None of them commits but `turn.py sub-turn`, which runs the checks first."""


class Task(enum.Enum):
    """What the agent is started for: R's review sub-turn, or the turn's cold read."""

    REVIEW = "review"
    COLD_READ = "cold-read"


class Ending(enum.Enum):
    """How R's review left the repository, each with the sentence that reports it."""

    UNCHANGED = "R changed nothing, so its sub-turn has no commit"
    CLOSED = "R's commit closes its sub-turn"
    UNCOMMITTED = "R left changes without a commit, so its sub-turn is not closed"
    UNCHECKED = "R committed without `turn.py sub-turn`, so the checks did not run on its sub-turn"


@dataclass(frozen=True, slots=True)
class Report:
    """What an agent reported when it ended: its last message, `text`; whether it `failed`; and what it used, its
    `rounds`, its time in `seconds`, the tokens it read from the cache, `cached`, and its `other` tokens, the new
    input, the input written to the cache and the output. The rounds are the command's `num_turns`: in the runs
    measured, one for each tool call of the agent and one for its last message, so fewer requests than rounds, a
    request to the model carrying several tool calls."""

    text: str
    failed: bool
    rounds: int
    seconds: float
    cached: int
    other: int


def model_of(root: pathlib.Path) -> str:
    """The agent's model: the one that the pyproject.toml of the project at `root` names under [tool.review], and
    otherwise the default."""
    named = common.settings(root).get("tool", {}).get("review", {}).get("model")
    return named if isinstance(named, str) else MODEL


def command(task: Task, model: str, program: str) -> list[str]:
    """The command that starts the agent for `task` on `model`, `program` being the path of the `claude` command: the
    tools it has, those it may use without asking, and the settings it loads, as the module's docstring gives them."""
    match task:
        case Task.REVIEW:
            tools = [*READING, *EDITING, "Bash"]
            allowed = [*READING, *EDITING, *(f"Bash({run}:*)" for run in COMMANDS)]
            sources = "project"
        case Task.COLD_READ:
            tools = allowed = list(READING)
            sources = ""
    return [
        program,
        "-p",
        "--model",
        model,
        "--tools",
        ",".join(tools),
        "--allowedTools",
        ",".join(allowed),
        "--output-format",
        "json",
        "--setting-sources",
        sources,
        "--strict-mcp-config",
    ]


REVIEW_BRIEF = """\
You are R, the reviewer of paired mode, started in this project's folder for your review sub-turn. The working
agreement is lalima/AGENTS.core.md, AGENTS.md and lalima/AGENTS.paired.md: read whichever of them you do not hold
yet, each whole.

Do your review as AGENTS.paired.md, "3. R's review", gives it. The turn started from the commit {since}, so
`git diff {since}` shows M's work.

- Run each command alone, from this folder, never joined to another by `cd`, `&&`, `;` or a pipe: a joined command
  is refused.
- You may run only these commands, with any arguments: {commands}. You edit with the file tools.
- You reach this repository alone. If lalima/REVIEW.md names another repository, write in it that that repository
  stays unreviewed.
- Close your sub-turn with `py -3.15 -m ouroboros.turn sub-turn "R's review: SUBJECT"`, which runs the checks and
  commits. If it refuses a change of yours, fix or undo that change as AGENTS.paired.md says, and run it again. Never
  commit another way, and never end with a change left uncommitted.
- Your last message says in a few lines what you changed and what you flagged.
"""
"""R's brief for its review; `since` is the commit that the turn started from, `commands` the commands R may run."""


def brief(root: pathlib.Path, task: Task, number: int) -> str:
    """The brief of the agent started for `task` in the project at `root`: R's names the commit that the turn started
    from; the cold read's is that of its round `number`, as `turn.py cold-read` prints it, turn.NoBrief being raised
    where it prints none. R's review has no round, and ignores `number`."""
    match task:
        case Task.REVIEW:
            commands = ", ".join(f"`{run}`" for run in COMMANDS)
            return REVIEW_BRIEF.format(since=turn.turn_start(root), commands=commands)
        case Task.COLD_READ:
            return turn.cold_read_brief(root, number)


def ask(root: pathlib.Path, command_line: Sequence[str], brief_text: str) -> Report:
    """The report of the agent that `command_line` starts in `root`, `brief_text` going through its input; a failed
    one, with what the command printed, if the command fails or prints no report."""
    done = subprocess.run(
        list(command_line),
        input=brief_text,
        capture_output=True,
        text=True,
        cwd=root,
        check=False,
    )
    try:
        result: Mapping[str, Any] = json.loads(done.stdout)
    except json.JSONDecodeError:
        return Report(text=done.stderr or done.stdout, failed=True, rounds=0, seconds=0.0, cached=0, other=0)
    usage: Mapping[str, Any] = result.get("usage", {})
    counted = ("input_tokens", "cache_creation_input_tokens", "output_tokens")
    return Report(
        text=str(result.get("result", "")),
        failed=done.returncode != 0 or bool(result.get("is_error")),
        rounds=int(result.get("num_turns", 0)),
        seconds=float(result.get("duration_ms", 0)) / 1000,
        cached=int(usage.get("cache_read_input_tokens", 0)),
        other=sum(int(usage.get(kind, 0)) for kind in counted),
    )


def ending(root: pathlib.Path, before: str) -> Ending:
    """How R's review left the repository at `root`, whose last commit was `before` when R started."""
    if turn.git_text(root, "status", "--porcelain"):
        return Ending.UNCOMMITTED
    if turn.last_commit(root) == before:
        return Ending.UNCHANGED
    return Ending.CLOSED if turn.turn_start(root) != turn.last_commit(root) else Ending.UNCHECKED


def run(root: pathlib.Path, task: Task, number: int) -> int:
    """Starts the agent for `task` in the project at `root`, for the cold read's round `number`, which R's review
    ignores; prints its report, and returns the exit status, as the module's docstring says."""
    program = shutil.which("claude")
    if program is None:
        print('review.py: no `claude` command is found, so R cannot be started (AGENTS.paired.md, "8. Without R")')
        return 1
    before, since = turn.last_commit(root), turn.turn_start(root)
    if task is Task.REVIEW and (since == before or turn.git_text(root, "status", "--porcelain")):
        print("review.py: R reviews a sub-turn that is closed; close M's with `turn.py sub-turn` first")
        return 1
    try:
        brief_text = brief(root, task, number)
    except turn.NoBrief as reason:
        print(f"review.py: {reason}")
        return 1
    report = ask(root, command(task, model_of(root), program), brief_text)
    used = f"{report.cached} tokens read from the cache, {report.other} other tokens"
    print(f"review.py: the agent ended after {report.rounds} rounds and {report.seconds:.0f} seconds: {used}")
    print(report.text)
    if report.failed:
        print("review.py: the agent failed")
        return 1
    match task:
        case Task.COLD_READ:
            return 0
        case Task.REVIEW:
            how = ending(root, before)
            print(f"review.py: {how.value}")
            return 0 if how in (Ending.UNCHANGED, Ending.CLOSED) else 1


def main(argv: Sequence[str]) -> int:
    """Runs `review.py review`, or `review.py cold-read` with its round, as `argv` says, from the current folder."""
    match list(argv):
        case [Task.REVIEW.value]:
            number = 0
        case [Task.COLD_READ.value, given] if given.isdecimal():
            number = int(given)
        case _:
            return common.usage(__doc__)
    return run(pathlib.Path.cwd(), Task(argv[0]), number)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
