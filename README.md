# Ouroboros

*An introduction to Ouroboros and its aim, then the user guide of its tools: how to build and check its code, how to start a project from it, and how to keep a project up to date with it.*

## What Ouroboros is

Ouroboros holds what Director's projects have in common, so that each project receives it from one place instead of keeping its own version. Director is the person who runs the projects: research and software projects, such as the design of a programming language.

Director works on each project with Lalima, an AI agent, such as Claude Code, in turns. Director writes a message in DIRECTOR_ANSWER.md; Lalima does the work, answers in LALIMA_ANSWER.md, and commits.

How Lalima works is set by a working agreement, a document of rules: how a turn goes, how the repository is organized, how to reason, and how to write. Most of that agreement is the same in every project, and so are the conventions of the code and the tools that check the code.

Before Ouroboros, each project kept its own copy of these, and the copies drifted apart: a rule improved in one project stayed missing from the others. Ouroboros now holds the one source. vendored.txt lists the shared files, each in a group, and a project receives the groups that fit it:

| What | Files | Group |
| --- | --- | --- |
| The shared part of the working agreement | AGENTS.core.md, the core; AGENTS.recurring.md, the cleanup and the step-back; AGENTS.filler.md, the turns that Lalima runs while Director is away; AGENTS.paired.md, paired mode, in which a second agent reviews each turn; AGENTS.independent.md, an independent design, Lalima's own version of the project's main design; AGENTS.shared.md, what one project's session asks of another's; CLAUDISMS.md, the phrases that read as unnatural English to Director, and the names that misname a thing; COLD_READ.md, the brief of each round of the cold read; CLEANUP_READ.md, the briefs of the agents that read for a cleanup | core |
| The code conventions | CONVENTIONS.md | core |
| The settings of git and of editors | .gitignore; .gitattributes, by which git stores every text file with LF line endings; .editorconfig, by which an editor writes them so | core |
| The license of Ouroboros's files | LICENSE, which a project receives as ouroboros/LICENSE ("License" below) | core |
| The tools of every project, in Python's standard library, which also check the project's own Python code | the package `ouroboros/`, but for push.py, which is Ouroboros's alone, and for session.py and build.py, in the rows below ("The shared Python tools") | core |
| Claude Code's means | CLAUDE.md, which Claude Code reads at startup, and which has it load AGENTS.core.md and the project's AGENTS.md; session.py | claude |
| The tools of every Scala project | build.py, which builds the code and runs its checks; the shared checks of Scala code, such as the conventions' scanner; checks.sbt, the libraries that these checks need | scala |

Every project runs Python, if only these tools, so the Python tools belong to the core group. Each agent's own means go into a group of its own, as Claude Code's are in claude, so that the core assumes no particular agent.

A project that receives its files from Ouroboros, started by `ouroboros.Sync init` or brought in later, is an ouroproject. Its own files, such as its CHECKPOINT.md, start from those of templates/ ("Templates" below).

In every project, the agent's files sit in the folder lalima/: the shared files of the working agreement and Lalima's bookkeeping, such as CHECKPOINT.md. The root keeps:

- what Director reads and writes at each turn, such as the answers;
- AGENTS.md and CLAUDE.md, which an agent reads at its start, and the files that tools look for there, such as pyproject.toml.

The working agreement thus has two parts: AGENTS.core.md, the same in every project, and each project's AGENTS.md, which says what the project is, how to read it, and its own rules.

## How a project uses it

A project holds a copy of each shared file of its groups. Each copy starts with a stamp, a comment naming its source in Ouroboros. hygiene.py, which runs before every commit, refuses a copy edited by hand.

So a change is always made in Ouroboros, then carried to the projects with `ouroboros.Sync`, run from Ouroboros's folder through build.py. Its command `init` starts a project, `update` brings one up to date, and `sync` and `check` copy and check the shared files, as the sections below describe.

Only Ouroboros's own session makes such a change. A project's session that needs one writes it as an item of its CHECKPOINT.md, under "Awaiting Ouroboros", with what the project does meanwhile, as in "- hygiene.py accepts a role line in bold; meanwhile none is written". Each turn of Ouroboros reads these items through `turn.py start`.

Two reasons rule out a project's session editing Ouroboros itself:

- two sessions working in Ouroboros's folder at once could each commit the other's unfinished edits, since turn.py commits everything changed;
- a change to a shared file changes every project, so it is weighed by the session that knows them all.

In the other direction, a change in Ouroboros may call for work in a project's own files, which only the project's sessions do. Ouroboros's session then leaves the project's Lalima an instruction, in Ouroboros's INSTRUCTIONS.md.

