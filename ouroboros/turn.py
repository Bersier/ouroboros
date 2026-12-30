"""Starts and ends a turn with its mechanical steps, those of AGENTS.core.md §1 that need no judgment.

    py -3.15 -m ouroboros.turn start
    py -3.15 -m ouroboros.turn check
    py -3.15 -m ouroboros.turn end SUBJECT [--trailer LINE] ... [--public MESSAGE] [--push]
    py -3.15 -m ouroboros.turn sub-turn SUBJECT [--trailer LINE] ... [--push]
    py -3.15 -m ouroboros.turn cleanup
    py -3.15 -m ouroboros.turn cold-read ROUND
    py -3.15 -m ouroboros.turn cleanup-read consistency
    py -3.15 -m ouroboros.turn cleanup-read soundness FILE ...
    py -3.15 -m ouroboros.turn cleanup-read repetition FILE

`start`, from the repository's root, prints in one run what a turn reads first:

1. Director's message, DIRECTOR_ANSWER.md;
2. each of Director's inline notes in the other files that git tracks or would track, with its file and the line
   where it opens;
3. what the other projects ask of this one: the items that each lists in the CHECKPOINT.md of its last commit under
   "Awaiting" and this project's name, as under "Awaiting Ouroboros" the changes that its sessions need in the shared
   files. The projects are those of the folder of repositories: Ouroboros, the repository that holds vendored.txt,
   and the ouroprojects, those that hold ouroboros.txt, a public ouroproject's being its private repository
   (common.projects). A project's name is its folder's, whatever the case of its letters, and a public
   ouroproject's folder is the one that holds both of its repositories;
4. under "From" and each other project's name, the instructions that its session left for this project's Lalima
   (AGENTS.shared.md, "3. An instruction to another project"). They are the items of the INSTRUCTIONS.md of its last
   commit that open with the name of this project's folder, alone or among others that commas separate, and a colon,
   as in "- newproject, oldproject: Delete what repeats the core.". An instruction of this project's own that names no
   project beside it gets a notice, since no start prints it;
5. at a turn whose step-back is due, what the step-back reads (AGENTS.recurring.md, "2. The step-back"). It is due when
   CHECKPOINT.md counts no turn left to it, and some to the cleanup of the whole project, which otherwise puts it off.
   The last step-back is the commit that last reset its count, and the start prints, since then:

   - Director's messages, then Director's inline notes, from git's history, each with the day of its commit. A message
     is a DIRECTOR_ANSWER.md as it stood when a turn ended, that is when a commit changed worklog.md, or as it stands
     now if no turn has ended since. A note is one that a commit added to a file, none of the files that the commit
     changed having held it before, so that a note which Lalima has since addressed and deleted is still found. In
     Ouroboros, the messages and notes of every ouroproject follow its own;
   - the cold read's counts: the sentences from the one that opens with "Cold read:" to the line's end, or to the
     turn's cost, which opens with "Cost:", in each line that worklog.md gained, each followed by the items nested
     under the line, the problems that the rounds reported as most important;
   - their totals by label: each count of those sentences is given with the label of the item of AGENTS.core.md that
     the problems go against, as "5 §6 Claims", ended by a semicolon or a period, and the start sums the counts of each
     label, the largest total first.

`end`, from the repository's root:

1. refuses, committing nothing, a SUBJECT over 72 characters, the most that git's custom gives a commit's first
   line, and a last line of worklog.md over 400 characters before its sentence on the cold read, which opens with
   "Cold read:". Then it runs the checks: hygiene.py, with its rule on inline notes; prose.py's check, which
   refuses a passage changed since the last commit that is over 500 characters; and `build.py check` where the
   project has build.py and build.sbt and git runs no pre-commit hook, the hooks running it otherwise when a commit
   touches the Scala code or its build. When the turn ends a cleanup of the whole project, resetting its count in
   CHECKPOINT.md from 0, it also checks the whole project: no passage over 500 characters, each budgeted file
   within its lower budget but for a stamped copy and the answer (hygiene.budget_problems), and nothing that
   codespell's hook would change. On any failure it stops, committing nothing, and so does the commit if a pre-commit
   hook fails;
2. shows the size of each file that AGENTS.core.md or the project's AGENTS.md gives budgets, beside its two
   budgets, those of the project's AGENTS.md where it gives the file its own;
3. counts down, in CHECKPOINT.md, the turns to each recurring task, such as the cleanup of the whole project, and
   says when one is due; while a cleanup is under way, the other tasks' countdowns are paused. Where the commit then
   fails, it puts the countdowns back as they were, so that `end`, run again, lowers each once;
4. commits every change, with SUBJECT as the message's first line and each trailer LINE after it, such as a
   Co-Authored-By line, the worklog's line staying in worklog.md alone, out of the message; when a hook fixes
   files, such as ruff's formatting, and so stops the commit, it stages the fixed files and commits once more, and
   when the hooks stop the commit without changing a file, it stops there, since they would fail again;
5. in the private repository of a public ouroproject, exports the listed files to the public repository, under the
   message of --public, written for the public (public.py). Before committing, it refuses, committing nothing, where
   the export would refuse, and where the public repository's files would differ from the listed ones without
   --public;
6. pushes, with --push, as a cloud session does, the private repository alone.

The steps of judgment, the review pass and the cold read, come before it, and the answer is written before it.

`check`, from the repository's root, runs what `end` checks, committing nothing: `end`'s own checks, then, where git
runs pre-commit's hooks, those hooks over every change, which it stages for them, as the commit would. A turn runs it
before the cold read (AGENTS.core.md §1), so that a failure is fixed while the cold read runs. The files are left as
they are until it ends, since a hook may rewrite them, as ruff's formatting does.

`sub-turn`, in paired mode, closes a sub-turn that is not the turn's last (AGENTS.paired.md, "6. Commits"). It does
as `end` does, but for three things:

- hygiene.py leaves out its rules on Director's notes and on the comments of M and R, since a sub-turn hands its
  comments to the other agent;
- the countdowns stay as they are, so that a turn of several commits lowers them once, at its `end`;
- a last trailer, `Turn-From`, names the commit that the turn started from.

Both commands check against the commit that the turn started from: the one that the last commit's `Turn-From` names,
when the last commit closed a sub-turn, and the last commit otherwise. So prose.py's check covers every passage that
the turn changed, whichever sub-turn wrote it, and the countdowns and the cleanup's end are read against the turn's
start. A sub-turn committed with git alone would lack the trailer, and the checks after it would start from it.
After a sub-turn, `end` commits even when nothing changed, so that the turn's last commit carries no `Turn-From`.

`cleanup`, from the repository's root, prints in one run the listings of a cleanup of the whole project
(AGENTS.recurring.md, "1. The cleanup"), in the order of its passes: those of `unused.py`, `hygiene.py --frozen`,
`hygiene.py --reading`, `duplicates.py --strict`, `conventions.py --long`, in a project with build.py and build.sbt
the scanner's `ouroboros.ConventionsCheck --long`, then `names.py`, `versions.py`, `prose.py --all`,
`docstrings.py --overrides`, `conventions.py --casts` and `conventions.py --numbers`, then what codespell's hook
prints when run over every file.
That hook rewrites what it corrects, as at a commit; the run changes no other tracked file, and commits nothing.
mutation.py is left out: Lalima runs it on its own once the code is cleaned up, so that it tests the cleaned code. A
summary comes first, each listing's number of lines and its command's exit status, so that Lalima sees when its shell
has cut a listing short; the listings follow, each under its name.

`cold-read`, from the repository's root, prints the brief of the cold read's round ROUND, a number, as
lalima/COLD_READ.md gives it: the text under its heading "The task", then that under the round's own heading, which
opens with "Round" and the number, as in "Round 2. The whole", then that under "The report". It fails, printing a
notice, where the file lacks one of the three, and, for the first round, where the answer is over its lower budget:
Lalima then reworks the answer as a whole, so that the fixes of the three rounds have room under the higher one
(AGENTS.core.md §1, "The answer").

`cleanup-read`, from the repository's root, prints the brief of an agent that reads for a focus of the cleanup's
second pass, or for what a file repeats before its budgets are raised (AGENTS.recurring.md, "1. The cleanup"), as
lalima/CLEANUP_READ.md gives it: the text under its heading "The task", then that under the reading's own heading, then
the list of the FILEs, which Soundness and Repetition need and Consistency has not, then the text under "The report". It
fails, printing a notice, where the file lacks one of the three, or where a FILE is missing.
"""

