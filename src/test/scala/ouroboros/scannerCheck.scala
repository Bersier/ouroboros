package ouroboros

import java.nio.file.Files

/**
  * Checks [[ConventionsCheck]]: a sample of code breaking one rule yields exactly that rule's violation, and a clean
  * sample yields none. Each sample is written as its own file in a folder of its own, so that no two samples meet.
  */
object ScannerCheck:
  /**
    * A sample and what the scanner must report on it.
    *
    * @param name what the sample breaks, for the messages
    * @param fileName the name of the sample's file
    * @param text the sample's text
    * @param expected a part of the one violation's message, or nothing for a clean sample
    */
  private final case class Case(name: String, fileName: String, text: String, expected: Option[String])

  /**
    * The [[lines]] as a file's text, each ending with a newline.
    */
  private def sample(lines: String*): String =
    lines.mkString("", "\n", "\n")

  /**
    * A case named [[name]] whose sample, of the [[lines]], in a file named sample.scala, yields the one violation
    * that [[expected]] is part of.
    */
  private def breaking(name: String, expected: String)(lines: String*): Case =
    Case(name = name, fileName = "sample.scala", text = sample(lines*), expected = Some(expected))

  /**
    * A case named [[name]] whose sample, of the [[lines]], in a file named sample.scala, yields no violation.
    */
  private def allowed(name: String)(lines: String*): Case =
    Case(name = name, fileName = "sample.scala", text = sample(lines*), expected = None)

  /**
    * A case named [[name]] whose sample, of the [[lines]], in a Markdown file named sample.md, yields the one violation
    * that [[expected]] is part of, or none if it is empty.
    */
  private def markdown(name: String, expected: Option[String])(lines: String*): Case =
    Case(name = name, fileName = "sample.md", text = sample(lines*), expected = expected)

  /**
    * A clean sample, an object with a documented method.
    */
  private val clean = sample(
    "package sample",
    "",
    "/**",
    "  * A sample.",
    "  */",
    "object Clean:",
    "  /**",
    "    * The sum.",
    "    */",
    "  def sum(a: Int, b: Int): Int = a + b",
  )

  /**
    * The body of a method of an object, of four lines.
    */
  private val fourLines = Seq("    val p = x + 1", "    val q = p + 1", "    val r = q + 1", "    r + 1")

  /**
    * The lines of the value that [[head]] declares, its line up to the `=`: a list of the numbers from 1 to [[last]],
    * each on a line of its own. Its body has [[last]] lines, the closing bracket being no deeper than the value.
    */
  private def listed(head: String, last: Int): Seq[String] =
    val indentation = head.takeWhile(_ == ' ')
    s"$head = List(" +: (1 to last).map(i => s"$indentation  ${i.toString},") :+ s"$indentation)"

  /**
    * An object whose values need no docstring: one is short, one has its docstring, one is an override, and one is
    * local to a body.
    */
  private val valuesWithoutNeed =
    ("object A49 extends T49:" +: listed("  val short", 3))
      ++ Seq("  /**", "    * The first numbers.", "    */") ++ listed("  @volatile val documented", 4)
      ++ listed("  override lazy val kept", 4)
      ++ Seq("  /**", "    * A sum.", "    */", "  def g(x: Int): Int =") ++ listed("    val local", 4)
      ++ Seq("    local.sum")

  /**
    * A method of 26 logical lines, one over the most a body may hold.
    */
  private val longBody = Seq("object Long:", "  /**", "    * Long.", "    */", "  def f(x: Int): Int =")
    ++ (1 to 25).map(i => s"    println(${i.toString})") ++ Seq("    x")

  /**
    * A method of 30 lines but 4 logical lines: a call whose arguments span 12 lines, a condition continued by an
    * infix operator over 12 lines, and a chain of calls continued by a `.` over 3 lines, annotated.
    */
  private val spreadBody =
    Seq("object Spread:", "  /**", "    * Spread.", "    */", "  def s(x: Int): Int =", "    println(")
      ++ (1 to 11).map(i => s"      ${i.toString},") ++ Seq("    )", "    val ok = x > 0")
      ++ (1 to 12).map(i => s"      && x != ${i.toString}")
      ++ Seq("    @annotation.nowarn", "    List(x)", "      .map(_ + 1)", "      .sum")

  /**
    * A method of 26 logical lines, a nested method's first line counting as one, its body measured apart.
    */
  private val nestedBody =
    Seq("object Nested:", "  /**", "    * Nested.", "    */", "  def n(x: Int): Int =")
      ++ (1 to 24).map(i => s"    println(${i.toString})") ++ Seq("    def inner: Int =", "      x + 1", "    inner")

  /**
    * A method whose body is a pattern match of 31 one-line cases, which pass, each case measured on its own.
    */
  private val longMatch =
    Seq("object A18:", "  /**", "    * Many.", "    */", "  def m(x: Int): Int =", "    x match")
      ++ (1 to 30).map(i => s"      case ${i.toString} => ${i.toString}") ++ Seq("      case _ => 0")

  /**
    * A method whose pattern match has one case of 27 lines of its own, two over the most a body may hold.
    */
  private val longCase =
    Seq("object A19:", "  /**", "    * One.", "    */", "  def n(x: Int): Int =", "    x match", "      case 0 =>")
      ++ (1 to 25).map(i => s"        println(${i.toString})") ++ Seq("        x", "      case _ => x")

  /**
    * The cases, a clean one first, then one for each rule of the scanner.
    */
  private val cases = List(
    Case(name = "a clean sample", fileName = "clean.scala", text = clean, expected = None),
    breaking("a closer within a line", "does not start its line")("object A1:", "  val xs = List(", "    1,", "    2)"),
    breaking("a value reached by its position", "by its position")("object A28:", "  val b = pairs.map(_._2)"),
    breaking("a cast without its comment", "a cast without")(
      "object A30:",
      "  val a = x.asInstanceOf[Int] // a cast",
      "  val b = y.asInstanceOf[Int]",
    ),
    breaking("a cast whose line holds // in a string", "a cast without")(
      "object A31:",
      "  val c = z.asInstanceOf[String] + \"//\" + w",
    ),
    allowed("a position named in a string, a comment, or as a longer name")(
      "object A29:",
      "  val s = \"a._1\" // the pair's ._2",
      "  val t = row._10 + row._1st",
    ),
    breaking("two closers within one line, one violation", "of line 3 but does not start its line; ')' closes")(
      "object A27:",
      "  val x = f(",
      "    g(",
      "      1))",
    ),
    breaking("a closer out of place", "sits at indentation")("object A2:", "  val ys = Seq(", "    3,", "      )"),
    breaking("no trailing comma", "no trailing comma")("object A3:", "  val zs = Set(", "    4", "  )"),
    breaking("a case block", "`{ case` block")("object A4:", "  val f: Int => Int = { case x => x }"),
    breaking("a tab", "a tab character")("object A5:", "\tval a = 1"),
    breaking("trailing whitespace", "trailing whitespace")("object A6: ", "  val b = 2"),
    Case(
      name = "no final newline",
      fileName = "sample.scala",
      text = "object A7:\n  val c = 3",
      expected = Some("no newline"),
    ),
    breaking("an overridable method", "is not final")("trait T8:", "  def d: Int = 4"),
    Case(name = "a capital file name", fileName = "Clean.scala", text = clean, expected = Some("file name starts")),
    breaking("a capital value", "the name Big starts")("object A9:", "  val Big = 5"),
    breaking("a docstring's mark", "docstring's opening line")("/** A sample.", "  */", "object A10"),
    breaking("a class's parameters without documentation", "documentation: @tparam B, @param y, @param z")(
      "/**",
      "  * A class.",
      "  *",
      "  * @tparam A documented",
      "  * @param x documented",
      "  * @param yes a name that opens with another's",
      "  */",
      "final class A39[+A, B <: Seq[A]] private[sample] (",
      "  x: Map[A, B],",
      "  private val y: Int = f(1, 2),",
      ")(using z: Ordering[A]) extends Base[A](x)",
    ),
    breaking("parameters used in what a class extends, not forwarded", "documentation: @tparam A, @param x, @param f")(
      "final class A44[A](x: Int, f: Int => A)",
      "  (using o: Order)",
      "  extends Base[Seq[A]](x + 1, g(f))(using o)",
    ),
    allowed("parameters forwarded to what the class extends")(
      "final class A45[A, +B](",
      "  support: Seq[A],",
      "  indexIn: A => Option[Int],",
      ") extends Base[A, Probability](support, f(1), index = indexIn), Other[B]:",
      "  def size: Int = support.size",
      "trait A46[C]",
      "  extends Base[C]",
    ),
    breaking("a trait without a docstring", "documentation: @tparam F")("trait A40[F[_]]"),
    allowed("parameters that need no documentation: of an override, without a name, of a method, of an enum")(
      "/**",
      "  * A class.",
      "  */",
      "@annotation.nowarn",
      "case class A41(override val x: Int)(using Ordering[Int]) extends Base(x):",
      "  def f[B](b: B): B = b",
      "class A42",
      "enum A43[A]:",
      "  case One(a: A)",
    ),
    breaking("an undocumented method", "has no docstring")(
      (Seq("object A12:", "  def g(x: Int): Int =") ++ fourLines)*,
    ),
    breaking("an undocumented method after annotations on its line", "has no docstring")(
      (Seq("object A47:", "  @main @targetName(\"h2\") private def h(x: Int): Int =") ++ fourLines)*,
    ),
    breaking("an undocumented field", "has no docstring")(
      ("object A48:" +: listed("  @transient private lazy val sizes: List[Int]", 4))*,
    ),
    breaking("an undocumented value at the top level", "has no docstring")(
      "val names =",
      "  List(1, 2)",
      "    .map(_ + 1)",
      "    .map(_ + 2)",
      "    .map(_ + 3)",
    ),
    allowed("values that need no docstring: short, documented, overriding, local")(valuesWithoutNeed*),
    allowed("an override without a docstring")(
      "trait T17:",
      "  /**",
      "    * The double.",
      "    */",
      "  def twice(x: Int): Int",
      "object A17 extends T17:",
      "  override def twice(x: Int): Int =",
      "    val s = x * 2",
      "    val t = s / 2",
      "    val u = t * 2",
      "    u",
    ),
    breaking("a tuple result", "a tuple in")("object A13:", "  def t(x: Int): (Int, Int) = (x, x)"),
    breaking("a tuple parameter", "a tuple in")("object A32:", "  def u(seen: Set[(Code, Code)]): Int = seen.size"),
    breaking("a tuple field", "a tuple in")(
      "/**",
      "  * A box.",
      "  *",
      "  * @param corners its corners",
      "  */",
      "final case class A33(corners: (Int, Int))",
    ),
    breaking("a tuple member", "a tuple in")("object A34:", "  val pair: (Int, String) = (1, \"a\")"),
    breaking("a tuple type", "a tuple in")("object A35:", "  type Pair = (Int, Int)"),
    breaking("a named tuple", "a tuple in")("object A36:", "  def v[A](p: (sub: A, sup: A)): A = p.sub"),
    breaking("a tuple with a fixed component", "a tuple in")(
      "object A37:",
      "  def indexed[A](xs: Seq[A]): Seq[(A, Int)] = xs.zipWithIndex",
    ),
    breaking("a nested tuple", "a tuple in")("object A38:", "  def w[A, B](p: (A, (B, Int))): A = p match"),
    allowed("tuples of type parameters, function types, and tuples in bodies")(
      "/**",
      "  * A box.",
      "  *",
      "  * @tparam A the type of what it holds",
      "  * @param a what it holds",
      "  */",
      "final class Box[A](a: A):",
      "  /**",
      "    * Zips.",
      "    */",
      "  def zip[B](bs: Seq[B]): Seq[(A, B)] =",
      "    val pairs: Seq[(A, Int)] = Seq((a, 1))",
      "    val (first, second) = (pairs, bs)",
      "    bs.map(b => (a, b))",
      "  def f(g: (Int, Int) => Int, h: (A, B) ?=> Int): Int = g(1, 2)",
      "  def k(x: Int = f((1, 2))): Int = x",
      "  type Both[C, D] = (C, D)",
    ),
    breaking("a long body", "a body of 26 logical lines")(longBody*),
    allowed("a body spread over many lines")(spreadBody*),
    breaking("a long body with a nested method", "a body of 26 logical lines")(nestedBody*),
    allowed("a long pattern match of short cases")(longMatch*),
    breaking("a pattern match with one long case", "a case of 27 logical lines")(longCase*),
    breaking("a long line", "over 120")("object A15:", s"  val e = \"${"x" * 120}\""),
    markdown("a Scala block of Markdown", Some("no trailing comma"))(
      "Some text.",
      "",
      "```scala",
      "val zs = Set(",
      "  4",
      ")",
      "```",
    ),
    markdown("a notation's block of Markdown", Some("does not start its line"))(
      "Some text.",
      "",
      "```",
      "Bag(Any,",
      "  Pulse)",
      "```",
    ),
    markdown("a notation's comment", None)("```", "Bag(Any, -- a remark (left open", "  Pulse,", ")", "```"),
    markdown("a Python block", None)("```python", "x = 1  # see (a", "bracket = '('", "half = (count // 2)", "```"),
    markdown("a shell block", None)("```bash", "head=$(git rev-parse --short HEAD)", "echo \"$head\"", "```"),
    markdown("a JSON block", None)("```json", "{", "  \"a\": 1", "}", "```"),
    markdown("a text block", None)("```text", "the duct: [ from line 1 to line 2 )", "the end", "```"),
    breaking("a local var", "a local var")(
      "object A16:",
      "  /**",
      "    * V.",
      "    */",
      "  def v(x: Int): Int =",
      "    var y = x",
      "    y",
    ),
  )

  /**
    * The failures of the case [[c]]: none if the scanner reports what the case expects, and nothing else.
    */
  private def failuresOf(c: Case): List[String] =
    val folder = Files.createTempDirectory("scannerCheck").nn
    Files.writeString(folder.resolve(c.fileName), c.text): Unit
    val messages = ConventionsCheck.check(List(folder.toFile.nn)).violations.map(_.message)
    val right = c.expected match
      case None => messages.isEmpty
      case Some(part) => messages.size == 1 && messages.head.contains(part)
    if right then Nil else List(s"${c.name}: ${if messages.isEmpty then "no violation" else messages.mkString("; ")}")

  /**
    * Runs git with the [[arguments]] in the [[folder]], and waits for its end.
    */
  private def git(folder: java.nio.file.Path, arguments: String*): Unit =
    ProcessBuilder(("git" :: arguments.toList)*).directory(folder.toFile).nn.inheritIO().nn.start().nn.waitFor(): Unit

  /**
    * The failures of the listing of a repository's Markdown files: it holds the files that git tracks or would
    * track, but not one deleted from the working tree before its deletion is staged, nor one in ignore/, nor
    * Director's message.
    */
  private def listingFailures: List[String] =
    val folder = Files.createTempDirectory("scannerCheck").nn
    git(folder, "init", "-q")
    for name <- List("deleted.md", "kept.md", "new.md", "ignore/notes.md", "DIRECTOR_ANSWER.md") do
      Files.createDirectories(folder.resolve(name).nn.getParent): Unit
      Files.writeString(folder.resolve(name), "# A\n"): Unit
    git(folder, "add", "deleted.md", "kept.md")
    Files.delete(folder.resolve("deleted.md"))
    val listed = ConventionsCheck.markdownFiles(folder).map(file => folder.relativize(file.toPath).nn.toString)
    if listed == List("kept.md", "new.md") then Nil else List(s"the Markdown files listed: ${listed.mkString(", ")}")

  /**
    * The failures of the reading of the project's records: a Markdown file that a pattern of pyproject.toml matches is
    * not listed, at any depth under a `**`, whereas a `*` stays within a folder's name; the list may span lines, hold
    * comments, and use either quote; a `records` of another table is not the project's; and a list of anything but
    * texts is an error.
    */
  private def recordFailures: List[String] =
    val folder = Files.createTempDirectory("scannerCheck").nn
    git(folder, "init", "--quiet")
    val kept = List("own.md", "talks/one/two/original.md")
    for name <- "saved/a.md" :: "saved/deep/b.md" :: "talks/one/original.md" :: kept do
      Files.createDirectories(folder.resolve(name).nn.getParent): Unit
      Files.writeString(folder.resolve(name), "# A\n"): Unit
    val settings = folder.resolve("pyproject.toml").nn
    val lists = "records = [\n  \"saved/**\", # a \"comment\"\n  'talks/*/original.md',\n]\n"
    val other = "[tool.other]\nrecords = [\"own.md\"]\n\n"
    Files.writeString(settings, s"$other[tool.ouroboros]\n$lists\n[tool.last]\n"): Unit
    val paths = ConventionsCheck.markdownFiles(folder).map(file => folder.relativize(file.toPath).toString)
    val listed = paths.map(_.replace('\\', '/'))
    Files.writeString(settings, "[tool.ouroboros]\nrecords = [1]\n"): Unit
    val refused = scala.util.Try(ConventionsCheck.records(folder)).isFailure
    List(
      Option.when(listed != kept)(s"the Markdown files but the records: ${listed.mkString(", ")}"),
      Option.when(!refused)("a list of records that holds a number is read"),
    ).flatten

  /**
    * The failures of the listing of long bodies: a body of 16 logical lines is listed, with the hash that common.py's
    * `exact_digest` gives its text, 0e20df23ec99, until the hashes judged include it; one of 15 is not listed, nor
    * one of 16 in a copy of a shared file, whose first line is a stamp, and which the check of the rules leaves out
    * too; and JUDGED.md's hashes are read under the scanner's name alone.
    */
  private def longFailures: List[String] =
    val folder = Files.createTempDirectory("scannerCheck").nn
    def method(name: String, count: Int): Seq[String] =
      Seq("  /**", "    * A method.", "    */", s"  def $name(x: Int): Int =")
        ++ (1 to count).map(i => s"    println(${i.toString})")
    val text = sample((Seq("object A:") ++ method("f", 16) ++ method("g", 15))*)
    Files.writeString(folder.resolve("a.scala"), text): Unit
    val stamp = "// copy of ouroboros's b.scala; edit it there. sha256:0123456789abcdef\n"
    Files.writeString(folder.resolve("b.scala"), stamp + sample((Seq("object B:") ++ method("h", 16))*)): Unit
    val roots = List(folder.toFile.nn)
    val listed = ConventionsCheck.longBodies(roots, Set.empty).map(b => b.toString.split(" ", 2).last)
    val judged = ConventionsCheck.longBodies(roots, Set("0e20df23ec99"))
    val judgment = folder.resolve("JUDGED.md").nn
    val lines = "- ouroboros.ConventionsCheck 0e20df23ec99: steps\n- conventions.py 0123456789ab: x\n"
    Files.writeString(judgment, lines): Unit
    val checkedCopyCount = ConventionsCheck.check(List(folder.resolve("b.scala").nn.toFile.nn)).fileCount
    List(
      Option.when(checkedCopyCount != 0)("a copy of a shared file is checked"),
      Option.when(listed != List("[0e20df23ec99]: f, 16 logical lines"))(s"long bodies: ${listed.mkString("; ")}"),
      Option.when(judged.nonEmpty)(s"a judged body listed: ${judged.map(_.toString).mkString("; ")}"),
      Option.when(ConventionsCheck.judged(judgment) != Set("0e20df23ec99"))("JUDGED.md's hashes misread"),
    ).flatten

  /**
    * Runs every case.
    */
  def main(args: Array[String]): Unit =
    Failures.report(
      checkName = "ScannerCheck",
      failures = cases.flatMap(failuresOf) ::: listingFailures ::: recordFailures ::: longFailures,
      summary = n => s"${cases.size.toString} cases, $n failures",
    )
