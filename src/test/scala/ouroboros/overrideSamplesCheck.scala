package ouroboros

import java.nio.file.{Files, Path}
import scala.jdk.CollectionConverters.*

/**
  * Checks [[OverrideCheck]] on samples that it compiles for the purpose, each in a folder of its own: a sample that
  * breaks one part of the rule yields that part's violations, at their lines, and a clean sample yields none. The
  * samples are compiled with the Scala compiler on this program's classpath, which the TASTy inspector depends on.
  */
object OverrideSamplesCheck:
  /**
    * A violation that a sample must yield.
    *
    * @param line the line of the definition, from 1
    * @param part a part of the violation's message
    */
  private final case class Expected(line: Int, part: String)

  /**
    * A sample and the violations that [[OverrideCheck]] must find in it.
    *
    * @param name what the sample shows, for the messages
    * @param text the sample's text, in the package `sample`
    * @param expected the violations, in the order of their lines, none for a clean sample
    */
  private final case class Case(name: String, text: String, expected: List[Expected])

  /**
    * A case named [[name]] whose sample, of the [[lines]] after the package's, yields one violation, at the file's line
    * [[line]], whose message holds [[part]]. The first of the [[lines]] is the file's third line.
    */
  private def breaking(name: String, line: Int, part: String)(lines: String*): Case =
    Case(name = name, text = sample(lines), expected = List(Expected(line = line, part = part)))

  /**
    * A case named [[name]] whose sample, of the [[lines]] after the package's, yields no violation.
    */
  private def clean(name: String)(lines: String*): Case =
    Case(name = name, text = sample(lines), expected = Nil)

  /**
    * The [[lines]] as the text of a file in the package `sample`, each ending with a newline.
    */
  private def sample(lines: Seq[String]): String =
    ("package sample" +: "" +: lines).mkString("", "\n", "\n")

  /**
    * A trait with the abstract method `Shape.area`, the file's lines 3 and 4 in the samples that open with it.
    */
  private val shape = Seq("trait Shape:", "  def area: Double")

  /**
    * The samples, each with the violations it must yield.
    */
  private val cases = List(
    breaking("an implementation without `override`", 6, "`Square.area` implements or overrides `Shape.area` without")(
      shape ++ Seq("final class Square extends Shape:", "  def area: Double = 1.0")*,
    ),
    breaking("a value implementing one without `override`", 6, "`Square.sides` implements or overrides")(
      "trait Shape:",
      "  val sides: Int",
      "final class Square extends Shape:",
      "  val sides: Int = 4",
    ),
    breaking("a class parameter implementing without `override`", 5, "`Person.name` implements or overrides")(
      "trait Named:",
      "  def name: String",
      "final case class Person(name: String) extends Named",
    ),
    clean("implementations marked `override`")(
      shape ++ Seq(
        "  val sides: Int",
        "final case class Square(override val sides: Int) extends Shape:",
        "  override def area: Double = 1.0",
      )*,
    ),
    breaking("a concrete method of the code checked overridden", 6, "`Circle.name` overrides the concrete `Named.")(
      "trait Named:",
      "  def name: String = \"shape\"",
      "final class Circle extends Named:",
      "  override def name: String = \"circle\"",
    ),
    breaking("a concrete method overridden through an abstract one", 8, "`Unit.area` overrides the concrete")(
      shape ++ Seq(
        "class Square extends Shape:",
        "  override def area: Double = 1.0",
        "final class Unit extends Square:",
        "  override def area: Double = 2.0",
      )*,
    ),
    clean("a library's concrete methods overridden, and the definitions that the compiler generates")(
      "final class Point:",
      "  override def toString: String = \"point\"",
      "final case class Pair(left: Int, right: Int)",
      "enum Color:",
      "  case Red, Green",
    ),
  )

  /**
    * Checks every sample, and fails the run with each sample whose violations differ from those it must yield.
    */
  def main(args: Array[String]): Unit =
    Failures.report(
      checkName = "OverrideSamplesCheck",
      failures = cases.flatMap(failureOf),
      summary = n => s"${cases.size} samples, $n failures",
    )

  /**
    * What went wrong with the sample of [[sampleCase]], if anything: it does not compile, or its violations are not
    * those expected, compared line by line and by a part of each message.
    */
  private def failureOf(sampleCase: Case): Option[String] =
    val folder = Files.createTempDirectory("override-sample")
    try
      val source = Files.writeString(folder.resolve("sample.scala"), sampleCase.text)
      val classes = Files.createDirectory(folder.resolve("classes"))
      if !compiled(source, classes) then Some(s"${sampleCase.name}: the sample does not compile")
      else
        val found = OverrideCheck.violations(OverrideCheck.tastyFiles(classes))
        val matching = found.size == sampleCase.expected.size
          && found.zip(sampleCase.expected).forall: (violation, expected) =>
            violation.line == expected.line && violation.message.contains(expected.part)
        if matching then None
        else Some(s"${sampleCase.name}: found ${found.mkString("[", "; ", "]")}")
    finally deleted(folder)

  /**
    * Whether the Scala compiler compiles the file [[source]] into the folder [[classes]] without an error, against
    * this program's classpath.
    */
  private def compiled(source: Path, classes: Path): Boolean =
    val arguments = Array[String](
      "-d",
      classes.toString,
      "-classpath",
      System.getProperty("java.class.path", ""),
      "-source:future",
      source.toString,
    )
    !dotty.tools.dotc.Main.process(arguments).hasErrors

  /**
    * Deletes the folder [[folder]] and everything in it, its deepest files first.
    */
  private def deleted(folder: Path): Unit =
    val walked = Files.walk(folder)
    try walked.iterator.asScala.toList.reverse.foreach(Files.delete)
    finally walked.close()