from __future__ import annotations

import enum
import itertools
import pathlib
import re
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from ouroboros import common, hygiene, prose, public


class Close(enum.Enum):
    """What a commit of turn.py closes: a sub-turn of paired mode that is not the turn's last, or the turn."""

    SUB_TURN = "sub-turn"
    END = "end"


@dataclass(frozen=True, slots=True)
class Options:
    """What `turn.py end` or `turn.py sub-turn` was given: what its commit closes, `close`, the commit's `subject`,
    its `trailers`, whether to `push`, and, for `end` alone, the message of an export to a public repository,
    `public`."""

    close: Close
    subject: str
    trailers: tuple[str, ...]
    push: bool
    public: str | None = None


def parse(argv: Sequence[str]) -> Options | None:
    """The options that `argv` gives `end` or `sub-turn`, or None if they are not one of the two commands, then a
    subject followed by trailers, --push, and, for `end`, --public with its message."""
    closes = {close.value: close for close in Close}
    if len(argv) < 2 or argv[0] not in closes or argv[1].startswith("--"):
        return None
    trailers: list[str] = []
    push = False
    public: str | None = None
    rest = list(argv[2:])
    while rest:
        match rest:
            case ["--trailer", line, *more]:
                trailers.append(line)
                rest = more
            case ["--push", *more]:
                push = True
                rest = more
            case ["--public", text, *more] if argv[0] == Close.END.value and public is None:
                public = text
                rest = more
            case _:
                return None
    return Options(close=closes[argv[0]], subject=argv[1], trailers=tuple(trailers), push=push, public=public)


TURN_FROM = "Turn-From"
"""The trailer of a commit that closes a sub-turn, which names the commit that the turn started from."""


def git_text(root: pathlib.Path, *arguments: str) -> str:
    """What git prints when run in `root` with `arguments`, without the blanks around it; empty if git fails."""
    done = subprocess.run(["git", *arguments], cwd=root, capture_output=True, check=False)
    return done.stdout.decode().strip() if done.returncode == 0 else ""


def last_commit(root: pathlib.Path) -> str:
    """The last commit of the repository at `root`, by its hash; empty in a repository without a commit."""
    return git_text(root, "rev-parse", "--verify", "HEAD")


def turn_start(root: pathlib.Path) -> str:
    """The commit that the turn of the repository at `root` started from, by its hash: the one that the last commit's
    trailer names, when the last commit closed a sub-turn, and the last commit otherwise; empty in a repository
    without a commit."""
    return git_text(root, "log", "-1", f"--format=%(trailers:key={TURN_FROM},valueonly)") or last_commit(root)


