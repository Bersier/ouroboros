# Working agreement: what projects ask of each other

*The part of the working agreement on what one project's session asks of another's: a change to a shared file, or work in the other project's own files. A turn reads it when its start prints such an item, or when it finds something to ask. Kept in Ouroboros and copied into each project. AGENTS.core.md §3, "Vendored files", says what a shared file is.*

## 1. Why a session asks

Only Ouroboros's own session edits a shared file, since a change to it changes every project, and only a project's sessions edit the project's own files. So a session asks for the work by an item of its own bookkeeping, which `turn.py start` prints in the other project's local sessions.

An item is read from the last commit of the project that wrote it, so it reaches the other project once that turn is committed.

## 2. A request to Ouroboros

A request to change a shared file is an item of CHECKPOINT.md under `## Awaiting Ouroboros`. It says what is wrong or missing, what is asked, and what the project does meanwhile.

- What shows a request may be a remark of Director's on this project. Before the turn answers it by a rule of its own AGENTS.md, it asks whether another project would need the same rule. If so, the rule is a request, and AGENTS.md holds it only meanwhile.
- The answer to Director names each request in a clause, as in "which I have asked Ouroboros to add for every project".
- The project deletes the item once an update makes the change, or once Director declines it.

## 3. An instruction to another project

An instruction, for work in another project's own files, is an item of INSTRUCTIONS.md, in lalima/, that opens with that project's folder, or with several, as in "- newproject, oldproject: Delete from AGENTS.md what now repeats the core."

- The first turn that reads it does what it says, or puts it in the queue. It also asks for the instruction's deletion, by an item of CHECKPOINT.md under "Awaiting" and the folder of the project that left it, such as `## Awaiting Ouroboros`. The session that left the instruction then takes that project's name out of it, and deletes it with the last name.
- A later local session deletes that item once its start prints the instruction no more.

## 4. The copies

- A project's code checks leave the copies out, since Ouroboros checks their sources. One of them, duplicates.py, still compares the project's code with them.
- Each shared tool is documented by its docstring.