The project's `turn.py start` prints the instruction, and the project asks for its deletion under "Awaiting Ouroboros" once its Lalima has done the work or queued it (AGENTS.shared.md).

The name comes from the snake that eats its own tail: Ouroboros follows the norms it holds. Its shared files are both the sources of every copy and the rules it is built by: its own commits pass the same hygiene.py, conventions scanner and hooks as every project's.

## Using this guide

The commands of this guide are written for Windows, where `py -3.15` runs Python 3.15 through the Python launcher. On Linux or macOS, `python3` takes its place.

The shared Python tools are the modules of a package, the folder `ouroboros/`, in Ouroboros and in every project. Each runs from the repository's root, as `py -3.15 -m ouroboros.` followed by its name, such as `py -3.15 -m ouroboros.hygiene`, and its docstring documents it. A project's own code imports one as `from ouroboros import common`. The guide names a tool by its file, such as hygiene.py.

A command of `ouroboros.Sync` names a project by the name of its folder in the folder of repositories, the folder that holds Ouroboros and the projects, or by a path, such as `../newproject`.

## Building and checking

build.py builds the Scala code offline, with the Scala version and the compiler options of build.sbt, and the libraries of build.sbt and checks.sbt. Its commands include:

- `fetch`, which downloads what the build needs and the machine lacks;
- `check`, which compiles the code and runs its checks: the shared ones, in src/main/scala, such as the conventions' scanner, and those of Ouroboros's own code, in src/test/scala, such as `ouroboros.SyncCheck`. In a project, it leaves out a check of the project's own code that passed before on the same files, and after two minutes it leaves some to later runs, as its docstring says;
- `run`, which runs a program of the code, such as `ouroboros.Sync` in the sections below.

The tests of Ouroboros's Python tools, in tests/, run with Python's unittest. These commands check the Scala code, then the Python tools:

```bash
py -3.15 -m ouroboros.build check
py -3.15 -m unittest discover -s tests -t .
```

## The shared Python tools

Each tool does steps of a turn that need no judgment:

| Tool | What it is for | Its usual command |
| --- | --- | --- |
| hygiene.py | the rules of the working agreement that a program can decide, such as the budgets and the links, at every commit | `py -3.15 -m ouroboros.hygiene` |
| turn.py | starting, checking and ending a turn; the brief of each round of the cold read; a cleanup's listings | `py -3.15 -m ouroboros.turn start` |
| edit.py | exact edits across files, by a plan of literal texts and their counts | `py -3.15 -m ouroboros.edit apply plan.txt` |
| session.py | the session in which to start the next turn | `py -3.15 -m ouroboros.session` |
| review.py | the second agent of paired mode | `py -3.15 -m ouroboros.review review` |
| prose.py | the passages too long to read whole | `py -3.15 -m ouroboros.prose` |
| duplicates.py | code written twice | `py -3.15 -m ouroboros.duplicates` |
| docstrings.py, conventions.py | the rules of CONVENTIONS.md, "Python", that ruff and pyright do not check, and the cap on a body's length | `py -3.15 -m ouroboros.conventions` |
| mutation.py | testing the tests of a project's own Python code, by mutation, and listing the findings again | `py -3.15 -m ouroboros.mutation` |
| names.py | the names that the code has gained since the last cleanup | `py -3.15 -m ouroboros.names` |
| unused.py | what nothing in the project uses any more, and the glossary entries that a cleanup should question | `py -3.15 -m ouroboros.unused` |
| versions.py | bringing pinned versions up to date | `py -3.15 -m ouroboros.versions --apply` |
| public.py | the export and the import of a public ouroproject | `py -3.15 -m ouroboros.public import` |