def checks_pass(root: pathlib.Path, close: Close, since: str) -> bool:
    """Whether the checks of the repository at `root` pass, run as the module's docstring says for a commit that
    closes `close`, against the commit `since`, which the turn started from."""
    problems = hygiene.problems_in(root, notes=close is Close.END)
    hygiene.report(problems)
    passed = prose.check(root, since) and not problems
    if cleanup_ends(root, since):
        print(
            "turn.py: the cleanup ends, so the whole project is checked: prose.py's limit, the lower budgets, codespell"
        )
        short, spelling = prose.check_whole(root), spelled(root)
        texts = hygiene.texts_in(root, common.listed_files(root))
        compact = not hygiene.report(hygiene.budget_problems(texts, hygiene.Moment.CLEANUP))
        passed = short and compact and spelling and passed
    if builds_scala(root) and not hooks_installed(root):
        built = subprocess.run([sys.executable, "-m", "ouroboros.build", "check"], cwd=root, check=False)
        return built.returncode == 0 and passed
    return passed


def hooks_installed(root: pathlib.Path) -> bool:
    """Whether git runs a pre-commit hook in the repository at `root`, as `pre-commit install` puts one: the file at
    the path that git gives it, wherever the repository keeps its hooks."""
    path = git_text(root, "rev-parse", "--git-path", "hooks/pre-commit")
    return bool(path) and (root / path).is_file()


def builds_scala(root: pathlib.Path) -> bool:
    """Whether the repository at `root` builds Scala code: it has build.py, in the package `ouroboros`, and
    build.sbt."""
    return (root / "ouroboros" / "build.py").is_file() and (root / "build.sbt").is_file()


def cleanup_ends(root: pathlib.Path, since: str) -> bool:
    """Whether the turn ends a cleanup of the whole project: the working copy's CHECKPOINT.md counts more turns to the
    next one than that of the commit `since`, which the turn started from, the count having been reset. The cleanup
    may have been held early, before its count was at 0."""
    before = committed_counts(root, since)
    now = counts_in(checkpoint_text(root))
    return any(is_cleanup(label) and label in before and now[label] > before[label] for label in now)


def pre_commit(root: pathlib.Path) -> str | None:
    """The pre-commit program that runs the hooks of the repository at `root`, found as common.program finds it; None
    where the repository has no hooks or no pre-commit is found."""
    return common.program(root, "pre-commit") if (root / ".pre-commit-config.yaml").is_file() else None


CODESPELL = ("run", "codespell", "--all-files")
"""What pre-commit is given to run codespell's hook over every file."""

NO_CODESPELL = "turn.py: codespell cannot run over every file: no .pre-commit-config.yaml, or no pre-commit found"
"""The notice printed where pre-commit cannot run codespell's hook."""


def spelled(root: pathlib.Path) -> bool:
    """Whether codespell's hook, run over every file of the repository at `root`, changes nothing; false, with a
    notice, where pre-commit cannot run it."""
    tool = pre_commit(root)
    if tool is None:
        print(NO_CODESPELL)
        return False
    return subprocess.run([tool, *CODESPELL], cwd=root, check=False).returncode == 0


@dataclass(frozen=True, slots=True)
class Listing:
    """A listing of a cleanup of the whole project: its `name`, as the summary shows it, and the `command` that
    prints it, run in the repository's root."""

    name: str
    command: tuple[str, ...]


TOOL_LISTINGS = (
    ("unused.py",),
    ("hygiene.py", "--frozen"),
    ("hygiene.py", "--reading"),
    ("duplicates.py", "--strict"),
    ("conventions.py", "--long"),
    ("names.py",),
    ("versions.py",),
    ("prose.py", "--all"),
    ("docstrings.py", "--overrides"),
    ("conventions.py", "--casts"),
    ("conventions.py", "--numbers"),
)
"""The shared tools that list for a cleanup (AGENTS.recurring.md, "1. The cleanup"), each followed by its flags, in
the order of the cleanup's passes. mutation.py is not among them, since it runs once the code is cleaned up."""


def module(tool: str) -> str:
    """The module of the package `ouroboros` that is the shared tool named `tool`, as "ouroboros.prose" is
    "prose.py"."""
    return "ouroboros." + tool.removesuffix(".py")


def listings(root: pathlib.Path) -> list[Listing]:
    """The listings of a cleanup of the repository at `root`: those of the shared tools, each run as a module of the
    package `ouroboros` from the repository's root; where the project builds Scala code, the scanner's long bodies of
    that code; then codespell's hook over every file, left out with a notice where pre-commit cannot run it."""
    tools = [
        Listing(" ".join(words), (sys.executable, "-m", module(words[0]), *words[1:], str(root)))
        for words in TOOL_LISTINGS
    ]
    if builds_scala(root):
        scanner = ("build.py", "run", "ouroboros.ConventionsCheck", "--long")
        after = [listing.name for listing in tools].index("conventions.py --long") + 1
        tools.insert(after, Listing(" ".join(scanner), (sys.executable, "-m", module(scanner[0]), *scanner[1:])))
    hooks = pre_commit(root)
    if hooks is None:
        print(NO_CODESPELL)
        return tools
    return [*tools, Listing("codespell", (hooks, *CODESPELL))]


def cleanup(root: pathlib.Path, wanted: Sequence[Listing]) -> int:
    """Runs each listing of `wanted` in the repository at `root`, and prints them as the module's docstring says:
    the summary, then each listing under its name. A listing whose command fails is a finding for Lalima to judge,
    not a failure of this run."""
    runs = [
        subprocess.run(
            listing.command,
            cwd=root,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            errors="replace",
            check=False,
        )
        for listing in wanted
    ]
    for listing, run in zip(wanted, runs, strict=True):
        print(f"turn.py: {listing.name}: {len(run.stdout.splitlines())} lines, exit status {run.returncode}")
    for listing, run in zip(wanted, runs, strict=True):
        print(f"\n=== {listing.name} ===\n{run.stdout.rstrip()}")
    return 0


