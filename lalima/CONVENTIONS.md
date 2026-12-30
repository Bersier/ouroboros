# Code conventions

*The conventions of the code that every project shares, kept in Ouroboros and copied into each project. A project has no code conventions of its own: one that a project needs is made here, for every project.*

The principle: correctness never hangs on an invisible coupling. Two pieces of code that must stay in sync are tied together explicitly, by a name, a type or a shared definition, or else guarded by a validation that fails loudly when they drift.

A second principle: every part of a definition, its name, its types, its representation and its body, makes sense exactly as it is. Code is reviewed piece by piece, each part against what it is for, rather than written by following a pattern from elsewhere.

## All code

- **One source for each fact.** A fact that several parts of the code depend on is defined once, and the others derive it from there. Where a fact must have two sources for a while, as during a port from one language to another, a test checks that the two agree, and the older source is removed once nothing uses it.
- **Frozen code.** During a port, the older code may be kept as it is, as records, files that the project's pyproject.toml lists and that the code checks do not read. So may the tests of it that do not change, and the code that a proposal's figures were computed with, such as a prototype or a checks script. Such code stays frozen, and only tests use it. hygiene.py refuses:
  - a change that adds a line to a record of code, since deleting lines, or the whole file, is the one change allowed;
  - a file of code that becomes a record without being in the last commit;
  - an import of a record of code by a Python file that is neither a record nor in tests/;
  - a record of code in src/, whose code the build compiles.
- **Constants.** A number stands bare in code only in the two cases below. Any other number is a constant with a carefully chosen name, and a reader of the code can find out why it has its value: from the code beside it, from its docstring, or from the documentation that its docstring names. The two cases are:
  - its line shows why it is there, as is usual for 0, 1, 2 and 3, and as `64 - 53` does where 53 of the 64 bits of a `Long` are kept;
  - it is a setting of a test or of a study.

  At each cleanup, `conventions.py --numbers` lists the lines of code with a number, to be judged once.
- **Words.** An identifier uses the documentation's words for the thing that it names. It may be shorter where its class or its module shows the sense, as `size` does in a class `Cache`, while the prose says "the size of the cache". At each cleanup, names.py lists the new identifiers, to be judged once.
- **Spelling.** Identifiers, comments and documents alike use American spelling: `color`, `behavior`, `normalize`, `labeled`. A codespell hook corrects British spellings at every commit, but keeps three words that name another thing than their American forms do in technical American English:
  - "dialogue", a conversation, not a "dialog" box;
  - "programme", a plan of work, not a "program" that runs;
  - "analogue", a thing analogous to another, not an "analog" signal.
- **Dependencies.** An outside library, one beyond the language's standard library, is used only when it is worth its cost and meets a high standard, above all in the abstractions it exposes, since those shape every piece of code that uses them. Lalima proposes each to Director with that case.
  - Every tool, library and language is at its latest stable version that the others support, the newest that all of them work with. An upgrade is held back only by a dependency that does not support the new version yet, and is made once it does.
- **Structure.** Code is designed with category theory in mind: its types are objects, its functions are morphisms between them, and a design is judged by how its morphisms compose:
  - a kind of data is first an abstract type: its operations and the laws they obey, which is what its users rely on. Its representation, a record, a choice of cases, a multiset, a quotient, or anything else, stays hidden behind it, as "Values and abstract types" below requires;
  - a representation is faithful to its abstract type: every value it can hold stands for a value of the type, and each value of the type has one representation, or else equality is defined on the classes, as a quotient's is;
  - a function is total over its parameters' types where it can be, and where it cannot, its type or a guard says so (an `Option`, a `require`, `NotImplementedError`);
  - an argument out of its range is refused, never silently replaced by one within it, which would hide the caller's mistake. The one exception is an argument that can only stand for the nearest value of the range, such as a share that rounding puts just above 1, and the docstring then says so;
  - a law is code, not only a comment: a law predicate, such as `ouroboros.Laws.isCommutative`, says whether a law holds for given values, and the tests apply it to corner cases and to random values;
  - an operation that combines values, such as one with associativity and an identity, is tested by the predicates of its laws, and so is a pair of inverse operations, such as reading and writing a file's format, whose round trip is a law;
  - a known structure, such as a monoid, a functor, a fold or an order, is named and used with its standard operations, rather than rebuilt under another name; a `map` over a structure is a functor's, preserving identity and composition;
  - a generic definition is as general as its meaning allows and never inspects the type it is generic over: it is natural in that type, so it works alike for every type it accepts, and commutes with every `map`.
