# Glossary of the working agreement

*The terms of the working agreement and of the shared tools, which every project uses, each with its meaning and the place that develops it, then, in a section of their own, the terms of Claude Code that its means use; kept in Ouroboros and copied into each project. A project's own terms are in its docs/glossary.md. Where Director has named a thing, Director's word is the term.*

## Terms of the working agreement and the shared tools

### core

The part of the working agreement that every project shares, AGENTS.core.md.

### Claudism

A phrase of Lalima's that reads as unnatural English to Director, often a common verb used in a sense it does not have; CLAUDISMS.md records each one found (AGENTS.core.md §6).

### shared file

A file of Ouroboros that projects receive a copy of, such as this one, listed in Ouroboros's vendored.txt (AGENTS.core.md §3, "Vendored files").

### group

A named set of shared files, which a project receives whole: core, claude and scala (Ouroboros's README.md, "Copying the shared files into a project").

### agent group

A group of shared files for one AI agent, such as claude, with its entry file, which gives the agent's means, so that the core assumes no particular agent (Ouroboros's README.md, "What Ouroboros is").

### means of an agent

How one AI agent follows the working agreement with its own tools, such as how it starts a fresh agent or reads the usage left, as opposed to a rule, which binds every agent (Ouroboros's README.md, "What Ouroboros is").

### fresh agent

An agent started for one task, knowing only the files and the brief it is given, such as the cold read's; an agent group says how its agent starts one (AGENTS.core.md §1).

### handing a task over

Giving a well-defined task to another agent, on a cheaper model where Lalima can run one, under the four conditions of the core's rule, and checking the result (AGENTS.core.md §1, "Handing tasks over").

### sentence on the next session

The sentence of advice that follows the chat message's pointer at a turn's end, on the session in which Director starts the next turn: the turn's own session, until a time given, or a fresh one. An agent group may give a tool that prints it (AGENTS.core.md §1).

### copy

A project's copy of a shared file, which starts with a stamp and is never edited in the project (AGENTS.core.md §3).

### stamp

The first line of a copy: a comment naming its source in Ouroboros and the SHA-256 of the rest of the copy, which hygiene.py checks (Ouroboros's README.md, "Copying the shared files into a project").

### ouroproject

A project that receives its files from Ouroboros: one that holds an ouroboros.txt, which `ouroboros.Sync update` keeps current, as the project's sessions run it at their start (Ouroboros's README.md, "What Ouroboros is").

### instruction for an ouroproject

A request that Ouroboros's session leaves for an ouroproject's Lalima, for work in the project's own files that a change in Ouroboros calls for. It is an item of Ouroboros's CHECKPOINT.md. The project's `turn.py start` prints it, and it is deleted when the project asks (AGENTS.core.md §3).

### folder of repositories

Director's folder that holds Ouroboros and the ouroprojects, each in a folder of its own, and the virtual environment that the projects share, .venv. A public ouroproject's folder holds its two repositories (common.py's `repositories`).

### public ouroproject

An ouroproject whose results Director publishes in a public repository, while its machinery and its discussions stay in a private one (public.py's docstring; Ouroboros's README.md, "Setting up a public ouroproject").

Its folder, the project's folder, in the folder of repositories, holds both: the private repository, an ordinary ouroproject in which the sessions work, and the public one, which holds the files of the public list alone.

### public list

The glob patterns, in a public ouroproject's lalima/public.toml, of the files that its public repository receives. hygiene.py refuses a list that publishes a private file, such as Lalima's bookkeeping, and a listed file's link to a file off the list (public.py's docstring).

### private word

A word that nothing public may contain, such as the name of a private project. A public ouroproject lists its own in lalima/public.toml. hygiene.py refuses one in a file of the public list, and the export refuses one in its message (public.py's docstring).

### export, import

The export makes a public ouroproject's public repository hold exactly the listed files of the private repository's last commit, each copy without its stamp and each file without Director's notes, in a commit of its own, which `turn.py end` makes. A commit of the private repository records it, so that nothing public shows that a private repository exists.

The import applies to the private repository the commits made in the public one since, such as an outside contributor's (public.py's docstring).

### JUDGED.md

A project's record of the findings of `prose.py --all`, `duplicates.py --strict`, `docstrings.py --overrides`, `conventions.py --casts`, `--long` and `--numbers`, `ouroboros.ConventionsCheck --long` and `mutation.py` that a cleanup judged acceptable, by a hash of each finding's text; the tools leave them out until the text changes.

A mutant's text is its function's, followed by the mutant. One more line, of names.py, names the commit whose names a cleanup judged (AGENTS.recurring.md, "1. The cleanup").

### open-questions.md

A project's index of everything open in it, at its root: per question, or per group of related questions, a short entry. Where another file develops the question and says what stands meanwhile, the entry is only a reference to that place; otherwise it says what is open and what stands meanwhile (AGENTS.core.md §3).

### turn

The unit of the work: Director's message in DIRECTOR_ANSWER.md, then Lalima's work, answer and commit (AGENTS.core.md §1).

### session

A conversation of the agent, in which Director starts turns; a fresh session starts with a context window that holds none of an earlier session's messages (AGENTS.core.md §1, "End of turn").

### context window

What the model receives at each request of a session: the instructions that the agent's program gives it, the tools' definitions, the session's messages and the results of its tool calls, the files read among them. Each model limits how much it holds.

### request

One exchange with the model, which carries one or more tool calls and sends the session's whole context window again. Where the agent's program keeps a cache of the context window, most of it comes from the cache.

### compaction of a context window

The replacement of the messages of a session's context window by a summary that the model writes, after which the session continues with a context window about as full as a fresh session's. It is another thing than the compaction of a file's text, as at a cleanup (AGENTS.core.md §2).

### takeover

A fresh Lalima's start on a project, from the project's files alone, as in a new session. Each turn may be one, so every turn reads, before working, CHECKPOINT.md, STATE.md, open-questions.md, the two answer files, and the files of its work (AGENTS.core.md §2).

### filler turn

Director's notion: a turn that Lalima runs while Director is away, which Director starts without a new message, after a message allowing such turns. It gets as much done as possible, from the queue's items that need nothing from Director, then by working ahead (AGENTS.core.md §1).

### work ahead

What a filler turn does once every item of the queue awaits Director: the work that Lalima judges most likely to be useful, such as:

- reading sources, noted in references/;
- exploring a question, or developing supporting theory, in lalima/notes/;
- reviewing the project's contents in depth;
- holding the step-back or the cleanup early.

Nothing confirmed rests on it before Director has agreed to it (AGENTS.core.md §1). In a project with an independent design, the independent design takes its place (AGENTS.independent.md, "2. The terms").

### independent design

Director's term: a version of the project's main design that Lalima develops on its own, unreviewed by Director, beside the work with Director, once Director has started one in the project.

It advances in filler turns and while a run is awaited, and Director decides at each milestone whether it goes on (AGENTS.independent.md).

### lalima/

The folder, at a project's root, of the agent's files: the working agreement's shared files and Lalima's bookkeeping, CHECKPOINT.md and worklog.md among them.

At the root stay the files that an agent reads at its start, AGENTS.md and the entry file of its agent group, and those of Director's: the answers and open-questions.md, which Director reads or writes at each turn, and this glossary, in which Director looks terms up (AGENTS.core.md §3).

### lalima/notes/

A project's folder of Lalima's scratchpad: notes free in form, from any turn, on what is not ready for the documentation, such as a half-formed idea; the folder is made with its first note. The notes are no source of truth, and Director does not read them (AGENTS.core.md §3).

### cold read

The reread, at the end of a turn, of the answer and the files it links to, as Director would read them, in three rounds, each by a fresh agent given only its round's brief. Each round has its own focus: the words and the sentences, then the whole as an expert short on time reads it, then the claims checked against the files.

It counts the problems that would make Director misread, stop to reconstruct what a passage needs, or decide on a misunderstanding, and the passages that repeat a linked file, and reports the most important of any kind. It is no authority: Lalima fixes the problems that it deems legitimate (AGENTS.core.md §1; lalima/COLD_READ.md holds the brief).

### round of the cold read

One of the cold read's three rounds: a fresh agent's reread, after which Lalima fixes the problems it reports, each round reading the fixes of the round before. Unlike a round of review, it involves no reviewer agent (AGENTS.core.md §1).

### label of an item

The name under which the cold read counts the problems that go against an item of AGENTS.core.md: the item's section's number and the words before the colon that opens it, as "§6 Claims" (lalima/COLD_READ.md, "The report").

### queued question

Director's term: a question that needs Director's ruling and waits in open-questions.md, "Queued for a later answer", so that each answer asks Director few questions (AGENTS.core.md §4, "Surface puzzles promptly").

### paired mode

A mode, switched on at Director's word, in which two agents share a project's turns, the main Lalima doing the work and a reviewer improving it (AGENTS.paired.md).

### M, R

In paired mode, M is the main Lalima, who does the turn's work, and R the reviewer, who improves it; both are Lalima (AGENTS.paired.md, "1. The two agents").

### sub-turn

One agent's part of a turn in paired mode, ending in a commit: M's work, R's review, or M's reply (AGENTS.paired.md, "2. A turn").

### round of review

R's review and M's reply to it; a reply that writes new material starts another (AGENTS.paired.md, "2. A turn").

### comment

An inline remark of M's or R's to the other, signed in its opening mark, `<M|` or `<R|`, unlike Director's notes (AGENTS.paired.md, "4. Comments").

### flag

A comment that raises an issue its writer, the reviewing agent, does not resolve, such as R's on a change of meaning it is unsure of (AGENTS.paired.md, "1. The two agents").

### dismissal

The judgment, by the agent that answers a flag, that the flag is spurious, with its reason, recorded in REVIEW.md (AGENTS.paired.md, "5. REVIEW.md and the reply").

### cleanup

The review and compaction of the whole project, from its rules and its text to its code and its tests, begun every 20 turns and lasting several turns if need be.

It asks questions, its focuses, in a few readings of the project, its passes. turn.py refuses to end it until the whole project passes prose.py's limit and codespell, and each budgeted file but a stamped copy is within its lower budget (AGENTS.recurring.md, "1. The cleanup").

A lower budget that the cleanup cannot meet without loss is raised instead.

### focus of the cleanup

One question that the cleanup asks of everything that the question covers, such as "What would be lost if this were gone?", the focus Removal (AGENTS.recurring.md, "1. The cleanup").

### pass of the cleanup

One reading of the whole project, with one focus or a few that go well together. A pass's findings are fixed before the next pass begins (AGENTS.recurring.md, "1. The cleanup").

### step-back

The review, every 5 turns, its count paused during a cleanup, in which Lalima judges the project's work and its path as its owner would (AGENTS.recurring.md, "2. The step-back").

### review pass

Lalima's reread, at the end of a turn, of every passage the turn touched, against the rules of writing, before the cold read (AGENTS.core.md §1 and §6).

### passage

A paragraph or a list item of a Markdown file, an item without the items nested in it, as prose.py measures it (prose.py's docstring).

### record

A file that a project keeps as it is: text written elsewhere, such as the transcript of a conversation, or frozen code, such as the code that a port is to replace (CONVENTIONS.md, "All code", "Frozen code").

The project lists its records in its pyproject.toml, by glob patterns. prose.py, docstrings.py, conventions.py and duplicates.py do not read them, and hygiene.py requires no role line of them (common.py's `records`).

### frozen code

Code that a project keeps as it is, as a record, such as the code that a port is to replace and the tests of it that do not change. docstrings.py, conventions.py and duplicates.py do not read it. hygiene.py refuses a change to it that adds a line, and an import of it by a Python file that is neither a test nor frozen code (CONVENTIONS.md, "All code", "Frozen code").

### role line

The italic line under a Markdown file's title that states the file's role (AGENTS.core.md §3), which hygiene.py requires of every Markdown file but a few that its docstring names. `ouroboros.Sync update` writes a template's new role line into a project's file that kept the old one.

### pin

A version written exactly into a file, such as ruff's in the hooks, which versions.py brings up to date (versions.py's docstring).

### mutant

A copy of a function with one small change, such as a `<` turned into `<=`, which a mutation-testing tool, such as mutmut, makes and runs the tests on.

A mutant that some test reaches, and that passes every test reaching it, survives, and points to a rule without a check, to code that does nothing, or to a change of what no rule fixes, such as a message's wording.

mutation.py lists the survivors, and the functions that no test reaches, at each cleanup (mutation.py's docstring).

### free choice

What the code chooses where no rule fixes it, such as a message's wording, which only a person reads, or a value whose neighbors serve as well.

A surviving mutant that changes only a free choice is judged acceptable at a cleanup, since a test that caught it would only restate the code (mutation.py's docstring).

### model, in a test

A second program written to be plainly right, which the test compares with the code, often on random inputs (CONVENTIONS.md, "All code", "Tests").

### unsettled mutant

A mutant whose result from mutmut says neither that its tests passed nor that one failed, as after a run that was stopped while its tests ran. mutation.py has mutmut test it again by name, and lists it as a finding if it stays unsettled (mutation.py's docstring).

A mutant without a result, which a stopped run had not reached, is not unsettled but not tested yet: it is no finding, and the next run tests it.

### UTF-8 mode

Python's setting by which a program reads and writes text in UTF-8 wherever a call names no encoding. It is on from Python 3.15 unless a run turns it off, as `PYTHONUTF8=0` does. The Python tools rely on it, and common.py stops a run that turns it off (CONVENTIONS.md, "Python", "Encodings").

### hard cap, soft cap

Two limits on one measure of size: a hard cap refuses what exceeds it at every commit, and a soft cap lists what exceeds it at a cleanup, to be judged once (CONVENTIONS.md, "All code", "Length").

### rule on pattern matches

Director's rule that each case of a pattern match is measured as a body of its own, its lines counting in no enclosing body (CONVENTIONS.md, "All code", "Length").

### logical line

A statement of a body, counted once however many lines it spans, the name being taken from Python. Python's own logical lines differ in details: a docstring is one, for instance, whereas it does not count in a body's length. A body's logical lines, counted at every depth, measure its length, which two caps limit (CONVENTIONS.md, "All code", "Length").

### repeated run of code

A run of consecutive lines of code that occurs a second time, which duplicates.py reports by either of two measures: the measure in tokens, from 40 words and marks, and the measure in lines, from three lines of code, some lines being left out, such as closing brackets alone (CONVENTIONS.md, "All code", "Written once").

### head of a definition

The line that gives a definition's name, its parameters and its type, its body following on the lines below, such as `override protected def declaredFieldAcceptances: Map[String, FieldAcceptance] =` (CONVENTIONS.md, "All code", "Written once").

## Claude Code's terms

The terms below serve where Claude Code works: its means, in CLAUDE.md, and session.py use them. The entries above hold for any agent.

### threshold for continuing a session

The number of tokens in a session's context window under which continuing the session within the cache's hour costs less than starting a fresh one. It depends on the project, the model and the requests of the next turn, and session.py computes it at each turn's end, for a usual turn and for a short one (session.py's docstring).

### start of a session

In session.py's measures, a session's first turn, or its first turn after a compaction, at which the session's context window is written anew (session.py's docstring).

### prompt cache

Claude Code's store of what a session last sent to the model, from which the next request reads most of the context window, at a fraction of the full price. On Director's plan, it keeps a session's context window for an hour after the session's last request (CLAUDE.md, "The prompt cache").

### 5-hour limit, weekly limit

The two kinds of limit that Claude Code's plan sets on the usage: one for each period of 5 hours, which Director also calls the 5-hour session, and others for each week, one for all models and one for each model that has its own (CLAUDE.md, "The usage left").

### effort level

Claude Code's setting of how much a model reasons before it answers: low, medium, high, extra high or max. The cold read's three rounds run at low, medium and high, in that order (CLAUDE.md, "The cold read").
