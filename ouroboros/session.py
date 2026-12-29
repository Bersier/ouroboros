"""Says in which session Director starts the next turn, from Claude Code's transcripts of the project's sessions.

    py -3.15 -m ouroboros.session [FOLDER]
    py -3.15 -m ouroboros.session --figures [FOLDER]

Run at a turn's end, in the session that ends it, for the project at FOLDER, the current folder by default. It prints
the sentence that the chat message gives Director (CLAUDE.md, "The next session"), one of:

    Next turn: this session until 15:42, then a fresh one.
    Next turn: a fresh session, unless it only answers a note or two before 15:42.
    Next turn: a fresh session.

It prints no figure that the sentence rests on, since seeing how full its context window is has led Lalima to cut its
work (CLAUDE.md, "How full the context window is"). With --figures, for a check of the tool itself, it prints them
before the sentence.

The time is an hour from now, when Claude Code's prompt cache drops the session's context window. A turn started later
writes that context again, at WRITE times the input price, so past the hour a fresh session costs less in every
project. So does a turn on another model than the session's, since a cache belongs to one model. Within the hour, a
continued session reads at each request what it carries from earlier turns, and a fresh
one reads the project's files again. Continuing costs less while the session's context window, in tokens, is under a
threshold:

    threshold = start + reading + WRITE × (written + reading) / (requests × read)

- `start` is the context of a session's first request, and `written` the part of it that the request writes to the
  cache;
- `reading` is what a session's start writes before its first edit, less what a later turn writes before its own:
  about the reading that a fresh session does and a continued one is spared. An edit is a call of a tool that edits a
  file, or a shell command that writes one, by the forms of SHELL_EDIT. The first request of a later turn that found
  the cache emptied writes the whole context again, and is left out;
- `requests` is the number of requests of the next turn: that of the project's last turns for a usual turn, and
  SHORT for a short one. The two thresholds separate the three sentences;
- `read` is the price of a token read from the cache, and WRITE that of a token written to it for an hour, both as
  multiples of the input price; `read` is the model's, as MODELS gives it.

Neither threshold exceeds the room left once the turn that grew the most is added, under the size at which Claude Code
compacts a context window, so that the advice leads no session into a compaction.

Each size is the median over the project's last TURNS turns, and the growth their largest; a turn that began more
than DAYS days ago is left out, so that a project resumed after a pause is measured by its new turns. A turn
runs from a message of Director's to the next, the requests that answer a finished task's notice included. A
session's start is its first turn, or the first after a compaction, which starts about as a fresh session does.
Where those turns hold no start, or this session has no transcript, the sentence is the third: within the hour a
fresh session costs little more than a continued one at worst, and it gives the next turn a start to measure.

The transcripts are those of ~/.claude/projects, or of CLAUDE_CONFIG_DIR's projects, in the folder named after the
project's path. This session's is the one that CLAUDE_CODE_SESSION_ID names, else the newest. The rows are read as
Claude Code 2.1.345 writes them; another agent's sessions have no such transcripts, and get the third sentence.
"""

from __future__ import annotations

import dataclasses
import datetime
import enum
import itertools
import json
import os
import pathlib
import re
import statistics
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ouroboros import common

WRITE = 2.0
"""The price of a token written to the prompt cache for an hour, as a multiple of the input price."""

SHORT = 10
"""The requests of a short turn, such as one that answers a note or two."""

TURNS = 20
"""How many of the project's last turns are measured."""

DAYS = 30
"""How many days back a turn began at most, for it to be measured."""

EDITORS = frozenset({"Edit", "Write", "NotebookEdit"})
"""Claude Code's tools that edit a file: a turn's first call of one ends what counts as its reading."""

SHELLS = frozenset({"Bash", "PowerShell"})
"""Claude Code's tools that run a command, which may edit a file too."""

SHELL_EDIT = re.compile(
    r"ouroboros\.edit (?:apply|rename --apply)"  # the shared tool of exact edits
    r"|\b(?:sed|perl) -\w*i"  # a command that edits in place
    r"|>\s*[^\s&|;<>]+\s*<{2}|<{2}-?\s*['\"]?\w+['\"]?\s*>"  # text given in the command, written to a file
    r"|\bwrite_(?:text|bytes)\(|\b(?:Set-Content|Out-File)\b"  # a script given in the command, and PowerShell's own
)
"""The forms by which a shell command writes a file. What a program prints, sent to a file to be read, is none."""

COMPACTED = 0.97
"""The share of its context window at which Claude Code compacts a session (its setting at 1 million tokens)."""