- **Written once.** Logic that two places share is written once, in one definition that both use, in every language. The Scala section, under "Written once", says more for Scala.
  - duplicates.py, at every commit, reports a run that occurs twice by either of two measures:
    - 40 tokens, words and marks, comments and docstrings included, since an explanation written twice is a point with two homes;
    - three lines of code, without comments, imports, closing brackets alone, decorators alone, and lines that only declare a parameter or name an argument. A line that has only the head of a Scala definition marked `override`, its body below, is left out too, since every class that overrides a definition restates its head.
  - Two classes that declare three fields in a row with the same names and the same types are code written twice: the fields describe one concept, which a class or a supertype of its own declares once. duplicates.py counts the field lines of a Python dataclass and of a Scala class, whose head tells its fields from a method's parameters.
  - A long list of arguments written twice is a sign that its values belong in one value of their own.
  - `duplicates.py --strict` lowers both measures, for a review from time to time, whose findings Lalima judges one by one.
- **Length.** The body of a definition, or of a case of a pattern match, is measured in logical lines: its statements, at every depth, each counted once however many lines it spans. A definition nested in the body counts as one statement, its own body measured apart, and so does a pattern match, each of its cases measured apart. Two caps apply, to tests too:
  - the hard cap, 25 logical lines: a body over it is refused at every commit, by the scanner for Scala and by conventions.py for Python;
  - the soft cap, 15 logical lines: each cleanup lists the bodies over it, by `ouroboros.ConventionsCheck --long` and `conventions.py --long`, and judges each once, recording in JUDGED.md those found acceptable (AGENTS.recurring.md, "1. The cleanup"). The judgment goes thus:
    - a body stays when it does one thing, as a loop, a recursive walk, a case analysis, a dispatch over commands, a test's scenario or fixture, or a model in a test does;
    - a body stays too when it is a sequence of steps that are each already a call, since a function made only to meet the cap holds nothing that the design requires (AGENTS.core.md §5, "Structure first");
    - a body that does several steps inline is split, each such step becoming a function named for the whole step, as build.py's `unpack` names the unpacking of an archive. A line merely wrapped in a call, whose name says no more than the line, counts as inline.

  Each language marks a logical line by its own syntax:
  - in Python, each statement counts, and so does each `else`, `except` and `finally`, but not a function's docstring;
  - in Scala, a line counts unless it starts inside an open parenthesis or square bracket, holds an annotation, or continues the line before, by opening with a `.`, an infix operator such as `&&`, or a closing bracket.

  This function has 4 logical lines: its docstring does not count, the call over three lines counts once, and the `if` and the two `return` statements count one each.

  ```python
  def share(values: list[float]) -> float:
      """The first value's share of the total of `values`."""
      total = sum(
          values,
      )
      if total == 0:
          return 0.0
      return values[0] / total
  ```

  The same function in Scala has 2 logical lines: the line that opens with `.sum` continues the line before, and the `if` stands on one line with its `else`, which would count too on a line of its own.

  ```scala
  /**
    * The first value's share of the total of [[values]].
    */
  def share(values: List[Double]): Double =
    val total = values
      .sum
    if total == 0 then 0.0 else values.head / total
  ```

- **Tests.** Each rule is checked against an independent quantity, or against an independent model: a second program, written to be plainly right, whose results the test compares with the code's.
  - Coverage is counted in rules, not in lines: every rule the code implements has a check that would fail if the rule broke, and every bug fixed gets a check that reproduces it.
  - A check that restates the code, or that no plausible change could make fail, is removed rather than kept for its coverage.
- **Files.** Every file ends with a newline, has LF line endings unless .gitattributes sets CRLF ones for it, as for a batch file, and is written through a temporary file when a program writes it.
  - hygiene.py checks the line endings of the repository's text files, and `edit.py lf` rewrites a file with LF ones.
  - Python's text mode writes CRLF line endings on Windows, so a Python program writes text with `newline="\n"`, as in `path.write_text(text, newline="\n")`, or writes bytes.
