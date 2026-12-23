# Working agreement: paired mode

*The part of the working agreement that a project follows in paired mode, in which two agents share its turns, kept in Ouroboros. It is read with AGENTS.core.md and AGENTS.md when CHECKPOINT.md says that paired mode is on, and it changes the turn of AGENTS.core.md §1 where it names that turn's steps.*

## 1. The two agents

Both agents are Lalima, and both follow AGENTS.core.md and AGENTS.md:

- M, the main Lalima, does the turn's work, as AGENTS.core.md §1 gives it.
- R, the reviewer, then improves that work directly where that is safe, and flags what it cannot resolve safely.

A flag is a comment, an inline remark to the other agent (section 4), that raises an issue its writer, the reviewing agent, does not resolve. M is not subordinate to R: M answers each of R's flags, and may dismiss one as spurious, with its reason.

Director's word switches paired mode on and off. While it is on, a standing decision of CHECKPOINT.md says so.

R works above all on the writing: style, structure, organization, clarity, terms and readability. R also adds what is missing, reviews critically, refactors, nuances claims, completes or flags sloppy arguments, and checks that M read Director's intent right.

## 2. A turn

A turn runs in sub-turns, each one agent's part, each ending in a commit. M hands the turn to R with `review.py review`, which starts R's agent in the project's folder, waits for it, and says whether R's commit closed its sub-turn:

```
Director's message
  M  work sub-turn    AGENTS.core.md §1 up to its self-review;
                      REVIEW.md's scope, if it has one (section 5)           -> commit
  R  review sub-turn  edits; comments and flags                              -> commit
  M  reply sub-turn   each comment answered; bookkeeping and answer updated;
                      after the last round of review, the cold read and its
                      fixes                                                  -> commit
```

R's review and M's reply to it make a round of review. A reply writes new material when it changes anything beyond what a flag asked for, and new material gets another round of review.

The record of the turn's own reviews and cold reads is no new material: their figures, as review.py prints them, and what each changed, flagged or found, as REVIEW.md or the cold read's report lists it. A judgment drawn from that record is new material.

The cold read runs its rounds, as AGENTS.core.md §1 gives them, with no round of review between them. Its fixes count as a reply: fixes that write new material get another round of review, and the cold read then runs again, in all its rounds. The turn ends at the first cold read whose fixes write no new material.

Each round of the cold read is done by a fresh agent of R's type, which `review.py cold-read ROUND` starts with its round's brief alone, as `turn.py cold-read ROUND` prints it. When R is another maker's agent, such as Codex, the cold read then reads with habits other than M's.

The two agents never work at once in one folder: control passes only at a commit.

## 3. R's review

R reads, in this order:

- Director's message, to check that M understood it;
- the answer, and the files it links to, before the bookkeeping and the turn's diff, so that R meets them as Director will, who reads neither. R notes each passage that it cannot follow from those files alone, and makes it readable once it knows what the turn did, within the bounds below;
- the diff of the project's repository from the commit that the turn started from, which R's brief names;
- the comments that M left for R.

R reaches the project's repository alone. Another repository that the turn committed to, which REVIEW.md's scope names, stays unreviewed: R writes so in REVIEW.md, and M's answer says so.

R also reviews the turn's work on an independent design (AGENTS.independent.md), within the bounds below. It reviews the design's note as it does the answer, although the note lies in lalima/notes/, and its code as the project's code. R judges that work by the requirements of AGENTS.md's item "Independent design" alone, since the design may depart from Director's.

A change of form keeps every claim as it was: rewording, restructuring, moving text, making a term consistent. A change of meaning adds, removes or alters a claim. "The parser's errors are rare" rewritten as "the parser rarely errs" is a change of form; "the parser's errors are rare in Scala" is a change of meaning. R's changes are bounded thus:

