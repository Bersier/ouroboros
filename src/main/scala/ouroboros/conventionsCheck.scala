package ouroboros

import java.io.File
import java.nio.file.{Files, Path}

/**
  * Checks the code conventions of CONVENTIONS.md that a scanner can decide, over the Scala sources:
  *   - a closing bracket on another line than its opener starts its line, after other closers at most, at the
  *     indentation of the opener's line, and a list closed on its own line ends with a trailing comma;
  *   - no `{ case` blocks;
  *   - no tabs, no trailing whitespace, and a newline at the end of the file;
  *   - no concrete member of a trait that is neither final nor private, a method being abstract or final;
  *   - a file name with a lower-case initial;
  *   - no value, field or method whose name starts with a capital;
  *   - a docstring's opening and closing marks on lines of their own;
  *   - a docstring before every definition whose body spans more than three lines, a `val` local to a body aside
  *     ([[definitionViolations]]), no body of more than [[hardCap]] logical lines ([[logicalLines]]), and no line
  *     longer than [[longestLine]] characters;
  *   - a docstring that documents each parameter of a class or a trait, its type parameters included, but those
  *     marked `override` and those forwarded as they are to what it extends ([[parameterViolations]]);
  *   - no tuple in a signature, but one of type parameters alone ([[tupleViolations]]);
  *   - no local `var`: a `var` is a field of a class, a trait or an object ([[localVarViolations]]);
  *   - no value reached by its position, as a tuple's `._1` ([[positionViolations]]);
  *   - no cast without a `//` comment on its line ([[castViolations]]).
  * Comments, string literals (their interpolations included), and character literals are blanked out before the
  * brackets and the definitions are checked, so that what they hold does not count. In Markdown files, the code blocks
  * tagged `scala` are checked by the same rules, and every other block of several lines by the bracket rules, as
  * CONVENTIONS.md, "Brackets", requires, but for blocks tagged `json` or `text`. Two kinds of files are left out, as by
  * the shared Python tools: the Markdown files that the project's pyproject.toml lists among its records ([[records]]),
  * and the copies of shared files, known by their stamp line ([[stamp]]), which Ouroboros checks at their source.
  *
  * Run with `--long`, it lists instead each body of more than [[softCap]] logical lines that JUDGED.md does not list
  * as judged acceptable, with the hash to record there, for a cleanup to judge (CONVENTIONS.md, "All code", "Length").
  */
