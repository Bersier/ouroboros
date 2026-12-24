// The libraries of Ouroboros's shared Scala checks, beside the project's own libraries, which build.sbt declares: sbt
// and build.py read every .sbt file at the repository's root. A project that publishes files (public.py) leaves this one
// out, since its checks stay private.

// The TASTy inspector, published with the compiler, with which ouroboros.OverrideCheck reads the compiled code
libraryDependencies += "org.scala-lang" %% "scala3-tasty-inspector" % scalaVersion.value