A project's records are the files that it keeps as they are, such as the transcript of a conversation, or frozen code that a port is to replace. Its pyproject.toml lists them, and no shared tool holds them to the rules of the project's own writing and code (common.py's `records`). ruff, pyright and codespell leave out a record by settings of their own, as the comment on that list says.

## Starting a new project

`ouroboros.Sync init`, run from Ouroboros's folder, starts a project in a folder, which it creates if needed:

- it writes the skeleton of templates/project into it, then the templates of each group named, each word PROJECT replaced by the project's name in prose. That is the folder's name, capitalized, unless `--name` gives another, as in `init newproject --name NewProject claude`;
- it records Ouroboros's last commit in the project's ouroboros.txt, with the name that `--name` gave, then copies the shared files of the core group and of the groups named.

It writes nothing if a file to write is already there. The skeleton holds these files, which are then the project's own:

- AGENTS.md, with the headings that AGENTS.core.md names, and README.md, which opens with the project's introduction;
- the bookkeeping files and the two answer files, CHECKPOINT.md's queue opening with the setup of the project;
- open-questions.md, the index of what is open in the project;
- docs/, proposals/ and references/, with their indexes, and ignore/, Director's folder, which Lalima does not read (AGENTS.core.md §8);
- pyproject.toml and .pre-commit-config.yaml, the settings of the tools and the hooks ("Templates" below).

These commands start a project of text, then a Scala project, each worked on with Claude Code:

```bash
py -3.15 -m ouroboros.build run ouroboros.Sync init newproject claude
py -3.15 -m ouroboros.build run ouroboros.Sync init newscalaproject scala claude
```

`init` runs from Windows, in PowerShell: in WSL, `py` is another program, and WSL lacks the JDK and the Scala compiler that build.py uses. Afterwards, in the project's folder, `git init` starts its repository, and `../.venv/Scripts/pre-commit install` turns its hooks on. A public ouroproject takes the steps of the next section instead.

## Setting up a public ouroproject

A public ouroproject publishes some of its files. Its folder, named after the project, holds two repositories:

- the private one, an ordinary ouroproject, which holds everything, and in which the sessions work;
- the public one, which receives at each turn's end the files of the private one that a list names.

For a project named newproject, in the folder of repositories:

```text
newproject/
  newproject/            the public repository
  newproject-private/    the private repository
```

It is set up by hand:

1. Make the project's folder. Move the public repository into it, or start an empty one there with `git init`.
2. Make the private repository beside it. Where the public repository already has commits, the private one is its clone, whose remote `origin` is then removed, so that no push from it reaches the public repository.
3. Write the private repository's lalima/public.toml, as below.
4. Give the private repository the skeleton and the shared files, by `ouroboros.Sync init` with its path from Ouroboros's folder, as in `init ../newproject/newproject-private claude`. `init` refuses to write over a clone's files, so for a clone, run it in a scratch folder named after the project, then copy its files into the clone, and merge by hand those that the clone already has.
5. Give the project its license, by default Ouroboros's: copy LICENSE and the section "License" below, with the project's name, and put LICENSE on the public list.
6. Turn the private repository's hooks on with `../../.venv/Scripts/pre-commit install`, the shared virtual environment being two folders up.

lalima/public.toml, which stays private, names the public repository, the public list, and the private words, those that no public file may contain, such as the name of a private project:

```toml
public_repository = "../newproject"
public = ["README.md", "build.sbt", "src/main/**"]
private_words = ["Secretproject"]
```

Then `turn.py end`, given `--public` and a message written for the public, exports the listed files under that message. Nothing is published before the public repository is pushed. public.py's docstring describes the export in full, and the import of a commit made in the public repository.

## Updating a started project

`ouroboros.Sync update`, run from Ouroboros's folder, brings a project up to date with Ouroboros's last commit, as every local session of the project does at its start (AGENTS.core.md §2):

- each template that changed since the commit that the project's ouroboros.txt records is merged into the project's file, as git merges branches, keeping the project's own edits;
- a conflict is left between git's markers for Lalima to resolve, and the next update refuses to run until it is resolved;
- the shared files are then copied as `sync` copies them, and ouroboros.txt records the new commit.

Without `--commit`, the update commits nothing: `git diff` in the project shows each of its changes, which Lalima reads before committing them.

With `--commit`, it commits the files that it wrote, once the project's checks pass, under a message that lists Ouroboros's commits since the last update. Lalima uses it for an update that Director asks of Ouroboros's session. These commands update newproject, then newscalaproject with a commit:

```bash
py -3.15 -m ouroboros.build run ouroboros.Sync update newproject
py -3.15 -m ouroboros.build run ouroboros.Sync update newscalaproject --commit --trailer "Co-Authored-By: ..."
```

The project's own changes, those not yet committed, stay out of the update's commit. Say Director has written the next message in newscalaproject's DIRECTOR_ANSWER.md and not committed it. The update commits its own files alone, and Director's message waits for the commit of the project's next turn. Only where the update also wrote DIRECTOR_ANSWER.md does it stop without its commit, saying why.

A project that `init` did not start, such as one older than Ouroboros, is updated the same way once two steps are done. First it merges by hand the templates, those it lacks and those whose role it shares. Then it writes its ouroboros.txt, naming the commit of Ouroboros whose templates it merged, in the form that `update` writes:

```
# The commit of Ouroboros whose templates this project last received, from which ouroboros.Sync update merges.
templates 53ec5e799af246897d14a57d54ecf877f7891fcc
```

`ouroboros.Sync update-all` updates every ouroproject of Ouroboros's folder of repositories, one after the other. An ouroproject needs no update from Ouroboros's folder, since its sessions update it at their start. The command is for Director, who may want every project current at once:

```bash
py -3.15 -m ouroboros.build run ouroboros.Sync update-all
```

## Copying the shared files into a project

A project receives a group whole. `ouroboros.Sync sync`, run from Ouroboros's folder, copies the files of the groups named into the project, the first time. With no group named, it brings up to date the copies of the groups that the project receives.

With groups named, Sync also writes each file of their templates that the project lacks, such as the scala group's build.sbt. For a project named oldproject, these commands start its copies, then bring them up to date:

```bash
py -3.15 -m ouroboros.build run ouroboros.Sync sync oldproject core scala
py -3.15 -m ouroboros.build run ouroboros.Sync sync oldproject
```

Sync copies each shared file as Ouroboros's last commit holds it, so an edit not yet committed reaches no project. Each copy starts with a stamp, a comment that names its source and the SHA-256 of the rest of the copy, so that a hand edit shows from the project alone:

```
<!-- copy of ouroboros's AGENTS.core.md; edit it there. sha256:ccfd0bfb6e5ac062 -->
```

Nothing is written over a file of the project's own, which has no stamp, or over a copy edited by hand: the run lists each such file, and fails. The project's own file is moved away or merged by hand first; a hand edit is carried into Ouroboros's source, or dropped.

`check` lists, in every group that the project receives, each copy that is missing, edited by hand, outdated, or the project's own file, and fails if there is any:

```bash
py -3.15 -m ouroboros.build run ouroboros.Sync check oldproject
```

The shared Scala files are Ouroboros's product, so they lie in src/main/scala/ouroboros here. In a project they are part of its checks, so they lie in src/test/scala/ouroboros, as vendored.txt's third column says. The libraries that they need are in checks.sbt, a shared file beside build.sbt, which sbt and build.py both read, so that a public ouroproject's public build.sbt names none of them.

## Pushing the private repositories

The script `push-private`, at Ouroboros's root, pushes Ouroboros and every ouroproject beside it to their remotes, each public ouroproject by its private repository alone. It runs in WSL, Linux or macOS, from any folder. Once a link to it is on the PATH, its name suffices:

```bash
ln -s "$PWD/push-private" ~/.local/bin/push-private
push-private --dry-run
push-private
```

The first command makes the link, and is run once, from Ouroboros's root. The second shows what would be pushed, and pushes nothing. A public repository is never pushed by the script, and push.py's docstring says what else is left out.

## Templates

templates/ holds the files that `ouroboros.Sync init` writes into a new project, which are then the project's own, unlike the shared files, which stay copies of Ouroboros's.

templates/project is the skeleton, which every project receives. A group's own templates are in a folder of its name:

- templates/scala holds build.sbt, with Ouroboros's compiler options, which build.py reads, and project/build.properties, with sbt's version;
- templates/claude holds .claude/settings.json, Claude Code's settings that the project's clones share. Its hook asks Lalima to read the project's files whenever Lalima's memory has been emptied (AGENTS.core.md §2). hygiene.py refuses a commit without it.

A placeholder is a line of a template that opens with "Placeholder:" and says what a section is to hold, such as the text under each heading of the skeleton's AGENTS.md. The project replaces it at its setup. Where a template changed nothing in a conflict but placeholders, `update` keeps the project's text rather than leave the conflict.

Two files of the skeleton set up the checks, and their comments say what each setting does:

- pyproject.toml holds the settings of the tools, such as ruff and pyright, set to the rules of CONVENTIONS.md, "Python";
- .pre-commit-config.yaml holds the hooks. hygiene.py runs at every commit, and each other hook when a commit touches what it checks, such as codespell, which turns British spellings into American ones.

pre-commit installs each hook's tool, at its pinned version, in an environment of its own. Ouroboros uses both files, and its hooks are on. pre-commit itself comes from the virtual environment that Director's projects share, in their parent folder. This command runs every hook on every file:

```bash
../.venv/Scripts/pre-commit run --all-files
```

Director may skip hooks for one commit, while Lalima never does: git's `--no-verify` skips them all, and pre-commit's variable SKIP skips the hooks it names, by their ids, such as `pyright`:

```powershell
git commit --no-verify -m "A message"
```

```powershell
$env:SKIP = "pyright,pytest"; git commit -m "A message"; Remove-Item Env:SKIP
```

## License

Ouroboros is published under version 3 of the GNU General Public License, and under no later version (GPL-3.0-only). The license's text is in LICENSE. A project receives it as ouroboros/LICENSE, since anyone who passes copies of Ouroboros's files on must include it.

If the license's requirement to share your source is a problem for you, ask me, the owner of this repository, by opening an issue in it. Please open one too before you send a change: I can take in only what I may also offer under other terms.