object ConventionsCheck:
  /**
    * The most characters a line may hold.
    */
  private val longestLine = 120

  /**
    * The most logical lines that a body may hold, a definition's or a case's of a pattern match.
    */
  private val hardCap = 25

  /**
    * The most logical lines that a body holds without being listed at a cleanup, for a judgment.
    */
  private val softCap = 15

  /**
    * The name under which JUDGED.md lists the bodies judged acceptable.
    */
  private val judgedName = "ouroboros.ConventionsCheck"

  /**
    * One violation, at a line of a file.
    *
    * @param file the file
    * @param line the line's number, from 1
    * @param message what is wrong
    */
  final case class Violation(file: File, line: Int, message: String):
    override def toString: String = s"${file.getPath}:$line: $message"

  /**
    * The outcome over the files checked.
    *
    * @param fileCount the number of files checked
    * @param violations the violations found
    */
  final case class Report(fileCount: Int, violations: List[Violation])

  /**
    * The violations found in one file, in the order found.
    *
    * @param file the file
    */
  private final class Found(file: File):
    private val found = List.newBuilder[Violation]

    /**
      * Records the violation [[message]] at the line [[line]], counted from 1.
      */
    def report(line: Int, message: String): Unit =
      found.addOne(Violation(file = file, line = line, message = message)): Unit

    /**
      * The violations recorded.
      */
    def all: List[Violation] = found.result()

  /**
    * Checks the Scala sources and Markdown files under the roots given in [[args]]; by default, those of
    * src/main/scala and src/test/scala that exist, since a project may have only one of them, and the repository's
    * Markdown files.
    */
  def main(args: Array[String]): Unit =
    val listing = args.headOption.contains("--long")
    val named = if listing then args.toList.tail else args.toList
    val roots =
      if named.isEmpty then
        val sources = List("src/main/scala", "src/test/scala").filter(File(_).isDirectory).map(File(_))
        sources ::: markdownFiles(Path.of(""))
      else named.map(File(_))
    if listing then
      val long = longBodies(roots, judged(Path.of("lalima/JUDGED.md")))
      Failures.report("ConventionsCheck", long.map(_.toString), n => s"$n long bodies not judged acceptable")
    else
      val report = check(roots)
      Failures.report(
        checkName = "ConventionsCheck",
        failures = report.violations.map(_.toString),
        summary = n => s"${report.fileCount} files, $n violations",
      )

  /**
    * The hashes that the JUDGED.md at [[path]] lists under [[judgedName]], none if there is no such file.
    */
  private[ouroboros] def judged(path: Path): Set[String] =
    val line = """^- (\S+) ([0-9a-f]{12})\b.*$""".r
    if !Files.isRegularFile(path) then Set.empty
    else
      val lines = Files.readString(path).nn.split("\n").toList
      val hashes = lines.collect:
        case line(name, hash) if Option(name).contains(judgedName) => hash.nn
      hashes.toSet

  /**
    * The hash that names in JUDGED.md a finding whose text is [[text]], every character counting: the first 12
    * hexadecimal digits of its SHA-256, in UTF-8, as common.py's `exact_digest` computes it.
    */
  private[ouroboros] def exactDigest(text: String): String =
    val bytes = java.security.MessageDigest.getInstance("SHA-256").nn.digest(text.getBytes("UTF-8")).nn
    bytes.take(6).map(b => f"${b & 0xff}%02x").mkString

  /**
    * A body over the soft cap.
    *
    * @param file its file
    * @param line its first line's number, from 1
    * @param name the definition's name, or "a case of a match"
    * @param count its logical lines
    * @param text its text, from its first line to its last
    */
  private[ouroboros] final case class Body(file: File, line: Int, name: String, count: Int, text: String):
    override def toString: String = s"${file.getPath}:$line [${exactDigest(text)}]: $name, $count logical lines"

  /**
    * The bodies of the Scala sources under the [[roots]] over the soft cap whose hashes are not among [[known]].
    */
  private[ouroboros] def longBodies(roots: List[File], known: Set[String]): List[Body] =
    val files = roots.flatMap(ownFiles).filter(_.getName.endsWith(".scala"))
    val all = files.flatMap(file => bodiesIn(file, Files.readString(file.toPath).nn.replace("\r\n", "\n")))
    all.filter(b => b.count > softCap && !known(exactDigest(b.text)))

  /**
    * The words of the stamp line that starts a copy of a shared file, as ouroboros.Sync writes it and hygiene.py's
    * `STAMP` reads it.
    */
  private val stamp = """copy of ouroboros's \S+; edit it there\. sha256:[0-9a-f]{16}""".r

  /**
    * Whether the [[file]] is a copy of a shared file, its first line a stamp.
    */
  private[ouroboros] def isCopy(file: File): Boolean =
    val text = Files.readString(file.toPath).nn
    stamp.findFirstIn(text.takeWhile(_ != '\n')).nonEmpty

  /**
    * The [[sourceFiles]] under [[root]] but the copies of shared files.
    */
  private def ownFiles(root: File): List[File] = sourceFiles(root).filterNot(isCopy)

  /**
    * Checks every .scala and .md file among the [[roots]], each a file or a folder, but the copies of shared files.
    */
  def check(roots: List[File]): Report =
    val files = roots.flatMap(ownFiles)
    Report(fileCount = files.length, violations = files.flatMap(violationsIn))

  /**
    * The table `[tool.ouroboros]` of a pyproject.toml, its text up to the next table the first group.
    */
  private val ouroborosTable = """(?ms)^\[tool\.ouroboros\][ \t]*$(.*?)(?=^\[|\z)""".r

  /**
    * The setting `records` of that table, a list of texts, with what stands between the brackets the first group.
    */
  private val recordList =
    """(?m)^records[ \t]*=[ \t]*\[((?:[\s,]|#[^\n]*|"[^"\\\n]*"|'[^'\n]*')*)\]""".r

  /**
    * A comment, or a text in either quote, in that list, the text the first or the second group.
    */
  private val listedText = """#[^\n]*|"([^"\n]*)"|'([^'\n]*)'""".r

  /**
    * The glob patterns of the project's records, the files that it keeps as they are, which the pyproject.toml of the
    * repository at [[root]] lists under `[tool.ouroboros]`, as common.py's `records` reads them; none without that
    * file or that list. A list of another form than the texts in quotes that common.py accepts is an error, rather
    * than read as empty.
    */
  private[ouroboros] def records(root: Path): List[String] =
    val settings = root.resolve("pyproject.toml").nn
    val text = if Files.isRegularFile(settings) then Files.readString(settings).nn.replace("\r\n", "\n") else ""
    val table = ouroborosTable.findFirstMatchIn(text).fold("")(_.group(1).nn)
    recordList.findFirstMatchIn(table) match
      case Some(list) =>
        val texts = listedText.findAllMatchIn(list.group(1).nn).toList
        texts.flatMap(found => Option(found.group(1)).orElse(Option(found.group(2))))
      case None if table.linesIterator.exists(_.startsWith("records")) =>
        throw IllegalStateException(s"${settings.toString}: the setting `records` is not a plain list of texts")
      case None => Nil

  /**
    * The Markdown files of the repository at [[root]], those that git tracks or would track and that the working tree
    * holds, without ignore/, Director's folder, which Lalima does not read, without Director's message, which stays as
    * Director wrote it, and without the project's [[records]]. A file deleted but not yet staged is left out, though
    * git still lists it. Each file's path is [[root]]'s followed by
    * the file's path in the repository. A failure of git, as outside a repository, is an error, so that no run passes
    * having read no Markdown file.
    */
  private[ouroboros] def markdownFiles(root: Path): List[File] =
    val listing = List("git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "*.md")
    val process = ProcessBuilder((listing ::: records(root).map(pattern => s":(exclude,glob)$pattern"))*)
      .directory(root.toAbsolutePath.nn.toFile)
      .redirectErrorStream(true)
      .start()
      .nn
    val output = String(process.getInputStream.nn.readAllBytes(), "UTF-8")
    if process.waitFor() != 0 then throw IllegalStateException(s"git ls-files failed in ${root.toString}: $output")
    else
      def isDirectors(path: String): Boolean = path.startsWith("ignore/") || path == "DIRECTOR_ANSWER.md"
      val paths = output.split('\u0000').toList.filter(p => p.nonEmpty && !isDirectors(p)).sorted
      paths.map(root.resolve(_).nn.toFile.nn).filter(_.isFile)

  /**
    * Whether the file at [[file]] is one that the scanner reads: a Scala source or a Markdown file.
    */
  private def scanned(file: File): Boolean =
    file.getName.endsWith(".scala") || file.getName.endsWith(".md")

  /**
    * The files that the scanner reads under [[root]], a file or a folder, a folder's depth first, its entries taken in
    * the order of their names.
    */
  private def sourceFiles(root: File): List[File] =
    if root.isFile then List(root).filter(scanned)
    else if !root.isDirectory then
      throw IllegalArgumentException(s"neither a file nor a folder: ${root.getPath}")
    else
      root.listFiles().toList.sortBy(_.getName).flatMap: entry =>
        if entry.isDirectory then sourceFiles(entry) else List(entry).filter(scanned)

  /**
    * A code block of a Markdown file.
    *
    * @param tag the language that its opening fence names, empty if none
    * @param first the index of its first line of code, from 0
    * @param last the index of its last line of code
    */
  private final case class Block(tag: String, first: Int, last: Int)

  /**
    * The tags of the code blocks that are not checked: JSON, whose syntax forbids a trailing comma, and text, such as
    * a diagram or mathematics, which is not code.
    */
  private val uncheckedTags = Set("json", "text")

  /**
    * Whether the [[line]] opens or closes a code block.
    */
  private def isFence(line: String): Boolean = line.trim.startsWith("```")

  /**
    * The code blocks of a Markdown file of the [[lines]], in order.
    */
  private def blocks(lines: List[String]): List[Block] =
    val start = (List.empty[Block], Option.empty[Block])
    val (found, _) = lines.zipWithIndex.foldLeft(start): (state, numbered) =>
      val (line, index) = numbered
      state match
        case (done, None) if isFence(line) => (
          done,
          Some(Block(tag = line.trim.stripPrefix("```").trim, first = index + 1, last = index)),
        )
        case (done, Some(open)) if isFence(line) => (
          open.copy(last = index - 1) :: done,
          None,
        )
        case _ => state
    found.reverse

  /**
    * The [[lines]] of a Markdown file with every line blanked but those of the [[chosen]] code blocks, so that the
    * rules read the blocks at their own line numbers, the text ending with a newline.
    */
  private def kept(lines: List[String], chosen: List[Block]): String =
    val inside = chosen.flatMap(block => block.first to block.last).toSet
    lines.zipWithIndex.map((line, index) => if inside(index) then line else "").mkString("\n").stripSuffix("\n") + "\n"

  /**
    * The violations in the Markdown [[file]] of text [[read]]: every rule of Scala in its blocks tagged `scala`, and
    * the bracket rules, read as a notation's, in its other blocks of several lines, but for the unchecked tags.
    */
  private def markdownViolations(file: File, read: String): List[Violation] =
    val lines = read.split("\n", -1).toList
    val (scala, others) = blocks(lines).partition(_.tag == "scala")
    val checked = others.filter(block => block.last > block.first && !uncheckedTags(block.tag))
    val (hashed, notation) = checked.partition(block => hashTags(block.tag))
    codeViolations(file, kept(lines, scala))
      ::: Brackets(file, kept(lines, hashed), Lexing.Hash).violations
      ::: Brackets(file, kept(lines, notation), Lexing.Notation).violations

  /**
    * The violations in [[file]] of the rules that one file decides.
    */
  private def violationsIn(file: File): List[Violation] =
    val read: String = Files.readString(file.toPath).replace("\r\n", "\n")
    if file.getName.endsWith(".md") then markdownViolations(file, read)
    else
      val nameViolation =
        if file.getName.headOption.exists(_.isUpper) then
          List(Violation(file, 1, "the file name starts with a capital"))
        else Nil
      nameViolation ::: codeViolations(file, read)

  /**
    * The violations of the rules of Scala in the [[text]] of [[file]], the file's name aside.
    */
  private def codeViolations(file: File, text: String): List[Violation] =
    whitespaceViolations(file, text)
      ::: nameViolations(file, text)
      ::: docstringViolations(file, text)
      ::: traitMethodViolations(file, text)
      ::: bracketViolations(file, text)
      ::: definitionViolations(file, text)
      ::: parameterViolations(file, text)
      ::: lengthViolations(file, text)
      ::: localVarViolations(file, text)
      ::: positionViolations(file, text)
      ::: castViolations(file, text)
      ::: tupleViolations(file, text)

  /**
    * A tuple among the types of a signature.
    *
    * @param components the types of its components, without their names
    * @param named whether its components are named, as in `(sub: Code, sup: Code)`
    */
  private final case class TupleType(components: List[String], named: Boolean)

  /**
    * A component of a named tuple, its name then its colon, the type being the first group.
    */
  private val namedComponent = """(?s)^\s*\w+\s*:(?!:)(.*)$""".r

  /**
    * The type of a tuple's component, written as [[part]], without its name if it has one.
    */
  private def componentType(part: String): String =
    part match
      case namedComponent(type_) => type_.nn.trim
      case _ => part.trim

  /**
    * The modifiers that may open the declaration of a definition or of a class, as a regular expression.
    */
  private val modifiers =
    """((private|protected|final|override|inline|implicit|transparent|sealed|abstract|case|open|into)"""
      + """(\[\w+\])?\s+)*"""

  /**
    * The start of a trimmed line that declares a definition, a class, a trait, an enum or an enum's case with
    * fields, after its modifiers.
    */
  private val signedStart = raw"""^$modifiers(def|class|trait|enum)\s|^case\s+[A-Z]\w*\s*[\[(](?!.*=>)""".r

  /**
    * A declaration's signature.
    *
    * @param text its text, comments and literals blanked
    * @param alias whether it defines a type, so that its text after the `=` is a type too
    */
  private final case class Declared(text: String, alias: Boolean)

  /**
    * The annotations that may open the line of a definition, as a regular expression.
    */
  private val annotations = """(@[\w.]+(\([^()]*\))?\s+)*"""

  /**
    * The start of a trimmed line that declares a `val` or a `var`, after its annotations and its modifiers.
    */
  private val valueStart =
    raw"""^$annotations((private|protected|final|override|lazy|implicit)(\[\w+\])?\s+)*(val|var)\s""".r

  /**
    * The start of a trimmed line that declares a type, after its modifiers.
    */
  private val typeStart = """^((private|protected|final|override|opaque)(\[\w+\])?\s+)*type\s""".r

  /**
    * The name of a definition, a class, a trait, an enum, an enum's case or a type, followed by the bracket that
    * opens its type parameters.
    */
  private val typeParameterList = """\b(def|class|trait|enum|type|case)\s+\w+\s*\[""".r

  /**
    * A type parameter's declaration, its variance then its name, the first group, then its bounds, if any.
    */
  private val typeParameterName = """(?s)^[+-]?(\w+).*$""".r

  /**
    * The index of the bracket that closes the one at [[open]] in [[text]], or the text's length where none does.
    */
  private def closing(text: String, open: Int): Int =
    /**
      * The index of that bracket, the scan being at [[k]], at the bracket [[depth]] before it.
      */
    @annotation.tailrec
    def from(k: Int, depth: Int): Int =
      if k >= text.length then text.length
      else
        val next = depthAfter(text(k), depth)
        if next == 0 then k else from(k + 1, next)
    from(open + 1, 1)

  /**
    * The parts of [[text]] between its commas outside brackets.
    */
  private def topLevelParts(text: String): List[String] =
    val depths = text.scanLeft(0)((depth, c) => depthAfter(c, depth))
    val commas = text.indices.toList.filter(k => text(k) == ',' && depths(k) == 0)
    (-1 :: commas).zip(commas :+ text.length).map((start, end) => text.slice(start + 1, end))

  /**
    * The names of the type parameters that a [[signature]] declares, in the brackets after its name, without
    * their variances and bounds.
    */
  private def typeParameters(signature: String): Set[String] =
    val names = typeParameterList.findFirstMatchIn(signature).toList.flatMap: found =>
      val open = found.end - 1
      topLevelParts(signature.slice(open + 1, closing(signature, open))).map(_.trim).collect:
        case typeParameterName(name) => name.nn
    names.toSet

  /**
    * Whether the round bracket at [[k]] in a [[signature]] opens a type. It opens a parameter list or an argument
    * list instead where it follows a name or a closing bracket, and a default value where it follows an `=`, but in
    * a type's definition, an [[alias]].
    */
  private def opensType(signature: String, k: Int, alias: Boolean): Boolean =
    signature.take(k).reverseIterator.find(c => !c.isWhitespace) match
      case Some(c) if c.isLetterOrDigit || c == '_' || c == ')' || c == ']' => false
      case Some('=') => alias
      case _ => true

  /**
    * The indices of the characters of a [[signature]] that its parameters' default values hold: from each defining
    * `=` within brackets to the comma or the bracket that ends its parameter.
    */
  private def defaults(signature: String): Set[Int] =
    val depths = signature.scanLeft(0)((depth, c) => depthAfter(c, depth))
    val held = signature.indices.toList.filter(k => depths(k) > 0 && defining(signature, k)).flatMap: k =>
      val ends = (k until signature.length).find: i =>
        depths(i + 1) < depths(k) || signature(i) == ',' && depths(i) == depths(k)
      k until ends.getOrElse(signature.length)
    held.toSet

  /**
    * The tuples among the types of a declaration's [[signature]], its comments and literals blanked: each pair of
    * round brackets that opens a type and holds a comma or a named component outside nested brackets, unless an
    * arrow follows it, which makes it a function's parameters. [[alias]] says whether the signature defines a type.
    */
  private def tuples(signature: String, alias: Boolean): List[TupleType] =
    val skipped = if alias then Set.empty[Int] else defaults(signature)
    val opening = signature.indices.toList.filter: k =>
      signature(k) == '(' && !skipped.contains(k) && opensType(signature, k, alias)
    opening.flatMap: open =>
      val close = closing(signature, open)
      val after = signature.drop(close + 1).trim
      val parts = topLevelParts(signature.slice(open + 1, close))
      val named = parts.exists(namedComponent.matches)
      val function = after.startsWith("=>") || after.startsWith("?=>")
      Option.when((parts.size > 1 || named) && !function):
        TupleType(parts.map(componentType), named)

  /**
    * The line of code whose body holds the line [[line]] of the [[code]], comments and literals blanked: the nearest
    * line of code above it with less indentation, past the lines that close a header's brackets.
    */
  private def owner(code: Array[String], line: Int): Option[Int] =
    def indentation(at: Int): Int = code(at).takeWhile(_ == ' ').length
    (line - 1 to 0 by -1).find: above =>
      val trimmed = code(above).trim
      val closing = trimmed.startsWith(")") || trimmed.startsWith("]")
      trimmed.nonEmpty && indentation(above) < indentation(line) && !closing

  /**
    * The lines of the [[code]] whose bodies hold the line [[line]], the nearest first.
    */
  private def enclosing(code: Array[String], line: Int): List[Int] =
    owner(code, line).fold(Nil)(above => above :: enclosing(code, above))

  /**
    * The rule of CONVENTIONS.md, "Scala", "Types", that values that belong together are a type of their own, over
    * the [[text]] of one [[file]]: no tuple in the signature of a definition, a class, a trait, an enum, an enum's
    * case, a field or a type, but a tuple whose every component is a type parameter of the declaration or of one
    * that holds it, as in a generic `zip`. A named tuple is reported too. A tuple inside a body, as in a local value,
    * is allowed.
    */
  private def tupleViolations(file: File, text: String): List[Violation] =
    val code = String(codeOnly(text)).split("\n", -1)
    /**
      * The signature declared on the line [[line]], with whether it defines a type, if the line declares one.
      */
    def declared(line: Int): Option[Declared] =
      val trimmed = code(line).trim
      def field = owner(code, line).exists(opensBody(code, _))
      if signedStart.findFirstIn(trimmed).nonEmpty then
        Some(Declared(signatureFrom(code, line).text, alias = false))
      else if valueStart.findFirstIn(trimmed).nonEmpty && field then
        Some(Declared(signatureFrom(code, line).text, alias = false))
      else if typeStart.findFirstIn(trimmed).nonEmpty then
        Some(Declared(trimmed, alias = true))
      else None
    code.indices.toList.flatMap: line =>
      declared(line).flatMap: signature =>
        val allowed = typeParameters(signature.text) ++ enclosing(code, line).flatMap(h => typeParameters(code(h)))
        val wrong = tuples(signature.text, signature.alias).exists: tuple =>
          tuple.named || !tuple.components.forall(allowed.contains)
        Option.when(wrong):
          val message = "a tuple in a signature: give it a type of its own, unless it holds type parameters"
          Violation(file, line + 1, message)

  /**
    * A tuple's field reached by its position, `._1` to `._9`, not followed by a letter, a digit or an underscore.
    */
  private val position = """\._[1-9](?!\w)""".r

  /**
    * The rule of CONVENTIONS.md, "Scala", "Keyed access", that no value is reached by its position, over the [[text]]
    * of one [[file]], its comments and literals blanked: a line that reaches a tuple's field by `._1` to `._9`.
    */
  private def positionViolations(file: File, text: String): List[Violation] =
    String(codeOnly(text)).split("\n", -1).zipWithIndex.toList.collect:
      case (content, index) if position.findFirstIn(content).nonEmpty =>
        Violation(file, index + 1, "a value reached by its position: name it, by a pattern or a type of its own")

  /**
    * The rule of CONVENTIONS.md, "Scala", "Types", that a cast says why it holds, over the [[text]] of one [[file]]:
    * a line whose code, comments and literals blanked, holds `asInstanceOf` has a `//` comment after it, one that the
    * blanking took for a comment, since everything after it on the line is blanked too.
    */
  private def castViolations(file: File, text: String): List[Violation] =
    val code = String(codeOnly(text)).split("\n", -1)
    val lines = text.split("\n", -1)
    code.indices.toList
      .filter(index => code(index).contains("asInstanceOf"))
      .filterNot: index =>
        val cast = code(index).indexOf("asInstanceOf")
        val comment = lines(index).indexOf("//", cast)
        comment >= 0 && code(index).drop(comment).isBlank
      .map(index => Violation(file, index + 1, "a cast without a `//` comment on its line saying why it holds"))

  /**
    * A definition of the code, a `def` or a `val`.
    *
    * @param line the index of the line of its `def` or `val`, from 0
    * @param bodyLineCount the number of lines of its body after its signature, blank lines left out
    * @param overriding whether it is marked `override`, its description then being the docstring of the definition
    *                   it implements
    */
  private final case class Definition(line: Int, bodyLineCount: Int, overriding: Boolean)

  /**
    * Where a definition lies in its file.
    *
    * @param start the index of the line of its `def`
    * @param signature its signature's text, up to its defining `=`
    * @param bodyLines the indices of its body's lines after its signature, blank lines left out
    */
  private final case class Span(start: Int, signature: String, bodyLines: Set[Int])

  /**
    * Where a case of a pattern match lies in its file.
    *
    * @param start the index of its `case` line
    * @param lines the indices of its lines, its `case` line and the deeper lines after it, blank lines left out
    */
  private final case class CaseSpan(start: Int, lines: Set[Int])

  /**
    * Where the definitions, the cases of pattern matches and the logical lines lie in a file.
    *
    * @param definitions where each definition lies
    * @param cases where each case of a pattern match lies
    * @param logical the indices of the lines that open a logical line ([[logicalLines]])
    */
  private final case class Layout(definitions: List[Span], cases: List[CaseSpan], logical: Set[Int])

  /**
    * The start of a trimmed line that continues the line before: a `.`, a closing bracket, or an infix operator
    * followed by a blank or the line's end, such as `&&` or `::`.
    */
  private val continuation = """^(\.|[)\]}]|[!#%&*+\-/:<=>?^|~\\]+(\s|$))""".r

  /**
    * The indices of the [[code]]'s lines, its comments and literals blanked, that open a logical line: a line with
    * code counts unless it starts inside an open parenthesis or square bracket, opens with an annotation, which
    * belongs to the definition below it, or continues the line before ([[continuation]]). So a statement counts once
    * however many lines it spans, but a `val` whose value starts on the next line counts twice, and the statements of
    * a lambda inside parentheses do not count, whereas those of one after a colon do.
    */
  private def logicalLines(code: Array[String]): Set[Int] =
    def roundOrSquare(depth: Int, c: Char): Int =
      if c == '(' || c == '[' then depth + 1 else if c == ')' || c == ']' then depth - 1 else depth
    val depths = code.scanLeft(0)((depth, line) => math.max(0, line.foldLeft(depth)(roundOrSquare)))
    def opens(trimmed: String): Boolean =
      trimmed.nonEmpty && !trimmed.startsWith("@") && continuation.findFirstIn(trimmed).isEmpty
    code.indices.filter(i => depths(i) == 0 && opens(code(i).trim)).toSet

  /**
    * The start of a trimmed line that opens a case of a pattern match, rather than a case class, a case object or an
    * enum's case: `case`, then a `=>` on the same line.
    */
  private val caseStart = """^case\s(?!(class|object)\s).*=>""".r


  /**
    * The start of a trimmed line that opens a definition: its annotations and its modifiers, then `def`.
    */
  private val definitionStart =
    raw"""^$annotations((private|protected|final|override|inline|implicit|transparent)(\[\w+\])?\s+)*def\s""".r

  /**
    * The `override` among the annotations and the modifiers that open a trimmed line.
    */
  private val overrideModifier =
    raw"""^$annotations((private|protected|final|inline|implicit|transparent|lazy)(\[\w+\])?\s+)*override\s""".r

  /**
    * Where the definitions and the cases of pattern matches lie in the [[code]]'s lines, its comments and literals
    * blanked: the lines of each are those after its opening line, until one indented no deeper than that line.
    */
  private def layoutOf(code: Array[String]): Layout =
    val spans = opening(code, definitionStart).map(spanFrom(code, _))
    val cases = opening(code, caseStart).map(start => CaseSpan(
      start = start,
      lines = deeper(code, start, start + 1) + start,
    ))
    Layout(definitions = spans, cases = cases, logical = logicalLines(code))

  /**
    * The indices of the [[code]]'s lines that, trimmed, open as [[start]] says.
    */
  private def opening(code: Array[String], start: scala.util.matching.Regex): List[Int] =
    code.indices.toList.filter(i => start.findFirstIn(code(i).trim).nonEmpty)

  /**
    * Where the definition that starts on the line [[start]] of the [[code]] lies.
    */
  private def spanFrom(code: Array[String], start: Int): Span =
    val signature = signatureFrom(code, start)
    Span(start = start, signature = signature.text, bodyLines = deeper(code, start, signature.end + 1))

  /**
    * The indices of the [[code]]'s lines from the line [[from]] on, blank lines left out, until one indented no deeper
    * than the line [[opener]].
    */
  private def deeper(code: Array[String], opener: Int, from: Int): Set[Int] =
    def indentation(line: Int): Int = code(line).takeWhile(_ == ' ').length
    def inBlock(i: Int): Boolean =
      i < code.length && (code(i).trim.isEmpty || indentation(i) > indentation(opener))
    Iterator.from(from).takeWhile(inBlock).filter(i => code(i).trim.nonEmpty).toSet

  /**
    * How many logical lines the [[lines]] of a body, opened by the line [[opener]], hold, leaving out those of the
    * bodies of the definitions and of the cases of pattern matches starting among them, each measured as a body of its
    * own. A nested definition's first line counts, as a statement of the body.
    */
  private def logicalLineCount(lines: Set[Int], opener: Int, layout: Layout): Int =
    val inDefinitions = layout.definitions.filter(s => lines.contains(s.start)).flatMap(_.bodyLines)
    val inCases = layout.cases.filter(c => c.start != opener && lines.contains(c.start)).flatMap(_.lines)
    val inner = (inDefinitions ++ inCases).toSet
    lines.count(i => !inner.contains(i) && layout.logical.contains(i))

  /**
    * The definitions in the [[code]]'s lines, its comments and literals blanked, that need a docstring where they are
    * long: each `def`, and each `val` but one local to a body, which is read only where it stands.
    */
  private def definitions(code: Array[String]): List[Definition] =
    val fields = opening(code, valueStart).filter(line => owner(code, line).forall(opensBody(code, _)))
    (opening(code, definitionStart) ::: fields).map(spanFrom(code, _)).map: span =>
      Definition(
        line = span.start,
        bodyLineCount = span.bodyLines.size,
        overriding = overrideModifier.findFirstIn(code(span.start).trim).nonEmpty,
      )

  /**
    * A definition's name in its [[signature]].
    */
  private val definitionName = """\bdef\s+([^\s(\[:=]+)""".r

  /**
    * The bodies of the Scala [[file]], whose text is [[text]]: each definition's and each case's of a pattern match,
    * with its logical lines, in the order of their first lines.
    */
  private def bodiesIn(file: File, text: String): List[Body] =
    val original = text.split("\n", -1)
    val code = String(codeOnly(text)).split("\n", -1)
    val layout = layoutOf(code)
    def measured(start: Int, lines: Set[Int], name: String): Body =
      val last = (lines + start).max
      val own = original.slice(start, last + 1).mkString("\n")
      Body(file, start + 1, name, logicalLineCount(lines, start, layout), own)
    val ofDefinitions = layout.definitions.map: span =>
      val name = definitionName.findFirstMatchIn(span.signature).map(_.group(1).nn).getOrElse("a definition")
      measured(span.start, span.bodyLines, name)
    val ofCases = layout.cases.map(c => measured(c.start, c.lines, caseName))
    (ofDefinitions ::: ofCases).sortBy(_.line)

  /**
    * The name of a body that is a case of a pattern match.
    */
  private val caseName = "a case of a match"

  /**
    * A definition's signature.
    *
    * @param end the index of its last line, the line where its brackets close and its defining `=` comes, or where
    *   it ends without one
    * @param text its text, up to that `=`
    */
  private final case class Signature(end: Int, text: String)

  /**
    * The signature of the definition that starts on the line [[start]] of [[code]].
    */
  private def signatureFrom(code: Array[String], start: Int): Signature =
    val text = StringBuilder()
    /**
      * Adds the characters of [[content]] from its character [[k]] on, at the bracket [[depth]], to [[text]], up to
      * a defining `=`: the bracket depth at the line's end, or none if such an `=` ends the signature.
      */
    @annotation.tailrec
    def scanned(content: String, k: Int, depth: Int): Option[Int] =
      if k == content.length then Some(depth)
      else
        val next = depthAfter(content(k), depth)
        if next == 0 && defining(content, k) then None
        else
          text += content(k)
          scanned(content, k + 1, next)
    /**
      * The signature from the line [[line]] on, at the bracket [[depth]].
      */
    @annotation.tailrec
    def from(line: Int, depth: Int): Signature =
      if line >= code.length then Signature(line, text.toString)
      else
        val atEnd = scanned(code(line), 0, depth)
        text += ' '
        atEnd match
          case Some(open) if open > 0 || line + 1 < code.length && code(line + 1).trim.startsWith(")") =>
            from(line + 1, open)
          case _ => Signature(line, text.toString)
    from(start, 0)

  /**
    * The bracket depth after the character [[c]], at the depth [[depth]] before it.
    */
  private def depthAfter(c: Char, depth: Int): Int =
    if c == '(' || c == '[' || c == '{' then depth + 1
    else if c == ')' || c == ']' || c == '}' then depth - 1
    else depth

  /**
    * Whether the `=` at [[k]] in [[content]] defines, rather than being part of `=>`, `==`, `<=`, `>=` or `!=`.
    */
  private def defining(content: String, k: Int): Boolean =
    def at(i: Int): Char = if i >= 0 && i < content.length then content(i) else ' '
    content(k) == '=' && at(k + 1) != '=' && at(k + 1) != '>' && !"=<>!:".contains(at(k - 1))

  /**
    * The rules on definitions over the [[text]] of one [[file]]: a docstring before every definition whose body spans
    * more than three lines, but one marked `override` and a `val` local to a body; and no body, a definition's or a
    * case's of a pattern match, of more than [[hardCap]] logical lines.
    */
  private def definitionViolations(file: File, text: String): List[Violation] =
    val original = text.split('\n')
    val code = String(codeOnly(text)).split("\n", -1)
    val ofDefinitions = definitions(code).flatMap: d =>
      val previous = original.take(d.line).reverseIterator.map(_.trim).find(l => l.nonEmpty && !l.startsWith("@"))
      val undocumented = d.bodyLineCount > 3 && !d.overriding && !previous.exists(_.endsWith("*/"))
      Option.when(undocumented)(Violation(file, d.line + 1, "a definition of more than three lines has no docstring"))
    val long = bodiesIn(file, text).filter(_.count > hardCap).map: b =>
      val what = if b.name == caseName then "a case" else "a body"
      Violation(file, b.line, s"$what of ${b.count} logical lines, over $hardCap: split it into named definitions")
    (ofDefinitions ::: long).sortBy(_.line)

  /**
    * The start of a trimmed line that declares a class or a trait, after its modifiers.
    */
  private val classStart = raw"""^$modifiers(class|trait)\s""".r

  /**
    * What may stand between the name or the type parameters of a class and its parameters: the modifier of its
    * constructor.
    */
  private val constructorModifier = """^\s*((private|protected)(\[\w+\])?\s*)?""".r

  /**
    * A parameter's declaration, its modifiers the first group, then its name, the second, then its colon.
    */
  private val parameterName =
    """^\s*((?:(?:using|implicit|private|protected|override|final|inline|val|var)(?:\[\w+\])?\s+)*)(\w+)\s*:""".r

  /**
    * The contents of the parameter lists that [[text]] opens with, blanks between them skipped.
    */
  private def parameterLists(text: String): List[String] =
    val trimmed = text.trim
    if !trimmed.startsWith("(") then Nil
    else
      val end = closing(trimmed, 0)
      trimmed.slice(1, end) :: parameterLists(trimmed.drop(end + 1))

  /**
    * The names of the parameters that the [[signature]] of a class or a trait declares, but those marked `override`,
    * which the definition that they implement documents, and those without a name, as in `(using Ordering[A])`.
    */
  private def ownParameters(signature: String): List[String] =
    val typed = typeParameterList.findFirstMatchIn(signature).map(found => closing(signature, found.end - 1) + 1)
    val named = """\b(class|trait)\s+\w+""".r.findFirstMatchIn(signature).map(_.end)
    val rest = constructorModifier.replaceFirstIn(signature.drop(typed.orElse(named).getOrElse(signature.length)), "")
    parameterLists(rest).flatMap(topLevelParts).flatMap(parameterName.findFirstMatchIn).collect:
      case found if !found.group(1).nn.contains("override") => found.group(2).nn

  /**
    * The start of a trimmed line that continues the head of a class or a trait: a list of parameters, or what it
    * extends or derives.
    */
  private val headContinued = """^(\(|(extends|with|derives)\s)""".r

  /**
    * The head of the class or the trait that starts on the line [[line]] of the [[code]]: its signature, with the lines
    * below it that continue it.
    */
  private def headFrom(code: Array[String], line: Int): String =
    val signature = signatureFrom(code, line)
    val next = signature.end + 1
    if next < code.length && headContinued.findFirstIn(code(next).trim).nonEmpty
    then signature.text + headFrom(code, next)
    else signature.text

  /**
    * The contents of the brackets, round or square, that [[text]] holds outside other brackets.
    */
  private def topLevelLists(text: String): List[String] =
    text.indexWhere(c => c == '(' || c == '[') match
      case -1 => Nil
      case open =>
        val end = closing(text, open)
        text.slice(open + 1, end) :: topLevelLists(text.drop(end + 1))

  /**
    * An argument that is a name alone, the first group, after the name of the parameter that receives it, if given.
    */
  private val forwardedName = """^\s*(?:using\s+)?(?:\w+\s*=\s*)?(\w+)\s*$""".r

  /**
    * The parameters that the [[head]] of a class or a trait forwards as they are, as arguments or type arguments of
    * what it extends, as `A` and `support` are in `extends Base[A](support, f(x))`: each is a copy of a parameter that
    * is documented there.
    */
  private def forwarded(head: String): Set[String] =
    """\bextends\s""".r.findFirstMatchIn(head).toList
      .flatMap(found => topLevelLists(head.drop(found.end)))
      .flatMap(topLevelParts)
      .collect:
        case forwardedName(name) => name.nn
      .toSet

  /**
    * The docstring that ends just above the line [[line]] of the [[lines]], blank lines and annotations skipped; empty
    * if there is none.
    */
  private def docstringAbove(lines: Array[String], line: Int): String =
    val above = lines.take(line).reverse.dropWhile(l => l.isBlank || l.trim.startsWith("@"))
    if !above.headOption.exists(_.trim.endsWith("*/")) then ""
    else
      val inside = above.takeWhile(l => !l.trim.startsWith("/**"))
      inside.reverse.mkString("\n")

  /**
    * The rule of CONVENTIONS.md, "Scala", "Docstrings", that each parameter of a class or a trait is documented, over
    * the [[text]] of one [[file]]: the docstring of each has a line `@tparam` for each type parameter, and a line
    * `@param` for each other parameter, but those marked `override` and those [[forwarded]].
    */
  private def parameterViolations(file: File, text: String): List[Violation] =
    val lines = text.split("\n", -1)
    val code = String(codeOnly(text)).split("\n", -1)
    code.indices.toList.filter(line => classStart.findFirstIn(code(line).trim).nonEmpty).flatMap: line =>
      val head = headFrom(code, line)
      val docstring = docstringAbove(lines, line)
      val copies = forwarded(head)
      val required = typeParameters(head).toList.sorted.filterNot(copies).map(name => s"@tparam $name")
        ::: ownParameters(head).filterNot(copies).map(name => s"@param $name")
      val missing = required.filter(tag => s"(?m)\\Q$tag\\E\\b".r.findFirstIn(docstring).isEmpty)
      Option.when(missing.nonEmpty):
        Violation(file, line + 1, s"parameters without documentation: ${missing.mkString(", ")}")

  /**
    * The rule that a docstring's marks stand on lines of their own: the line that opens a docstring holds its
    * opening mark alone, and the line that closes it holds its closing mark alone.
    */
  private def docstringViolations(file: File, text: String): List[Violation] =
    val lines = text.split('\n').map(_.trim)
    /**
      * Whether the scan is within a docstring, after its opening line, once past the line [[trimmed]], [[inside]]
      * saying whether it was before that line.
      */
    def after(inside: Boolean, trimmed: String): Boolean =
      if !inside && trimmed.startsWith("/**")
      then !trimmed.contains("*/")
      else inside && !trimmed.contains("*/")
    val insideBefore = lines.scanLeft(false)(after)
    lines.indices.toList.flatMap: index =>
      val trimmed = lines(index)
      val opening = !insideBefore(index) && trimmed.startsWith("/**") && trimmed != "/**"
      val closing = insideBefore(index) && trimmed.contains("*/") && trimmed != "*/"
      Option.when(opening)(Violation(file, index + 1, "text on a docstring's opening line"))
        ++ Option.when(closing)(Violation(file, index + 1, "text on a docstring's closing line"))

  /**
    * The rule that a method is abstract or final: a member `def` of a trait with a body is a violation unless it
    * is `final` or `private`. A trait's members are the lines indented exactly two spaces past its header; a
    * header without a colon opens no body.
    */
  private def traitMethodViolations(file: File, text: String): List[Violation] =
    val found = Found(file)
    val lines = text.split('\n')
    /**
      * Checks the lines from the line [[index]] on, counted from 0, the open trait's members being indented by
      * [[memberIndentation]] there, -1 outside traits.
      */
    @annotation.tailrec
    def from(index: Int, memberIndentation: Int): Unit =
      if index < lines.length then
        val indentation = lines(index).takeWhile(_ == ' ').length
        val trimmed = lines(index).trim
        val openIndentation =
          if trimmed.nonEmpty && memberIndentation >= 0 && indentation < memberIndentation then -1
          else memberIndentation
        if trimmed.startsWith("sealed trait ") || trimmed.startsWith("trait ")
        then from(index + 1, if trimmed.endsWith(":") then indentation + 2 else -1)
        else
          if openIndentation >= 0 && indentation == openIndentation && overridable(trimmed) then
            found.report(index + 1, "a concrete method of a trait is not final")
          from(index + 1, openIndentation)
    from(0, -1)
    found.all

  /**
    * Whether the line [[trimmed]], a member of a trait, defines a method with a body that is neither final nor
    * private.
    */
  private def overridable(trimmed: String): Boolean =
    val words = trimmed.split(' ').toList
    val modifiers = words.takeWhile(_ != "def")
    val isDef = words.contains("def")
      && modifiers.forall(word => word == "override" || word == "protected" || word == "private" || word == "final")
    val concrete = trimmed.contains(" = ") || trimmed.endsWith(" =")
    isDef && concrete && !modifiers.contains("final") && !modifiers.contains("private")

  /**
    * The start of a trimmed line of code that declares a `var`, after its modifiers.
    */
  private val varStart = """^((private|protected|override|final)(\[\w+\])?\s+)*var\s""".r

  /**
    * The start of a trimmed line of code that opens the body of a class, a trait, an object or an enum, after its
    * modifiers, or the end of one that opens the body of an anonymous class.
    */
  private val bodyStart =
    val modifiers = """((private|protected|final|sealed|abstract|case|implicit|open)(\[\w+\])?\s+)*"""
    raw"""^$modifiers(class|trait|object|enum)\s|\bnew\s.*:$$""".r

  /**
    * The rule that a `var` is a field, over the [[text]] of one [[file]], its comments and literals blanked: a line
    * that declares a `var` lies directly in the body of a class, a trait, an object or an anonymous class, whose
    * header is the nearest line of code above it with less indentation, past the lines that close the header's
    * brackets.
    */
  private def localVarViolations(file: File, text: String): List[Violation] =
    val code = String(codeOnly(text)).split("\n", -1)
    code.indices.toList
      .filter(line => varStart.findFirstIn(code(line).trim).nonEmpty)
      .filterNot(line => owner(code, line).exists(opensBody(code, _)))
      .map(line => Violation(file, line + 1, "a local var: make its loop a tail-recursive definition or a fold"))

  /**
    * Whether the line [[header]] of the [[code]] opens the body of a class, a trait, an object or an enum.
    */
  private def opensBody(code: Array[String], header: Int): Boolean =
    bodyStart.findFirstIn(code(header).trim).nonEmpty

  /**
    * The rule that a line holds at most [[longestLine]] characters, over the [[text]] of one [[file]].
    */
  private def lengthViolations(file: File, text: String): List[Violation] =
    val found = Found(file)
    for (content, index) <- text.split('\n').zipWithIndex if content.length > longestLine do
      found.report(index + 1, s"a line of ${content.length.toString} characters, over $longestLine")
    found.all

  /**
    * A `def`, `val` or `var` whose name starts with a capital, the name its group.
    */
  private val capitalName = """\b(?:def|val|var)\s+([A-Z]\w*+)""".r

  /**
    * The rule that a value, a field or a method is named in lower camel case, over the [[text]] of one [[file]], its
    * comments and literals blanked: a `val`, `var` or `def` whose name starts with a capital, a pattern such as
    * `val Seq(a, b) = …` left out.
    */
  private def nameViolations(file: File, text: String): List[Violation] =
    val found = Found(file)
    for
      (content, index) <- String(codeOnly(text)).split("\n", -1).zipWithIndex
      m <- capitalName.findAllMatchIn(content)
      if content.drop(m.start).startsWith("def") || !content.drop(m.end).trim.startsWith("(")
    do
      val name: String = m.group(1).nn
      found.report(index + 1, s"the name $name starts with a capital")
    found.all

  /**
    * The rules on blanks over the [[text]] of one [[file]]: no trailing whitespace, no tab, and a newline at the end.
    */
  private def whitespaceViolations(file: File, text: String): List[Violation] =
    val found = Found(file)
    val lines = text.split('\n')
    for (content, index) <- lines.zipWithIndex do
      if content.endsWith(" ") || content.endsWith("\t") then found.report(index + 1, "trailing whitespace")
      if content.indexOf("\t") >= 0 then found.report(index + 1, "a tab character")
    if !text.endsWith("\n") then found.report(lines.length, "no newline at the end of the file")
    found.all

  private def closes(opener: Char): Char = opener match
    case '(' => ')'
    case '[' => ']'
    case _ => '}'

  /**
    * Whether the word `case` is the next code after the position [[start]] of [[code]], blanks skipped.
    */
  private def caseFollows(code: Array[Char], start: Int): Boolean =
    val found = code.indexWhere(c => c != ' ' && c != '\n' && c != '\t', start)
    val next = if found < 0 then code.length else found
    val end = next + 4
    val spelled = end <= code.length
      && code(next) == 'c'
      && code(next + 1) == 'a'
      && code(next + 2) == 's'
      && code(next + 3) == 'e'
    spelled && (end == code.length || !code(end).isLetterOrDigit)

  /**
    * The bracket rules over the [[text]] of one [[file]].
    */
  private def bracketViolations(file: File, text: String): List[Violation] =
    Brackets(file, text, Lexing.Scala).violations

  /**
    * How a text is read for its comments and literals:
    *   - as Scala;
    *   - as a language whose comments open with `#` and whose strings take either quote, such as Python or a shell;
    *   - as the notation of an untagged code block, such as that of a language that a project designs, whose strings
    *     are double-quoted and whose comments open with `//` or `--`, with no character literals.
    */
  private enum Lexing derives CanEqual:
    case Scala, Hash, Notation

  /**
    * The tags of the code blocks read with [[Lexing.Hash]].
    */
  private val hashTags = Set("python", "py", "sh", "bash", "shell", "console", "powershell", "ps1", "yaml", "toml")

  /**
    * A bracket left open, in a scan of brackets.
    *
    * @param bracket the bracket
    * @param line the index of its line, from 0
    */
  private final case class Opened(bracket: Char, line: Int)

  /**
    * A scan of the brackets of a file that records the violations of the bracket rules as it moves on.
    *
    * @param file the file, which the violations name
    * @param text its text, whose comments and literals the scan blanks
    * @param lexing how to tell these comments and literals
    */
  private final class Brackets(file: File, text: String, lexing: Lexing):
    private val found = Found(file)
    private val lines = text.split('\n')
    private val code = codeOnly(text, lexing)
    /**
      * The open brackets, innermost first.
      */
    private var stack: List[Opened] = Nil
    private var line = 0
    /**
      * Whether a code character has been seen on the current line.
      */
    private var lineHasCode = false
    /**
      * Whether every code character seen so far on the line is a closing bracket.
      */
    private var closersOnly = true
    /**
      * The last code character before the current one.
      */
    private var previous = ' '

    /**
      * Records a violation on the line of index [[at]], from 0.
      */
    private def report(at: Int, message: String): Unit = found.report(at + 1, message)

    private def indentation(at: Int): Int = lines(at).takeWhile(c => c == ' ' || c == '\t').length

    /**
      * The violations, every character scanned, one per line in the order of the lines: those of one line are one
      * violation, whose message joins theirs, since one fix of the line usually settles them all.
      */
    lazy val violations: List[Violation] =
      for i <- code.indices do step(i)
      stack.foreach(open => report(open.line, s"unclosed '${open.bracket}'"))
      val all = found.all
      all.map(_.line).distinct.sorted.map: line =>
        val ofLine = all.filter(_.line == line)
        ofLine.head.copy(message = ofLine.map(_.message).mkString("; "))

    /**
      * Scans the code character at [[i]].
      */
    private def step(i: Int): Unit =
      val c = code(i)
      if c == '\n'
      then
        line += 1
        lineHasCode = false
        closersOnly = true
      else if c != ' ' && c != '\t'
      then
        val closer = c == ')' || c == ']' || c == '}'
        if c == '(' || c == '[' || c == '{'
        then
          stack = Opened(c, line) :: stack
          if lexing == Lexing.Scala && c == '{' && caseFollows(code, i + 1) then
            report(line, "a `{ case` block: use the colon syntax")
        else if closer then close(c)
        lineHasCode = true
        if !closer then closersOnly = false
        previous = c

    /**
      * Checks the closing bracket [[c]] against the bracket it closes, the innermost one open.
      */
    private def close(c: Char): Unit =
      stack match
        case Opened(open, openLine) :: rest =>
          stack = rest
          if closes(open) != c then report(line, s"'$c' closes the '$open' of line ${openLine + 1}")
          else if openLine != line
          then
            if !closersOnly
            then
              report(line, s"'$c' closes the '$open' of line ${openLine + 1} but does not start its line")
            else if indentation(line) != indentation(openLine)
            then
              report(
                line,
                s"'$c' sits at indentation ${indentation(line)}, but the line of its '$open', "
                  + s"line ${openLine + 1}, has indentation ${indentation(openLine)}",
              )
            if !lineHasCode && c != '}' && previous != ',' && previous != open then
              report(line, s"no trailing comma before this '$c' (its '$open' is on line ${openLine + 1})")
        case Nil => report(line, s"unmatched '$c'")

  /**
    * The [[text]] with comments, string literals, and character literals replaced by spaces, newlines kept.
    */
  private def codeOnly(text: String, lexing: Lexing = Lexing.Scala): Array[Char] =
    val chars = text.toCharArray
    Blanking(chars, lexing).code(inInterpolation = false)
    chars

  /**
    * A scan through [[chars]] that blanks its comments and literals as it moves on, newlines kept.
    *
    * @param chars the text, blanked in place
    * @param lexing how the text is read
    */
  private final class Blanking(chars: Array[Char], lexing: Lexing):
    private val n = chars.length
    private var i = 0

    private def at(k: Int): Char = if k < n then chars(k) else ' '

    /**
      * Blanks the next [[count]] characters, newlines kept, and moves past them.
      */
    private def skip(count: Int): Unit =
      for k <- i until math.min(n, i + count) if chars(k) != '\n' do chars(k) = ' '
      i += count

    /**
      * Blanks a block comment, the comments nested in it included.
      */
    private def blockComment(): Unit =
      skip(2)
      /**
        * Blanks the rest of the comment, [[depth]] comments deep.
        */
      @annotation.tailrec
      def from(depth: Int): Unit =
        if i < n && depth > 0 then
          val opens = chars(i) == '/' && at(i + 1) == '*'
          val closes = chars(i) == '*' && at(i + 1) == '/'
          skip(if opens || closes then 2 else 1)
          from(if opens then depth + 1 else if closes then depth - 1 else depth)
      from(1)

    /**
      * Blanks a string literal, single or triple, its interpolations scanned as code.
      */
    private def string(): Unit =
      val triple = at(i + 1) == '"' && at(i + 2) == '"'
      skip(if triple then 3 else 1)
      @annotation.tailrec
      def rest(): Unit = if i < n && stringGoesOn(triple) then rest()
      rest()

    /**
      * Blanks the next character of a string literal, single or triple as [[triple]] says, or its escape, its
      * closing quotes, or its interpolation, scanned as code: whether the literal goes on after it.
      */
    private def stringGoesOn(triple: Boolean): Boolean =
      val c = chars(i)
      if triple && c == '"' && at(i + 1) == '"' && at(i + 2) == '"'
      then
        skip(3)
        while i < n && chars(i) == '"' do skip(1)
        false
      else if !triple && c == '"'
      then
        skip(1)
        false
      else if !triple && c == '\n' then false
      else
        if !triple && c == '\\' then skip(2)
        else if c == '$' && at(i + 1) == '{'
        then
          skip(1)
          i += 1
          code(inInterpolation = true)
        else skip(1)
        true

    /**
      * Whether the character [[c]], at the position [[i]], opens a comment to the end of its line.
      */
    private def opensLineComment(c: Char): Boolean =
      lexing match
        case Lexing.Scala => c == '/' && at(i + 1) == '/'
        case Lexing.Hash => c == '#'
        case Lexing.Notation => (c == '/' && at(i + 1) == '/') || (c == '-' && at(i + 1) == '-')

    /**
      * Blanks a string between single quotes, up to its closing quote or the end of its line, escapes included.
      */
    private def singleQuoted(): Unit =
      skip(1)
      while i < n && chars(i) != '\'' && chars(i) != '\n' do skip(if chars(i) == '\\' then 2 else 1)
      if i < n && chars(i) == '\'' then skip(1)

    /**
      * Blanks a character literal, or moves past a lone quote.
      */
    private def charLiteral(): Unit =
      if at(i + 1) == '\\'
      then
        val end = Iterator.from(i + 2).find(k => k >= n || chars(k) == '\'' || chars(k) == '\n').getOrElse(n)
        if end < n && chars(end) == '\'' then skip(end + 1 - i) else i += 1
      else if at(i + 2) == '\'' && at(i + 1) != '\'' then skip(3)
      else i += 1

    /**
      * Scans code, blanking what it holds, up to the text's end, or past the brace that closes an interpolation's
      * code if [[inInterpolation]].
      */
    def code(inInterpolation: Boolean): Unit =
      /**
        * Scans on, at the brace [[depth]] within an interpolation's code; a negative depth ends the scan.
        */
      @annotation.tailrec
      def from(depth: Int): Unit = if i < n && depth >= 0 then from(codeAt(depth, inInterpolation))
      from(0)

    /**
      * Scans the code at the position [[i]], a comment, a literal or one character, at the brace [[depth]] within an
      * interpolation's code if [[inInterpolation]]: the depth after it, −1 past the brace that closes the
      * interpolation.
      */
    private def codeAt(depth: Int, inInterpolation: Boolean): Int =
      val c = chars(i)
      if opensLineComment(c) then while i < n && chars(i) != '\n' do skip(1)
      else if c == '/' && at(i + 1) == '*' && lexing != Lexing.Hash then blockComment()
      else if c == '"' then string()
      else if c == '\'' && lexing == Lexing.Scala then charLiteral()
      else if c == '\'' && lexing == Lexing.Hash then singleQuoted()
      else i += 1
      if inInterpolation && c == '}' then depth - 1
      else if inInterpolation && c == '{' then depth + 1
      else depth
