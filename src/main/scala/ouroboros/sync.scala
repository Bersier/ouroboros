package ouroboros

import java.nio.file.{Files, Path, StandardCopyOption}
import java.security.MessageDigest
import scala.jdk.CollectionConverters.*

/**
  * Vendors Ouroboros's shared files into a project and checks the copies there, as AGENTS.core.md, "Vendored files",
  * describes. The shared files are listed in vendored.txt, each under a group, at the path it has in Ouroboros, which
  * is also its path in every project that receives it. A copy starts with a stamp line, a comment that names its source
  * and the SHA-256 of the rest of the copy, so that a hand edit shows from the project alone. A new project starts
  * from the skeleton in templates/project and from the templates of its groups, whose files become the project's own;
  * the project records the commit of Ouroboros whose templates it received, with the name that they write for it where
  * it is not its folder's, and a later update merges the templates' changes since that commit into the project's
  * files, as git merges branches. An update may also commit the files it wrote in the project, without the project's
  * own changes, once the project's checks pass.
  */
object Sync:
  /**
    * A group of shared files, which a project receives whole.
    *
    * @param name its name in vendored.txt
    */
  final case class Group(name: String) derives CanEqual

  /**
    * A shared file.
    *
    * @param group the group it belongs to
    * @param path its path, relative to Ouroboros's root, with forward slashes
    * @param target its copy's path, relative to a project's root, with forward slashes: [[path]] unless vendored.txt
    *   names another, such as a path under src/test for a file that is part of Ouroboros's product but of a project's
    *   tests
    */
  final case class Entry(group: Group, path: String, target: String)

  /**
    * Where a project's copy of a shared file stands.
    */
  enum Status derives CanEqual:
    /**
      * The project has no file at the entry's path.
      */
    case Absent

    /**
      * The project has a file of its own at the entry's path, without a stamp.
      */
    case Own

    /**
      * The copy's text no longer matches its stamp: someone edited it by hand.
      */
    case Edited

    /**
      * The copy is Ouroboros's current file.
      */
    case Current

    /**
      * The copy is intact but older than Ouroboros's current file.
      */
    case Outdated

  /**
    * The comment syntax that a stamp line takes in a file of each kind, from its extension.
    *
    * @param opening what starts the comment, empty in a file without comments
    * @param closing what ends it, empty for a line comment
    */
  private final case class Comment(opening: String, closing: String)

  /**
    * The comment syntax of the file at [[path]], by its extension. The license's text has none, so that its stamp is
    * a plain line above the text, which stays whole.
    */
  private def commentFor(path: String): Comment =
    if path.endsWith(".md") then Comment("<!-- ", " -->")
    else if List(".scala", ".sbt").exists(path.endsWith) then Comment("// ", "")
    else if List(".py", ".gitignore", ".gitattributes", ".editorconfig").exists(path.endsWith) then Comment("# ", "")
    else if path.endsWith("LICENSE") then Comment("", "")
    else throw IllegalArgumentException(s"no stamp syntax for $path: give its extension one in Sync.commentFor")

  /**
    * The words of a stamp line, between the comment's marks, before the digest.
    */
  private def stampWords(path: String): String = s"copy of ouroboros's $path; edit it there. sha256:"

  /**
    * The first 16 hexadecimal digits of the SHA-256 of [[text]], in UTF-8.
    */
  private def digest(text: String): String =
    val bytes = MessageDigest.getInstance("SHA-256").nn.digest(text.getBytes("UTF-8")).nn
    bytes.take(8).map(b => f"${b & 0xff}%02x").mkString

  /**
    * The stamp line of a copy of the shared file at [[path]] whose text after the stamp is [[body]].
    */
  private def stamp(path: String, body: String): String =
    val comment = commentFor(path)
    s"${comment.opening}${stampWords(path)}${digest(body)}${comment.closing}"

  /**
    * The text of the file at [[file]], its line endings made `\n`.
    */
  private def read(file: Path): String = Files.readString(file).nn.replace("\r\n", "\n").nn

  /**
    * The text of Ouroboros's file at [[path]] under [[root]], as its last commit holds it: a copy never includes an
    * edit not yet committed, such as one in progress or one holding Director's inline notes.
    */
  private def committedText(root: Path, path: String): String =
    val run = git(root, "show", s"HEAD:$path")
    if run.code != 0 then throw IllegalStateException(s"$path: not in ouroboros's last commit")
    run.output

  /**
    * The shared files that vendored.txt lists in Ouroboros's last commit under [[root]]: each line not blank and not
    * a comment (`#`) names a group, then a path, then, if the copy's path in a project differs, that path.
    */
  def manifest(root: Path): List[Entry] = parsedManifest(committedText(root, "vendored.txt"))

  /**
    * The shared files that vendored.txt listed in Ouroboros's [[commit]] under [[root]], none where that commit had
    * no vendored.txt.
    */
  private def manifestAt(root: Path, commit: String): List[Entry] =
    val run = git(root, "show", s"$commit:vendored.txt")
    if run.code != 0 then Nil else parsedManifest(run.output)

  /**
    * The shared files that the [[text]] of a vendored.txt lists, as [[manifest]] reads them.
    */
  private def parsedManifest(text: String): List[Entry] =
    text.split('\n').toList
      .map(_.trim.nn)
      .filter(line => line.nonEmpty && !line.startsWith("#"))
      .map: line =>
        line.split("\\s+").toList match
          case group :: path :: Nil => Entry(Group(group.nn), path.nn, path.nn)
          case group :: path :: target :: Nil => Entry(Group(group.nn), path.nn, target.nn)
          case _ => throw IllegalArgumentException(s"vendored.txt: not a group, a path and a target: $line")

  /**
    * Whether the [[project]] holds a file at the path of the copy of the shared file [[entry]].
    */
  private def holds(project: Path, entry: Entry): Boolean = Files.isRegularFile(project.resolve(entry.target))

  /**
    * Where the [[project]]'s copy of the shared file [[entry]] stands against [[sourceText]], the text of Ouroboros's
    * file.
    */
  def status(project: Path, entry: Entry, sourceText: String): Status =
    if !holds(project, entry) then Status.Absent
    else
      val text = read(project.resolve(entry.target).nn)
      val first = text.takeWhile(_ != '\n')
      val body = text.dropWhile(_ != '\n').drop(1)
      if !first.contains(stampWords(entry.path)) then Status.Own
      else if first != stamp(entry.path, body) then Status.Edited
      else if body == sourceText then Status.Current
      else Status.Outdated

  /**
    * Writes [[text]] at [[path]] in the [[project]], through a temporary file.
    */
  private def writeText(project: Path, path: String, text: String): Unit =
    val file = project.resolve(path).nn
    Files.createDirectories(file.getParent): Unit
    val temporary = file.resolveSibling(s"${file.getFileName.toString}.part").nn
    Files.writeString(temporary, text): Unit
    Files.move(temporary, file, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE): Unit

  /**
    * Writes each of the template [[files]] into the [[project]], printing its path.
    */
  private def writeTemplates(project: Path, files: List[TemplateFile]): Unit =
    files.foreach: file =>
      writeText(project, file.path, file.text)
      println(s"Sync: wrote ${file.path}")

  /**
    * Writes the copy of the shared file at [[path]], whose text is [[sourceText]], into the [[project]], stamped.
    */
  private def write(project: Path, entry: Entry, sourceText: String): Unit =
    writeText(project, entry.target, s"${stamp(entry.path, sourceText)}\n$sourceText")

  /**
    * What git printed when run, and its exit code; what it printed as errors is discarded.
    *
    * @param code the exit code
    * @param output what git printed, its line endings made `\n`
    */
  private[ouroboros] final case class GitRun(code: Int, output: String)

  /**
    * Runs git in the [[folder]] with the [[args]].
    */
  private[ouroboros] def git(folder: Path, args: String*): GitRun =
    val process = ProcessBuilder(("git" +: args).asJava)
      .directory(folder.toFile).nn
      .redirectError(ProcessBuilder.Redirect.DISCARD).nn
      .start().nn
    val output = String(process.getInputStream.nn.readAllBytes().nn, "UTF-8").replace("\r\n", "\n").nn
    GitRun(process.waitFor(), output)

  /**
    * What git prints when run in the [[folder]] with the [[args]]; a failure of git is an error, never an empty output.
    */
  private def gitOutput(folder: Path, args: String*): String =
    val run = git(folder, args*)
    if run.code != 0 then throw IllegalStateException(s"git ${args.mkString(" ")}: failed in ${folder.toString}")
    run.output

  /**
    * The commit that Ouroboros's repository at [[root]] has checked out, whose templates a project receives.
    */
  private def headCommit(root: Path): String =
    val run = git(root, "rev-parse", "HEAD")
    if run.code != 0 then throw IllegalStateException("ouroboros has no commit, and Sync reads the templates from git")
    run.output.trim.nn

  /**
    * The problems, if files of Ouroboros under [[root]] that a run of Sync rests on have changes not committed: the
    * templates, which a project could not name as the base of a later update; and the Scala code and the build's
    * files, from which sbt builds Sync as they are, so that a half-edited Sync could write into the project.
    */
  private def uncommitted(root: Path): List[String] =
    val templates =
      if changed(root, "templates") then
        List("templates/ has changes not committed: commit them first, so that the project can record its base")
      else Nil
    val tool =
      if changed(root, "src/main", "build.sbt", "project") then
        List("Sync's own code has changes not committed: commit them first, since sbt builds Sync from the files")
      else Nil
    templates ::: tool

  /**
    * Whether git finds changes not committed, or files not tracked and not ignored, under the [[paths]] of [[root]].
    */
  private def changed(root: Path, paths: String*): Boolean =
    gitOutput(root, ("status" :: "--porcelain" :: "--" :: paths.toList)*).trim.nn.nonEmpty

  /**
    * A file that a template writes into a project.
    *
    * @param path its path in the project, relative to its template's folder, with forward slashes
    * @param text its text, the word PROJECT replaced by the project's name in prose
    */
  private final case class TemplateFile(path: String, text: String)

  /**
    * The folders of templates that a project receiving the [[groups]] receives: the skeleton, templates/project, then
    * the folder of each group, under the group's name.
    */
  private def withSkeleton(groups: Set[Group]): List[String] = "project" :: groups.toList.map(_.name).sorted

  /**
    * The files that a project named [[name]] in prose receives from the [[folders]] of templates/ in Ouroboros's
    * [[commit]] under [[root]], a group's folder giving nothing where the group has no template.
    */
  private def templateFiles(root: Path, commit: String, folders: List[String], name: String): List[TemplateFile] =
    folders.flatMap: folder =>
      val prefix = s"templates/$folder/"
      gitOutput(root, "ls-tree", "-r", "--name-only", commit, "--", prefix).linesIterator.toList
        .filter(_.nonEmpty)
        .map: source =>
          val text = gitOutput(root, "show", s"$commit:$source")
          TemplateFile(source.stripPrefix(prefix), text.replace("PROJECT", name).nn)

  /**
    * The problems of the [[files]] that two templates write at one path.
    */
  private def clashes(files: List[TemplateFile]): List[String] =
    val paths = files.map(_.path)
    paths.distinct.filter(path => paths.count(_ == path) > 1).sorted.map(_ + ": in two templates")

  /**
    * The path, in a project, of the file that records the commit of Ouroboros whose templates it last received.
    */
  val recordPath = "ouroboros.txt"

  /**
    * The text of the record that names the [[commit]] and, where the project has a [[name]] in prose other than its
    * folder's, that name.
    */
  private def recordText(commit: String, name: Option[String]): String =
    val named = name.map: chosen =>
      s"# The project's name in prose, which the templates write for the word PROJECT.\nname $chosen\n"
    "# The commit of Ouroboros whose templates this project last received, from which ouroboros.Sync update merges.\n" +
      s"templates $commit\n${named.getOrElse("")}"

  /**
    * What the [[project]]'s record gives after the word [[key]] that opens one of its lines, if it has such a line.
    */
  private def recorded(project: Path, key: String): Option[String] =
    projectText(project, recordPath).flatMap: text =>
      text.linesIterator.find(_.startsWith(s"$key ")).map(_.stripPrefix(s"$key ").trim.nn)

  /**
    * The commit that the [[project]]'s record names, if it has one.
    */
  private def recordedCommit(project: Path): Option[String] = recorded(project, "templates")

  /**
    * The name in prose that the [[project]]'s record gives, if it gives one.
    */
  private def recordedName(project: Path): Option[String] = recorded(project, "name")

  /**
    * The name in prose of the [[project]], which its templates write for the word PROJECT: the one [[chosen]] for it,
    * or else that of its folder, by [[projectName]], capitalized.
    */
  private def proseName(project: Path, chosen: Option[String]): String =
    chosen.getOrElse(projectName(project).capitalize)

  /**
    * The text of the [[project]]'s file at [[path]], if it has one.
    */
  private def projectText(project: Path, path: String): Option[String] =
    val file = project.resolve(path).nn
    if Files.isRegularFile(file) then Some(read(file)) else None

  /**
    * Whether the [[text]] holds the markers that a merge leaves around a conflict.
    */
  private def hasMarkers(text: String): Boolean = text.linesIterator.exists(_.startsWith("<<<<<<< "))

  /**
    * Starts the [[project]] from Ouroboros's [[root]]: writes the files of the skeleton and of the [[groups]]'
    * templates, as Ouroboros's last commit holds them, each word PROJECT replaced by the project's name in prose, the
    * [[name]] given or else that of [[proseName]]; records that commit in the project, and the [[name]] given; then
    * copies the [[groups]]' shared files, core always. Nothing is written if a file to write is already in the project,
    * if two templates hold a file at one path, or if the templates or Sync's own code have changes not committed, as
    * [[uncommitted]] finds; the problems are returned.
    */
  def init(root: Path, project: Path, groups: Set[Group], name: Option[String] = None): List[String] =
    val chosen = groups + Group("core")
    val commit = headCommit(root)
    val files = templateFiles(root, commit, withSkeleton(chosen), proseName(project, name))
    val present = (files.map(_.path) :+ recordPath)
      .filter(path => Files.exists(project.resolve(path)))
      .map(_ + ": already in the project")
    val problems = uncommitted(root) ::: present ::: clashes(files)
    if problems.nonEmpty then problems
    else
      writeTemplates(project, files)
      writeText(project, recordPath, recordText(commit, name))
      sync(root, project, chosen)

  /**
    * One shared file seen from a project: the [[entry]], the text of Ouroboros's file, and where the copy stands.
    *
    * @param entry the shared file
    * @param sourceText the text of Ouroboros's file
    * @param status where the project's copy stands
    */
  final case class Seen(entry: Entry, sourceText: String, status: Status)

  /**
    * Every shared file of the manifest under Ouroboros's [[root]], seen from the [[project]], as Ouroboros's last
    * commit holds it; a notice is printed if a shared file has changes not committed, which no copy receives.
    */
  def survey(root: Path, project: Path): List[Seen] =
    val entries = manifest(root)
    val pending = gitOutput(root, ("status" :: "--porcelain" :: "--" :: "vendored.txt" :: entries.map(_.path))*)
    if pending.trim.nn.nonEmpty then
      println("Sync: some shared files have changes not committed; the copies are made from their last commit")
    entries.map: entry =>
      val sourceText = committedText(root, entry.path)
      Seen(entry, sourceText, status(project, entry, sourceText))

  /**
    * The groups that the [[project]] receives, among those of the shared files [[entries]]: the groups of which it
    * holds a file at a shared path.
    */
  def groupsReceived(project: Path, entries: Iterable[Entry]): Set[Group] =
    entries.filter(holds(project, _)).map(_.group).toSet

  /**
    * The files that a step wrote in a project, with the problems it found.
    *
    * @param paths the paths of the files written or deleted, relative to the project's root
    * @param problems the problems found
    */
  private final case class Written(paths: Set[String] = Set(), problems: List[String] = Nil)

  /**
    * Brings the [[project]]'s copies of the [[groups]] up to date as [[synced]] does, with Ouroboros's files under
    * [[root]], then writes each file of the templates of the [[groups]] named, as Ouroboros's last commit holds them,
    * that the project lacks, never over a file the project has, so that a project that newly receives a group, such
    * as scala, gets its starting files, such as build.sbt. Without a group named, it writes no template, so that a
    * template file that a project deleted stays deleted. It returns the problems found, and writes nothing more after
    * a problem.
    */
  def sync(root: Path, project: Path, groups: Set[Group]): List[String] =
    val copied = synced(project, survey(root, project), groups).problems
    val name = proseName(project, recordedName(project))
    val files = templateFiles(root, headCommit(root), groups.toList.map(_.name).sorted, name)
    val problems = copied ::: clashes(files)
    if problems.isEmpty then writeTemplates(project, files.filterNot(file => Files.exists(project.resolve(file.path))))
    problems

  /**
    * Brings the [[project]]'s copies of the [[groups]] up to date with the shared files [[seen]] from it, or, if the
    * [[groups]] are empty, those of the groups it already receives, and returns the files written, with the problems
    * found. Nothing is written if a file to write is the project's own or was edited by hand.
    */
  private def synced(project: Path, seen: Seq[Seen], groups: Set[Group]): Written =
    val chosen = if groups.isEmpty then groupsReceived(project, seen.map(_.entry)) else groups
    val unknownGroupProblems =
      chosen.filterNot(g => seen.exists(_.entry.group == g)).toList.map(g => s"no group ${g.name}")
    val wanted = seen.filter(s => chosen.contains(s.entry.group))
    val blockedProblems = wanted.filter(s => s.status == Status.Own || s.status == Status.Edited).map: s =>
      s"${s.entry.target}: ${if s.status == Status.Own then "the project's own file" else "edited by hand"}"
    val problems = (if chosen.isEmpty then List("the project receives no group yet: name the groups") else Nil)
      ::: unknownGroupProblems ::: blockedProblems.toList
    val missingOrOutdated = wanted.filter(s => s.status == Status.Absent || s.status == Status.Outdated)
    val toWrite = if problems.isEmpty then missingOrOutdated else Nil
    toWrite.foreach: s =>
      write(project, s.entry, s.sourceText)
      println(s"Sync: wrote ${s.entry.target}")
    Written(paths = toWrite.map(_.entry.target).toSet, problems = problems)

  /**
    * The problems of the [[project]]'s copies, against Ouroboros's files under [[root]]: in every group the project
    * receives, each file that is missing, the project's own, edited by hand, or outdated.
    */
  def check(root: Path, project: Path): List[String] =
    val seen = survey(root, project)
    val received = groupsReceived(project, seen.map(_.entry))
    seen.filter(s => received.contains(s.entry.group) && s.status != Status.Current).map: s =>
      s"${s.entry.target}: ${s.status.toString.toLowerCase}"

  /**
    * The ouroprojects of Ouroboros at [[root]], the projects that receive their files from it, in the order of their
    * names, as common.py's `repositories_holding` finds them: in Ouroboros's folder of repositories, each folder that
    * holds a record of the commit whose templates it received, and, within each other folder, a public ouroproject's
    * private repository that holds one. Its public repository never holds the record, which public.py keeps off every
    * public list.
    */
  def ouroprojects(root: Path): List[Path] =
    def holds(folder: Path): Boolean = Files.isRegularFile(folder.resolve(recordPath))
    def found(folder: Path): List[Path] =
      if holds(folder) then List(folder)
      else folders(folder).filter(inner => holds(inner) && publicRepository(inner).isDefined)
    folders(repositories(root)).flatMap(found).filterNot(folder => Files.isSameFile(folder, root))

  /**
    * The folders in [[folder]], in the order of their names.
    */
  private def folders(folder: Path): List[Path] =
    Files.list(folder).nn.toList.nn.asScala.toList.filter(Files.isDirectory(_)).sortBy(_.getFileName.nn.toString)

  /**
    * The line of the settings of a public ouroproject's private repository that names its public repository, as
    * `public_repository = "../project"`, the path being the group.
    */
  private val publicSetting = """(?m)^public_repository\s*=\s*["']([^"']+)["']""".r

  /**
    * The public repository of the public ouroproject whose private repository is at [[folder]], as common.py's
    * `public_repository` finds it: the folder that lalima/public.toml names; none in a repository without that file,
    * where it names none, or where that folder is [[folder]] itself.
    */
  private def publicRepository(folder: Path): Option[Path] =
    Option(folder.resolve("lalima/public.toml"))
      .filter(Files.isRegularFile(_))
      .flatMap(settings => publicSetting.findFirstMatchIn(Files.readString(settings).nn))
      .map(found => absolute(folder.resolve(found.group(1)).nn))
      .filterNot(_.equals(absolute(folder)))

  /**
    * The [[path]] made absolute, without `.` or `..`.
    */
  private def absolute(path: Path): Path = path.toAbsolutePath.nn.normalize.nn

  /**
    * The folder of the whole project whose repository is at [[repository]], as common.py's `full_project` finds it:
    * the repository itself, or, for the private repository of a public ouroproject, the folder that holds both of its
    * repositories.
    */
  private def projectFolder(repository: Path): Path =
    if publicRepository(repository).isDefined then absolute(repository).getParent.nn else absolute(repository)

  /**
    * The folder of repositories, which holds the project whose repository is at [[repository]] and the others, as
    * common.py's `repositories` finds it.
    */
  private def repositories(repository: Path): Path = projectFolder(repository).getParent.nn

  /**
    * The name of the project whose repository is at [[project]], by which a command names it: that of the project's
    * folder.
    */
  private def projectName(project: Path): String = projectFolder(project).getFileName.nn.toString

  /**
    * The repository that the argument [[project]] of a command gives, from Ouroboros's [[root]]: the one at that path
    * where the argument is a path, one that holds a slash or opens with a dot, such as `../newproject`; otherwise the
    * project of that name in the folder of repositories, an ouroproject by its repository, which for a public one is
    * the private repository, and any other project by its folder, which may not exist yet.
    */
  private[ouroboros] def located(root: Path, project: String): Path =
    if project.startsWith(".") || project.exists("/\\".contains(_)) then absolute(root.resolve(project).nn)
    else ouroprojects(root).find(projectName(_) == project).getOrElse(repositories(root).resolve(project).nn)

  /**
    * Why Sync does not run from [[root]], if it does not: it runs from Ouroboros's root, which holds vendored.txt, and
    * where Ouroboros is a public ouroproject, from its private repository, since a project records the commit of
    * Ouroboros that its templates come from, and the private repository's commits are other ones than the public
    * repository's.
    */
  private[ouroboros] def refusal(root: Path): Option[String] =
    def owner: Option[Path] = folders(absolute(root).getParent.nn).find(publicRepository(_).contains(absolute(root)))
    if !Files.isRegularFile(root.resolve("vendored.txt")) then
      Some("Sync runs from ouroboros's root, where vendored.txt is")
    else owner.map(found => s"this is the public repository of ${found.toString}: Sync runs from there")

  /**
    * Brings every ouroproject of Ouroboros at [[root]] up to date, as [[update]] does for one, printing each one's
    * path from the folder of repositories first; the problems found are returned, each after that path.
    */
  def updateAll(root: Path): List[String] =
    ouroprojects(root).flatMap: project =>
      val name = repositories(root).relativize(project).nn.toString.replace('\\', '/')
      println(s"Sync: updating $name")
      update(root, project).map(problem => s"$name: $problem")

  /**
    * What an update left in a project.
    *
    * @param problems the problems found, each merge that left conflicts among them
    * @param written the paths of the files that the update wrote or deleted, relative to the project's root
    * @param message the message of the project's commit, absent where the update was refused and wrote nothing
    */
  private final case class Updated(problems: List[String], written: Set[String], message: Option[String]):
    require(message.nonEmpty || written.isEmpty, "an update that was refused writes nothing")

  /**
    * Brings the [[project]] up to date as [[updated]] does, and returns the problems found.
    */
  def update(root: Path, project: Path): List[String] = updated(root, project).problems

  /**
    * Brings the [[project]] up to date with Ouroboros's templates and shared files under [[root]]: the project's files
    * whose templates moved since the commit the project records, which [[moveAfterTemplates]] moves after them; the
    * template files that changed since that commit, through [[updateFile]], a moved template merged at its new path
    * with its text at that commit as the base; then the copies that Ouroboros no longer shares at their path, which
    * [[retire]] deletes; then the shared files, as [[synced]] copies them; then the record, which names Ouroboros's
    * last commit. Nothing is written if the project has no record, if its record names a commit that Ouroboros's
    * repository does not hold, if a file of its templates still holds conflict markers, or if Ouroboros's templates
    * or Sync's own code have changes not committed, as [[uncommitted]] finds. The message of the project's commit is
    * printed, and returned with the files written and the problems found.
    */
  private def updated(root: Path, project: Path): Updated =
    recordedCommit(project) match
      case None =>
        val missing = s"$recordPath: missing, so the commit whose templates the project received is unknown"
        Updated(problems = List(missing), written = Set(), message = None)
      case Some(base) if git(root, "cat-file", "-e", s"$base^{commit}").code != 0 =>
        val unknown = s"$recordPath: names the commit $base, which Ouroboros's repository does not hold"
        Updated(problems = List(unknown), written = Set(), message = None)
      case Some(base) =>
        val name = proseName(project, recordedName(project))
        val groups = groupsReceived(project, manifest(root)) + Group("core")
        val head = headCommit(root)
        val moves = movedTemplates(root, base, head, withSkeleton(groups))
        val before = templateFiles(root, base, withSkeleton(groups), name)
          .map(file => moves.get(file.path).fold(file)(to => file.copy(path = to)))
        val after = templateFiles(root, head, withSkeleton(groups), name)
        val paths = (before.map(_.path) ::: after.map(_.path)).distinct.sorted
        val marked = (paths ::: moves.keys.toList.sorted)
          .filter(path => projectText(project, path).exists(hasMarkers))
          .map(_ + ": holds conflict markers from an earlier update; resolve them first")
        val problems = uncommitted(root) ::: clashes(after) ::: marked
        /**
          * The project's file at [[path]] updated from its template, as [[updateFile]] does.
          */
        def fromTemplate(path: String): Written =
          updateFile(
            project = project,
            path = path,
            base = before.find(_.path == path).map(_.text),
            theirs = after.find(_.path == path).map(_.text),
          )
        if problems.nonEmpty then Updated(problems = problems, written = Set(), message = None)
        else
          val moved = moveAfterTemplates(project, moves)
          val steps =
            moved :: paths.map(fromTemplate) ::: List(
              retire(project, retired(root, base, groups)),
              synced(project, survey(root, project), Set()),
            )
          writeText(project, recordPath, recordText(head, recordedName(project)))
          val message = commitMessage(broughtSubjects(root, base, groups))
          println(s"Sync: the message of the project's commit:\n$message")
          Updated(
            problems = steps.flatMap(_.problems),
            written = steps.flatMap(_.paths).toSet + recordPath,
            message = Some(message),
          )

  /**
    * The shared files of the [[groups]] that Ouroboros under [[root]] shared at the [[base]] commit and shares no
    * longer at the same path in a project, as when a tool moves into a folder: their copies are retired.
    */
  private def retired(root: Path, base: String, groups: Set[Group]): List[Entry] =
    val shared = manifest(root).map(_.target).toSet
    manifestAt(root, base).filter(entry => groups.contains(entry.group) && !shared.contains(entry.target))

  /**
    * Deletes the [[project]]'s copy of each of the [[retired]] shared files where the copy is intact, and returns what
    * it deleted. A copy edited by hand, or a file of the project's own at that path, is kept, and reported.
    */
  private def retire(project: Path, retired: List[Entry]): Written =
    val deleted = retired.filter(holds(project, _)).flatMap: entry =>
      status(project, entry, sourceText = "") match
        case Status.Own | Status.Edited =>
          println(s"Sync: ${entry.target} is no longer a shared file there; the project's file, not a copy, is kept")
          None
        case Status.Absent | Status.Current | Status.Outdated =>
          Files.delete(project.resolve(entry.target))
          println(s"Sync: deleted ${entry.target}, no longer a shared file there, a copy never edited")
          Some(entry.target)
    Written(paths = deleted.toSet)

  /**
    * The template files of the [[folders]] of templates/ that git finds moved between Ouroboros's [[base]] commit and
    * its [[head]] commit under [[root]]: each one's path in a project then, with its path in a project now. git takes a
    * file deleted and one added in the same commit for a move where their texts are at least half the same. The moves
    * are read commit by commit and composed, so that a template moved in one commit and rewritten in a later one is
    * still found moved, which a comparison of [[base]] with [[head]] alone would miss.
    */
  private def movedTemplates(root: Path, base: String, head: String, folders: List[String]): Map[String, String] =
    folders.flatMap: folder =>
      val prefix = s"templates/$folder/"
      val log = List("log", "--reverse", "--format=", "--name-status", "--find-renames", "--diff-filter=R")
      val steps = gitOutput(root, log ::: List(s"$base..$head", "--", prefix)*)
        .linesIterator.toList
        .map(_.split('\t').toList)
        .collect:
          case _ :: from :: to :: Nil if from.startsWith(prefix) && to.startsWith(prefix) =>
            Move(from.stripPrefix(prefix), to.stripPrefix(prefix))
      composedMoves(steps)
    .map(move => move.from -> move.to)
    .toMap

  /**
    * A file's move.
    *
    * @param from its path before the move
    * @param to its path after it
    */
  private[ouroboros] final case class Move(from: String, to: String) derives CanEqual

  /**
    * The moves that the successive [[steps]] make in all, each from a path before the first step to its path after the
    * last one, a path moved back where it started left out.
    */
  private[ouroboros] def composedMoves(steps: List[Move]): List[Move] =
    steps.foldLeft(Map.empty[String, String]): (moves, step) =>
      val start = moves.collectFirst:
        case (origin, step.from) => origin
      moves.updated(start.getOrElse(step.from), step.to)
    .toList.collect:
      case (start, end) if start != end => Move(start, end)

  /**
    * Moves each of the [[project]]'s files at a path that [[moves]] maps to the path where its template moved, so that
    * the update then merges the template's changes into the project's own text there, and returns the paths moved
    * from and to. A file that the project lacks is not moved, and neither is one whose new path the project already
    * holds, which is reported.
    */
  private def moveAfterTemplates(project: Path, moves: Map[String, String]): Written =
    val moved = moves.toList.sorted.flatMap: (from, to) =>
      val source = project.resolve(from).nn
      val target = project.resolve(to).nn
      if !Files.isRegularFile(source) then Nil
      else if Files.exists(target) then
        println(s"Sync: $from stays, since the project already holds $to, where its template moved")
        Nil
      else
        Files.createDirectories(target.getParent): Unit
        Files.move(source, target): Unit
        println(s"Sync: moved $from to $to, where its template moved")
        List(from, to)
    Written(paths = moved.toSet)

  /**
    * The exit code of the [[command]] run in the [[folder]], what it prints going where this program prints.
    */
  private def shown(folder: Path, command: List[String]): Int =
    ProcessBuilder(command.asJava).directory(folder.toFile).nn.inheritIO().nn.start().nn.waitFor()

  /**
    * The environment variable in which build.py names the Python that runs it.
    */
  private val pythonVariable = "BUILD_PYTHON"

  /**
    * The Python that runs a project's Python tools: the one that build.py names, without which the run fails.
    */
  private def pythonCommand: String =
    sys.env.getOrElse(
      pythonVariable,
      throw IllegalStateException(s"$pythonVariable is not set: run Sync through build.py, which sets it"),
    )

  /**
    * A check that a project passes before the commit of an update: a shared Python tool of the project, a module of
    * the package `ouroboros`, run with its flags.
    *
    * @param module the tool's module in the package, as `hygiene`
    * @param flags its flags
    */
  private final case class CommitCheck(module: String, flags: List[String]):
    /**
      * The arguments that run the check, after the Python that runs it.
      */
    def arguments: List[String] = "-m" :: s"ouroboros.$module" :: flags

    /**
      * The check's name, as a problem gives it: the tool's file, then its flags.
      */
    def name: String = (s"$module.py" :: flags).mkString(" ")

  /**
    * The checks that a project passes before the commit of an update: hygiene.py, run with `--commit` as at any
    * commit, which leaves out the rules of a turn's end, and prose.py's check of the passages changed since the last
    * commit.
    */
  private val commitChecks = List(CommitCheck("hygiene", List("--commit")), CommitCheck("prose", List("--check")))

  /**
    * How a problem opens that says why an update stays without its commit.
    */
  private val notCommitted = "not committed:"

  /**
    * The paths, relative to the [[project]]'s root, of the files that git's status lists there: each file changed
    * since the last commit, staged or not, a renamed one at both its paths, and each file that git would track and
    * does not yet, those of a new folder listed one by one.
    */
  private def changedPaths(project: Path): Set[String] =
    gitOutput(project, "status", "--porcelain", "-z", "--untracked-files=all", "--no-renames")
      .split('\u0000').toSet
      .filter(_.nonEmpty)
      .map(_.drop("XY ".length))

  /**
    * Whether git commits the files at the [[paths]] of the [[project]], and no other change, with the [[message]]
    * within [[triesLeft]] tries: a hook that fixes files stops a commit, and the next try takes the fixed files. Git
    * reads each path literally, never as a pattern.
    */
  @annotation.tailrec
  private def committed(project: Path, paths: Iterable[String], message: String, triesLeft: Int): Boolean =
    if triesLeft == 0 then false
    else
      val pathspecs = paths.toList.sorted.map(path => s":(literal)$path")
      git(project, ("add" :: "--all" :: "--" :: pathspecs)*): Unit
      val messageFile = Files.createTempFile("syncCommit", ".txt").nn
      Files.writeString(messageFile, message): Unit
      val command = List("git", "commit", "--only", "--quiet", "--file", messageFile.toString, "--") ::: pathspecs
      val code = shown(project, command)
      Files.delete(messageFile)
      if code == 0 then true else committed(project, paths, message, triesLeft - 1)

  /**
    * Commits in the [[project]], with the [[message]], the files at the [[paths]], those that an update wrote, once
    * the [[commitChecks]] pass there; returns the problems: each check that fails, or a commit that git refuses. The
    * commit holds those of the files that git's status lists, and no other change of the project: a file unchanged
    * since the last commit, or one that git ignores, has nothing to commit, and where none of the files changed, the
    * checks are not run and no commit is made.
    */
  private def commitUpdate(project: Path, paths: Set[String], message: String): List[String] =
    val changed = paths.intersect(changedPaths(project))
    if changed.isEmpty then Nil
    else
      val failed = commitChecks.filter(check => shown(project, pythonCommand :: check.arguments) != 0)
      if failed.nonEmpty then failed.map(check => s"$notCommitted ${check.name} fails in the project")
      else if committed(project, changed, message, triesLeft = 2) then Nil
      else List(s"$notCommitted git refused the commit, as when a hook fails")

  /**
    * Brings the [[project]] up to date as [[update]] does, then commits there the files that the update wrote, with
    * the message that [[update]] prints followed by the [[trailers]], once the [[commitChecks]] pass. The project's
    * own changes, in the files that git's status lists before the update, stay out of the commit. The update stays
    * without its commit, which a returned problem says, in three cases: a file that the update wrote held some of the
    * project's own changes, which the commit would take with it, and the problem names the file; the update left a
    * problem, such as a conflict; or a check fails.
    */
  def updateAndCommit(root: Path, project: Path, trailers: List[String]): List[String] =
    val changedBefore = changedPaths(project)
    val done = updated(root, project)
    val unresolved = if done.problems.isEmpty then Nil else List(s"$notCommitted the update left the problems above")
    val heldOwnChanges = done.written.intersect(changedBefore).toList.sorted.map: path =>
      s"$notCommitted the update wrote $path, which held the project's own changes before the update"
    val reasons = unresolved ::: heldOwnChanges
    if reasons.nonEmpty then done.problems ::: reasons
    else done.message.toList.flatMap(message => commitUpdate(project, done.written, withTrailers(message, trailers)))

  /**
    * The [[message]] followed by the [[trailers]], after a blank line, as a commit's message ends.
    */
  private def withTrailers(message: String, trailers: List[String]): String =
    if trailers.isEmpty then message else s"$message\n\n${trailers.mkString("\n")}"

  /**
    * The subjects of the commits of Ouroboros under [[root]] since the [[base]] commit, up to its last commit, oldest
    * first, that changed what a project receiving the [[groups]] receives: their templates or their shared files.
    */
  private[ouroboros] def broughtSubjects(root: Path, base: String, groups: Set[Group]): List[String] =
    val templates = withSkeleton(groups).map(folder => s"templates/$folder")
    val shared = manifest(root).filter(entry => groups.contains(entry.group)).map(_.path)
    val paths = templates ::: shared
    gitOutput(root, ("log" :: "--reverse" :: "--format=%s" :: s"$base..HEAD" :: "--" :: paths)*)
      .linesIterator.filter(_.nonEmpty).toList

  /**
    * The message of a project's commit that an update from Ouroboros's session leaves, which writes no line of the
    * project's worklog.md: a subject line, then the [[subjects]] of the commits that the update applies, one per line.
    */
  private[ouroboros] def commitMessage(subjects: List[String]): String =
    val count = if subjects.sizeIs == 1 then "one commit" else s"${subjects.size} commits"
    if subjects.isEmpty then "Update from Ouroboros: no commit changed what the project receives"
    else s"Update from Ouroboros, applying $count:\n\n${subjects.map("- " + _).mkString("\n")}"

  /**
    * Updates the [[project]]'s file at [[path]] from a template whose text was [[base]] at the commit the project
    * records, and is [[theirs]] now, either absent where the template has no such file, and returns what it wrote or
    * deleted, with the problems found:
    *   - a template unchanged leaves the file alone;
    *   - a template removed deletes the file if the project never edited it, and otherwise leaves it alone, which
    *     is reported;
    *   - a template added is written, unless the project has a file there already, which is merged with it;
    *   - a file the project deleted is not written back, and is reported;
    *   - a file the project never edited receives the new template;
    *   - otherwise the three texts are merged, as git merges branches, keeping both the project's edits and the
    *     template's, a conflict left between markers and returned as a problem, except where the template's side
    *     holds placeholders alone, which keeps the project's side. A new role line of the template's is written into
    *     the project's file first, as [[adoptRoleLine]] gives, so that it leaves no conflict.
    */
  private def updateFile(project: Path, path: String, base: Option[String], theirs: Option[String]): Written =
    val ours = projectText(project, path)
    theirs match
      case _ if base == theirs => Written()
      case None => remove(project, path, ours, base)
      case Some(_) if ours.isEmpty && base.nonEmpty =>
        println(s"Sync: $path was deleted by the project, and is not written back")
        Written()
      case Some(text) if ours.isEmpty || ours == base =>
        writeText(project, path, text)
        println(s"Sync: wrote $path")
        Written(paths = Set(path))
      case Some(text) if ours.contains(text) => Written()
      case Some(text) =>
        val adopted =
          if !path.endsWith(".md") then Sides(ours = ours.getOrElse(""), base = base.getOrElse(""))
          else adoptRoleLine(ours = ours.getOrElse(""), base = base.getOrElse(""), theirs = text)
        if adopted.ours != ours.getOrElse("") then println(s"Sync: $path receives the template's new role line")
        val merged = merge(ours = adopted.ours, base = adopted.base, theirs = text)
        writeText(project, path, merged.text)
        if merged.placeholdersKept > 0 then
          println(s"Sync: $path keeps its own text in ${merged.placeholdersKept} conflicts over placeholders alone")
        if merged.conflicts == 0
        then
          println(s"Sync: merged $path")
          Written(paths = Set(path))
        else
          val conflicted = s"$path: merged with conflicts, left between markers, to resolve by hand"
          Written(paths = Set(path), problems = List(conflicted))

  /**
    * Deletes the [[project]]'s file at [[path]], whose text is [[ours]], now that its template, whose text was
    * [[base]], is removed, if the project never edited it, and returns what it deleted; an edited file is kept, and
    * reported.
    */
  private def remove(project: Path, path: String, ours: Option[String], base: Option[String]): Written =
    ours match
      case None => Written()
      case Some(_) if ours == base =>
        Files.delete(project.resolve(path))
        println(s"Sync: deleted $path, no longer a template, which the project never edited")
        Written(paths = Set(path))
      case Some(_) =>
        println(s"Sync: $path is no longer a template; the project's file, which it edited, is kept")
        Written()

  /**
    * The labels of the project's side, of the base side and of the template's side of a conflict, after git's
    * markers.
    */
  private val projectSide = "the project"
  private val baseSide = "the base"
  private val templateSide = "ouroboros"

  /**
    * Whether the [[line]] is a template's placeholder, text that says what a section is to hold and that the project
    * replaces at its setup: it opens with "Placeholder:", as a line of its own or as a list item.
    */
  private def isPlaceholder(line: String): Boolean =
    line.startsWith("Placeholder: ") || line.startsWith("- Placeholder: ")

  /**
    * A merged text, with the number of its conflicts left between markers, and the number of conflicts resolved to
    * the project's side because the template's side held placeholders alone.
    *
    * @param text the merged text
    * @param conflicts the conflicts left between markers
    * @param placeholdersKept the conflicts resolved to the project's side
    */
  private final case class Merged(text: String, conflicts: Int, placeholdersKept: Int)

  /**
    * Whether a conflict's template side, [[theirs]], changed nothing from its base side, [[base]], but placeholders:
    * the two are the same once their placeholders and blank lines are left out. A placeholder only guides a setup
    * that the project has done, so such a change has nothing for the project.
    */
  private def onlyPlaceholders(base: List[String], theirs: List[String]): Boolean =
    /**
      * The [[lines]] without their placeholders and blank lines.
      */
    def rest(lines: List[String]): List[String] = lines.filter(line => line.trim.nn.nonEmpty && !isPlaceholder(line))
    theirs != base && rest(theirs) == rest(base)

  /**
    * The [[merged]] text, as `git merge-file --diff3` printed it, with each conflict whose template side changed
    * nothing but placeholders, as [[onlyPlaceholders]] decides, resolved to the project's side.
    */
  private def resolvePlaceholders(merged: String): Merged =
    val opening = s"<<<<<<< $projectSide"
    val middle = s"||||||| $baseSide"
    val closing = s">>>>>>> $templateSide"
    /**
      * The lines of [[rest]] resolved after the lines [[done]], last first, with the counts so far of the
      * [[conflicts]] left and of the placeholders [[kept]].
      */
    @scala.annotation.tailrec
    def resolve(rest: List[String], done: List[String], conflicts: Int, kept: Int): Merged = rest match
      case Nil => Merged(text = done.reverse.mkString("\n"), conflicts = conflicts, placeholdersKept = kept)
      case line :: tail if line == opening =>
        val (ours, afterOurs) = tail.span(_ != middle)
        val (base, afterBase) = afterOurs.drop(1).span(_ != "=======")
        val (theirs, afterTheirs) = afterBase.drop(1).span(_ != closing)
        if onlyPlaceholders(base, theirs) then
          resolve(afterTheirs.drop(1), ours.reverse ::: done, conflicts, kept + 1)
        else
          val conflict = opening :: ours ::: middle :: base ::: "=======" :: theirs ::: List(closing)
          resolve(afterTheirs.drop(1), conflict.reverse ::: done, conflicts + 1, kept)
      case line :: tail => resolve(tail, line :: done, conflicts, kept)
    resolve(merged.split("\n", -1).toList, Nil, 0, 0)

  /**
    * The project's text and the base's, ready for a three-way merge with the template's.
    *
    * @param ours the project's text
    * @param base the base's text
    */
  private final case class Sides(ours: String, base: String)

  /**
    * The index, among the [[lines]] of a Markdown file, of its role line, the italic line that states the file's role
    * (AGENTS.core.md §3): the first line after the title that is not blank, if the file opens with a title and that
    * line is in italics.
    */
  private def roleLineIndex(lines: IndexedSeq[String]): Option[Int] =
    if !lines.headOption.exists(_.startsWith("# ")) then None
    else
      lines.indices.drop(1).find(i => lines(i).trim.nn.nonEmpty).filter: i =>
        val line = lines(i)
        line.length > 2 && line.startsWith("*") && line.endsWith("*") && !line.startsWith("**")

  /**
    * The role line of the Markdown [[text]], if it has one.
    */
  private def roleLine(text: String): Option[String] =
    val lines = text.split("\n", -1).toIndexedSeq
    roleLineIndex(lines).map(lines(_))

  /**
    * The Markdown [[text]] with its role line replaced by [[line]]; a text without a role line is returned unchanged.
    */
  private def withRoleLine(text: String, line: String): String =
    val lines = text.split("\n", -1).toIndexedSeq
    roleLineIndex(lines).fold(text)(i => lines.updated(i, line).mkString("\n"))

  /**
    * The project's Markdown text [[ours]] and the base's [[base]], each given the template's new role line, where the
    * template's text [[theirs]] changed the base's role line and the project kept that role line as it was. The merge
    * then sees no change of the role line on either side, so that a change next to it, such as the text a project
    * writes right under it, leaves no conflict. A role line that the project changed too is left to the merge, which
    * reports the conflict.
    */
  private def adoptRoleLine(ours: String, base: String, theirs: String): Sides =
    (roleLine(ours), roleLine(base), roleLine(theirs)) match
      case (Some(kept), Some(old), Some(updated)) if kept == old && old != updated =>
        Sides(ours = withRoleLine(ours, updated), base = withRoleLine(base, updated))
      case _ => Sides(ours = ours, base = base)

  /**
    * The three-way merge of [[ours]] and [[theirs]], two texts edited from [[base]], by `git merge-file`, its
    * conflicts over placeholders alone resolved to [[ours]], the others shown with their base.
    */
  private def merge(ours: String, base: String, theirs: String): Merged =
    val folder = Files.createTempDirectory("syncMerge").nn
    val files = List(projectSide -> ours, baseSide -> base, templateSide -> theirs).map: (label, text) =>
      val file = folder.resolve(label.replace(' ', '-')).nn
      Files.writeString(file, text): Unit
      (label, file)
    val labels = files.flatMap((label, _) => List("-L", label))
    val paths = files.map((_, file) => file.toString)
    val run = git(folder, (List("merge-file", "-p", "--diff3") ::: labels ::: paths)*)
    files.foreach((_, file) => Files.delete(file))
    Files.delete(folder)
    if run.code > 127 then throw IllegalStateException(s"git merge-file failed on $base")
    resolvePlaceholders(run.output)

  /**
    * The trailer lines that the arguments [[rest]] give, each after `--trailer`; none if they hold anything else.
    */
  private def trailersIn(rest: List[String]): Option[List[String]] = rest match
    case Nil => Some(Nil)
    case "--trailer" :: line :: more => trailersIn(more).map(line :: _)
    case _ => None

  /**
    * How Sync is run, printed when its arguments are not one of its commands.
    */
  private val usage = "usage: Sync init PROJECT [--name NAME] [GROUP ...], Sync sync PROJECT [GROUP ...], " +
    "Sync check PROJECT, Sync update PROJECT [--commit [--trailer LINE] ...], or Sync update-all"

  /**
    * Starts the project that the argument [[project]] of a command gives, whose folder is created if needed, with the
    * [[groups]] and the [[name]] in prose given, and ends the run as [[end]] does.
    */
  private def start(root: Path, project: String, name: Option[String], groups: List[String]): Unit =
    Files.createDirectories(located(root, project)): Unit
    val problems =
      init(root = root, project = projectAt(root, project), groups = groups.map(Group(_)).toSet, name = name)
    end(checkName = "Sync init", problems = problems)

  /**
    * Runs `init PROJECT [--name NAME] [GROUP ...]`, `sync PROJECT [GROUP ...]`, `check PROJECT`, `update PROJECT`, with
    * `--commit` and its trailers or without, or `update-all`, from Ouroboros's root, as [[args]] say, and fails the run
    * on any problem. PROJECT is a name or a path, as [[located]] reads it, and NAME the project's name in prose, where
    * it is not its folder's, capitalized.
    */
  def main(args: Array[String]): Unit =
    val root = Path.of("").nn.toAbsolutePath.nn
    refusal(root).foreach(reason => throw IllegalStateException(reason))
    args.toList match
      case "init" :: project :: "--name" :: name :: groups => start(root, project, Some(name), groups)
      case "init" :: project :: groups => start(root, project, None, groups)
      case "sync" :: project :: groups =>
        end(
          checkName = "Sync",
          problems = sync(root = root, project = projectAt(root, project), groups = groups.map(Group(_)).toSet),
        )
      case "check" :: project :: Nil => end(checkName = "Sync check", problems = check(root, projectAt(root, project)))
      case "update" :: project :: Nil =>
        end(checkName = "Sync update", problems = update(root, projectAt(root, project)))
      case "update" :: project :: "--commit" :: rest =>
        trailersIn(rest) match
          case Some(trailers) =>
            end(checkName = "Sync update", problems = updateAndCommit(root, projectAt(root, project), trailers))
          case None => end(checkName = "Sync", problems = List(usage))
      case "update-all" :: Nil => end(checkName = "Sync update-all", problems = updateAll(root))
      case _ => end(checkName = "Sync", problems = List(usage))

  /**
    * The repository that the argument [[name]] gives, as [[located]] reads it, which must exist and must not be
    * Ouroboros's [[root]] itself, whose files are the sources rather than copies.
    */
  private def projectAt(root: Path, name: String): Path =
    val project = located(root, name)
    if !Files.isDirectory(project) then throw IllegalArgumentException(s"not a folder: ${project.toString}")
    if Files.isSameFile(project, root) then throw IllegalArgumentException("ouroboros holds the sources, not copies")
    project

  /**
    * Ends the run of the check [[checkName]] with its [[problems]], as every check ends.
    */
  private def end(checkName: String, problems: List[String]): Unit =
    Failures.report(checkName = checkName, failures = problems, summary = n => s"$n problems")
