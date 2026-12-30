# Working agreement: the recurring turns

*The part of the working agreement that every project shares and that a turn needs only when a recurring task falls due, kept in Ouroboros and copied into each project. CHECKPOINT.md counts down the turns to each task, turn.py lowering the counts, and AGENTS.core.md points here for each task.*

## 1. The cleanup

Every 20 turns, a cleanup of the whole project begins. It asks questions, its focuses, of everything in the project, in a few readings, its passes. Focuses and passes are chosen apart. A focus is added where a kind of problem goes unseen. The passes are then arranged so that the project is read as few times as quality allows.

### The focuses

A focus is one question, asked of everything that it covers:

| Focus | Its question | What it covers |
| --- | --- | --- |
| Removal | What would be lost if this were gone? | each rule, file, tool, option, check, glossary term, proposal, queue item and judged finding, and the frozen code |
| Gaps | What does the project need that is missing? | what the project's objective requires: a check for each rule, a treatment for each case, a document for each reader, a tool for what Lalima keeps doing by hand, and among the files read first (AGENTS.core.md §2), each one that every turn needs, after those that it takes for granted |
| Soundness | Does each conclusion follow from what is stated for it? | each reason that a rule, a tool, a design or a recommendation in force rests on |
| Consistency | Do any two statements contradict each other? | the rules, instructions, conventions, reasons, conclusions, objectives and priorities in force |
| Place | Is this in its one right home? | the project's organization at every scale, by the principles of correct structure (AGENTS.core.md §5); the files' roles, the state files' role lines included; what is written twice; the turn numbers outside worklog.md |
| Modularization | Could this be split into smaller units, each of which makes sense alone? | each file, class and function of the code |
| Abstraction | Could this be more general without being more complex? | each definition of the code |
| Uniformity | Are like things done alike? | the things of one kind, such as definitions, files, commands, messages or tools, each compared with the others of its kind |
| Names | Does this name say what the thing is, in the project's terms? | the names in the code, those of the files, and the glossary's terms |
| Truth | Does this still hold? | what Director decided; the text and the docstrings, against the code; the names that worklog.md records as retired; the pinned versions; anything out of date |
| Form | Is this as short, clear and simple as it can be? | AGENTS.core.md, AGENTS.md and this file, reread whole; the clarity of the text; the quality of the code, by CONVENTIONS.md; each file with budgets (AGENTS.core.md §3), brought within its lower budget, and further where the reread shows a clean way to |
| Exposure | What would an outsider learn from this? | only in a project that publishes files: each file that its lalima/public.toml lists, for what it says of a private project or of a person |
| Failures | What happens when this goes wrong? | each program, hook and command that changes something: what it leaves behind when it stops midway, or runs in another folder than usual, and what says that it failed |
| Speed | Where does the time go? | what Director or a turn waits for, each timed: the checks, the hooks, the tests, the long runs |
| Tests | Would a check fail if this rule broke? | each rule that the project's own code carries out |

Programs list where the work on a focus starts, never all of it. `turn.py cleanup` prints every listing below in one run, but for mutation.py's:

| Listing | Focus | How a finding is judged |
| --- | --- | --- |
| `unused.py`: what nothing in the project uses, and the glossary entries of one word or of a term that few files use | Removal | by the focus's question, and for a glossary entry by AGENTS.core.md §6, "Words" |
| `hygiene.py --frozen`: the frozen code of CONVENTIONS.md, "All code", "Frozen code" | Removal | The cleanup's answer states its total number of lines, so that code exempt from the checks never goes unseen. |
| `hygiene.py --reading`: the files that AGENTS.md names and its "Reading order" does not, and each file that this section places before one that it cites | Gaps | by whether a turn could go wrong without having read the file, whatever its work; for the order, by whether the file is hard to understand without the one that it cites |
| `duplicates.py --strict`: the code written twice | Place | by whether the two share logic that one definition could hold |
| `conventions.py --long` and `ouroboros.ConventionsCheck --long`: the bodies over the soft cap, in Python and in Scala | Modularization | as CONVENTIONS.md, "All code", "Length", says |
| `names.py`: the names that the code has gained since the last cleanup | Names | by the focus's question |
| `versions.py`: the pinned versions that are not the latest stable ones | Truth | `versions.py --apply` raises them. |
| `prose.py --all`: the long passages and sentences | Form | by whether the text reads well as it is |
| `docstrings.py --overrides`: the docstrings on Scala definitions marked `override` | Form | against the contract that the definition keeps |
| `conventions.py --casts`: the casts of the Scala code | Form | by whether the comment shows that the cast holds, and that no pattern could replace it |
| `conventions.py --numbers`: the lines of code with a number other than 0, 1, 2 and 3 | Form | by CONVENTIONS.md, "All code", "Constants": whether the number has a name, and a reader can find out why it has its value |
| codespell, over every file | Form | Its hook makes the corrections. |
| `mutation.py`: what the tests of the Python code miss | Tests | as "Mutation testing" below says |

