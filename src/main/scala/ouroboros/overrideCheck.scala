package ouroboros

import java.io.File
import java.nio.file.{Files, Path}
import scala.jdk.CollectionConverters.*
import scala.quoted.{Quotes, quotes}
import scala.tasty.inspector.{Inspector, Tasty, TastyInspector}

/**
  * Checks, in the compiled code, the part of CONVENTIONS.md, "Scala", "Abstract or final", that a definition's text
  * cannot settle, since the text does not say what the definition overrides:
  *   - a definition that implements or overrides another is marked `override`;
  *   - no definition overrides a concrete definition of the code checked, a method being abstract or final; one of a
  *     library, such as `toString`, may be overridden.
  * It reads, with Scala's TASTy inspector, the TASTy files that the compiler writes beside the classes, which record
  * for each definition the definitions it overrides and whether it carries `override`. The definitions that the
  * compiler generates, such as a case class's `toString`, are left out, the compiler marking them synthetic. So are
  * those of the copies of shared files, which Ouroboros checks at their source ([[ConventionsCheck.isCopy]]).
  */
object OverrideCheck:
  /**
    * Checks the TASTy files under the folders given in [[args]]; by default, those under out/scala, where build.py
    * puts the classes of both source sets. It fails where it finds no TASTy file, as where the code is not compiled.
    */
  def main(args: Array[String]): Unit =
    val roots = if args.isEmpty then List(Path.of("out/scala")) else args.toList.map(Path.of(_))
    val files = roots.flatMap(tastyFiles)
    val found = violations(files).map(_.toString)
    val none = s"no TASTy file under ${roots.mkString(", ")}: a check that reads nothing has not passed"
    Failures.report(
      checkName = "OverrideCheck",
      failures = if files.isEmpty then List(none) else found,
      summary = n => s"${files.size} TASTy files, $n violations",
    )

  /**
    * The TASTy files under the folder [[root]], in the order of their paths; none where the folder does not exist.
    */
  def tastyFiles(root: Path): List[Path] =
    if !Files.isDirectory(root) then Nil
    else
      val walked = Files.walk(root)
      try walked.iterator.asScala.filter(_.toString.endsWith(".tasty")).toList.sortBy(_.toString)
      finally walked.close()

  /**
    * The violations of the definitions that the TASTy [[files]] hold, in the order of their sources and lines.
    */
  def violations(files: List[Path]): List[ConventionsCheck.Violation] =
    if files.isEmpty then Nil
    else
      val finder = Finder()
      TastyInspector.inspectTastyFiles(files.map(_.toString))(finder): Unit
      val own = finder.found.filterNot(violation => violation.file.isFile && ConventionsCheck.isCopy(violation.file))
      own.sortBy(violation => (violation.file.getPath, violation.line))

  /**
    * The path of the source [[path]] that a TASTy file records, relative to the current folder where it is absolute,
    * as the compiler records the paths that build.py gives it.
    */
  private def relative(path: String): File =
    val source = Path.of(path)
    File((if source.isAbsolute then Path.of("").toAbsolutePath.relativize(source) else source).toString)

  /**
    * The inspector that finds the violations, which it keeps for [[found]].
    */
  private final class Finder extends Inspector:
    private val kept = List.newBuilder[ConventionsCheck.Violation]

    /**
      * The violations found by the inspections so far.
      */
    def found: List[ConventionsCheck.Violation] = kept.result()

    override def inspect(using Quotes)(tastys: List[Tasty[quotes.type]]): Unit =
      import quotes.reflect.*

      val definitions = List.newBuilder[Definition]

      /**
        * The traverser that collects every definition of a tree, nested ones included.
        */
      object Collector extends TreeTraverser:
        override def traverseTree(tree: Tree)(owner: Symbol): Unit =
          tree match
            case definition: Definition => definitions.addOne(definition): Unit
            case _ => ()
          super.traverseTree(tree)(owner)

      tastys.foreach(tasty => Collector.traverseTree(tasty.ast)(Symbol.spliceOwner))
      val all = definitions.result()
      val ownClasses = all.map(_.symbol).filter(_.isClassDef).map(_.fullName).toSet

      /**
        * The name of the definition [[symbol]] with its owner's, as `Shape.area`.
        */
      def named(symbol: Symbol): String = s"`${symbol.owner.name}.${symbol.name}`"

      all.filterNot(_.symbol.flags.is(Flags.Synthetic)).foreach: definition =>
        val symbol = definition.symbol
        val overridden = symbol.allOverriddenSymbols.toList
        val position = definition.pos

        /**
          * Keeps the violation [[message]] at the definition's line.
          */
        def keep(message: String): Unit =
          val at = ConventionsCheck.Violation(relative(position.sourceFile.path), position.startLine + 1, message)
          kept.addOne(at): Unit

        overridden.headOption
          .filter(_ => !symbol.flags.is(Flags.Override))
          .foreach(first => keep(s"${named(symbol)} implements or overrides ${named(first)} without `override`"))
        overridden
          .filter(other => !other.flags.is(Flags.Deferred) && ownClasses.contains(other.owner.fullName))
          .foreach: other =>
            keep(s"${named(symbol)} overrides the concrete ${named(other)}: a method is abstract or final")
