"""Checks session.py: it reads the turns of a transcript, measures a project's sizes from them, and gives the sentence
on the next session where a count of each session's cost, request by request, puts it."""

from __future__ import annotations

import contextlib
import datetime
import io
import json
import os
import pathlib
import re
import string
import tempfile
import unittest
from collections.abc import Generator, Mapping, Sequence
from unittest import mock

from ouroboros import session

FABLE = session.MODELS["claude-fable-5-2"]
OPUS = session.MODELS["claude-opus-5-5"]

SIZES = session.Sizes(start=80_000, written=36_770, reading=30_000, requests=34, growth=200_000)
"""Sizes of the order of those measured on a project, for which the tests give the thresholds worked out by hand."""


def prompt() -> str:
    """A transcript's row for a message of Director's."""
    return json.dumps({"type": "user", "origin": {"kind": "human"}, "message": {"content": "."}})


def notice() -> str:
    """A transcript's row for the notice of a finished task, which starts no turn."""
    row = {"type": "user", "origin": {"kind": "task-notification"}, "message": {"content": "<task-notification>"}}
    return json.dumps(row)


def summary() -> str:
    """A transcript's row for a compaction's summary, which starts no turn."""
    return json.dumps({"type": "user", "isCompactSummary": True, "message": {"content": "The summary."}})


WHEN = datetime.datetime(2026, 5, 4, 10, tzinfo=datetime.UTC)
"""The time of a row or of a request, where a test gives none."""


def sent(
    ident: str, read: int, written: int, *tools: str, side: bool = False, at: datetime.datetime | None = WHEN
) -> str:
    """A transcript's row for a request of Fable 5.2 whose message is `ident`: it reads `read` tokens from the cache,
    writes `written`, sends 2 at the full price, and calls each of `tools`; a subagent's row if `side`, written at
    the time `at`, or without a time."""
    usage = {"input_tokens": 2, "cache_read_input_tokens": read, "cache_creation_input_tokens": written}
    content = [{"type": "tool_use", "name": tool} for tool in tools] or [{"type": "text", "text": "Done."}]
    message = {"id": ident, "model": "claude-fable-5-2", "usage": usage, "content": content}
    time = {"timestamp": at.isoformat().replace("+00:00", "Z")} if at else {}
    return json.dumps({"type": "assistant", "isSidechain": side, "message": message, **time})


def turn(start: bool, *requests: session.Request) -> session.Turn:
    """A turn of `requests`, a session's start or not."""
    return session.Turn(requests=requests, start=start)


def request(context: int, written: int, edits: bool = False, ident: str = "") -> session.Request:
    """A request of `context` tokens, `written` of them to the cache, which edits a file or not."""
    model = "claude-fable-5-2"
    return session.Request(ident=ident, model=model, at=WHEN, context=context, written=written, edits=edits)


def transcript(path: pathlib.Path, began: datetime.datetime, count: int, written: datetime.datetime) -> None:
    """Writes at `path` a transcript of `count` turns of one request each, the first at the time `began` and each
    other a minute after the one before, the file last written at the time `written`. Each request's message is named
    after the file, followed by the turn's number."""
    times = [began + datetime.timedelta(minutes=index) for index in range(count)]
    rows = [row for index, at in enumerate(times) for row in (prompt(), sent(f"{path.stem}{index}", 9, 9, at=at))]
    path.write_text("\n".join(rows), newline="\n")
    os.utime(path, (written.timestamp(), written.timestamp()))


def firsts(turns: Sequence[session.Turn]) -> list[str]:
    """The message of the first request of each of `turns`."""
    return [found.requests[0].ident for found in turns]


@contextlib.contextmanager
def project(transcripts: Mapping[str, Sequence[str]]) -> Generator[str]:
    """The folder of a scratch project, run in the session named "own", whose folder of transcripts, in a scratch
    folder of Claude Code's, holds `transcripts`, each by its name with its rows; there is no such folder where
    `transcripts` is empty."""
    with (
        tempfile.TemporaryDirectory() as home,
        tempfile.TemporaryDirectory() as root,
        mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": home, session.SESSION: "own"}),
    ):
        folder = session.transcripts_of(pathlib.Path(root))
        for name, rows in transcripts.items():
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{name}.jsonl").write_text("\n".join(rows), newline="\n")
        yield root


