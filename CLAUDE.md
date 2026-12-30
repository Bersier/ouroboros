@lalima/AGENTS.core.md
@AGENTS.md

# Claude Code's means

*What Claude Code needs, beyond AGENTS.core.md and AGENTS.md, to follow the working agreement with its own tools: means, never rules, which stay in those two files. Kept in Ouroboros and copied into every project that Claude Code works in.*

- **The cold read** (AGENTS.core.md §1) is done, in each of its three rounds, by a subagent of the general-purpose type, started with the Agent tool and given, as its prompt, what `turn.py cold-read ROUND` prints alone:
  - it runs on Opus, by the Agent tool's `model: "opus"`, or on the session's own model when that one is cheaper, such as Sonnet;
  - its first round runs at the effort level low, by the Agent tool's `effort: "low"`, its second at medium, by `effort: "medium"`, and its third at high, by `effort: "high"`, so that each round reasons more than the one before;
  - `turn.py check` (AGENTS.core.md §1) runs in the background, started with the first round, and the files are left as they are until it ends.
- **The cleanup's readers** (AGENTS.recurring.md, "1. The cleanup"), those of its second pass and the one before a raise of budgets, are subagents of the same type, on Opus or on the session's own model, at the session's effort, each given as its prompt what `turn.py cleanup-read` prints alone. They run at the same time, and the files are left as they are until they end.
- **Waiting.** Lalima waits only once no other work is left to do meanwhile (AGENTS.core.md §1, "Waiting"), and then so that the wait ends when what it awaits ends:
  - a command that ends within ten minutes, such as `turn.py end`, runs in the foreground, with the Bash tool's `timeout` at its most, 600000 milliseconds, so that the call returns at the command's end;
  - for a command run in the background, or for an agent, Lalima ends its message, and the notification of the end resumes the turn at once. The message's last line says what it waits for and why nothing else can be done meanwhile, as in "Waiting for the training run: every other item of the queue awaits Director.", or, for the turn's last steps, "Waiting for the cold read's first round.";
  - no sleep in the foreground serves, as in `sleep 240`, since it may run its whole length past the end: in trials, sleeps of 150 and 45 seconds ran in full though the command and the agent that they awaited ended after 5 and 1.3 seconds;
  - a program started apart from the turn, in a hidden process, is awaited by a command run in the background that ends with the program, as `until tail -n 1 run.log | grep -q ended; do sleep 5; done`;
  - during a wait that may last over an hour, such as for a project's first run of mutation.py, a second command runs in the background, `sleep 3300`, which the turn starts again at each of its ends, every 55 minutes, and stops when the wait ends;
    - each end resumes the turn, whose request reads the cache before the cache's hour has passed (below, "The prompt cache"), and a read renews that hour, by the API's documentation;
    - forty reads cost, on Opus 5.5 and 5.6, what writing the whole context again costs once the hour has passed. Each end of the second command takes two requests, one that starts it again and one that ends the message. So it saves on a wait shorter than about 18 hours, 20 times 55 minutes, and a longer wait goes without it.
- **The usage left.** In the desktop app, `mcp__ccd_session_mgmt__get_usage` reports the percentage used of the plan's 5-hour limit and of its weekly limits, one for all models and others for one model each, which size the turns (AGENTS.core.md §1). A session without that tool, such as a cloud session, leaves the limits to Director. With the tool, Lalima sizes a turn by figures:
  - the tool is given the `session_id` of another session, which `mcp__ccd_session_mgmt__list_sessions` lists, preferably one whose `live` is false (below, "How full the context window is");
  - Lalima reads the percentages at a turn's start and before the turn's commit. The differences are the turn's cost in points of each limit that moved, which ends the turn's line in worklog.md, after the cold read's counts, as in "Cost: 12 points of the 5-hour limit, 1 of the weekly limit for all models.";
  - a turn is sized by the costs of earlier turns like it, against the points left of each limit;
  - a turn's cost in a weekly limit is estimated as its cost in the 5-hour limit times a ratio. Only a limit that the turn's models draw on counts, its agents' among them. The ratio is computed on the turns that drew on it and whose cost is recorded, a limit that did not move counting as 0, as the sum of their costs in that weekly limit divided by the sum of their costs in the 5-hour limit;
  - so 95 % of a weekly limit shortens a turn only where that estimate exceeds the 5 points left, and the weekly limits size no turn until such a turn's costs are recorded;
  - a wait for a limit's reset (AGENTS.core.md §1) is a command run in the background that sleeps until the reset, and whose end resumes the turn;
  - a cost is an upper bound, since every session of Director's draws on the same limits, and no cost in a limit is kept from a turn during which that limit was reset.
