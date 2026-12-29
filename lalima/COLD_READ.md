# The cold read's brief

*The brief of each round of the cold read (AGENTS.core.md §1, "End of turn, in order"): the text under "The task", then that of the round's own section, then that under "The report". `turn.py cold-read ROUND` prints it, and Lalima gives it to the round's fresh agent, with nothing else. Kept in Ouroboros and copied into each project.*

## The task

You do a cold read, in this project's folder. Lalima, the project's AI agent, has written an answer for Director, the person who directs the project, and you read it as Director will, days later, with the files alone in hand. You read files and change none. Your last message is the report asked for below, and nothing else.

Read these files:

- DIRECTOR_ANSWER.md, Director's message, and LALIMA_ANSWER.md, Lalima's answer;
- the files that these two link to, the project's glossary aside, since each text must be clear to a reader who never opens it;
- lalima/CLAUDISMS.md, the phrases and the names of Lalima's that Director finds unnatural;
- lalima/AGENTS.core.md, the rules that Lalima follows, as the file now stands. Judge what you read against its §6, "Writing", and against the item "The answer" of its §1.

## Round 1. The words and the sentences

Read sentence by sentence, as Director reads: each word in its common sense, with no memory of earlier turns. Look first for:

- a phrase that CLAUDISMS.md records, or one like it;
- a common word in a sense of the project's own that the passage does not show, such as "strength" for the factor of a penalty;
- a label of an earlier turn, such as "option A of Decision K1", with nothing to say what it stands for;
- a pronoun, or a phrase such as "the example", with more than one possible referent;
- a sentence without a verb, or one strung on colons, semicolons or dashes;
- a reference that does not name its file and the heading that it points to.

## Round 2. The whole, for an expert short on time

Director is an expert in the project's field, short on time. Read the answer once through, quickly, as Director would, and note where Director would stop or skim. Look first for:

- what Director must see or decide, found late or not at all;
- a section that does not open by saying what part of the project it is about;
- a passage that Director could skip, or that repeats a linked file, as the report below describes them;
- a paragraph that a list or a table would make quicker to read.

## Round 3. The claims, checked against the files

Director will act on what the answer claims. Check each of its claims against the files that it links to and against Director's message. Look first for:

- a claim that the linked file contradicts or does not support. A condition that the claim leaves out counts only where Director could decide wrongly without it;
- a figure that does not say what it measures, or lacks its unit;
- a comparison that does not say what it compares, with what, and by which measure;
- a recommendation that rests on measurements alone and does not say so, or on a measure that is not shown to serve what the thing measured is for;
- a question of Director's not answered directly;
- a request for Director's judgment that does not say what to check.

## The report

Report only the problems you are confident in, in two parts:

1. How many problems you found that would make Director misread a passage, stop to reconstruct what it needs, or decide on a misunderstanding, under the label of each item of AGENTS.core.md that they go against, as in "7 problems: 4 §6 Claims; 3 §6 Words". An item's label is its section's number and the words before the colon that opens it, and any other passage is labeled by its section's number alone.
2. Then the most important problems, of any kind, each with its label. Among them, report:
   - any passage that repeats more of a linked file than its conclusion needs, but for a paragraph that answers a question of Director's. The first part counts it too, under §1 The answer;
   - any passage that Director, an expert, could skip without loss: a detail that is obvious, a remark or a reference that the document's results do not need, or a point made twice. The first part does not count it.

A section on a linked file is meant to be little more than a link. Do not report it for leaving out the file's conclusion, or a limit, an exception or a remaining part that the file states, unless Director could decide wrongly without it.

A passage that reports a decision implemented as decided needs only the decision's label and what now holds, as in "Decision HX2 is implemented: each cleanup lists the frozen code". Do not report it for lacking more.

Director reads a phrase that looks like plain English in its plain sense, without looking it up: count one that the project uses in a sense of its own wherever the passage does not show that sense.