- R makes changes of form freely, under AGENTS.core.md §6.
- R makes a change of meaning where it is confident M would agree, such as adding what is missing, nuancing a claim, completing an argument, or refactoring code that the checks cover.
- R flags a change of meaning it is less sure of, and any that would alter a decision, a design, or how M understood Director.
- R edits the answer, which Director reads, but not the bookkeeping, whose errors it flags.
- R never edits Director's message, Director's notes, or a quotation of Director.
- R's commit runs the checks, since R closes its sub-turn with `turn.py sub-turn`. When a check refuses a change of R's, R fixes the change, as Lalima fixes its own. If R joins two paragraphs into one of 520 characters, which prose.py refuses, R restructures the result, for example into a list.
- A change that R cannot make pass without losing what it was for is undone and flagged, so that R's commit holds only what passes, as in `<R| The two paragraphs above make one point, and I would join them, but joined they exceed prose.py's limit of 500 characters, and a list does not suit them. |>`.

R records no dissent for Director. A flag on a decision that awaits Director is resolved by working out what it raised: a flag that an option's best version was never worked out has M work it out in the proposal.

## 4. Comments

M and R leave each other comments inline, at the passage concerned, signed in their opening mark, whereas Director's notes stay unsigned:

- R flags an issue as `<R| … |>`, saying what is wrong and what R would do.
- M points R at a passage it doubts as `<M| … |>`, in its work sub-turn or its reply.

The other agent deletes each comment once it is answered. No comment remains at the turn's last commit.

## 5. REVIEW.md and the reply

REVIEW.md, in the folder lalima/, is bookkeeping, which Director does not read. It is overwritten each turn, its dismissals aside, and holds:

- the scope, which M writes in its work sub-turn when the turn committed to another repository than the project's: each such repository, with the commit the turn started from in it;
- a few lines by R on what it changed, the passages it noted at its first reading of the answer, and any flag with no single passage to sit at;
- the dismissals, each with its reason, kept until the reviewing agent has read them in its next review, of this turn or the next, then cleared;
- the number of rounds of review the turn took.

In its reply, M reads R's whole diff, every removed line accounted for, and answers each flag: resolved, or dismissed in REVIEW.md with its reason. M then brings the bookkeeping and the answer up to date.

At its next review, R may raise a dismissed flag again only with a new point or a challenge to the dismissal's reason, which M then answers. Without one, the dismissal's reason stands.

## 6. Commits

Each sub-turn ends with turn.py, whose checks run against the commit the turn started from, so that nothing written in an earlier sub-turn escapes them:

- `turn.py sub-turn SUBJECT` closes every sub-turn but the turn's last, without lowering the countdowns of AGENTS.recurring.md;
- `turn.py end SUBJECT` closes the turn's last sub-turn, M's reply that ends with the cold read. It lowers the countdowns once per turn, and refuses a comment of M's or R's left in any file.

Each commit's message says whose sub-turn it closes, as in "R's review: the answer's terms made consistent".

A sub-turn's commit records the commit that the turn started from, where turn.py's checks and R's brief read it. So a sub-turn is never committed with git alone: the checks after it would start from that commit, not from the turn's start.

## 7. The step-back and the cleanup

In a step-back, M writes its step-back into the answer in its work sub-turn. R then does three things, in the turn's first review:

- it writes its own step-back before reading the answer, which holds M's, or any file that M's work changed, the working agreement and Director's message aside;
- for that, it reads the project's other files as the commit that the turn started from holds them, with `git show`, since M's work has brought the bookkeeping up to date with its own step-back;
- it merges the two into the answer's step-back section, within its limit of five suggestions, each suggestion saying whether M, R or both made it.

In a cleanup of the whole project, the roles of the sub-turns are reversed:

- R does the cleanup, M reviews it, looking above all for meanings lost or changed, and R replies, the commands of section 6 closing these sub-turns too.
- R may dismiss M's flag of form, but resolves each flag saying that the cleanup lost or changed a meaning.
- The rest of a cleanup turn, such as the answer to Director's message, runs as section 2 gives it.

## 8. Without R

A session that cannot start R, such as a cloud session, where review.py finds no agent to start, runs the turn as AGENTS.core.md §1 gives it, M alone, and its answer says that R did not review it.