SIZES = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
"""The parts of a request's context, as its `usage` counts them in tokens: sent at the full price, read from the
cache, and written to it."""

FIGURES = "--figures"
"""The option that prints the figures on which the sentence rests."""

SESSION = "CLAUDE_CODE_SESSION_ID"
"""The environment variable by which Claude Code names the session that a command runs in."""


@dataclass(frozen=True, slots=True)
class Model:
    """What the advice needs of a model: `read`, the price of a token read from the prompt cache as a multiple of
    the input price, and `window`, the tokens that its context window holds."""

    read: float
    window: int


MODELS: Mapping[str, Model] = {
    "claude-fable-5-2": Model(read=0.025, window=1_000_000),
    "claude-opus-5-6": Model(read=0.05, window=1_000_000),
    "claude-opus-5-5": Model(read=0.05, window=1_000_000),
    "claude-sonnet-5-6": Model(read=0.05, window=1_000_000),
    "claude-sonnet-5-5": Model(read=0.05, window=1_000_000),
}
"""The models that the projects' sessions run on, each under the name that opens its identifier."""

UNKNOWN = Model(read=0.1, window=200_000)
"""A model that MODELS lacks, counted with the dearest read and the smallest window of Claude's models, which errs
toward a fresh session."""


@dataclass(frozen=True, slots=True)
class Request:
    """A request of a session, as its transcript records it: the `ident` of the model's message, the `model`, the
    time `at` which the transcript first records it, the tokens of the `context` it sent, how many of them it
    `written` to the cache, and whether it `edits` a file."""

    ident: str
    model: str
    at: datetime.datetime
    context: int
    written: int
    edits: bool


@dataclass(frozen=True, slots=True)
class Turn:
    """A turn of a session: its `requests`, in order and never empty, and whether it is a `start`, the session's
    first turn or the first after a compaction."""

    requests: tuple[Request, ...]
    start: bool


@dataclass(frozen=True, slots=True)
class Sizes:
    """What the project's last turns measure, in tokens but for `requests`: the context of a session's `start`, the
    part of it `written` to the cache, the `reading` that a start does beyond a later turn's, the `requests` of a
    turn, and the largest `growth` of a turn's context."""

    start: int
    written: int
    reading: int
    requests: int
    growth: int


class Advice(enum.Enum):
    """The sentence on the next session, `{time}` standing for the time when the cache's hour ends."""

    CONTINUE = "Next turn: this session until {time}, then a fresh one."
    SHORT = "Next turn: a fresh session, unless it only answers a note or two before {time}."
    FRESH = "Next turn: a fresh session."


def row_of(line: str) -> Mapping[str, Any]:
    """The row that a transcript's `line` holds; empty for a line that is no JSON object, such as one cut short."""
    try:
        value: Any = json.loads(line)
    except json.JSONDecodeError:
        return {}
    match value:
        case {**row}:
            return row
        case _:
            return {}


def is_prompt(row: Mapping[str, Any]) -> bool:
    """Whether `row` records a message of Director's, which starts a turn: Claude Code gives it a human origin. A
    tool's result, the notice of a finished task, a compaction's summary and a subagent's rows have another origin
    or none."""
    match row:
        case {"type": "user", "origin": {"kind": "human"}}:
            return not (row.get("isSidechain") or row.get("isMeta") or row.get("isCompactSummary"))
        case _:
            return False


def is_edit(part: object) -> bool:
    """Whether `part`, a part of a message of the model's, calls a tool that edits a file, or runs a command that
    does."""
    match part:
        case {"type": "tool_use", "name": str(name), "input": {"command": str(command)}} if name in SHELLS:
            return SHELL_EDIT.search(command) is not None
        case {"type": "tool_use", "name": str(name)}:
            return name in EDITORS
        case _:
            return False


def moment(stamp: str) -> datetime.datetime | None:
    """The time that `stamp` gives in ISO 8601, as a transcript's rows do, in UTC where it names no zone; None for a
    text that gives none."""
    try:
        found = datetime.datetime.fromisoformat(stamp)
    except ValueError:
        return None
    return found if found.tzinfo else found.replace(tzinfo=datetime.UTC)


def request_in(row: Mapping[str, Any]) -> Request | None:
    """The request that `row` records, as this row alone shows it; None for a row of another kind, of a subagent,
    without its time, or of a message that Claude Code wrote itself, which sent no token."""
    match row:
        case {
            "type": "assistant",
            "timestamp": str(stamp),
            "message": {"id": str(ident), "model": str(model), "usage": {**usage}, **rest},
        }:
            at = moment(stamp)
            context = sum(int(usage.get(size) or 0) for size in SIZES)
            written = int(usage.get("cache_creation_input_tokens") or 0)
            parts: list[object] = rest.get("content") or []
            edits = any(is_edit(part) for part in parts)
            if at is None or row.get("isSidechain") or context == 0:
                return None
            return Request(ident=ident, model=model, at=at, context=context, written=written, edits=edits)
        case _:
            return None