def show_budgets(root: pathlib.Path) -> None:
    """Prints the size of each file that AGENTS.core.md or the project's AGENTS.md gives budgets, beside its two
    budgets, those of the project's AGENTS.md where it gives the file its own, each with when it applies."""
    core, agents = root / common.CORE, root / "AGENTS.md"
    project = agents.read_text() if agents.is_file() else ""
    paths = frozenset(common.listed_files(root))
    found = hygiene.budgets(core.read_text(), paths, project) if core.is_file() else None
    for budget in found or []:
        path = root / budget.path
        size = hygiene.budgeted_size(path.read_text()) if path.is_file() else 0
        when = "before the cold read" if budget.reworked is hygiene.Moment.COLD_READ else "at a cleanup's end"
        print(f"turn.py: {path.name}: {size} characters, of {budget.lower:g}K {when}, {budget.higher:g}K always")


def worklog_lines(root: pathlib.Path) -> list[str]:
    """The lines of the worklog.md under `root`, none if there is no such file."""
    log = root / common.WORKLOG
    return log.read_text().splitlines() if log.is_file() else []


def last_worklog_line(root: pathlib.Path) -> str:
    """The text of worklog.md's last entry, its date left out, or an empty text if there is none."""
    entries = [line for line in worklog_lines(root) if line.startswith("- ")]
    return re.sub(r"^- \d{4}-\d{2}-\d{2}: ", "", entries[-1]) if entries else ""


def message(options: Options, since: str) -> str:
    """The commit message: the subject, then the trailers, the last of which, for a sub-turn, names the commit `since`
    that the turn started from."""
    turn_from = [f"{TURN_FROM}: {since}"] if options.close is Close.SUB_TURN and since else []
    trailers = [*options.trailers, *turn_from]
    return "\n\n".join([options.subject] + (["\n".join(trailers)] if trailers else [])) + "\n"


def git(root: pathlib.Path, *arguments: str, text: str | None = None) -> int:
    """The exit status of git run in `root` with `arguments`, `text` given on its input."""
    return subprocess.run(["git", *arguments], cwd=root, input=text, text=True, check=False).returncode


COUNTDOWN = re.compile(r"(Turns to the next ([^:\n]*): )(\d+)")
"""A line of CHECKPOINT.md that counts down the turns to a recurring task, such as the cleanup of the whole project:
its label the second group, its number the third."""


def counts_in(text: str) -> dict[str, int]:
    """The turns to each recurring task that a CHECKPOINT.md of `text` counts, by the task's label."""
    return {found.group(2): int(found.group(3)) for found in COUNTDOWN.finditer(text)}


def is_cleanup(label: str) -> bool:
    """Whether the countdown labeled `label` is the cleanup's, of the whole project."""
    return label.startswith("cleanup")


def is_step_back(label: str) -> bool:
    """Whether the countdown labeled `label` is the step-back's."""
    return label.startswith("step-back")


def step_back_count(counts: Mapping[str, int]) -> int | None:
    """The turns to the next step-back among `counts`, the turns to each recurring task by its label; None if they
    count none to it."""
    return next((count for label, count in counts.items() if is_step_back(label)), None)


def step_back_due(counts: Mapping[str, int]) -> bool:
    """Whether a turn that starts with `counts`, the turns to each recurring task by its label, owes a step-back: no
    turn is left to it, and some are left to the cleanup of the whole project, which otherwise puts the step-back
    off until it ends."""
    cleaning = any(is_cleanup(label) and count == 0 for label, count in counts.items())
    return step_back_count(counts) == 0 and not cleaning


def checkpoint_text(root: pathlib.Path) -> str:
    """The working copy's CHECKPOINT.md under `root`, empty if there is none."""
    checkpoint = root / common.CHECKPOINT
    return checkpoint.read_text() if checkpoint.is_file() else ""


def committed_counts(root: pathlib.Path, since: str) -> dict[str, int]:
    """The turns to each recurring task that the CHECKPOINT.md of the commit `since` counts, by the task's label;
    none where `since` is empty, in a repository without a commit."""
    return counts_in(common.committed_agent_file(root, since, common.CHECKPOINT))


def last_step_back(root: pathlib.Path) -> str:
    """The commit that ended the last step-back of the repository at `root`, by its hash: the last commit whose
    CHECKPOINT.md counts more turns to the next step-back than the commit before it that changed the file, the count
    having been reset; empty if there is none."""
    commits = git_text(root, "log", "--format=%H", "--", common.CHECKPOINT, "CHECKPOINT.md").split()
    counted = ((commit, step_back_count(committed_counts(root, commit))) for commit in commits)
    for (newer, count), (_, before) in itertools.pairwise(counted):
        if count is not None and before is not None and count > before:
            return newer
    return ""


COLD_READ = re.compile(r"^- (\d{4}-\d{2}-\d{2}): .*?(Cold read: .*?)(?: Cost: .*)?$")
"""A line of worklog.md that gives the cold read's counts: its date the first group, and the second its sentences
from the one that opens with "Cold read:" to the line's end, or to the turn's cost, which opens with "Cost:"."""


def cold_reads_since(root: pathlib.Path, commit: str) -> list[str]:
    """The cold read's counts in each line that the worklog.md of the repository at `root` gained since `commit`, or
    in each of its lines where `commit` is empty: the line's date, then its sentence that opens with "Cold read:",
    then, each on a line of its own, the items nested under it, which are the problems that the rounds reported. A
    line without that sentence, such as one of another session's work, is left out, with its items."""
    old = set(common.committed_agent_file(root, commit, common.WORKLOG).splitlines())
    found: list[str] = []
    kept = False
    for line in worklog_lines(root):
        if line.startswith("  "):
            if kept:
                found[-1] += f"\n{line}"
            continue
        entry = COLD_READ.match(line) if line not in old else None
        kept = entry is not None
        if entry:
            found.append(f"{entry[1]}: {entry[2]}")
    return found