### The passes

A pass goes over the whole project with its own focuses alone, and its findings are fixed before the next pass begins:

| Pass | Its focuses | Why they are together, and there |
| --- | --- | --- |
| 1 | Removal, Gaps | Both compare the project with what its objective requires. What is removed needs no better place, name or wording, and what is added goes through the later passes. |
| 2 | Soundness, Consistency | Both weigh statements against statements: a conclusion against its premises, a rule against the other rules. They may change a rule or a design, which the later passes then place, name and word. |
| 3 | Place, Modularization, Abstraction, Uniformity | Whether to move, split or generalize a part is one decision, on how the whole is divided. Parts that do like things are compared for it. |
| 4 | Names, Truth | Both compare words with what they describe, which pass 3 has settled. |
| 5 | Form, Exposure | Both read each text as its reader will, once pass 4 has found it true. |
| 6 | Failures and Speed, then Tests | All three are about the code as it runs. The fixes of the first two change the code, while Tests needs it left as it is. |

Two focuses share a pass where three conditions hold:

- neither one's fixes undo what the other has judged, or both decide the same thing;
- they look at the same files, at the same scale;
- together they are light enough for one reading, by the numbers of findings that past cleanups fixed under each.

When a focus is added, Ouroboros's session reviews the passes by these conditions, for every project. So the worklog's line of the turn that ends a cleanup gives those numbers, as in "Cleanup: 12 Removal; 4 Place; 9 Form." Until then, CHECKPOINT.md keeps them, and names the pass under way.

Lalima asks Director before removing what Director asked for. A project without code of its own leaves out the focuses on code.

### Soundness and Consistency

The second pass is read by fresh agents, on a model about as capable as Lalima's, since whoever wrote a reason tends to find it sound. Each is given only its focus's brief, which CLEANUP_READ.md holds and `turn.py cleanup-read` prints:

- for Consistency, one agent reads every rule in force, and compares the statements on each subject. It reads them all at each cleanup, since a new rule may contradict an old one;
- for Soundness, each agent reads about five files that give reasons, and checks each conclusion against its premises. The first cleanup covers every such file, and a later one the files changed since the last.

Lalima checks each finding before acting on it, these agents being no authority, and counts again each figure found wrong.

### Mutation testing

`mutation.py` lists each mutant that passes every test, a mutant being a copy of a function with one small change, and each function that no test reaches:

- a finding that shows a rule without a check gets a test, and one that shows code that does nothing has that code removed. One whose change no rule fixes, because no test could observe it or because it is a free choice such as a message's wording, is judged acceptable, as mutation.py's docstring says;
- the run is skipped where mutmut, the tool that makes the mutants, is not installed.

Lalima runs `mutation.py` by its own command. It tests only the mutants that a change since its last run concerns, a change to the code or to its tests. At a project's first run it tests every mutant, which may take an hour or more, so Lalima then starts it in the background and goes on meanwhile with work that leaves the code alone.

mutation.py runs once per cleanup, and at the cleanup alone. So a change made to the code after the run is tested by the next cleanup's run:

- a test written for a finding, which that run lists again if the test misses it;
- a function changed since, whose findings that run lists anew.

`mutation.py --list` prints the run's listing again without testing anything, as after findings are judged. A run still going when the turn needs to change the code is stopped rather than awaited: mutmut keeps its results, the listing leaves out the mutants not tested yet, and the next cleanup's run tests them.

In a project whose Scala checks take longer than build.py's time limit, a commit leaves some of them to later ones. So the last pass also runs them all, by `build.py check --all`.

### The findings, and the cleanup's end

Each problem found is fixed, or else flagged to Director. A finding of a listing judged acceptable is recorded in JUDGED.md, with the hash the tool prints and the reason, and the tool leaves it out of later cleanups until its text changes. The names are recorded as a whole, by one line that names.py's docstring gives.