def grouped(events: Iterable[Request | None]) -> list[Turn]:
    """The turns of `events`, a transcript's requests in order, with None where a message of Director's starts a
    turn; the requests before the first such message are left out, and so is a message that no request answers. A
    turn is a start when no turn precedes it, or when its context opens at under half of what the turn before ended
    with, as after a compaction."""
    groups: list[list[Request]] = []
    for event in events:
        if event is None:
            groups.append([])
        elif groups:
            groups[-1].append(event)
    filled = [group for group in groups if group]
    ends = [None, *(group[-1].context for group in filled)]
    return [
        Turn(requests=tuple(group), start=end is None or 2 * group[0].context < end)
        for group, end in zip(filled, ends, strict=False)
    ]


def turns_in(lines: Iterable[str]) -> list[Turn]:
    """The turns that a transcript of `lines` records, in order. Claude Code writes a request on several rows, one
    per part of the model's message, which are merged: the request edits if any of them does."""
    requests: dict[str, Request] = {}
    order: list[str | None] = []
    for row in map(row_of, lines):
        request = request_in(row)
        if is_prompt(row):
            order.append(None)
        elif request is not None and request.ident in requests:
            first = requests[request.ident]
            requests[request.ident] = dataclasses.replace(first, edits=first.edits or request.edits)
        elif request is not None:
            requests[request.ident] = request
            order.append(request.ident)
    return grouped(None if ident is None else requests[ident] for ident in order)


def reading(turn: Turn) -> int:
    """The tokens that `turn` writes to the cache before its first edit: about what the turn reads before it works. The
    first request is left out where it writes most of its context, as a start's does, which `Sizes.written` counts, and
    as a later turn's does once the cache was emptied."""
    first = turn.requests[0]
    rest = turn.requests[1:] if turn.start or 2 * first.written > first.context else turn.requests
    return sum(request.written for request in itertools.takewhile(lambda request: not request.edits, rest))


def began(turn: Turn) -> datetime.datetime:
    """The time at which `turn` began: that of its first request."""
    return turn.requests[0].at


def middle(values: Iterable[int]) -> int:
    """The median of `values`, rounded; 0 if there is none."""
    listed = list(values)
    return round(statistics.median(listed)) if listed else 0


def sizes_of(turns: Sequence[Turn]) -> Sizes | None:
    """What `turns` measure, as the module's docstring defines each size; None if none of them is a start."""
    starts = [turn for turn in turns if turn.start]
    if not starts:
        return None
    spared = middle(reading(turn) for turn in turns if not turn.start)
    return Sizes(
        start=middle(turn.requests[0].context for turn in starts),
        written=middle(turn.requests[0].written for turn in starts),
        reading=max(middle(reading(turn) for turn in starts) - spared, 0),
        requests=middle(len(turn.requests) for turn in turns),
        growth=max(grown(turn) for turn in turns),
    )


def grown(turn: Turn) -> int:
    """The tokens by which the context of `turn` grew from its first request to its largest, which a turn compacted
    midway holds before its last."""
    return max(request.context for request in turn.requests) - turn.requests[0].context


def room(sizes: Sizes, model: Model) -> int:
    """The context, in tokens, that a session may hold on `model` without being compacted during the next turn, in a
    project of `sizes`."""
    return round(COMPACTED * model.window) - sizes.growth


def threshold(sizes: Sizes, requests: int, model: Model) -> int:
    """The context, in tokens, under which a turn of `requests` requests costs less in a session continued within
    the cache's hour than in a fresh one, by the module's formula, for a project of `sizes` on `model`."""
    once = WRITE * (sizes.written + sizes.reading)
    return round(sizes.start + sizes.reading + once / (requests * model.read))


def advice(context: int, sizes: Sizes | None, model: Model) -> Advice:
    """The advice for a session whose context window holds `context` tokens on `model`, in a project of `sizes`: to
    continue it under the usual turn's threshold, to continue it for a short turn alone under the short turn's, each
    within the room that the window leaves, and to start a fresh one otherwise, or where `sizes` is None."""
    if sizes is None:
        return Advice.FRESH
    most = room(sizes, model)
    if context < min(threshold(sizes, sizes.requests, model), most):
        return Advice.CONTINUE
    if context < min(threshold(sizes, SHORT, model), most):
        return Advice.SHORT
    return Advice.FRESH