LABELED = re.compile(r"(\d+) (§\d+(?: [^;.]+?)?)\s*(?=[;.]|$)")
"""A count by label in the cold read's sentence, as in "5 §6 Claims": the count the first group, and the second the
label, the item's section and its words before its colon, or the section alone, ended by a semicolon, a period or
the sentence's end."""


def totals_by_label(counts: Sequence[str]) -> list[str]:
    """The sum of each label's counts in `counts`, the cold read's sentences, as in "23 §6 Claims": the largest total
    first, and equal totals in the order of their labels. A count without a label adds to none."""
    totals: dict[str, int] = {}
    for sentence in counts:
        for found in LABELED.finditer(sentence):
            totals[found[2]] = totals.get(found[2], 0) + int(found[1])
    ordered = sorted(totals.items(), key=lambda total: (-total[1], total[0]))
    return [f"{count} {label}" for label, count in ordered]


@dataclass(frozen=True, slots=True)
class Change:
    """What a `commit`, made on the day `day`, did to the file at `path`: git's names of the file's contents `before`
    and `after` it, empty where there was no such file."""

    commit: str
    day: str
    path: str
    before: str
    after: str


LOGGED_COMMIT = re.compile(r"\x01(\w+) ([\d-]+)([^\x01]*)")
"""A commit in the log that `changes_since` asks for: its hash, its day, and what it says of the files changed."""

LOGGED_FILE = re.compile(r":(\d+) (\d+) (\w+) (\w+) \w\0([^\0]+)\0")
"""A file changed, in that log: its modes, then its contents' hashes, before and after the commit, then its path."""


def changes_since(root: pathlib.Path, date: str) -> list[Change]:
    """What the commits of the repository at `root` made since `date`, or all of them where `date` is empty, did to
    each file, the oldest commit first; the files in ignore/, Director's folder, are left out."""
    since = [f"--since={date}"] if date else []
    shape = ["--reverse", "--raw", "--no-abbrev", "--no-renames", "-z", "--format=%x01%H %cs"]
    log = git_text(root, "log", *since, *shape, "--", ".", ":(exclude)ignore")

    def blob(mode: str, name: str) -> str:
        """The `name` of a file's contents, empty where its `mode` is of no file, or of another repository's commit."""
        return name if mode.startswith(("100", "120")) else ""

    return [
        Change(commit[1], commit[2], file[5], blob(file[1], file[3]), blob(file[2], file[4]))
        for commit in LOGGED_COMMIT.finditer(log)
        for file in LOGGED_FILE.finditer(commit[3])
    ]


def messages_in(changes: Sequence[Change], texts: Mapping[str, str]) -> list[str]:
    """Director's messages in `changes`, each after its day, `texts` giving the contents that are text: of the
    versions committed until a turn ended, which a change of worklog.md shows, the last one alone."""
    found: list[Change] = []
    latest: Change | None = None
    for _, group in itertools.groupby(changes, key=lambda change: change.commit):
        changed = {change.path: change for change in group}
        if common.MESSAGE in changed:
            latest = changed[common.MESSAGE]
        if latest is not None and not changed.keys().isdisjoint((common.WORKLOG, "worklog.md")):
            found.append(latest)
            latest = None
    found += [latest] if latest is not None else []
    said = [(change.day, texts.get(change.after, "").strip()) for change in found]
    return [f"{day}: {message}" for day, message in said if message]


def notes_in(changes: Sequence[Change], texts: Mapping[str, str]) -> list[str]:
    """Director's inline notes that `changes` added, each once, after its day and its file, `texts` giving the contents
    that are text: those that no file changed by the same commit held before it, a note that moves being no new one."""
    found: dict[str, str] = {}
    for _, group in itertools.groupby(changes, key=lambda change: change.commit):
        changed = [change for change in group if change.path != common.MESSAGE]
        held = {note for change in changed for note in common.WHOLE_NOTE.findall(texts.get(change.before, ""))}
        for change in changed:
            for note in common.WHOLE_NOTE.findall(texts.get(change.after, "")):
                if note not in held:
                    found.setdefault(note, f"{change.day}: {change.path}: {note}")
    return list(found.values())


def written_since(root: pathlib.Path, date: str) -> list[str]:
    """Director's messages, then Director's inline notes, that the commits of the repository at `root` hold since
    `date`, or from the first one where `date` is empty."""
    changes = changes_since(root, date)
    blobs = {blob for change in changes for blob in (change.before, change.after) if blob}
    contents = common.blob_contents(root, sorted(blobs))
    texts = {blob: text for blob, data in contents.items() if (text := common.decoded(data)) is not None}
    return [*messages_in(changes, texts), *notes_in(changes, texts)]


def show_step_back_reading(root: pathlib.Path) -> None:
    """Prints what a step-back of the project whose repository is at `root` reads, as the module's docstring says."""
    last = last_step_back(root)
    date = git_text(root, "show", "--no-patch", "--format=%cI", last) if last else ""
    for repository in [root, *(projects_beside(root) if is_ouroboros(root) else [])]:
        heading = f"Director's messages and notes in {project_name(repository)} since the last step-back:"
        print(heading, *(written_since(repository, date) or ["none"]), sep="\n")
    counts = cold_reads_since(root, last)
    print("The cold read's counts since the last step-back:", *(counts or ["none"]), sep="\n")
    totals = totals_by_label(counts)
    print("The cold read's totals by label since the last step-back:", *(totals or ["none"]), sep="\n")