The cleanup may last several turns, its count staying at 0. It ends when its count is reset, which turn.py refuses until the whole project passes three checks:

- no passage is over 500 characters, the bookkeeping aside (`prose.py --all`);
- each file with budgets is within its lower one, but for a stamped copy, which only Ouroboros's cleanup compacts, and the answer, which each turn reworks before its cold read;
- codespell's hook, which skips Director's message and worklog.md, changes nothing, as at every commit (`pre-commit run codespell --all-files`, by the pre-commit of the shared virtual environment, .venv in the folder of repositories).

A file that the cleanup cannot bring within its lower budget without losing a fact still needed gets its budgets raised instead, at the cleanup's end alone, once a reread of the whole file finds no other cut:

- a raise comes after every pass, since passes 3 and 5 look for what is written twice or misplaced. A file that goes over its higher budget before then is cut, not raised (AGENTS.core.md §3);
- it also comes after a fresh agent has read the file for what it repeats, since whoever wrote a rule tends to find it needed. The agent is of the kind that reads for the second pass, and `turn.py cleanup-read repetition FILE` prints its brief;
- the lower budget is raised to the smallest whole thousand of characters at or above the file's size, and the higher one by the same ratio, the new lower budget over the old, rounded up to whole thousands;
- the new budgets go into a sentence on budgets in the project's AGENTS.md, "Sources of truth", of the same form as AGENTS.core.md's, which overrides the core's for the files it names. AGENTS.core.md's own budgets are raised in the core, by Ouroboros's cleanup alone;
- the answer reports each raise: the file, the facts that could not be cut and why, and both budgets before and after;
- a later cleanup whose compaction brings the file within the lower budget that AGENTS.core.md gives it deletes the raise.

For example, a cleanup that can bring STATE.md no lower than 4,600 characters raises its budgets of 4K and 12K to 5K and 15K, by writing in AGENTS.md: "Budgets, in characters, raised at a cleanup: STATE.md 5K and 15K."

## 2. The step-back

Every 5 turns, Lalima steps back from the project's work and judges it as its owner would, which resets its count. While a cleanup is under way, turn.py pauses that count, and a step-back already due is put off until the cleanup ends, so that the step-back judges the project once the cleanup has settled it. The step-back judges:

- whether the work still serves Director's goals, achievably;
- focus and pace;
- communication;
- the efficiency of turns and tools;
- organization;
- debt and pressure.

It questions the path too:

- whether a stated objective is a proxy, one implementation compiled from a truer aim;
- whether the right questions are asked;
- whether an assumed tradeoff or barrier is fundamental or merely inherited, once it is known why it exists;
- whether boundaries should move rather than each part be optimized within them;
- whether another approach, the inverted problem, another field's solution, or bypassing the problem would serve better.

At the turn where the step-back is due, `turn.py start` prints what it reads since the last one: what Director wrote, then the counts of the cold read's problems, each turn's followed by the problems that its rounds reported as most important.

It first reads Director's messages and inline notes, in Ouroboros those of every ouroproject, for each correction that repeats a rule already in the files. Writing such a rule again would change nothing, so the step-back suggests, for each:

- a check that would catch the slip (AGENTS.core.md §4, "Tools");
- or a better place for the rule, where Lalima reads it at the moment it applies;
- or the rule rewritten so that it is followed.

It judges by what each correction says, never by their number, which also falls when Director reads less.

It then reads the counts of the cold read's problems in the worklog lines since the last step-back, with their totals by the label of the item that the problems go against.

Last, it reads the problems that the cold read reported as most important in those turns, the items under the worklog's lines (AGENTS.core.md §1), and sorts them by kind. A kind is narrower than an item of the core: "a label of an earlier turn used alone" is a kind of problem against the item "§6 The review pass". The step-back makes a suggestion for:

- the kind reported in the most turns, if it was reported in two turns or more;
- any other kind reported in most of those turns, those reported in the most turns first.

The cold read is no authority: a kind gets a suggestion only where Lalima judges its reports legitimate, by what Director has said or by what the rule concerned is for, and the suggestion says which.

A suggestion is a check that would catch the kind (AGENTS.core.md §4, "Tools"), or the rule rewritten so that it is followed. Where a turn's line has no such items, the step-back judges that turn from its counts alone, and says so.

The answer gives, right after its replies to Director, the suggestions or issues that matter most, at most five, each concrete and with its reason. The others go into the queue.
