package ouroboros

/**
  * Checks [[Laws]]: each law holds where it should, on corner cases and random values, and each fails where it
  * should, with the values it fails for.
  */
object LawsCheck:
  /**
    * Integers: the corners, then random ones.
    */
  private val integers = Laws.samples(
    corners = Seq(0, 1, -1, Int.MaxValue, Int.MinValue),
    count = 20,
    seed = 1,
  )(_.nextInt())

  /**
    * The laws of integer addition hold.
    */
  private def addition(): List[String] =
    val plus = (a: Int, b: Int) => a + b
    Laws.failuresOnPairs("commutativity", integers)(Laws.isCommutative[Int, Int](plus))
      ::: Laws.failuresOnTriples("associativity", integers)(Laws.isAssociative[Int](plus))
      ::: Laws.failuresOnValues("identity", integers)(Laws.isIdentity[Int](plus, 0))

  /**
    * Writing an integer and reading it back round-trips, and taking an absolute value is idempotent but for the
    * least integer, whose absolute value overflows.
    */
  private def unary(): List[String] =
    val write = (a: Int) => a.toString
    val read = (s: String) => s.toInt
    Laws.failuresOnValues("round trip", integers)(Laws.roundTrips[Int, String](write, read))
      ::: Laws.failuresOnValues("idempotence", integers.filter(_ != Int.MinValue))(Laws.isIdempotent[Int](_.abs))

  /**
    * Subtraction is neither commutative nor associative, and the failures name the values.
    */
  private def caught(): List[String] =
    val minus = (a: Int, b: Int) => a - b
    val commutative = Laws.failuresOnPairs("commutativity", Seq(1, 2))(Laws.isCommutative[Int, Int](minus))
    val associative = Laws.failuresOnTriples("associativity", Seq(1, 2))(Laws.isAssociative[Int](minus))
    val expected = List("commutativity fails for 1 and 2", "commutativity fails for 2 and 1")
    (if commutative == expected then Nil else List(s"subtraction's commutativity: ${commutative.mkString("; ")}"))
      ::: (if associative.nonEmpty then Nil else List("subtraction's associativity was not caught"))

  /**
    * Runs every case.
    */
  def main(args: Array[String]): Unit =
    Failures.report(
      checkName = "LawsCheck",
      failures = addition() ::: unary() ::: caught(),
      summary = n => s"3 cases, $n failures",
    )