def sentence(advised: Advice, now: datetime.datetime) -> str:
    """The sentence that gives `advised` at the time `now`, the hour's end in hours and minutes of a clock of 24
    hours."""
    return advised.value.format(time=f"{now + datetime.timedelta(hours=1):%H:%M}")


def model_of(identifier: str) -> Model:
    """The model whose `identifier` a request names, UNKNOWN, with a notice, for one that MODELS lacks."""
    known = next((model for name, model in MODELS.items() if identifier.startswith(name)), None)
    if known is None:
        print(f"session.py: {identifier} is not among MODELS; a read is counted at {UNKNOWN.read} of the input price")
    return known or UNKNOWN


def transcripts_of(root: pathlib.Path) -> pathlib.Path:
    """The folder where Claude Code keeps the transcripts of the sessions of the project at `root`: named after the
    project's path, each character but a letter or a digit replaced by a hyphen."""
    home = os.environ.get("CLAUDE_CONFIG_DIR") or str(pathlib.Path.home() / ".claude")
    return pathlib.Path(home) / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(root.resolve()))


def newest_first(folder: pathlib.Path) -> list[pathlib.Path]:
    """The transcripts in `folder`, the last one written first; none if there is no such folder."""
    return sorted(folder.glob("*.jsonl"), key=lambda path: path.stat().st_mtime, reverse=True)


def turns_at(path: pathlib.Path) -> list[Turn]:
    """The turns that the transcript at `path` records."""
    with path.open(errors="replace") as lines:
        return turns_in(lines)


def last_turns(folder: pathlib.Path, now: datetime.datetime) -> list[Turn]:
    """The last TURNS turns of the project whose transcripts are in `folder`, in order, among those that began in
    the DAYS days before `now`. The transcripts are read from the last one written back, down to the first one
    written before the earliest turn that could still count."""
    oldest = now - datetime.timedelta(days=DAYS)
    found: list[Turn] = []
    for path in newest_first(folder):
        written = datetime.datetime.fromtimestamp(path.stat().st_mtime, datetime.UTC)
        if written < (began(found[-TURNS]) if len(found) >= TURNS else oldest):
            break
        found = sorted([*found, *(turn for turn in turns_at(path) if began(turn) >= oldest)], key=began)
    return found[-TURNS:]


def own_turns(folder: pathlib.Path) -> list[Turn]:
    """The turns of this session, whose transcript in `folder` the environment names, else the newest one there;
    none where there is no transcript."""
    named = folder / f"{os.environ.get(SESSION, '')}.jsonl"
    own = named if named.is_file() else next(iter(newest_first(folder)), None)
    return turns_at(own) if own else []


def measures(last: Request, sizes: Sizes | None, model: Model) -> str:
    """What the tool prints, with --figures, of `last`, the session's last request, of `sizes`, and of the two
    thresholds that they give on `model`."""
    opening = f"session.py: this session's context window holds {last.context:,} tokens, on {last.model}\n"
    if sizes is None:
        return f"{opening}session.py: no session's start in the turns of the last {DAYS} days"
    usual, short = threshold(sizes, sizes.requests, model), threshold(sizes, SHORT, model)
    return (
        f"{opening}"
        f"session.py: a start of {sizes.start:,} tokens, {sizes.written:,} of them written; {sizes.reading:,} of "
        f"reading; {sizes.requests} requests a turn; a growth of {sizes.growth:,} at most\n"
        f"session.py: continuing costs less under {usual:,} tokens for a usual turn, under {short:,} for one of "
        f"{SHORT} requests, and never over {room(sizes, model):,}"
    )


def main(argv: Sequence[str]) -> None:
    """Prints the sentence on the next session of the project that `argv` names, after what its transcripts measure if
    `argv` has --figures."""
    invocation = common.folder_and_flags(argv, frozenset({FIGURES}), __doc__ or "")
    folder = transcripts_of(invocation.root)
    turns = own_turns(folder)
    if not turns:
        print(f"session.py: no turn of this session is recorded in {folder}")
        print(Advice.FRESH.value)
        return
    last = turns[-1].requests[-1]
    model = model_of(last.model)
    now = datetime.datetime.now().astimezone()
    sizes = sizes_of(last_turns(folder, now))
    if FIGURES in invocation.flags:
        print(measures(last, sizes, model))
    print(sentence(advice(last.context, sizes, model), now))


if __name__ == "__main__":
    main(sys.argv[1:])