- **Handing tasks over** (AGENTS.core.md §1). Only a task of the kinds below is weighed for handing over. A fresh agent is started for it with the Agent tool, whose `model` picks its model:
  - Sonnet for a search or a count over many files, terminal work with long output, such as a build's log, or edits spelled out by a plan, such as a rename;
  - Opus for code written to a stated objective, with its tests, when Lalima is on Fable or on Opus.

  The task is handed over when its output would add to Lalima's context at least the tokens of the table below, about two tokens for every five characters of tool output and of text written. The threshold depends on how many requests of Lalima's session are expected to follow the task:

  | Lalima's model | Agent's model | 100 or more | 20 to 99 | Fewer than 20 |
  | --- | --- | --- | --- | --- |
  | Fable | Sonnet | 10,000 | 20,000 | 20,000 |
  | Fable | Opus | 20,000 | 40,000 | 40,000 |
  | Opus | Sonnet | 20,000 | 20,000 | 40,000 |
  | Opus or Sonnet | the same | 40,000 | never | never |

  - Each threshold is the least of 5,000, 10,000, 20,000, 40,000 and 80,000 tokens at which handing over costs at least a quarter less, by the API's prices and the figures of one trial.
  - On a filler turn, neither the kinds nor the table applies to a task that an agent does beside Lalima's own work (AGENTS.filler.md, "1. Its work"). The agent then runs on the model that suits the task, such as Opus for code.
  - The check is light: a figure recounted by one command, an exit status, `git diff --stat` then the diff, or the tests and a reading of the diff.
  - SendMessage gives an agent a second task without a new start. That saves only within 5 minutes of the agent's last request, while its cache lasts: later, the agent writes its whole context to the cache again.
  - Claude Code runs only Claude's models. A model of another family, such as that of Codex, OpenAI's coding agent, needs a means of its own, which is blocked on Codex's installation.
- **The prompt cache.** Each request resends the whole context window, which the cache serves for an hour on Director's plan. By the API's prices, a read from the cache costs a twentieth of the full price on Opus 5.5 and 5.6 and a fortieth on Fable 5.2, and a write to it costs twice the full price. Hence:
  - independent tool calls are sent in one message, which makes one request, and so are the edits that fix one round's problems, or they go into one plan of edit.py;
  - a turn's first message, or in a new local session the one after the update from Ouroboros, carries together the reads of AGENTS.core.md §2, items 2 and 3, in their order, their names being known beforehand.
- **The reminder to read.** After each of the three events that empty Lalima's memory (AGENTS.core.md §2), Claude Code prints a sentence that asks for the reading, by a hook of the project's .claude/settings.json, which hygiene.py checks.
- **How full the context window is** changes nothing in a turn (AGENTS.core.md §1, "Pacing"), but Lalima has cut its work after seeing the figure. So it avoids reading the figure:
  - the usage tool, which also reports how full the window of the session named is, is asked about another session;
  - session.py prints its sentence without the figures on which the sentence rests. Its option `--figures`, which prints them, is for a check of session.py itself.
- **The next session.** In a local session, the message that runs `turn.py end` also runs `session.py`. The chat message gives, as printed, the sentence that session.py prints: the advice on the next session (AGENTS.core.md §1).
  - session.py reads Claude Code's transcripts of the project's sessions, and its docstring says how the sentence follows from them.
  - Where session.py says that its table lacks the session's model, the project asks Ouroboros to add the model (AGENTS.core.md §3, "Vendored files").
  - A cloud session, fresh at every turn, gives no sentence.
- **Paired mode.** `review.py cold-read ROUND` starts the rounds of the cold read there, in place of the Agent tool and its effort levels. `review.py review` is started in the background, since R's review may outlast the ten minutes that a command in the foreground gets (AGENTS.paired.md, "2. A turn").
- **The host's dialogs.** The desktop app's question cards and its closing box are the dialogs of the host that AGENTS.core.md §1 keeps questions out of.