- **Order.** Three criteria order the definitions of a file, and those of a class, a trait or an object, each one deciding only where those before it leave a choice:
  1. a more public definition comes before a more private one;
  2. a definition comes before those that it uses, so that the complex definitions, built on others, are at the top, and the basic ones at the bottom. Where no order achieves this for every definition, the one chosen has the fewest uses of a definition by one below it;
  3. an abstract definition comes before a concrete one.

  A definition that has to exist before another is computed comes first all the same: in Scala, a `val` that another `val` uses, both being computed as their object is made; in Python, a constant, a decorator or a base class that a definition below it uses as the module is loaded.
- **Arguments on several lines.** A call whose arguments are spread over several lines names each of them, wherever the language has named arguments, the notation of a language that a project designs included. An argument without a name of its own, such as an element given to `List(…)`, stays as it is.
- **Brackets.** A closing bracket on another line than its opener starts its line, at the indentation of the line that opened it, and the list it closes ends with a trailing comma, wherever the language allows one. Every bracket closes. The rule holds in every language, the notation of a language that a project designs included, and in the code blocks of the documentation.
  - `ouroboros.ConventionsCheck` checks it in the Scala sources and in the code blocks of Markdown files, except those of one line and those tagged `json` or `text`. It reads the comments and strings of a block tagged `scala`, of one tagged with a language that opens its comments with `#`, such as `python` or `bash`, and of an untagged block, read as a notation whose comments open with `//` or `--`.
  - A block that is not the project's code, such as a diagram, mathematics or a quotation of code from elsewhere, is tagged `text`.
- **Code that stays.** Most code should be written to stay. An experiment or a check should be code in the repository, under these conventions and the hooks, so that a clone has it, it can be reused, and its quality can improve. A scratch script, outside the repository, should be only a short probe on which no claim will rest.
- **Runs.** Lalima's runs on the computer that Director works on, such as a model's training or a run of mutation testing, should not slow Director's work there. The point is to avoid contention for the machine's resources that gains nothing, such as thrashing, where threads keep evicting each other's data from a cache or from memory, and the unresponsiveness that it causes:
  - the runs that take place at the same time should use together at most as many threads as the machine has physical cores, 8 on Director's computer, and fewer where another resource, such as memory, is the bottleneck;
  - they may use up to as many threads as the machine has logical cores, 16 on Director's computer, but only where the risk of thrashing is small in each cache that several logical cores share, such as the caches of a physical core, which its logical cores share;
  - the threads counted are the operating system's. A runtime's lightweight threads, such as Erlang's processes, are not counted one by one: the operating system's threads on which the runtime runs them are counted instead;
  - a thread counts while it keeps a core busy. One that spins as it waits, as some do for a GPU, counts, and one that sleeps until it is woken does not;
  - mutation.py, for one, has mutmut test as many mutants at a time as the machine has physical cores, which common.py counts;
  - a run, or a batch of runs, that would delay the turn by half an hour or more should be discussed with Director first, but for a cleanup's run of mutation.py.

## Scala

These rules govern src/main/scala and src/test/scala, and any Scala in the documentation's code blocks.