def count_down(root: pathlib.Path, since: str) -> None:
    """Lowers by one each countdown of CHECKPOINT.md, once per turn: not again when its count is already below that
    of the commit `since`, which the turn started from, and not at all when that commit counts none under its
    label, such as a new project's first commit or a countdown just added. While a cleanup of the whole project is
    under way, its count at 0 in that commit and still at 0, the other countdowns are paused, so that no other
    recurring task falls due during it. Says when each task is due."""
    text = checkpoint_text(root)
    before = committed_counts(root, since)
    now = counts_in(text)
    under_way = any(is_cleanup(label) and before.get(label) == 0 and count == 0 for label, count in now.items())

    def lowered(found: re.Match[str]) -> str:
        """The countdown `found`, lowered by one if it is due to be."""
        label, current = found.group(2), int(found.group(3))
        last = before.get(label)
        if last is None or current < last:
            return found.group(0)
        if under_way:
            print(f"turn.py: the {label} is under way" if is_cleanup(label) else f"turn.py: the {label} is paused")
            return found.group(0)
        left = max(current - 1, 0)
        print(f"turn.py: {left} turns to the next {label}" if left else f"turn.py: the {label} is due next turn")
        return f"{found.group(1)}{left}"

    lowered_text = COUNTDOWN.sub(lowered, text)
    if lowered_text != text:
        common.write_through(root / common.CHECKPOINT, lowered_text.encode())


def committed(root: pathlib.Path, options: Options, since: str) -> bool:
    """Whether every change is committed, once more after hooks that fixed files and so stopped the commit; hooks that
    stop it without changing a file stop it at once, since they would fail again. The commit may be empty, as one
    that ends a turn of sub-turns without a change is."""
    for _ in range(2):
        git(root, "add", "--all")
        text = message(options, since)
        if git(root, "commit", "--quiet", "--allow-empty", "--file", "-", text=text) == 0:
            return True
        if git(root, "diff", "--quiet") == 0:
            return False
    return False


def check(root: pathlib.Path) -> int:
    """Runs what `end` checks in the repository at `root`, committing nothing, as the module's docstring says: `end`'s
    own checks, then, where git runs pre-commit's hooks, those hooks over every change, staged for them."""
    passed = checks_pass(root, Close.END, turn_start(root))
    tool = pre_commit(root) if hooks_installed(root) else None
    if tool is not None:
        staged = git(root, "add", "--all") == 0
        passed = staged and subprocess.run([tool, "run"], cwd=root, check=False).returncode == 0 and passed
    print("turn.py: the checks pass" if passed else "turn.py: the checks fail")
    return 0 if passed else 1


SUBJECT_LIMIT = 72
"""The most characters of a commit's subject, the most that git's custom gives a commit's first line."""

WORKLOG_LIMIT = 400
"""The most characters of the worklog's line before its sentence on the cold read, "a sentence or two"
(AGENTS.core.md §3)."""


def message_problems(root: pathlib.Path, options: Options) -> list[str]:
    """What exceeds its limit in the commit's message for the repository at `root`: a subject over SUBJECT_LIMIT
    characters and, at the turn's end, the worklog's last line, its date left out, over WORKLOG_LIMIT characters
    before its sentence on the cold read, which opens with "Cold read:"."""
    problems: list[str] = []
    if len(options.subject) > SUBJECT_LIMIT:
        problems.append(f"the subject has {len(options.subject)} characters, over {SUBJECT_LIMIT}")
    work = last_worklog_line(root).partition("Cold read:")[0].rstrip()
    if options.close is Close.END and len(work) > WORKLOG_LIMIT:
        problems.append(f"the worklog's line has {len(work)} characters before its cold read, over {WORKLOG_LIMIT}")
    return problems


def commit(root: pathlib.Path, options: Options) -> int:
    """Closes a sub-turn or ends the turn of the repository at `root`, as the module's docstring says."""
    if problems := message_problems(root, options):
        print(*(f"turn.py: {problem}; nothing is committed" for problem in problems), sep="\n")
        return 1
    since = turn_start(root)
    if not checks_pass(root, options.close, since):
        print("turn.py: the checks fail; nothing is committed")
        return 1
    show_budgets(root)
    if git(root, "add", "--all") != 0:
        return 1
    return staged_committed(root, options, since)


def staged_committed(root: pathlib.Path, options: Options, since: str) -> int:
    """The exit status of the commit of what the repository at `root` staged, for a turn that started from the commit
    `since`, then of the export to a public repository and of the push, as the module's docstring says. It commits
    nothing where the export would refuse, and nothing, pushing nothing, where nothing changed and the turn ends no
    sub-turns; a due export then runs all the same, as after a cloud session's turns."""
    try:
        exported = public.prepared(root, options.public) if options.close is Close.END else None
    except public.Refused as refusal:
        print(f"turn.py: {refusal}; nothing is committed")
        return 1
    ends_sub_turns = options.close is Close.END and since != last_commit(root)
    changed = git(root, "diff", "--cached", "--quiet") != 0 or ends_sub_turns
    if not changed:
        print("turn.py: nothing to commit")
    elif not counted_down_and_committed(root, options, since):
        return 1
    if exported is not None and exported_after_commit(root, options.public or "") != 0:
        return 1
    return git(root, "push") if options.push and changed else 0


def exported_after_commit(root: pathlib.Path, message: str) -> int:
    """The exit status of the export of the private repository at `root`, its commit made, under `message`; a refusal
    is printed, the commit staying made."""
    try:
        return public.export(root, message)
    except public.Refused as refusal:
        print(f"turn.py: the turn is committed, but its export failed: {refusal}")
        return 1


