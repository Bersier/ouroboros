package ouroboros

/**
  * The predicates of common laws, each saying whether a law holds for given values, and the means of applying them to
  * many values, as CONVENTIONS.md, "All code", under "Structure", requires. A test applies a law to corner cases and to
  * random values with [[failuresOnValues]], [[failuresOnPairs]] or [[failuresOnTriples]], and ends with
  * [[Failures.report]].
  */
object Laws:
  /**
    * Whether [[f]] gives the same result for [[a1]] and [[a2]] in either order.
    */
  def isCommutative[A, B](using CanEqual[B, B])(f: (A, A) => B)(a1: A, a2: A): Boolean =
    f(a1, a2) == f(a2, a1)

  /**
    * Whether [[f]] combines [[a1]], [[a2]] and [[a3]] alike whichever pair it combines first.
    */
  def isAssociative[A](using CanEqual[A, A])(f: (A, A) => A)(a1: A, a2: A, a3: A): Boolean =
    f(f(a1, a2), a3) == f(a1, f(a2, a3))

  /**
    * Whether [[unit]] leaves [[a]] unchanged when [[f]] combines them, on either side.
    */
  def isIdentity[A](using CanEqual[A, A])(f: (A, A) => A, unit: A)(a: A): Boolean =
    f(unit, a) == a && f(a, unit) == a

  /**
    * Whether applying [[f]] twice to [[a]] gives what applying it once does.
    */
  def isIdempotent[A](using CanEqual[A, A])(f: A => A)(a: A): Boolean =
    f(f(a)) == f(a)

  /**
    * Whether [[back]] undoes [[forth]] on [[a]], as reading undoes writing.
    */
  def roundTrips[A, B](using CanEqual[A, A])(forth: A => B, back: B => A)(a: A): Boolean =
    back(forth(a)) == a

  /**
    * The failures of the law [[lawName]], [[law]], over the [[samples]]: one message for each sample it fails on.
    */
  def failuresOnValues[A](lawName: String, samples: Iterable[A])(law: A => Boolean): List[String] =
    samples.filterNot(law).toList.map(a => s"$lawName fails for ${a.toString}")

  /**
    * The failures of the law [[lawName]], [[law]], over every pair of the [[samples]].
    */
  def failuresOnPairs[A](lawName: String, samples: Iterable[A])(law: (A, A) => Boolean): List[String] =
    for a1 <- samples.toList; a2 <- samples if !law(a1, a2)
    yield s"$lawName fails for ${a1.toString} and ${a2.toString}"

  /**
    * The failures of the law [[lawName]], [[law]], over every triple of the [[samples]].
    */
  def failuresOnTriples[A](lawName: String, samples: Iterable[A])(law: (A, A, A) => Boolean): List[String] =
    for a1 <- samples.toList; a2 <- samples; a3 <- samples if !law(a1, a2, a3)
    yield s"$lawName fails for ${a1.toString}, ${a2.toString} and ${a3.toString}"

  /**
    * The [[corners]], then [[count]] values that [[draw]] makes from a generator seeded with [[seed]], so that a run
    * can be repeated.
    */
  def samples[A](corners: Seq[A], count: Int, seed: Long)(draw: scala.util.Random => A): Seq[A] =
    val random = scala.util.Random(seed)
    corners ++ Seq.fill(count)(draw(random))