- **Build.** Scala 3, at the version and with the compiler options of build.sbt, warnings being errors. A package's checks are in src/test/scala, as objects named `...Check` that `build.py check` runs; The shared checks, such as `ouroboros.ConventionsCheck`, which check other code rather than test their own, are in src/main/scala in Ouroboros and are copied into a project's src/test/scala.
- **Keyed access.** A value is reached by its name, so that a call site can be verified locally: a named field, or a map keyed by an enum, rather than a position (`_._1`, or a vector's index standing for an axis).
- **Types.** A type states its value's meaning exactly, so that a signature says what each value is without its docstring:
  - an identity, such as a node of a graph, is an opaque type over its number, never a bare `Int`: a bare `Int` is a count or a quantity in whole units. Its companion gives only what the identity has, such as a node's neighbors, and no conversion from or to any `Int`, which would undo the type. Where arrays hold an identity's values, the conversion stays private to the package that owns the arrays;
  - values that belong together, such as a box's two corners, are a type of their own with named members, never a tuple, named or not; a tuple serves only inside a body, as a pair destructured at once:
    - a signature may hold a tuple whose every component is a type parameter, as the result `Seq[(A, B)]` of a generic `zip[A, B]`, which means no more than its positions, but not `Seq[(A, Int)]`, whose `Int` has a meaning to name;
  - one of a few kinds, such as a side of a box, is an enum, never a `String`: a string holds text only, read at a boundary, such as a command line or a file, and composed for output;
  - a set is a `Set` and an optional thing an `Option`;
  - a parameter's type is the most general that its body needs: an `Iterable` for one only iterated, a `Seq` when its order counts, an `IndexedSeq` when it is indexed, a `Map`, or a `SeqMap` when the order of its keys counts;
  - a result's type is the most abstract that keeps what its callers rely on, such as an order or indexed access, and never names the implementation (`Vector`, `VectorMap`);
  - a mutable collection, such as an array or a builder, appears in a signature where its mutation is the point, as a builder that a definition fills, or where speed needs it;
  - a mismatch between a value's type and its meaning is a bug even when the code works;
  - a cast, `asInstanceOf`, is rare: a pattern tests a value's type and binds the value at once, as `case c: Capability`. Where Scala cannot state the fact that a cast relies on, a `//` comment on the cast's line says why the cast holds;
  - when two members encode one fact, only the source is kept, unless the other view is load-bearing: a node of a binary tree numbered as in a heap needs no fields for its level, its parent and its children, which follow from its number.

  Opaque types and `inline` definitions cost nothing at run time, so speed is no reason to skip a type.
- **Values and abstract types.** Every type is a value or an abstract type:
  - a case class is a value: its fields are its whole meaning, it is compared by its fields, and a combination of them that is not valid is rejected by a `require` or kept out by a private constructor;
  - any other type is abstract: its methods are its interface, its representation stays hidden, and it is built by its owner alone or through its companion. A type with several representations is a trait.
- **Composition.** A definition does its own part, and its callers compose it with others for the rest:
  - it takes the value it works on rather than the parameters that make it;
  - a definition that only forwards to another, adding nothing, is removed;
  - a behavior that varies is a value passed in, never a Boolean flag that branches through a class;
  - a name means one thing in every case: two meanings are two values.
- **Numbers.** A conversion appears only where it changes something. Scala widens an `Int` to a `Double` where a `Double` is expected, so `.toDouble` serves only against an integer division or an overflow. A value keeps the precision it is computed in until the boundary that needs less.
- **Loops.** No `var` is declared inside a definition: a loop is a tail-recursive local definition, marked `@annotation.tailrec`, whose parameters are the loop's state, or else a fold or a collection's own method, such as `sum`, `count` or `scanLeft`.
  - A field of a class or an object may be a `var`, as the position of a reader that moves through a text is.

  This loop of a bisection has the bracket and the halvings left as its state:

  ```scala
  /**
    * The middle of the bracket from [[low]] to [[high]] once it is halved [[left]] more times.
    */
  @annotation.tailrec
  def halved(low: Double, high: Double, left: Int): Double =
    val mid = (low + high) / 2
    if left == 0 then mid
    else if below(mid) then halved(mid, high, left - 1)
    else halved(low, mid, left - 1)
  ```

  A tail recursion compiles to a jump, and runs as fast as a `while` loop. A `for` over a range does not: the range's `foreach` calls the loop's body through an interface, which the JVM may not inline, so a loop that runs millions of times is a tail recursion.
- **Modularity.** A definition does one thing, and most bodies are a few lines: a short composition of named definitions.
  - A body that strings several steps together, such as setting up, iterating and checking, is split into named definitions: a small class for a state that the steps share, a method for each step. A check is split alike, one definition per situation it checks.
  - A definition needed in one place only is nested there, so that the rest of the code does not see it.
  - A pattern match over many cases, such as a table of rules, one case per rule, is not split for its length alone. Each of its cases is measured as a body of its own, and split when longer than "All code", "Length", allows.
- **Written once.** Code is written once: logic that two places share lives in one definition that both use, a function, a trait or a generic class, so that a change is made in one place only.
  - Two calls that name the same arguments do not count as code written twice by the measure in lines.
  - Two classes that declare three fields in a row alike count as code written twice, as under "All code", "Written once", unless the fields are marked `override`, since a supertype requires them. duplicates.py checks the fields written below a class's head, not those on the line of the head itself.
- **Guards.** A shape the code does not handle throws `NotImplementedError` rather than getting a plausible result: the exception tells the truth. When a perfect static check is disproportionate, a cheap runtime validation that fails loudly is legitimate.
- **Abstract or final.** A method is either abstract or final: a concrete method is never overridden. A default behavior lives in a trait that provides it as a final method, mixed in by the classes that want it; several independent defaults are several mixin traits. A trait's concrete methods are therefore `final` or `private`. A definition that implements or overrides another is marked `override`.
  - `ouroboros.OverrideCheck`, which `build.py check` runs, reads the compiled code and refuses a definition that implements or overrides another without `override`, and one that overrides a concrete definition of the project's own code. A method of a library, such as `toString`, may be overridden. The definitions that the compiler generates, such as a case class's `equals`, are left out.
- **Quiet syntax.** The syntax is quiet throughout, anonymous functions included: `xs.map: x =>` and `xs.fold(z): (acc, x) =>`, never `{ case … }` blocks. A given is written `given [T] => X = …`.
- **Names.** A value, a field or a method is named in lower camel case, a constant too; a type, an object and an enum's case in upper camel case. The abstract top of a family is named `Any<X>`. A file's name has a lower-case initial: it is its main definition's name in lower camel case, as `sync.scala` and `conventionsCheck.scala`. A name's length serves its reader alone:
  - a word is spelled out wherever shortening it costs readability: `skeleton`, not `sk`; `direction`, not `dir`;
  - a single letter serves where it reads better than a word: for a value that means nothing beyond its type, such as a point `p`, indices `i`, `j` and `k`, or two numbers `n1` and `n2`. It serves too for the notation of a method or a formula that a docstring gives;
  - a value that has a meaning of its own is named for it: a box's corner is `corner`, not `p`, and an index that counts levels is `level`, not `i`;
  - a string or an axis is named in words even when it means nothing beyond its type, `string` or `axis`, since what the code does with it is seldom arithmetic. A letter serves only where the value starts so many calls in a body that its name would make the body much longer;
  - a value that stands for a thing without being it is named for what it is: a check's name is `checkName`, never `check`, and a number of apples is `appleCount`, never `apples`, a plural naming a collection. So is the distribution of a die's rolls, `dieDistribution` and never `die`, a text `sourceText`, an indentation `memberIndentation`, and a place where something was seen `firstSeenAt`;
  - a bound is named for what it bounds: `sizeUpperBound`, not `greatest`;
  - a predicate reads, at its call, as the question it answers: `grid.contains(x, y, z)`, `box.liesOnHighSideOf(point, axis)`.
- **Layout.** No line is longer than 120 characters, a hard cap rather than a target: a definition, a call or a condition takes several lines wherever that aligns its parts or shows its structure, unless it is short on one line:
  - a body on the line after its `=` where that shows the definition better, while a short definition may stay on one line;
  - a call's arguments one per line;
  - values defined one per line rather than as a tuple destructured at once.

  Brackets follow "All code", "Brackets".
- **Conditionals.** A choice among the cases of a value is a pattern match; an `if` decides a Boolean condition alone.
  - An `if` with an `else` stays on one line when it is short there. Otherwise its keywords `if`, `then` and `else` each start a line, at one indentation, and a branch of several lines is a block under its keyword, never after a `then` that ends the condition's line.

  This body, of a duct's friction, has both forms:

  ```scala
  if re <= laminarEnd
  then
    val developed = laminarFactor * fluid.viscosity * length * v / (width * width)
    if developing && q != 0 then developed * development(lengthPlus(q, fluid)) else developed
  else
    val start = if developing then development(length / (width * laminarEnd)) else 1.0
    math.signum(v) * frictionFactor(re, start) * length / width * fluid.density * v * v / 2
  ```

  When the `else` branch is a block, the `then` branch may stay on the condition's line, but only if the condition and that branch are both short and easy to read:

  ```scala
  if section.isEmpty then section
  else
    val larger = math.pow(shapeFactor(axis), -1.0 / 6)
    section.map((across, w) => across -> w * larger)
  ```

  An `if` without `else`, a step done only when its condition holds, is rare. It ends its condition's line with `then`, above the block, when the condition fits on that line; otherwise `if` and `then` each start a line above a block, the condition's included:

  ```scala
  if toward > depth(pixel) then
    depth(pixel) = toward
    image.setRGB(x, y, rgb)
  ```

  A chain of `else if`, one case per line, is fine where a pattern match cannot replace it.
- **Named arguments.** A call names its arguments wherever the call alone does not show what each one does, as when it has several arguments of one type, or several whose roles a reader would match to the parameters by counting.
  - A call that is long, or nested several brackets deep, gives each argument its own line, named ("All code", "Arguments on several lines"), so that its structure shows on the page.

  `ouroboros.ConventionsCheck.main` ends this way:

  ```scala
  Failures.report(
    checkName = "ConventionsCheck",
    failures = report.violations.map(_.toString),
    summary = n => s"${report.fileCount} files, $n violations",
  )
  ```

  A short call whose arguments are evident stays positional, such as a point's three coordinates, and mixing the two is fine when it keeps a call readable and concise.
- **Comments.** Comments document the code and nothing else:
  - no history, attributions, or notes on why a convention was adopted;
  - a file's header names the documentation once, and no other comment points into the documentation, but for a constant's docstring, which may name the place that derives its value ("All code", "Constants"). The header is the docstring of the file's one top-level definition (with its companion), or, in a file with several, a comment before the package clause;
  - a docstring says only what the code does not show: a sentence restating the code is removed, and a quantity that a docstring would have to name gets a named definition instead;
  - every reference to a definition of the code, a parameter included, is written `[[name]]`, except the name right after `@param`;
  - a definition, local or not, is described by a docstring, never by a `//` comment beside or above it, so that tools show the description wherever the definition is used. `//` is for a remark on a step inside a body, and for the `todo` markers at the guards;
  - "unconfirmed" marks a guessed derivation.
- **Docstrings.** Every definition whose body spans more than three lines has a docstring, local definitions included, and so does every class and object. Two kinds need none: a definition marked `override`, and a `val` local to a body, which is read only where it stands. A docstring has one layout, its marks on lines of their own:
  - the docstring of a class or a trait says in a sentence what it is, then, after a blank line, gives one line, usually short, for each of its parameters: `@tparam` for a type parameter and `@param` for any other, a private one included. Two kinds of parameters need none, each being a copy of one documented elsewhere:
    - a parameter marked `override`;
    - one that the class or the trait forwards as it is to what it extends, as `A` and `support` in `class Distribution[A](support: Seq[A]) extends Base[A](support)`;
  - a method's says what the method computes, its parameters named in the text, and adds an `@param` line for each parameter that needs words of its own.

  This docstring shows the layout:

  ```scala
  /**
    * A corner of a box.
    *
    * @param x whether the corner is on the box's high side along x, its right, rather than its left
    * @param y whether the corner is on the high side along y, the top, rather than the bottom
    * @param z whether the corner is on the high side along z, the back, rather than the front
    */
  ```

  A definition marked `override` keeps the contract of the definition it overrides, so it needs no docstring of its own. In the project's own code, that definition is abstract ("Abstract or final"), and its docstring states the contract; otherwise it is a method of a library, such as `toString`.

  A docstring on such a definition may narrow the contract to its own case, or say how it keeps the contract, but never restates or changes it. A program cannot tell which, so `docstrings.py --overrides` lists each such docstring at a cleanup, to be judged once (AGENTS.recurring.md, "1. The cleanup").

- **The scanner.** ouroboros.ConventionsCheck, which `build.py check` runs, enforces the decidable rules and fails the run with each violation's file and line. It reads the Scala sources and the Markdown files, but for the copies of shared files and the project's records, which its pyproject.toml lists:
  - the rule of "All code", "Brackets";
  - no `{ case` block;
  - no tab, no trailing whitespace, and a newline at the end of every file;
  - no concrete method of a trait that is neither final nor private;
  - a file name with a lower-case initial;
  - no value, field or method whose name starts with a capital;
  - a docstring's marks on lines of their own;
  - a docstring before every definition whose body spans more than three lines, but those marked `override` and each `val` local to a body;
  - a line of the docstring for each parameter of a class or a trait, as "Docstrings" requires;
  - no tuple in a signature, of a definition, a class, an enum's case, a field or a type, but one whose every component is a type parameter;
  - no body, a definition's or a case's of a pattern match, of more than 25 logical lines, as "All code", "Length", measures it;
  - no line longer than 120 characters;
  - no local `var`: a line that declares a `var` lies directly in the body of a class, a trait or an object;
  - no value reached by its position, as a tuple's `._1` to `._9`, outside comments and strings;
  - no cast, `asInstanceOf`, without a `//` comment on its line.

  A rule that becomes decidable by a scanner is added to it, and every file meets every rule above.

## Python

These rules govern every Python file of a project, and any Python in the documentation's code blocks.

- **Types.** Every definition is annotated, its parameters and its result, and the annotations state each value's meaning exactly, as the Scala section's "Types" requires:
  - one of a few kinds is an `Enum`, never a `str`;
  - values that belong together are a frozen dataclass with slots and named fields, `@dataclass(frozen=True, slots=True)`, never a tuple or a `NamedTuple`. As in Scala, a signature may hold a tuple of type parameters alone, as `tuple[A, B]`, and a tuple of any length, `tuple[int, ...]`, is a sequence;
  - an optional thing is `X | None`;
  - a parameter's type is the most general that its body needs, from `collections.abc`: an `Iterable` for one only iterated, a `Sequence` when its order counts, a `Mapping` for a mapping only read.
- **Matching.** A choice among the kinds of a value is a `match` statement, never a chain of `isinstance` checks. This function chooses by the kind of a shape:

  ```python
  def area(shape: Shape) -> float:
      """The area of `shape`."""
      match shape:
          case Circle(radius=r):
              return math.pi * r * r
          case Rectangle(width=w, height=h):
              return w * h
  ```

- **Layout.** No line is longer than 120 characters.
- **Docstrings.** Every function whose body spans more than three lines has a docstring, nested functions included, and so does every class. A docstring says only what the code does not show, as the Scala section's "Comments" requires.

  Each field of a class is documented, usually in a few words, by a docstring on the line after it, where pyright and editors read it. The class's docstring may name the field in backticks instead, but the field's own docstring is preferred. The class's docstring names each type parameter, which cannot have a docstring, but for one that the class forwards as it is to a class that it extends:

  ```python
  @dataclass(frozen=True, slots=True)
  class Sample[A]:
      """Values of the type `A`, drawn at random."""

      values: Sequence[A]
      """The values, in the order drawn."""
      seed: int
      """The seed of the generator that drew them."""
  ```

  A module's constant that needs words is described in the same way, never by a comment:

  ```python
  HEAP = "-XX:MaxRAMPercentage=60"
  """The heap of the programs run: 60 % of the machine's memory."""
  ```
- **Encodings.** Text is read and written in UTF-8 by Python's defaults, and no call names an encoding: `path.read_text()`, `text.encode()`, `data.decode()`, and `text=True` for a program run in text mode.
  - `encode` and `decode` default to UTF-8 always. A file's text, and the text that a program run in text mode reads and prints, default to UTF-8 by Python's UTF-8 mode, which is on from Python 3.15 unless a run turns it off, as `PYTHONUTF8=0` does.
  - common.py, as soon as it is imported, stops, with a message, any run whose UTF-8 mode is off. So every program imports it, as each shared tool does.
- **The checks.** Programs check these rules, but for two that are left to the review pass, the rule on `match`, which has exceptions, and the rule on encodings:
  - ruff and pyright, with the settings of the project's pyproject.toml, check the annotations and the length of lines.
    - Some libraries lack full type information, and no package of type stubs supplies it. Pyright's strict mode then reports as partly unknown the type of every name computed from such a library. The mode's four rules on unknown types are then turned off: `reportUnknownMemberType`, `reportUnknownVariableType`, `reportUnknownArgumentType` and `reportUnknownLambdaType`.
    - Where most modules use such a library, the four rules are turned off in pyproject.toml, with a comment that names the library, such as JAX.
    - Otherwise each module that uses the library turns them off by a comment at its top, `# pyright: reportUnknownMemberType=false` for the first.
  - docstrings.py checks the docstrings of classes, of their fields and type parameters, and of functions of more than three lines, which ruff does not;
  - conventions.py checks the rule on values that belong together: no tuple of fixed length in a signature, but one of type parameters alone, and no `NamedTuple`. It also refuses a body over the hard cap of "All code", "Length";
  - at each cleanup, mutation.py tests by mutation the tests of a project's own Python code, against "All code", "Tests" (AGENTS.recurring.md, "1. The cleanup").
