
lazy val root = (project in file("."))
  .settings(
    name := "ouroboros",
    version := "0.1.0",

    // See https://www.scala-lang.org/news/new-scala-nightlies-repo.html
    scalaVersion := "3.10.1",
    resolvers += Resolver.scalaNightlyRepository,

    // See https://github.com/lampepfl/dotty/blob/main/compiler/src/dotty/tools/dotc/config/ScalaSettings.scala
    scalacOptions ++= Seq(
      "-Wenum-comment-discard",
      "-Wimplausible-patterns",
      "-Wnonunit-statement",
      "-Wrecurse-with-default",
      "-Wsafe-init",
      "-Wtostring-interpolated",
      "-WunstableInlineAccessors",
      "-Wunused:all",
      "-Wvalue-discard",
      "-Wwrong-arrow",
      "-Xcook-docs",
      "-Xdebug-macros",
      "-Xkind-projector:underscores",
      "-Ycheck-all-patmat",
      "-Ydebug-pos",
      "-Yexplicit-nulls",
      "-deprecation",
      "-experimental",
      "-explain",
      "-feature",
      "-language:strictEquality",
      "-new-syntax",
      "-preview",
      "-release:25",
      "-source:future",
      "-unchecked",
    ),
)
