"""Checks unused.py: the judgments whose finding is gone, the glossary entries to question, and the proposals and
references that no file names."""

from __future__ import annotations

import unittest

from ouroboros import common, unused
from tests.scratch import outcome, repository

LONG = " ".join(["word"] * 90)
"""A passage of 449 characters, which prose.py lists at a cleanup."""

GLOSSARY = (
    "# Glossary\n\n## stamp\n\nThe first line of a copy.\n\n## round of review\n\nA review.\n\n## M, R\n\nThe agents.\n"
)


class UnusedTest(unittest.TestCase):
    """One test per kind of thing listed."""

    def test_dead_judgments(self) -> None:
        """A judgment is listed, with its tool, its hash and its reason, once no finding of its tool has its hash, as
        when its text has changed; one that a finding has is not, nor one of names.py or of the scanner. The judgments
        of mutation.py are left out with a notice, where no run has left results, and without one where it has none."""
        body = "def f() -> None:\n" + "    pass\n" * 16
        cast = "val a = x.asInstanceOf[Int] // tested"
        docstring = "One case, narrowed."
        scala = f"object A extends B:\n  {cast}\n  /** {docstring} */\n  override def f: Int = 1\n"
        live = {
            "prose.py": [common.digest(LONG), common.digest("D10")],
            "conventions.py": [common.exact_digest(body.rstrip("\n")), common.digest(cast)],
            "docstrings.py": [common.digest(docstring)],
        }
        gone = "0123456789ab"
        lines = [f"- {tool} {key}: kept" for tool, keys in live.items() for key in keys]
        lines += [f"- {tool} {gone}: a reason" for tool in (*live, "duplicates.py", "names.py", "a.Scanner")]
        judged = "\n".join(["# JUDGED", "", "*The findings.*", "", *lines, ""])
        files = {"a.md": f"{LONG}\n\nSee D10.\n", "b.py": body, "c.scala": scala, common.JUDGED: judged}
        with repository(files) as root:
            found = outcome(lambda: unused.dead_judgments(root, unused.current_hashes(root)))
            expected = [
                f"{common.JUDGED}: {tool} {gone}, whose finding is gone: a reason" for tool in (*live, "duplicates.py")
            ]
            self.assertEqual(sorted(str(line) for line in found.result), sorted(expected))  # type: ignore[union-attr]
            self.assertEqual(found.printed, "")
            (root / common.JUDGED).write_text(f"- mutation.py {gone}: a reason\n", newline="\n")
            again = outcome(lambda: unused.dead_judgments(root, unused.current_hashes(root)))
            self.assertEqual(again.result, [])
            self.assertIn("mutation.py has no run here", again.printed)

    def test_entries(self) -> None:
        """A glossary's terms are its headings of the deepest level, outside code blocks; a heading of several terms
        gives each, but for a part that qualifies the term before it."""
        text = (
            "# Glossary\n\n## Terms\n\n### stamp\n\nThe first line.\n\n### M, R\n\nThe agents.\n\n"
            "### model, in a test\n\nA model.\n\n```\n### not a term\n```\n"
        )
        self.assertEqual(unused.entries(text), ["stamp", "M", "R", "model"])
        self.assertEqual(unused.entries("# Glossary\n\n## placeholder\n\nA mark.\n"), ["placeholder"])
        self.assertEqual(unused.entries("# Glossary\n"), [])

    def test_term_pattern(self) -> None:
        """A term matches as a whole word, singular or plural, in any case unless it holds a capital letter. A term of
        over three letters that ends in "s", a plural or a singular, matches the word without its "s" too, beside its
        own plural; a shorter one is a singular, which matches its plural."""
        self.assertTrue(unused.term_pattern("ouroproject").search("Ouroprojects receive it."))
        self.assertTrue(unused.term_pattern("full-price tokens").search("one full-price token"))
        self.assertFalse(unused.term_pattern("M").search("5 m away"))
        self.assertFalse(unused.term_pattern("turn").search("a turnstile, a re-turn, turn.py"))
        self.assertTrue(unused.term_pattern("docs").search("one doc"))
        self.assertTrue(unused.term_pattern("loss").search("two losses"))
        self.assertFalse(unused.term_pattern("loss").search("it loses heat"))
        self.assertTrue(unused.term_pattern("bus").search("two buses"))

    def test_terms(self) -> None:
        """The glossary's entry is listed when its term is a single word in lower case, however many texts have it, and
        when fewer than three other texts have its term, singular or plural, the proposals and the bookkeeping aside.
        A term of several words counts as used where its part before `of` is."""
        texts = {
            "docs/glossary.md": GLOSSARY,
            "a.md": "Two stamps, a round, and M.\n",
            "b.md": "The stamp, two rounds, M and R.\n",
            "c.py": "# The stamp, a round of review, and M.\n",
            "proposals/open/x.md": "R is here.\n",
            common.STATE: "R is here too.\n",
        }
        stamp, reviewer = common.digest("stamp"), common.digest("R")
        expected = {
            stamp: f'docs/glossary.md [{stamp}]: the term "stamp", a single word',
            reviewer: f'docs/glossary.md [{reviewer}]: the term "R", in fewer than 3 other files: 1',
        }
        self.assertEqual(unused.doubtful_entries(texts), expected)
        self.assertEqual(unused.doubtful_entries({"a.md": "No glossary.\n"}), {})

    def test_judged_terms(self) -> None:
        """An entry of the glossary judged acceptable in JUDGED.md is listed no more, and its judgment is listed once
        the entry is gone."""
        key = common.digest("stamp")
        glossary = "# Glossary\n\n## stamp\n\nThe first line of a copy.\n"
        with repository({common.GLOSSARY: glossary, common.JUDGED: f"- unused.py {key}: looked up\n"}) as root:
            self.assertEqual(unused.unused(root), [])
            (root / common.GLOSSARY).write_text("# Glossary\n", newline="\n")
            gone = f"{common.JUDGED}: unused.py {key}, whose finding is gone: looked up"
            self.assertEqual(unused.unused(root), [gone])

    def test_files(self) -> None:
        """A proposal is listed when only the index and other proposals name it, and a reference when only the index
        does; a name inside a longer one, as `x.md` in `ax.md`, is no mention."""
        texts = {
            "proposals/index.md": "x.md y.md z.md",
            "proposals/open/x.md": "See y.md.",
            "proposals/shelved/y.md": "See ax.md.",
            "proposals/shelved/z.py": "",
            "references/index.md": "a.md b.md",
            "references/a.md": "A.",
            "references/b.md": "B.",
            "docs/c.md": "See proposals/open/x.md, x.md5 and references/a.md.",
        }
        expected = [
            "proposals/shelved/y.md, which no file names but the index and proposals",
            "references/b.md, which no file names but the index",
        ]
        self.assertEqual(unused.unnamed_files(texts), expected)

    def test_main(self) -> None:
        """The run prints each thing found, then their number, and fails if there is any."""
        with repository({"a.md": "# A\n\n*Its role.*\n"}) as root:
            self.assertEqual(outcome(lambda: unused.main([str(root)])).result, 0)
            (root / "references").mkdir()
            (root / "references/b.md").write_text("# B\n", newline="\n")
            run = outcome(lambda: unused.main([str(root)]))
        self.assertEqual(run.result, 1)
        listed = ["Unused: references/b.md, which no file names but the index", "Unused: 1 things that nothing uses"]
        self.assertEqual(run.printed.splitlines(), listed)


if __name__ == "__main__":
    unittest.main()
