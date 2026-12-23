package ouroboros

/**
  * How every check ends: it prints the failures it found and its summary, and fails the run if there is any.
  */
object Failures:
  /**
    * Prints, each line after "[[checkName]]: ", the first [[shown]] of the [[failures]], all of them by default, then
    * the [[summary]] of their number, and exits with 1 if there is any.
    */
  def report(checkName: String, failures: Seq[String], summary: Int => String, shown: Int = Int.MaxValue): Unit =
    failures.take(shown).foreach(f => println(s"$checkName: $f"))
    println(s"$checkName: ${summary(failures.size)}")
    if failures.nonEmpty then sys.exit(1)
