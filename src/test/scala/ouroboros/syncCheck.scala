package ouroboros

import java.nio.file.{Files, Path}
import java.util.concurrent.{Callable, Executors}
import scala.jdk.CollectionConverters.*
import scala.util.Using

/**
  * Checks [[Sync]] on a scratch Ouroboros, a git repository, and a scratch project, made afresh in a temporary folder
  * for each case: copying, the refusals, the statuses that a check reports, starting a project, the laws of an
  * update, and an update's commit in the project.
  */
object SyncCheck:
  /**
    * The scratch Ouroboros's manifest: two groups, with a file of each comment syntax.
    */
  private val manifest =
    "# a comment\ncore notes.md\ncore .gitignore\ncore .gitattributes\ncore .editorconfig\n" +
      "core LICENSE ouroboros/LICENSE\nscala code.scala src/test/code.scala\nscala tool.py\nscala checks.sbt\n"

  /**
    * A scratch Ouroboros and a scratch project beside it.
    *
    * @param root the scratch Ouroboros's folder
    * @param project the scratch project's folder
    */
  private final case class Scratch(root: Path, project: Path):
    /**
      * Writes [[text]] at [[path]] under [[folder]].
      */
    def put(folder: Path, path: String, text: String): Unit =
      val file = folder.resolve(path).nn
      Files.createDirectories(file.getParent): Unit
      Files.writeString(file, text): Unit

    /**
      * The status of the project's copy of the shared file at [[path]].
      */
    def statusOf(path: String): Sync.Status =
      val entry = Sync.manifest(root).find(_.path == path).getOrElse(throw IllegalArgumentException(path))
      Sync.status(project, entry, Files.readString(root.resolve(path)).nn)

    /**
      * Commits every change of the scratch Ouroboros, with the [[subject]] as its message.
      */
    def commit(subject: String = "a change"): Unit =
      git(root, "add", "-A")
      git(root, "-c", "user.name=SyncCheck", "-c", "user.email=sync@example.com", "commit", "-q", "-m", subject)

    /**
      * The text of the project's file at [[path]].
      */
    def projectFile(path: String): String =
      Files.readString(project.resolve(path)).nn

    /**
      * Edits the project's settings.toml, started from [[settings]], replacing [[old]] by [[replacement]].
      */
    def editProject(old: String, replacement: String): Unit =
      put(project, "settings.toml", settings.replace(old, replacement).replace("PROJECT", "P"))

    /**
      * Gives the template's options a second value, as [[changedSettings]] has them, and commits it.
      */
    def editTemplate(): Unit =
      put(root, "templates/project/settings.toml", changedSettings)
      commit()

    /**
      * Edits the template as [[editTemplate]] does, and updates the project; returns the problems found.
      */
    def updateAfterTemplateEdit(): List[String] =
      editTemplate()
      Sync.update(root, project)

    /**
      * Makes [[text]] the template's settings.toml, commits it as "the template", then updates the project and
      * commits the update there, with one trailer; returns the problems found.
      */
    def commitUpdateTo(text: String): List[String] =
      put(root, "templates/project/settings.toml", text)
      commit("the template")
      Sync.updateAndCommit(root, project, List("Reviewed-By: SyncCheck"))

    /**
      * The project's last commit, by its hash.
      */
    def projectHead(): String =
      Sync.git(project, "rev-parse", "HEAD").output.trim.nn

    /**
      * Every file of the project, by its path, with its text.
      */
    def snapshot(): Map[String, String] =
      Files.walk(project).nn.toList.nn.asScala.toList
        .filter(Files.isRegularFile(_))
        .map(file => project.relativize(file).toString -> Files.readString(file).nn)
        .toMap

  /**
    * Runs git in the [[folder]] with the [[args]], and fails if git does.
    */
  private def git(folder: Path, args: String*): Unit =
    if Sync.git(folder, args*).code != 0 then throw IllegalStateException(s"git ${args.mkString(" ")} failed")

  /**
    * A fresh scratch Ouroboros, its shared files written, and an empty project.
    */
  private def scratch(): Scratch =
    val folder = Files.createTempDirectory("syncCheck").nn
    val made = Scratch(
      root = Files.createDirectory(folder.resolve("ouroboros")).nn,
      project = Files.createDirectory(folder.resolve("p")).nn,
    )
    made.put(made.root, "vendored.txt", manifest)
    val settingFiles = List(".gitignore", ".gitattributes", ".editorconfig")
    ("notes.md" :: "LICENSE" :: "code.scala" :: "tool.py" :: "checks.sbt" :: settingFiles).foreach: path =>
      made.put(made.root, path, if path.endsWith(".md") then s"# $path\n\n*A shared file.*\n" else s"# $path\n")
    git(made.root, "init", "-q")
    made.commit()
    made

  /**
    * The failure [[message]] unless [[holds]].
    */
  private def expect(holds: Boolean, message: String): List[String] =
    if holds then Nil else List(message)

  /**
    * A first copy writes every file of the groups named, the license's whole text below its stamp, a line without the
    * marks of a comment, and a check then finds nothing.
    */
  private def firstCopy(): List[String] =
    val s = scratch()
    val problems = Sync.sync(s.root, s.project, Set(Sync.Group("core")))
    val license = s.projectFile("ouroboros/LICENSE")
    val stamped = "copy of ouroboros's LICENSE; edit it there\\. sha256:[0-9a-f]{16}\n# LICENSE\n"
    expect(problems.isEmpty, s"first copy: ${problems.mkString("; ")}")
      ::: expect(s.statusOf("notes.md") == Sync.Status.Current, "first copy: notes.md not current")
      ::: expect(license.matches(stamped), s"first copy: the license copied as $license")
      ::: expect(s.statusOf("code.scala") == Sync.Status.Absent, "first copy: a group not named was copied")
      ::: expect(!Files.exists(s.project.resolve("src")), "first copy: a group not named was copied")
      ::: expect(Sync.check(s.root, s.project).isEmpty, "first copy: the check found problems")

  /**
    * A project that receives no group yet, and a group that does not exist, are refused.
    */
  private def refusedGroups(): List[String] =
    val s = scratch()
    expect(Sync.sync(s.root, s.project, Set()).nonEmpty, "no group: not refused")
      ::: expect(Sync.sync(s.root, s.project, Set(Sync.Group("none"))).nonEmpty, "unknown group: not refused")

  /**
    * A copy older than Ouroboros's file is outdated, and a copy without the group named brings it up to date,
    * once the change is committed: an edit not committed is not copied.
    */
  private def outdated(): List[String] =
    val s = scratch()
    Sync.sync(s.root, s.project, Set(Sync.Group("scala"))): Unit
    s.put(s.root, "tool.py", "tool.py, changed\n")
    Sync.sync(s.root, s.project, Set()): Unit
    val uncommitted = s.projectFile("tool.py").endsWith("\n# tool.py\n")
    s.commit()
    val before = s.statusOf("tool.py")
    val problems = Sync.sync(s.root, s.project, Set())
    expect(uncommitted, "outdated: an edit not committed was copied")
      ::: expect(before == Sync.Status.Outdated, s"outdated: ${before.toString}")
      ::: expect(Files.exists(s.project.resolve("src/test/code.scala")), "outdated: a copy not at its target path")
      ::: expect(!Files.exists(s.project.resolve("code.scala")), "outdated: a copy at ouroboros's path")
      ::: expect(problems.isEmpty && s.statusOf("tool.py") == Sync.Status.Current, "outdated: not brought up to date")

  /**
    * A shared file that moves to another group stays received: the project, holding the file, receives its new group
    * at the next sync, though no group is named.
    */
  private def movedToAnotherGroup(): List[String] =
    val s = scratch()
    Sync.sync(s.root, s.project, Set(Sync.Group("core"))): Unit
    s.put(s.root, "vendored.txt", manifest.replace("core notes.md", "agent notes.md"))
    s.put(s.root, "notes.md", "notes.md, changed\n")
    s.commit()
    val problems = Sync.sync(s.root, s.project, Set())
    expect(problems.isEmpty && s.statusOf("notes.md") == Sync.Status.Current, "moved: the file not brought up to date")

  /**
    * A copy edited by hand, and a project's own file at a shared path, are reported and never overwritten.
    */
  private def protectedFiles(): List[String] =
    val s = scratch()
    Sync.sync(s.root, s.project, Set(Sync.Group("core"))): Unit
    Files.writeString(s.project.resolve("notes.md"), "edited\n", java.nio.file.StandardOpenOption.APPEND): Unit
    s.put(s.project, "src/test/code.scala", "the project's own\n")
    val refused = Sync.sync(s.root, s.project, Set(Sync.Group("core"), Sync.Group("scala")))
    expect(s.statusOf("notes.md") == Sync.Status.Edited, "edited: not seen")
      ::: expect(s.statusOf("code.scala") == Sync.Status.Own, "own: not seen")
      ::: expect(refused.size == 2, s"protected: ${refused.mkString("; ")}")
      ::: expect(s.statusOf("tool.py") == Sync.Status.Absent, "protected: written despite a refusal")

  /**
    * A stamp's digest is the one that hygiene.py computes: a copy stamped with the digest that tests/test_hygiene.py
    * gives for the same text is current.
    */
  private def sharedDigest(): List[String] =
    val s = scratch()
    s.put(s.root, "notes.md", "a shared file\n")
    val stamp = "<!-- copy of ouroboros's notes.md; edit it there. sha256:470d41330b741a15 -->"
    s.put(s.project, "notes.md", s"$stamp\na shared file\n")
    expect(s.statusOf("notes.md") == Sync.Status.Current, "the digest differs from hygiene.py's")

  /**
    * A new project receives the skeleton and the templates of the groups named, as Ouroboros's last commit holds them,
    * its name put in for PROJECT; it records that commit, and receives the core group's copies. A second start is
    * refused, and so is a start while the templates, or Sync's own Scala code, have changes not committed.
    */
  private def newProject(): List[String] =
    val s = scratch()
    s.put(s.root, "templates/project/docs/index.md", "# PROJECT's documentation\n")
    s.put(s.root, "templates/core/settings.toml", "name = PROJECT\n")
    s.put(s.root, "templates/other/other.toml", "of another group\n")
    s.commit()
    s.put(s.root, "templates/project/later.md", "not committed\n")
    val refused = Sync.init(s.root, s.project, Set())
    val writtenAnyway = Files.exists(s.project.resolve("docs"))
    Files.delete(s.root.resolve("templates/project/later.md"))
    s.put(s.root, "src/main/scala/ouroboros/half.scala", "// half-edited\n")
    val refusedForCode = Sync.init(s.root, s.project, Set())
    Files.delete(s.root.resolve("src/main/scala/ouroboros/half.scala"))
    val problems = Sync.init(s.root, s.project, Set())
    expect(refused.nonEmpty && !writtenAnyway, "new project: uncommitted templates not refused")
      ::: expect(refusedForCode.exists(_.contains("Sync's own code")), "new project: uncommitted code not refused")
      ::: expect(problems.isEmpty, s"new project: ${problems.mkString("; ")}")
      ::: expect(s.projectFile("docs/index.md") == "# P's documentation\n", "new project: the skeleton misread")
      ::: expect(s.projectFile("settings.toml") == "name = P\n", "new project: the core group's template misread")
      ::: expect(s.projectFile(Sync.recordPath).contains("templates "), "new project: no record of the commit")
      ::: expect(!Files.exists(s.project.resolve("other.toml")), "new project: a group not named copied")
      ::: expect(s.statusOf("notes.md") == Sync.Status.Current, "new project: the core group not copied")
      ::: expect(Sync.init(s.root, s.project, Set()).nonEmpty, "new project: a second start not refused")

  /**
    * A group that a started project newly receives adds, with its shared files, the files of its template that the
    * project lacks, but never over a file the project has; a sync that names no group writes no template, so that a
    * template file that the project deleted stays deleted.
    */
  private def newGroup(): List[String] =
    val s = started()
    s.put(s.root, "templates/scala/build.sbt", "name := PROJECT\n")
    s.put(s.root, "templates/scala/own.txt", "the template's\n")
    s.commit()
    s.put(s.project, "own.txt", "the project's own\n")
    val problems = Sync.sync(s.root, s.project, Set(Sync.Group("scala")))
    val built = s.project.resolve("build.sbt").nn
    val written = if Files.exists(built) then s.projectFile("build.sbt") else "nothing"
    Files.deleteIfExists(built): Unit
    val unnamed = Sync.sync(s.root, s.project, Set())
    expect(problems.isEmpty && unnamed.isEmpty, s"new group: ${(problems ::: unnamed).mkString("; ")}")
      ::: expect(written == "name := P\n", s"new group: the template written as $written")
      ::: expect(s.projectFile("own.txt") == "the project's own\n", "new group: the project's own file overwritten")
      ::: expect(s.statusOf("tool.py") == Sync.Status.Current, "new group: its shared files not copied")
      ::: expect(s.projectFile("checks.sbt").startsWith("// copy of ouroboros's checks.sbt;"), "new group: .sbt stamp")
      ::: expect(!Files.exists(s.project.resolve("build.sbt")), "new group: a deleted template written again")

  /**
    * The template of the update cases, a skeleton of one file, its edited lines one unchanged line apart.
    */
  private val settings = "name = PROJECT\noptions = a\nversion = 1\ndeps = none\n"

  /**
    * A scratch Ouroboros whose skeleton is settings.toml, holding [[settings]], committed, and its project not started.
    */
  private def withSettings(): Scratch =
    val s = scratch()
    s.put(s.root, "templates/project/settings.toml", settings)
    s.commit()
    s

  /**
    * A scratch Ouroboros whose skeleton is settings.toml, holding [[settings]], and a project started from it.
    */
  private def started(): Scratch =
    val s = withSettings()
    val problems = Sync.init(s.root, s.project, Set())
    if problems.nonEmpty then throw IllegalStateException(problems.mkString("; "))
    s

  /**
    * An update whose record names a commit that Ouroboros's repository does not hold, as after a rebase, is refused
    * and writes nothing, rather than merging against no base.
    */
  private def updateRefusesUnknownBase(): List[String] =
    val s = started()
    s.put(s.project, Sync.recordPath, s"templates ${"0" * 40}\n")
    val before = s.snapshot()
    s.editTemplate()
    val problems = Sync.update(s.root, s.project)
    expect(problems.exists(_.contains("does not hold")), s"unknown base: not refused: ${problems.mkString("; ")}")
      ::: expect(s.snapshot() == before, "unknown base: the project changed")

  /**
    * The private repository of a public ouroproject, q-private in the project's folder q, writes the project's name,
    * Q, for the word PROJECT, at its start and at its update, not its own folder's name.
    */
  private def updateNamesPrivateRepository(): List[String] =
    val s = withSettings()
    val inner = s.copy(project = s.project.resolveSibling("q").nn.resolve("q-private").nn)
    s.put(inner.project, "lalima/public.toml", "public_repository = \"../q\"\n")
    val started = Sync.init(s.root, inner.project, Set())
    val atStart = inner.projectFile("settings.toml")
    inner.editTemplate()
    val updated = Sync.update(s.root, inner.project)
    val expected = settings.replace("= a", "= a b").replace("PROJECT", "Q")
    expect(started.isEmpty && atStart == settings.replace("PROJECT", "Q"), s"private repository's start: $atStart")
      ::: expect(updated.isEmpty && inner.projectFile("settings.toml") == expected, "private repository's update")

  /**
    * A project started with a name in prose other than its folder's, PQ in the folder p, has that name for the word
    * PROJECT at its start, after an update that merges a change on the line beside its name, and in the template of a
    * group that it receives later. Its record keeps the name at the update.
    */
  private def nameInProse(): List[String] =
    val s = withSettings()
    val started = Sync.init(s.root, s.project, Set(), Some("PQ"))
    val atStart = s.projectFile("settings.toml")
    s.put(s.project, "settings.toml", atStart.replace("none", "cats"))
    s.put(s.root, "templates/scala/build.sbt", "name := PROJECT\n")
    s.editTemplate()
    val updated = Sync.update(s.root, s.project)
    val grouped = Sync.sync(s.root, s.project, Set(Sync.Group("scala")))
    val merged = settings.replace("= a", "= a b").replace("none", "cats").replace("PROJECT", "PQ")
    val problems = started ::: updated ::: grouped
    expect(problems.isEmpty, s"name in prose: ${problems.mkString("; ")}")
      ::: expect(atStart == settings.replace("PROJECT", "PQ"), s"name in prose: at the start, $atStart")
      ::: expect(s.projectFile("settings.toml") == merged, s"name in prose: ${s.projectFile("settings.toml")}")
      ::: expect(s.projectFile("build.sbt") == "name := PQ\n", s"name in prose: ${s.projectFile("build.sbt")}")
      ::: expect(s.projectFile(Sync.recordPath).endsWith("\nname PQ\n"), "name in prose: not kept in the record")

  /**
    * Laws: an update right after the start changes nothing, and neither does an update after the project's edits
    * when no template changed.
    */
  private def updateWithoutChange(): List[String] =
    val s = started()
    val first = s.snapshot()
    val right = Sync.update(s.root, s.project)
    val unchanged = s.snapshot() == first
    s.editProject("none", "cats")
    val edited = s.snapshot()
    val again = Sync.update(s.root, s.project)
    expect(right.isEmpty && unchanged, "update after the start: changed the project")
      ::: expect(again.isEmpty && s.snapshot() == edited, "update without a template change: changed the project")

  /**
    * Law: a project that never edited a template file receives the new template exactly.
    */
  private def updateUnedited(): List[String] =
    val s = started()
    val problems = s.updateAfterTemplateEdit()
    val expected = settings.replace("= a", "= a b").replace("PROJECT", "P")
    expect(problems.isEmpty && s.projectFile("settings.toml") == expected, "unedited: the new template not received")

  /**
    * Laws: the project's edit and the template's, one unchanged line apart, both survive; and a second update then
    * changes nothing.
    */
  private def updateMerges(): List[String] =
    val s = started()
    s.editProject("none", "cats")
    val problems = s.updateAfterTemplateEdit()
    val merged = s.snapshot()
    val again = Sync.update(s.root, s.project)
    val expected = "name = P\noptions = a b\nversion = 1\ndeps = cats\n"
    expect(problems.isEmpty && s.projectFile("settings.toml") == expected, s"merge: ${s.projectFile("settings.toml")}")
      ::: expect(again.isEmpty && s.snapshot() == merged, "merge: a second update changed the project")

  /**
    * A conflict is reported and left between markers, and blocks the next update until it is resolved.
    */
  private def updateConflicts(): List[String] =
    val s = started()
    s.editProject("= a", "= c")
    val problems = s.updateAfterTemplateEdit()
    val marked = s.projectFile("settings.toml").contains("<<<<<<< ")
    val blocked = Sync.update(s.root, s.project)
    expect(problems.nonEmpty && marked, "conflict: not reported between markers")
      ::: expect(blocked.exists(_.contains("conflict markers")), "conflict: the next update not blocked")

  /**
    * A conflict whose template side changed nothing but placeholders, here two placeholders around a heading, keeps
    * the project's text; one whose template side also renamed the heading, or removed it, keeps the conflict; and the
    * template's other changes are merged.
    */
  private def updateKeepsFilledPlaceholders(): List[String] =
    val s = scratch()
    val guide = "# PROJECT\n\nPlaceholder: what it is.\n## Code\nPlaceholder: its commands.\n\n## Ignore\n\nNothing.\n"
    s.put(s.root, "templates/project/guide.md", guide)
    s.put(s.root, "templates/project/other.md", guide)
    s.put(s.root, "templates/project/removed.md", guide)
    s.commit()
    Sync.init(s.root, s.project, Set()): Unit
    val filled = "# P\n\nA guide.\n## Code\nRun the checks.\n\n## Ignore\n\nNothing.\n"
    s.put(s.project, "guide.md", filled)
    s.put(s.project, "other.md", filled)
    s.put(s.project, "removed.md", filled)
    val reworded = guide.replace("what it is", "what PROJECT is").replace("its commands", "a pointer")
    s.put(s.root, "templates/project/guide.md", reworded.replace("Nothing", "None"))
    s.put(s.root, "templates/project/other.md", reworded.replace("## Code", "## The code"))
    s.put(s.root, "templates/project/removed.md", reworded.replace("## Code\n", ""))
    s.commit()
    val problems = Sync.update(s.root, s.project)
    val conflicts =
      List("other.md", "removed.md").map(_ + ": merged with conflicts, left between markers, to resolve by hand")
    expect(problems == conflicts, s"placeholders: ${problems.mkString("; ")}")
      ::: expect(s.projectFile("guide.md") == filled.replace("Nothing", "None"), s.projectFile("guide.md"))

  /**
    * A template's new role line reaches a project that kept the old one, though the project wrote its text right under
    * it, and the template's other change is merged; a role line that the project changed too stays a conflict.
    */
  private def updateTakesNewRoleLine(): List[String] =
    val s = scratch()
    val answer = "# PROJECT's answer\n\n*Its role.*\n"
    List("answer.md", "renamed.md").foreach(path => s.put(s.root, s"templates/project/$path", answer))
    s.commit()
    Sync.init(s.root, s.project, Set()): Unit
    s.put(s.project, "answer.md", "# P's answer\n\n*Its role.*\nThe project's text.\n")
    s.put(s.project, "renamed.md", "# P's answer\n\n*The project's role.*\nThe project's text.\n")
    val changed = answer.replace("Its role", "Its new role").replace("answer", "reply")
    List("answer.md", "renamed.md").foreach(path => s.put(s.root, s"templates/project/$path", changed))
    s.commit()
    val problems = Sync.update(s.root, s.project)
    val expected = "# P's reply\n\n*Its new role.*\nThe project's text.\n"
    val conflict = "renamed.md: merged with conflicts, left between markers, to resolve by hand"
    expect(problems == List(conflict), s"role line: ${problems.mkString("; ")}")
      ::: expect(s.projectFile("answer.md") == expected, s"role line: ${s.projectFile("answer.md")}")

  /**
    * The message that an update prints for the project's commit names the commits that changed what the project
    * receives, oldest first, and leaves out a commit that changed only a shared file of a group the project does not
    * receive, or a file that no project receives.
    */
  private def updateNamesItsCommits(): List[String] =
    val s = started()
    val base = Sync.git(s.root, "rev-parse", "HEAD").output.trim.nn
    s.put(s.root, "templates/project/settings.toml", settings.replace("= a", "= a b"))
    s.commit("the template")
    s.put(s.root, "unrelated.txt", "received by no project\n")
    s.commit("unrelated")
    s.put(s.root, "tool.py", "tool.py, changed\n")
    s.commit("a shared file of the scala group")
    s.put(s.root, "notes.md", "notes.md, changed\n")
    s.commit("a shared file of the core group")
    val subjects = Sync.broughtSubjects(s.root, base, Set(Sync.Group("core")))
    val message = "Update from Ouroboros, applying 2 commits:\n\n- the template\n- a shared file of the core group"
    expect(subjects == List("the template", "a shared file of the core group"), s"commits: ${subjects.mkString("; ")}")
      ::: expect(Sync.commitMessage(subjects) == message, s"commits: ${Sync.commitMessage(subjects)}")
      ::: expect(Sync.broughtSubjects(s.root, "HEAD", Set(Sync.Group("core"))).isEmpty, "commits: some after the last")

  /**
    * An update prints once its notice that a shared file, here notes.md, has changes not committed.
    */
  private def updatePrintsNoticeOnce(): List[String] =
    val s = started()
    s.put(s.root, "notes.md", "notes.md, not committed\n")
    val printed = java.io.ByteArrayOutputStream()
    Console.withOut(printed)(Sync.update(s.root, s.project)): Unit
    val noticeCount = printed.toString("UTF-8").linesIterator.count(_.contains("changes not committed"))
    expect(noticeCount == 1, s"notice: printed $noticeCount times")

  /**
    * A template file added since the start is written, and a file the project deleted is not written back.
    */
  private def updateAddsAndKeepsDeletions(): List[String] =
    val s = started()
    Files.delete(s.project.resolve("settings.toml"))
    s.put(s.root, "templates/project/settings.toml", settings.replace("= a", "= a b"))
    s.put(s.root, "templates/project/added.md", "# PROJECT\n")
    s.commit()
    val problems = Sync.update(s.root, s.project)
    expect(problems.isEmpty, s"additions: ${problems.mkString("; ")}")
      ::: expect(Files.exists(s.project.resolve("added.md")), "additions: a new template file not written")
      ::: expect(!Files.exists(s.project.resolve("settings.toml")), "additions: a deleted file written back")

  /**
    * A template file removed since the start is deleted from the project that never edited it, and kept where the
    * project edited it.
    */
  private def updateRemoves(): List[String] =
    val s = started()
    s.put(s.root, "templates/project/kept.md", "# PROJECT\n")
    s.put(s.root, "templates/project/dropped.md", "# PROJECT\n")
    s.commit()
    val added = Sync.update(s.root, s.project)
    s.put(s.project, "kept.md", "# p\n\nThe project's own text.\n")
    List("kept.md", "dropped.md").foreach(path => Files.delete(s.root.resolve(s"templates/project/$path")))
    s.commit()
    val problems = added ::: Sync.update(s.root, s.project)
    expect(problems.isEmpty, s"removals: ${problems.mkString("; ")}")
      ::: expect(!Files.exists(s.project.resolve("dropped.md")), "removals: a file never edited not deleted")
      ::: expect(Files.exists(s.project.resolve("kept.md")), "removals: a file the project edited deleted")

  /**
    * Shared files that move to another path, as tools into a folder, are written at the new path by the next update,
    * which deletes the copy at the old path where it is intact, and keeps it where the project edited it.
    */
  private def updateRetires(): List[String] =
    val s = started()
    Files.writeString(s.project.resolve(".gitignore"), "edited\n", java.nio.file.StandardOpenOption.APPEND): Unit
    List("notes.md", ".gitignore").foreach: path =>
      Files.delete(s.root.resolve(path))
      s.put(s.root, s"shared/$path", s"# shared/$path\n")
    val moved = manifest
      .replace("core notes.md", "core shared/notes.md").nn
      .replace("core .gitignore", "core shared/.gitignore").nn
    s.put(s.root, "vendored.txt", moved)
    s.commit()
    val problems = Sync.update(s.root, s.project)
    val held = List("notes.md", ".gitignore", "shared/notes.md", "shared/.gitignore", ".gitattributes")
      .map(path => Files.exists(s.project.resolve(path)))
    expect(problems.isEmpty, s"retired: ${problems.mkString("; ")}")
      ::: expect(held == List(false, true, true, true, true), s"retired: the project holds ${held.mkString(", ")}")

  /**
    * A template file that moves into a folder, its text changed too, moves the project's file after it, whose own
    * edit survives the merge with the template's change; a second update then changes nothing.
    */
  private def updateMovesAfterTemplates(): List[String] =
    val s = editedWithMovedTemplate(changedSettings)
    val problems = Sync.update(s.root, s.project)
    val moved = s.snapshot()
    val again = Sync.update(s.root, s.project)
    val text = movedText(s)
    val both = "name = P\noptions = a b\nversion = 1\ndeps = cats\n"
    expect(problems.isEmpty, s"moved: ${problems.mkString("; ")}")
      ::: expect(!Files.exists(s.project.resolve("settings.toml")), "moved: the file left at its old path")
      ::: expect(text == both, s"moved: $text")
      ::: expect(again.isEmpty && s.snapshot() == moved, "moved: a second update changed the project")

  /**
    * A template file that moves into a folder in one commit, then has its text rewritten in the next, which leaves the
    * two ends of the update less than half alike, still moves the project's file after it, whose own edit survives.
    */
  private def updateMovesAfterRewrittenTemplates(): List[String] =
    val s = editedWithMovedTemplate(settings)
    val rewritten = List("title = PROJECT", "choices = x y z", "release = 2", "level = high", "mode = fast")
      .mkString("", "\n", "\nversion = 1\ndeps = none\n")
    s.put(s.root, "templates/project/agent/settings.toml", rewritten)
    s.commit("the rewrite")
    val problems = Sync.update(s.root, s.project)
    val text = movedText(s)
    val both = rewritten.replace("PROJECT", "P").replace("none", "cats")
    expect(problems.isEmpty, s"moved and rewritten: ${problems.mkString("; ")}")
      ::: expect(!Files.exists(s.project.resolve("settings.toml")), "moved and rewritten: the file left where it was")
      ::: expect(text == both, s"moved and rewritten: $text")

  /**
    * A project started by [[started]], its file then edited by hand, and a commit of the scratch Ouroboros that moves
    * the template into agent/, with the [[text]] in place of its own.
    */
  private def editedWithMovedTemplate(text: String): Scratch =
    val s = started()
    s.editProject("none", "cats")
    Files.delete(s.root.resolve("templates/project/settings.toml"))
    s.put(s.root, "templates/project/agent/settings.toml", text)
    s.commit("the move")
    s

  /**
    * The text of the project's agent/settings.toml in the scratch [[s]], or "no file" where it has none.
    */
  private def movedText(s: Scratch): String =
    val file = s.project.resolve("agent/settings.toml").nn
    if Files.isRegularFile(file) then Files.readString(file).nn else "no file"

  /**
    * Moves composed over several commits: a chain gives one move, a move back gives none, and moves of different
    * files stay apart.
    */
  private def composesMoves(): List[String] =
    import Sync.Move
    val chain = Sync.composedMoves(List(Move("a", "b"), Move("b", "c")))
    val back = Sync.composedMoves(List(Move("a", "b"), Move("b", "a")))
    val apart = Sync.composedMoves(List(Move("a", "b"), Move("x", "y"))).sortBy(_.from)
    def shown(moves: List[Move]): String = moves.map(move => s"${move.from} to ${move.to}").mkString(", ")
    expect(chain == List(Move("a", "c")), s"composed: a chain gives ${shown(chain)}")
      ::: expect(back.isEmpty, s"composed: a move back gives ${shown(back)}")
      ::: expect(apart == List(Move("a", "b"), Move("x", "y")), s"composed: two files give ${shown(apart)}")

  /**
    * Updating all brings every ouroproject up to date, a sibling project without a record left alone.
    */
  private def updateAllOuroprojects(): List[String] =
    val s = started()
    val other = Files.createDirectory(s.root.getParent.nn.resolve("q")).nn
    s.put(other, "settings.toml", "not an ouroproject\n")
    s.editTemplate()
    val problems = Sync.updateAll(s.root)
    val expected = settings.replace("= a", "= a b").replace("PROJECT", "P")
    expect(problems.isEmpty, s"update-all: ${problems.mkString("; ")}")
      ::: expect(Sync.ouroprojects(s.root).map(_.getFileName.toString) == List("p"), "update-all: wrong ouroprojects")
      ::: expect(s.projectFile("settings.toml") == expected, "update-all: an ouroproject not updated")
      ::: expect(!Files.exists(other.resolve(Sync.recordPath)), "update-all: a sibling made an ouroproject")

  /**
    * The path from the folder [[folders]] of the repository at [[path]], with forward slashes.
    */
  private def within(folders: Path, path: Path): String = folders.relativize(path).nn.toString.replace('\\', '/')

  /**
    * The ouroprojects are the folders beside Ouroboros that hold a record, and, within another folder, the private
    * repository of a public ouroproject that holds one; a folder within another that holds a record without naming a
    * public repository in lalima/public.toml, and the public repository, are left out. A command names each by its
    * project's name or by its path, and a project without a record by its folder, which need not exist.
    */
  private def ouroprojectsInFolders(): List[String] =
    val s = started()
    val folders = s.root.getParent.nn
    s.put(folders, "r/r-private/ouroboros.txt", "templates 0\n")
    s.put(folders, "r/r-private/lalima/public.toml", "public_repository = \"../r\"\n")
    s.put(folders, "r/r/README.md", "# R\n")
    s.put(folders, "t/t/ouroboros.txt", "templates 0\n")
    s.put(folders, "u/u-private/ouroboros.txt", "templates 0\n")
    s.put(folders, "u/u-private/pyproject.toml", "[tool.ouroboros]\npublic_repository = \"../u\"\n")
    val names = Sync.ouroprojects(s.root).map(within(folders, _))
    val arguments = List("p", "r", "t", "new", "../p", "../r/r-private")
    val located = arguments.map(argument => within(folders, Sync.located(s.root, argument)))
    val expected = List("p", "r/r-private", "t", "new", "p", "r/r-private")
    expect(names == List("p", "r/r-private"), s"ouroprojects: ${names.mkString(", ")}")
      ::: expect(located == expected, s"located: ${located.mkString(", ")}")

  /**
    * An Ouroboros that is a public ouroproject finds the ouroprojects two folders above its private repository, and
    * locates a project there by its name; Sync runs from the private repository, not from the public one, and from no
    * folder without vendored.txt.
    */
  private def publicOuroboros(): List[String] =
    val s = started()
    val folders = s.root.getParent.nn
    s.put(folders, "o/o-private/vendored.txt", manifest)
    s.put(folders, "o/o-private/lalima/public.toml", "public_repository = \"../o\"\n")
    s.put(folders, "o/o/vendored.txt", manifest)
    val inside = folders.resolve("o/o-private").nn
    val names = Sync.ouroprojects(inside).map(within(folders, _))
    val located = List("p", "new").map(name => within(folders, Sync.located(inside, name)))
    val refusals = List("ouroboros", "o/o-private", "o/o", "p").map(path => Sync.refusal(folders.resolve(path).nn))
    val reasons = refusals.map(_.fold("none")(reason => if reason.contains("o-private") then "public" else "no list"))
    expect(names == List("p"), s"a public Ouroboros's ouroprojects: ${names.mkString(", ")}")
      ::: expect(located == List("p", "new"), s"located from a public Ouroboros: ${located.mkString(", ")}")
      ::: expect(reasons == List("none", "none", "public", "no list"), s"refusals: ${reasons.mkString(", ")}")

  /**
    * The template of the update cases with a second value for its options, as a commit of the scratch Ouroboros
    * changes it.
    */
  private val changedSettings = settings.replace("= a", "= a b")

  /**
    * A project started as [[started]] gives it, then made a git repository of its own, everything committed, that
    * holds the tools which the commit of an update runs, every module of the package `ouroboros` copied from the
    * Ouroboros that this check runs in, so that a module that those tools come to import is there. Like a project
    * whose .gitignore is Ouroboros's, it ignores the bytecode that Python may leave beside the tools.
    */
  private def committedProject(): Scratch =
    val s = started()
    val modules = Files.list(Path.of("ouroboros")).nn.toList.nn.asScala.toList.map(_.getFileName.nn.toString)
    modules.filter(_.endsWith(".py")).map("ouroboros/" + _).foreach: tool =>
      s.put(s.project, tool, Files.readString(Path.of(tool)).nn)
    git(s.project, "init", "-q")
    s.put(s.project, ".git/info/exclude", "__pycache__/\n")
    git(s.project, "config", "user.name", "SyncCheck")
    git(s.project, "config", "user.email", "sync@example.com")
    git(s.project, "add", "-A")
    git(s.project, "commit", "-q", "-m", "the project's start")
    s

  /**
    * An update with its commit commits what it writes, under the update's message and the trailer given, and leaves
    * no change without a commit.
    */
  private def updateCommits(): List[String] =
    val s = committedProject()
    val problems = s.commitUpdateTo(changedSettings)
    val message = Sync.git(s.project, "log", "-1", "--format=%B").output.trim.nn
    val expected = "Update from Ouroboros, applying one commit:\n\n- the template\n\nReviewed-By: SyncCheck"
    expect(problems.isEmpty, s"commit: ${problems.mkString("; ")}")
      ::: expect(message == expected, s"commit: $message")
      ::: expect(Sync.git(s.project, "status", "--porcelain").output.trim.nn.isEmpty, "commit: a change left")

  /**
    * An update with its commit that changes nothing in the project makes no commit and runs no check, so that a change
    * of the project's own that a check refuses, here a file without its last newline, stops nothing.
    */
  private def updateWithNothingToCommit(): List[String] =
    val s = committedProject()
    s.put(s.project, "own.md", "The project's own change, without its last newline.")
    val before = s.projectHead()
    val problems = Sync.updateAndCommit(s.root, s.project, Nil)
    expect(problems.isEmpty, s"nothing to commit: ${problems.mkString("; ")}")
      ::: expect(s.projectHead() == before, "nothing to commit: committed all the same")

  /**
    * A project with a change of its own in a file that the update does not write, here a new file staged and not
    * committed, receives the update's commit, which holds the update's files alone: the change stays as it was,
    * staged and not committed.
    */
  private def updateLeavesOwnChangesOut(): List[String] =
    val s = committedProject()
    s.put(s.project, "own.md", "# Own\n\n*The project's own change.*\n")
    git(s.project, "add", "own.md")
    val problems = s.commitUpdateTo(changedSettings)
    val committedPaths = Sync.git(s.project, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD").output
    val statusAfter = Sync.git(s.project, "status", "--porcelain").output
    expect(problems.isEmpty, s"own change elsewhere: ${problems.mkString("; ")}")
      ::: expect(committedPaths == "ouroboros.txt\nsettings.toml\n", s"own change elsewhere: committed $committedPaths")
      ::: expect(statusAfter == "A  own.md\n", s"own change elsewhere: left $statusAfter")

  /**
    * A project whose change of its own lies in a file that the update writes, here settings.toml, receives the
    * update, the file holding both changes, and stays without the update's commit, the problem naming the file.
    */
  private def updateStopsAtFileHoldingBoth(): List[String] =
    val s = committedProject()
    s.editProject("none", "cats")
    val before = s.projectHead()
    val problems = s.commitUpdateTo(changedSettings)
    val named = problems match
      case List(problem) => problem.contains("settings.toml") && problem.contains("own changes")
      case _ => false
    val both = "name = P\noptions = a b\nversion = 1\ndeps = cats\n"
    expect(named, s"own change within: ${problems.mkString("; ")}")
      ::: expect(s.projectFile("settings.toml") == both, s"own change within: ${s.projectFile("settings.toml")}")
      ::: expect(s.projectHead() == before, "own change within: committed all the same")

  /**
    * An update that fails a check of the project, here hygiene.py's on a template that lost its last newline, stays
    * without its commit.
    */
  private def updateStopsAtFailingCheck(): List[String] =
    val s = committedProject()
    val before = s.projectHead()
    val problems = s.commitUpdateTo(changedSettings.stripSuffix("\n"))
    expect(problems.exists(_.contains("hygiene.py --commit fails")), s"failing check: ${problems.mkString("; ")}")
      ::: expect(s.projectHead() == before, "failing check: committed all the same")

  /**
    * Every case, each giving its failures.
    */
  private val cases: List[() => List[String]] = List(
    firstCopy, refusedGroups, outdated, movedToAnotherGroup, protectedFiles, sharedDigest, newProject, newGroup,
    updateRefusesUnknownBase, updateNamesPrivateRepository, nameInProse, updateWithoutChange, updateUnedited,
    updateMerges,
    updateConflicts, updateAddsAndKeepsDeletions, updateRemoves, updateRetires, updateMovesAfterTemplates,
    updateMovesAfterRewrittenTemplates, composesMoves, updateAllOuroprojects, ouroprojectsInFolders, publicOuroboros,
    updateKeepsFilledPlaceholders,
    updateTakesNewRoleLine, updateNamesItsCommits, updatePrintsNoticeOnce, updateCommits, updateWithNothingToCommit,
    updateLeavesOwnChangesOut, updateStopsAtFileHoldingBoth, updateStopsAtFailingCheck,
  )

  /**
    * Runs every case, as many at once as the machine has processors, since each makes its own scratch folders and
    * waits mostly on the git and Python processes that it starts. The failures keep the cases' order.
    */
  def main(args: Array[String]): Unit =
    val failures = Using.resource(Executors.newFixedThreadPool(Runtime.getRuntime.nn.availableProcessors).nn): pool =>
      cases.map(run => pool.submit((() => run()): Callable[List[String]]).nn).flatMap(_.get().nn)
    Failures.report(checkName = "SyncCheck", failures = failures, summary = n => s"${cases.size} cases, $n failures")