def counted_down_and_committed(root: pathlib.Path, options: Options, since: str) -> bool:
    """Whether every change is committed, the countdowns of CHECKPOINT.md lowered first at a turn's end. Where the
    commit fails, CHECKPOINT.md is put back as it was, so that the end, run again, lowers each countdown once, even
    one that the turn reset above its count in the commit `since`, which the guard of `count_down` cannot tell from
    one already lowered."""
    path = root / common.CHECKPOINT
    before = path.read_bytes() if path.is_file() else None
    if options.close is Close.END:
        count_down(root, since)
    if committed(root, options, since):
        return True
    if before is not None and path.read_bytes() != before:
        common.write_through(path, before)
        print("turn.py: the commit failed, so CHECKPOINT.md's countdowns are put back as they were")
    return False


def notes(root: pathlib.Path) -> list[str]:
    """Each inline note in the files of the repository at `root` but Director's message, as `path:line: note`, the
    line being the one where the note opens."""
    found: list[str] = []
    for path in common.listed_files(root):
        text = (hygiene.text_of(root / path) if path != common.MESSAGE else None) or ""
        matches = common.WHOLE_NOTE.finditer(text)
        found.extend(f"{path}:{text.count('\n', 0, match.start()) + 1}: {match[0]}" for match in matches)
    return found


def section(text: str, heading: str) -> str:
    """The section of the Markdown `text` under the second-level `heading`, whatever the case of its letters, up to
    the next heading of that level, without the blanks around it; empty if `text` has no such heading."""
    flags = re.MULTILINE | re.DOTALL | re.IGNORECASE
    found = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", text, flags)
    return found.group(1).strip() if found else ""


BRIEF_TASK = "The task"
"""The heading of a file of briefs, such as lalima/COLD_READ.md, over the text that opens each of its briefs."""

BRIEF_REPORT = "The report"
"""The heading of a file of briefs over the text that ends each of its briefs."""

CLEANUP_READS = {"consistency": False, "soundness": True, "repetition": True}
"""The readings of a cleanup that fresh agents do, each by the heading of its section of lalima/CLEANUP_READ.md,
whatever the case of its letters, with whether its agents are given files to read."""


class NoBrief(Exception):
    """A round of the cold read, or a reading of a cleanup, without a brief, with the reason."""


