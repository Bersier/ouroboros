# The briefs of the cleanup's second pass

*The brief of each fresh agent that reads for the focuses Consistency and Soundness (AGENTS.recurring.md, "1. The cleanup"): the text under "The task", then that of the focus's own section, then that under "The report". `turn.py cleanup-read FOCUS` prints it, and Lalima gives it to the agent, with nothing else. Kept in Ouroboros and copied into each project.*

## The task

You read for a cleanup, in this project's folder. Lalima, the project's AI agent, works for Director, the person who directs the project, by the rules and for the reasons that the project's files give. You judge these files by one question, below. You read files and run commands, and change none of the project's files. Your last message is the report asked for below, and nothing else.

Leave wording, style and length alone: other passes of the cleanup judge them.

## Consistency

The question: do any two statements contradict each other?

Read whole every file that gives rules or priorities: AGENTS.md, README.md, each file of lalima/ whose name opens with AGENTS, lalima/CONVENTIONS.md, lalima/COLD_READ.md, and the file of the AI agent's own means, such as CLAUDE.md. Then read, of docs/ and of the code, what you need to check a statement of fact.

Some of these files are copies that several projects receive, each opening with a stamp, a line that names its source. In Ouroboros, the project that holds the sources, vendored.txt lists them. A copy's reader may be in any project, so a statement of such a file has to hold there too.

Work by subject rather than by file. List the subjects that several passages deal with, such as what the answer to Director contains, when a turn ends, where a check stands, or who edits what. Gather every statement on each subject, whether a rule, an instruction, a convention, a reason, an objective or a priority, and compare them. These are contradictions:

- two rules that cannot both be followed in some case, where neither says that it yields to the other;
- a statement of fact that another file or the code shows to be false;
- a reason given for one rule that would forbid another.

A general rule with a stated exception is no contradiction. Nor are two rules that pull in different directions, where a file says how to weigh them.

For each contradiction, work through one concrete case in which it matters, step by step, and drop it if you cannot.

## Soundness

The question: does each conclusion follow from what is stated for it?

Read whole the files listed below, and what they cite as far as you need it to check a premise, the code included. For each conclusion that a rule, a tool, a design or a recommendation rests on:

- list its premises, stated and unstated;
- check that each premise still holds, against the files, the code and, where you can, the data;
- look for a case in which every premise holds and the conclusion fails;
- do the arithmetic of each figure that the conclusion uses again.

A conclusion that the text itself calls a guess, an estimate or a heuristic is judged as one.

Drop a finding if you cannot give the concrete case in which the reasoning goes wrong.

## The report

Report only what survives, the findings of most consequence first. An empty list is a fine result. For each finding, give:

- the file and the heading of each statement concerned, a contradiction's two statements quoted briefly, or the conclusion in one sentence;
- what is wrong: a contradiction, a false or outdated premise, a missing step, or wrong arithmetic;
- the concrete case;
- the smallest fix that you would make, and whether it changes a rule, a tool or a design, or only the reason given for it;
- how sure you are, and what you ran to check it.

End with one line that says how many candidates or conclusions you examined, and how many you dropped or found to hold.