def fresh_cost(sizes: session.Sizes, requests: int, model: session.Model) -> float:
    """What the context of a turn of `requests` requests costs in a fresh session, in tokens at the input price: the
    start and the reading written once, then read at each request."""
    wrote = session.WRITE * (sizes.written + sizes.reading)
    return wrote + sum(model.read * (sizes.start + sizes.reading) for _ in range(requests))


def continued_cost(context: int, requests: int, model: session.Model) -> float:
    """What the context of a turn of `requests` requests costs in a session whose context window holds `context`
    tokens, continued within the cache's hour, in tokens at the input price: the context read at each request."""
    return sum(model.read * context for _ in range(requests))


def printed(*argv: str) -> list[str]:
    """The lines that session.py prints when run with `argv`."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        session.main(argv)
    return out.getvalue().splitlines()


class SessionTest(unittest.TestCase):
    """One test per behavior of session.py."""

    def test_rows(self) -> None:
        """A transcript's line gives the JSON object that it holds, and an empty row where it holds none: a line cut
        short, or another value of JSON."""
        self.assertEqual(session.row_of('{"type": "user"}'), {"type": "user"})
        for line in ('{"type": "us', "[1, 2]", "3", "null", '"text"'):
            with self.subTest(line=line):
                self.assertEqual(session.row_of(line), {})

    def test_prompts(self) -> None:
        """A message of Director's is a user's row of human origin, unless the row is flagged as a subagent's, as
        meta, or as a compaction's summary; a row of another kind or origin is not one."""
        human: dict[str, object] = {"type": "user", "origin": {"kind": "human"}}
        self.assertIs(session.is_prompt(human), True)
        for flag in ("isSidechain", "isMeta", "isCompactSummary"):
            with self.subTest(flag=flag):
                self.assertIs(session.is_prompt(human | {flag: True}), False)
                self.assertIs(session.is_prompt(human | {flag: False}), True)
        others: list[dict[str, object]] = [
            {},
            {"type": "user"},
            {"type": "user", "origin": {"kind": "task-notification"}},
            human | {"type": "assistant"},
        ]
        for row in others:
            with self.subTest(row=row):
                self.assertIs(session.is_prompt(row), False)

    def test_edits(self) -> None:
        """A part of the model's message edits a file where it calls Edit, Write or NotebookEdit, or runs a command
        that writes text given in it, and any other part does not, a command whose output goes to a file included."""
        for name in ("Edit", "Write", "NotebookEdit"):
            with self.subTest(name=name):
                self.assertIs(session.is_edit({"type": "tool_use", "name": name}), True)
        others: list[object] = [{"type": "tool_use", "name": "Read"}, {"type": "text", "text": "Edit"}, "Edit"]
        for part in others:
            with self.subTest(part=part):
                self.assertIs(session.is_edit(part), False)
        commands = {
            "py -3.15 -m ouroboros.edit apply plan.txt": True,
            "py -3.15 -m ouroboros.edit check plan.txt": False,
            "sed -i 's/a/b/' a.md": True,
            "sed -n 1,9p a.md": False,
            "cat > src/a.scala <<'E'\nobject A\nE": True,
            "cat <<'E' > src/a.scala\nobject A\nE": True,
            "py -3.15 - <<'E'\npath.write_text(text)\nE": True,
            "py -3.15 - <<'E'\nprint(1 > 0)\nE": False,
            "'object A' | Set-Content a.scala": True,
            "py -3.15 -m ouroboros.turn start > start.txt; cat start.txt 2>/dev/null": False,
        }
        for command, expected in commands.items():
            with self.subTest(command=command):
                for shell in ("Bash", "PowerShell"):
                    part = {"type": "tool_use", "name": shell, "input": {"command": command}}
                    self.assertIs(session.is_edit(part), expected)

    def test_reading_after_the_hour(self) -> None:
        """The first request of a later turn counts as its reading, but where it writes over half of its context, as
        once the cache's hour has passed; what the turn writes next, before its first edit, counts all the same."""
        rest = (request(230_000, 6_000), request(240_000, 9_000, edits=True))
        self.assertEqual(session.reading(turn(False, request(224_000, 4_000), *rest)), 10_000)
        self.assertEqual(session.reading(turn(False, request(224_000, 112_000), *rest)), 118_000)
        self.assertEqual(session.reading(turn(False, request(224_000, 112_001), *rest)), 6_000)

    def test_times(self) -> None:
        """A row's time is read in ISO 8601, in the zone that it names, else in UTC; a text that gives no time gives
        none."""
        for stamp in ("2026-05-04T10:00:00Z", "2026-05-04T12:00:00+02:00", "2026-05-04T10:00:00"):
            with self.subTest(stamp=stamp):
                self.assertEqual(session.moment(stamp), WHEN)
        self.assertIsNone(session.moment("yesterday"))

    def test_request_sizes(self) -> None:
        """A request's context counts the tokens that it sent, read from the cache and wrote to it, and the tokens that
        it wrote are none where its usage gives them as 0, as null, or not at all."""
        usage: dict[str, int | None] = {"input_tokens": 2, "cache_read_input_tokens": 1_000}
        writes: list[dict[str, int | None]] = [
            {"cache_creation_input_tokens": 0},
            {"cache_creation_input_tokens": None},
            {},
        ]
        for written in writes:
            message: dict[str, object] = {"id": "a", "model": "claude-fable-5-2", "usage": usage | written}
            row: dict[str, object] = {"type": "assistant", "timestamp": "2026-05-04T10:00:00Z", "message": message}
            with self.subTest(written=written):
                self.assertEqual(session.request_in(row), request(1_002, 0, ident="a"))

    def test_turns(self) -> None:
        """A turn runs from a message of Director's to the next; the rows of one request are merged; a subagent's
        row, a row without its time, a row that sent no token and the requests before the first message are left
        out."""
        lines = [
            sent("early", 10, 10),
            prompt(),
            sent("a", 50_000, 30_000, "Read"),
            sent("a", 50_000, 30_000, "Edit"),
            json.dumps({"type": "user", "message": {"content": [{"type": "tool_result"}]}}),
            notice(),
            sent("b", 80_000, 5_000),
            sent("side", 1_000, 1_000, side=True),
            sent("untimed", 1_000, 1_000, at=None),
            sent("silent", 0, 0).replace('"input_tokens": 2', '"input_tokens": 0'),
            "not a row",
            prompt(),
            prompt(),
            sent("c", 85_000, 1_000),
        ]
        first = turn(True, request(80_002, 30_000, edits=True, ident="a"), request(85_002, 5_000, ident="b"))
        second = turn(False, request(86_002, 1_000, ident="c"))
        self.assertEqual(session.turns_in(lines), [first, second])

    def test_start_after_compaction(self) -> None:
        """The first turn after a compaction is a start, its context opening under half of the last turn's end: far
        under it, or over a third of it, as where a context of 270,000 tokens is compacted to one of 96,000. A turn
        that opens at exactly half of it is no start."""
        compactions = [
            (sent("a", 400_000, 100_000), sent("b", 40_000, 50_000)),
            (sent("a", 200_000, 70_000), sent("b", 43_000, 53_000)),
        ]
        for before, after in compactions:
            lines = [prompt(), before, summary(), prompt(), after]
            self.assertEqual([found.start for found in session.turns_in(lines)], [True, True])
        halved = session.grouped([None, request(200_000, 0), None, request(100_000, 0)])
        self.assertEqual([found.start for found in halved], [True, False])

    def test_cut_character(self) -> None:
        """A transcript whose last line is cut short within a character, as while Claude Code writes it, is read, that
        line left out: the byte 0xC3 opens a character of two bytes in UTF-8."""
        cut = b'\n{"type": "user", "message": {"content": "caf\xc3'
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "own.jsonl"
            path.write_bytes("\n".join([prompt(), sent("a", 50_000, 30_000)]).encode() + cut)
            found = session.turns_at(path)
        self.assertEqual(found, [turn(True, request(80_002, 30_000, ident="a"))])

    def test_sizes(self) -> None:
        """Each size is a median over the turns, the reading a start's less a later turn's, and the growth the
        largest; turns without a start measure nothing."""
        starts = [
            turn(True, request(80_000, 30_000), request(100_000, 20_000), request(150_000, 40_000, edits=True)),
            turn(True, request(90_000, 40_000), request(140_000, 50_000), request(200_000, 9_000, edits=True)),
            turn(True, request(70_000, 20_000), request(100_000, 30_000, edits=True)),
        ]
        later = [
            turn(False, request(210_000, 4_000), request(220_000, 6_000), request(230_000, 9_000, edits=True)),
            turn(False, request(300_000, 8_000, edits=True)),
        ]
        expected = session.Sizes(start=80_000, written=30_000, reading=20_000 - 5_000, requests=3, growth=110_000)
        self.assertEqual(session.sizes_of([*starts, *later]), expected)
        self.assertIsNone(session.sizes_of(later))
        self.assertEqual(session.sizes_of(starts[:1]), session.Sizes(80_000, 30_000, 20_000, 3, 70_000))

    def test_no_reading_or_growth(self) -> None:
        """The reading is none where a start writes less before its first edit than a later turn, and the growth none
        where no turn's context grows, as where a compaction shrinks it within the turn; turns of one request each
        have one request a turn."""
        single = [
            turn(True, request(90_000, 40_000)),
            turn(True, request(80_000, 30_000)),
            turn(False, request(100_000, 5_000)),
        ]
        expected = session.Sizes(start=85_000, written=35_000, reading=0, requests=1, growth=0)
        self.assertEqual(session.sizes_of(single), expected)
        shrunk = [turn(True, request(300_000, 50_000), request(60_000, 20_000, edits=True))]
        self.assertEqual(session.sizes_of(shrunk), session.Sizes(300_000, 50_000, 0, 2, 0))

    def test_growth_before_compaction(self) -> None:
        """A turn compacted midway grew up to its largest context, not to its last."""
        compacted = turn(True, request(80_000, 30_000), request(950_000, 20_000), request(100_000, 20_000))
        self.assertEqual(session.grown(compacted), 870_000)

    def test_threshold(self) -> None:
        """The threshold is where the two sessions cost the same, by a count of each session's cost request by
        request, and it gives the figures that the proposal computed by hand."""
        for sizes, requests, model in [(SIZES, 34, FABLE), (SIZES, 10, OPUS), (SIZES, 1, FABLE), (SIZES, 200, OPUS)]:
            with self.subTest(requests=requests, model=model):
                least = session.threshold(sizes, requests, model)
                fresh = fresh_cost(sizes, requests, model)
                self.assertLess(continued_cost(least - 1_000, requests, model), fresh)
                self.assertGreater(continued_cost(least + 1_000, requests, model), fresh)
        by_hand = {(34, FABLE): 267_106, (10, FABLE): 644_160, (34, OPUS): 188_553, (10, OPUS): 377_080}
        found = {(requests, model): session.threshold(SIZES, requests, model) for requests, model in by_hand}
        self.assertEqual(list(found.values()), list(by_hand.values()))

    def test_advice(self) -> None:
        """The session continues under the usual turn's threshold, continues for a short turn alone under the short
        turn's, and yields to a fresh one over it, where no size is known, or where the window leaves no room. A
        context at a bound, a threshold or the room, is not under it."""
        self.assertEqual(session.advice(267_000, SIZES, FABLE), session.Advice.CONTINUE)
        self.assertEqual(session.advice(267_106, SIZES, FABLE), session.Advice.SHORT)
        self.assertEqual(session.advice(644_000, SIZES, FABLE), session.Advice.SHORT)
        self.assertEqual(session.advice(644_160, SIZES, FABLE), session.Advice.FRESH)
        self.assertEqual(session.advice(100_000, None, FABLE), session.Advice.FRESH)
        grown = session.Sizes(start=80_000, written=36_770, reading=30_000, requests=34, growth=800_000)
        self.assertEqual(session.advice(169_000, grown, FABLE), session.Advice.CONTINUE)
        self.assertEqual(session.advice(170_000, grown, FABLE), session.Advice.FRESH)
        few = session.Sizes(start=80_000, written=36_770, reading=30_000, requests=5, growth=100_000)
        self.assertEqual(session.advice(700_000, few, FABLE), session.Advice.CONTINUE)

    def test_sentence(self) -> None:
        """The sentence gives the time an hour later, past midnight too, and the third sentence gives none."""
        afternoon = datetime.datetime(2026, 5, 4, 14, 42, 59)
        night = datetime.datetime(2026, 5, 4, 23, 30)
        continued = "Next turn: this session until 15:42, then a fresh one."
        self.assertEqual(session.sentence(session.Advice.CONTINUE, afternoon), continued)
        short = "Next turn: a fresh session, unless it only answers a note or two before 00:30."
        self.assertEqual(session.sentence(session.Advice.SHORT, night), short)
        self.assertEqual(session.sentence(session.Advice.FRESH, night), "Next turn: a fresh session.")

    def test_models(self) -> None:
        """A model is found by the name that opens its identifier, and an unknown one is counted as UNKNOWN, with a
        notice."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(session.model_of("claude-opus-5-5[1m]"), OPUS)
            self.assertEqual(out.getvalue(), "")
            self.assertEqual(session.model_of("another-model"), session.UNKNOWN)
        self.assertIn("another-model is not among MODELS", out.getvalue())

    def test_transcripts_folder(self) -> None:
        """The transcripts' folder is among the projects of CLAUDE_CONFIG_DIR, else of ~/.claude, and is named after
        the project's path, each character but an ASCII letter or a digit replaced by a hyphen."""
        with tempfile.TemporaryDirectory() as home:
            root = pathlib.Path(home) / "A_Long.Name-2"
            kept = string.ascii_letters + string.digits
            name = "".join(character if character in kept else "-" for character in str(root.resolve()))
            with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": home}):
                configured = session.transcripts_of(root)
            with mock.patch.dict(os.environ), mock.patch.object(pathlib.Path, "home", return_value=pathlib.Path(home)):
                os.environ.pop("CLAUDE_CONFIG_DIR", None)
                default = session.transcripts_of(root)
        self.assertEqual(configured, pathlib.Path(home) / "projects" / name)
        self.assertEqual(default, pathlib.Path(home) / ".claude" / "projects" / name)

    def test_own_turns(self) -> None:
        """This session's transcript is the one that the environment names, else the newest, where the environment
        names none or a missing one; without a transcript, the session has no turn."""
        with tempfile.TemporaryDirectory() as home:
            folder = pathlib.Path(home)
            transcript(folder / "a.jsonl", began=WHEN, count=1, written=WHEN)
            transcript(folder / "b.jsonl", began=WHEN, count=1, written=WHEN - datetime.timedelta(days=1))
            with mock.patch.dict(os.environ, {session.SESSION: "b"}):
                named = firsts(session.own_turns(folder))
                os.environ[session.SESSION] = "missing"
                missing = firsts(session.own_turns(folder))
                del os.environ[session.SESSION]
                unnamed = firsts(session.own_turns(folder))
                empty = firsts(session.own_turns(folder / "none"))
        self.assertEqual([named, missing, unnamed, empty], [["b0"], ["a0"], ["a0"], []])

    def test_last_turns(self) -> None:
        """The last turns are the newest TURNS of them, whatever transcript holds them, and none that began more
        than DAYS days ago, even in a transcript that the app wrote to since."""
        now = WHEN + datetime.timedelta(hours=2)
        ages = {"new": 0, "middle": 1, "old": 2, "few": 0, "stale": session.DAYS + 1}
        with tempfile.TemporaryDirectory() as home:
            for name, age in ages.items():
                folder = pathlib.Path(home) / ("many" if name in ("new", "middle", "old") else "paused")
                folder.mkdir(exist_ok=True)
                began = WHEN - datetime.timedelta(days=age)
                written = now if name == "stale" else began + datetime.timedelta(minutes=14)
                transcript(folder / f"{name}.jsonl", began=began, count=15, written=written)
            many = firsts(session.last_turns(pathlib.Path(home) / "many", now))
            paused = firsts(session.last_turns(pathlib.Path(home) / "paused", now))
        expected = [*(f"middle{index}" for index in range(10, 15)), *(f"new{index}" for index in range(15))]
        self.assertEqual(many, expected)
        self.assertEqual(paused, [f"few{index}" for index in range(15)])

    def test_last_turns_at_bounds(self) -> None:
        """A turn that began exactly DAYS days before now is not more than DAYS days old, so it counts, and a
        transcript last written at that instant is not written before the earliest turn that could still count, so
        it is read."""
        now = WHEN + datetime.timedelta(hours=2)
        oldest = now - datetime.timedelta(days=session.DAYS)
        with tempfile.TemporaryDirectory() as home:
            transcript(pathlib.Path(home) / "later.jsonl", began=oldest, count=1, written=now)
            transcript(pathlib.Path(home) / "exactly.jsonl", began=oldest, count=1, written=oldest)
            found = firsts(session.last_turns(pathlib.Path(home), now))
        self.assertEqual(found, ["later0", "exactly0"])

    def test_transcripts_read(self) -> None:
        """The transcripts are read from the last one written back, and the reading stops at the first one written
        before the earliest turn that could still count, which is the TURNS-th last turn found once there are that
        many."""
        now = WHEN + datetime.timedelta(hours=2)
        with tempfile.TemporaryDirectory() as home:
            folder = pathlib.Path(home)
            for name, age, count in (("a", 0, session.TURNS), ("b", 1, 5), ("c", 2, 5)):
                began = WHEN - datetime.timedelta(days=age)
                written = began + datetime.timedelta(hours=1)
                transcript(folder / f"{name}.jsonl", began=began, count=count, written=written)
            with mock.patch.object(session, "turns_at", wraps=session.turns_at) as reader:
                found = firsts(session.last_turns(folder, now))
        self.assertEqual([made.args[0].stem for made in reader.call_args_list], ["a"])
        self.assertEqual(found, [f"a{index}" for index in range(session.TURNS)])

    def test_measures(self) -> None:
        """The measures printed give, in order, the tokens that the session's context window holds, the five sizes,
        the thresholds of a usual and of a short turn, the requests of a short turn, and the room left once the largest
        growth is added, under the 970,000 tokens at which Claude Code compacts; the thresholds are the figures
        computed by hand that test_threshold checks."""
        lines = session.measures(request(123_456, 0), SIZES, FABLE).split("\n")
        figures = re.findall(r"\d+(?:,\d{3})*", lines[0].partition(", on ")[0] + "".join(lines[1:]))
        expected = [123_456, 80_000, 36_770, 30_000, 34, 200_000, 267_106, 644_160, 10, 770_000]
        self.assertEqual([int(figure.replace(",", "")) for figure in figures], expected)

    def test_usage(self) -> None:
        """Given an option, the tool prints its usage, the module's docstring, and stops with the status 2."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as stop:
            session.main(["--help"])
        self.assertEqual([stop.exception.code, out.getvalue()], [2, f"{session.__doc__}\n"])

    def test_main(self) -> None:
        """Run in a session, the tool prints the sentence for this session's context alone, and, with --figures, what
        it measured in the project's transcripts before it; without a transcript, it names the folder where it looked
        and prints the third sentence."""
        at = datetime.datetime.now(datetime.UTC)
        earlier = [
            prompt(),
            sent("a", 43_230, 36_770, at=at),
            sent("b", 80_000, 30_000, at=at),
            sent("c", 110_000, 0, "Edit", at=at),
        ]
        own = [
            prompt(),
            sent("d", 43_230, 36_770, at=at),
            sent("e", 80_000, 30_000, at=at),
            sent("f", 110_000, 90_000, "Write", at=at),
        ]
        with project({}) as root:
            folder = session.transcripts_of(pathlib.Path(root))
            nothing = printed(root)
        with project({"own": own, "earlier": earlier}) as root:
            yesterday = (datetime.datetime.now() - datetime.timedelta(days=1)).timestamp()
            os.utime(session.transcripts_of(pathlib.Path(root)) / "own.jsonl", (yesterday, yesterday))
            alone = printed(root)
            lines = printed("--figures", root)
        self.assertEqual(len(alone), 1, alone)
        self.assertRegex(alone[0], r"^Next turn: this session until \d\d:\d\d, then a fresh one\.$")
        self.assertIn(str(folder), nothing[0])
        self.assertEqual(nothing[-1], "Next turn: a fresh session.")
        self.assertEqual(
            lines[0], "session.py: this session's context window holds 200,002 tokens, on claude-fable-5-2"
        )
        self.assertIn("a start of 80,002 tokens, 36,770 of them written; 30,000 of reading; 3 requests", lines[1])
        self.assertRegex(lines[-1], r"^Next turn: this session until \d\d:\d\d, then a fresh one\.$")

    def test_main_without_start(self) -> None:
        """Where the turns of the last DAYS days hold no session's start, as in a session resumed after a longer
        pause, the tool prints the third sentence, and says why with --figures."""
        now = datetime.datetime.now(datetime.UTC)
        then = now - datetime.timedelta(days=session.DAYS + 1)
        own = [prompt(), sent("a", 50_000, 30_000, at=then), prompt(), sent("b", 90_000, 1_000, at=now)]
        with project({"own": own}) as root:
            self.assertEqual(printed(root), ["Next turn: a fresh session."])
            lines = printed("--figures", root)
        self.assertIn(f"{session.DAYS} days", lines[1])
        self.assertEqual(lines[-1], "Next turn: a fresh session.")


if __name__ == "__main__":
    unittest.main()