def cold_read_brief(root: pathlib.Path, number: int) -> str:
    """The brief of the cold read's round `number` in the repository at `root`, assembled from its lalima/COLD_READ.md
    as the module's docstring says. Raises NoBrief where the file is missing or lacks one of the brief's three parts,
    and, for the first round, where the answer is over its lower budget."""
    path = root / common.COLD_READ
    text = path.read_text() if path.is_file() else ""
    own = re.search(rf"^## Round {number}\.[^\n]*\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    parts = [section(text, BRIEF_TASK), own.group(1).strip() if own else "", section(text, BRIEF_REPORT)]
    if not all(parts):
        raise NoBrief(f"{common.COLD_READ} is missing, or lacks a section that the brief of round {number} needs")
    budgeted = [name for name in (common.CORE, "AGENTS.md", common.ANSWER) if (root / name).is_file()]
    long = hygiene.budget_problems(hygiene.texts_in(root, budgeted), hygiene.Moment.COLD_READ) if number == 1 else []
    if long:
        how = 'leave out or merge whole points, rather than shorten sentences (AGENTS.core.md §1, "The answer")'
        raise NoBrief(f"{long[0]}: before the cold read, {how}")
    return "\n\n".join(parts) + "\n"


def cleanup_read_brief(root: pathlib.Path, focus: str, files: Sequence[str]) -> str:
    """The brief of an agent that reads the `files` for the `focus`, one of CLEANUP_READS, in the repository at `root`,
    as the module's docstring says. Raises NoBrief where lalima/CLEANUP_READ.md is missing or lacks one of the brief's
    three parts, where a file is missing, or where a reading of files is given none, or another one any."""
    path = root / common.CLEANUP_READ
    text = path.read_text() if path.is_file() else ""
    task, own, report = (section(text, heading) for heading in (BRIEF_TASK, focus, BRIEF_REPORT))
    if not (task and own and report):
        raise NoBrief(f"{common.CLEANUP_READ} is missing, or lacks a section that the brief of {focus} needs")
    if missing := [file for file in files if not (root / file).is_file()]:
        raise NoBrief(f"no such file: {', '.join(missing)}")
    if bool(files) != CLEANUP_READS[focus]:
        given = [name for name, is_given in CLEANUP_READS.items() if is_given]
        raise NoBrief(f"{' and '.join(given)} are given the files to read, and they alone")
    listed = ["\n".join(["The files to read:", "", *(f"- {file}" for file in files)])] if files else []
    return "\n\n".join([task, own, *listed, report]) + "\n"


def show_brief(brief: Callable[[], str]) -> int:
    """Prints what `brief` gives, or why there is none, and returns the exit status, 1 where there is none."""
    try:
        print(brief(), end="")
    except NoBrief as reason:
        print(f"turn.py: {reason}")
        return 1
    return 0


def brief_asked(root: pathlib.Path, argv: Sequence[str]) -> Callable[[], str] | None:
    """What gives the brief that `argv` asks for in the repository at `root`, `cold-read` with its round or
    `cleanup-read` with its focus and files; None where it asks for none."""
    match list(argv):
        case ["cold-read", number] if number.isdecimal():
            return lambda: cold_read_brief(root, int(number))
        case ["cleanup-read", focus, *files] if focus in CLEANUP_READS:
            return lambda: cleanup_read_brief(root, focus, files)
        case _:
            return None


def projects_beside(root: pathlib.Path) -> list[pathlib.Path]:
    """The other projects of the folder of repositories that holds the one at `root`, as common.projects lists them.
    None where `root` is no project's, or where no other is beside it, as in a cloud session."""
    if not any((root / mark).is_file() for mark in common.MEMBERS):
        return []
    found = common.projects(common.repositories(root))
    return [repository for repository in found if common.full_project(repository) != common.full_project(root)]


def is_ouroboros(root: pathlib.Path) -> bool:
    """Whether the repository at `root` is Ouroboros's, which holds vendored.txt."""
    return (root / common.MEMBERS[0]).is_file()


def project_name(root: pathlib.Path) -> str:
    """The name of the project whose repository is at `root`, by which the other projects name it: Ouroboros, whatever
    its folder, for the repository that holds vendored.txt, and otherwise the name of the project's folder, which for
    a public ouroproject holds both of its repositories."""
    return "Ouroboros" if is_ouroboros(root) else common.full_project(root).name


def requests(root: pathlib.Path) -> list[str]:
    """What each other project asks of the one whose repository is at `root`, after the other's name: its items under
    "Awaiting" and the name of the project at `root`, read from the CHECKPOINT.md of its last commit, so that an item
    is read once the other project's turn has committed it. A project whose section is empty or missing gives none."""
    asked = {
        project_name(other): section(
            common.committed_agent_file(other, "HEAD", common.CHECKPOINT),
            f"Awaiting {project_name(root)}",
        )
        for other in projects_beside(root)
    }
    return [f"{name}:\n{items}" for name, items in asked.items() if items]


@dataclass(frozen=True, slots=True)
class Instruction:
    """An instruction that a project's session leaves for another project's Lalima (AGENTS.shared.md): the `project`
    that it is for, by its name, and the instruction's `text`, with the items nested under it."""

    project: str
    text: str


INSTRUCTION = re.compile(r"^- (\S+?(?:, \S+?)*): (.*?)(?=^- |\Z)", re.MULTILINE | re.DOTALL)
"""An instruction for other projects, an item of an INSTRUCTIONS.md that opens with the projects' names, separated by
commas, and a colon: the names the first group, and the second the instruction's text, up to the next item of the
first level."""


def instructions_left(text: str) -> list[Instruction]:
    """The instructions that a project whose INSTRUCTIONS.md is `text` leaves for others, in the file's order, one for
    each project that an item names."""
    return [
        Instruction(project, found[2].strip())
        for found in INSTRUCTION.finditer(text)
        for project in found[1].split(", ")
    ]


def instructions_for(root: pathlib.Path) -> dict[str, list[str]]:
    """The instructions that the other projects leave for the one whose repository is at `root`, by the name of the
    project that leaves them: those of the INSTRUCTIONS.md of its last commit, so that an instruction still being
    written is not read. A project that leaves none is left out, but for Ouroboros, whose empty list tells a start
    that could read its instructions from one that could not, as in a cloud session."""
    name = project_name(root).casefold()
    found: dict[str, list[str]] = {}
    for other in projects_beside(root):
        left = instructions_left(common.committed_agent_file(other, "HEAD", common.INSTRUCTIONS))
        mine = [instruction.text for instruction in left if instruction.project.casefold() == name]
        if mine or is_ouroboros(other):
            found[project_name(other)] = mine
    return found


def strays(root: pathlib.Path) -> list[str]:
    """A notice for each instruction of the INSTRUCTIONS.md of the repository at `root` that names no project beside
    it, which no start would print; none where no project is beside it, as in a cloud session."""
    names = {project_name(other).casefold() for other in projects_beside(root)}
    file = root / common.INSTRUCTIONS
    left = instructions_left(file.read_text()) if names and file.is_file() else []
    return [
        f"turn.py: an instruction is left for {instruction.project}, which is no project beside this one"
        for instruction in left
        if instruction.project.casefold() not in names
    ]


def start(root: pathlib.Path) -> int:
    """Prints what a turn of the repository at `root` reads first, as the module's docstring says."""
    message = root / common.MESSAGE
    print(hygiene.text_of(message) if message.is_file() else "turn.py: no DIRECTOR_ANSWER.md")
    print("Inline notes:", *(notes(root) or ["none"]), sep="\n")
    asked = requests(root)
    if asked or is_ouroboros(root):
        print(f"Awaiting {project_name(root)}:", *(asked or ["none"]), sep="\n")
    for source, left in instructions_for(root).items():
        print(f"From {source}:", *([f"- {instruction}" for instruction in left] or ["none"]), sep="\n")
    for notice in strays(root):
        print(notice)
    if step_back_due(counts_in(checkpoint_text(root))):
        show_step_back_reading(root)
    return 0


def main(argv: Sequence[str]) -> int:
    """Runs `turn.py start`, `turn.py cleanup`, `turn.py check`, `turn.py cold-read` with its round, or `turn.py
    cleanup-read` with its focus and files, or `turn.py end` or `turn.py sub-turn` with the options of `argv`, from the
    current folder."""
    if list(argv) == ["start"]:
        return start(pathlib.Path.cwd())
    if list(argv) == ["cleanup"]:
        return cleanup(pathlib.Path.cwd(), listings(pathlib.Path.cwd()))
    if list(argv) == ["check"]:
        return check(pathlib.Path.cwd())
    if brief := brief_asked(pathlib.Path.cwd(), argv):
        return show_brief(brief)
    options = parse(argv)
    if options is None:
        print(__doc__)
        return 2
    return commit(pathlib.Path.cwd(), options)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
