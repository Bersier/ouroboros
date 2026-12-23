"""Checks versions.py on recorded answers of the registries: the pins read, the order of versions, the stable releases
chosen, the pins reported and rewritten, and the command. Stand-ins answer in place of the network."""

from __future__ import annotations

import contextlib
import io
import itertools
import json
import pathlib
import unittest
import urllib.request
from unittest import mock

from ouroboros import common, versions
from ouroboros.versions import Registry
from tests.scratch import repository

PYPI = json.dumps(
    {
        "releases": {
            "1.2.0": [{"yanked": False}],
            "1.10.0": [{"yanked": False}],
            "1.10.0.post1": [{"yanked": False}],
            "2.0.0rc1": [{"yanked": False}],
            "1.11.0": [{"yanked": True}],
        }
    }
)
"""PyPI's answer for a package whose latest stable release is 1.10.0.post1, a post-release of 1.10.0: 2.0.0rc1 is a
pre-release, and 1.11.0 is yanked."""

UNRELEASED = json.dumps({"releases": {"0.1.0": [{"yanked": True}], "0.2.0b1": [{"yanked": False}]}})
"""PyPI's answer for a package that has no stable release: its one final release is yanked, and the other is a beta."""

MAVEN = """\
<?xml version="1.0" encoding="UTF-8"?>
<metadata>
  <groupId>org.scala-lang</groupId>
  <artifactId>scala3-compiler_3</artifactId>
  <versioning>
    <latest>3.12.0-bin-20261201-nightly</latest>
    <release>3.10.1</release>
    <versions>
      <version>3.9.0</version>
      <version>3.10.1</version>
      <version>3.11.0-RC1</version>
      <version>3.12.0-bin-20261201-nightly</version>
    </versions>
    <lastUpdated>20261201093000</lastUpdated>
  </versioning>
</metadata>
"""
"""Maven Central's answer for an artifact whose latest stable release is 3.10.1, laid out as a maven-metadata.xml is:
3.11.0-RC1 is a release candidate, 3.12.0-bin-20261201-nightly is a nightly, and the time of the last update, all
digits, is no version."""

BUILD = 'scalaVersion := "3.9.0"\nlibraryDependencies += "org.typelevel" %% "cats-core" % "3.9.0"\n'
"""A build.sbt with the Scala version and one Scala library."""

PINNED = {
    ".pre-commit-config.yaml": "additional_dependencies: [ruff==1.2.0.post1]\n",
    "build.sbt": BUILD,
    "project/build.properties": "sbt.version = 3.9.0.post1\n",
    "pyproject.toml": 'dependencies = ["jax==0.5.0rc1", "numpy==1.2.0", "scipy==1.10.0.post1"]\n',
}
"""A repository's files that hold pins, one of each name, one of them in a folder. A version that ends with `.post1` is
stable on PyPI but not on Maven Central; jax's pin is a pre-release, and scipy's is at the latest stable release."""


def fetch(url: str) -> str:
    """The recorded answer for `url`: PyPI's or Maven Central's."""
    return PYPI if url.startswith("https://pypi.org/") else MAVEN


def maven(path: str) -> str:
    """The URL of the list of versions of the artifact at `path` on Maven Central, its group's dots written as
    slashes."""
    return f"https://repo1.maven.org/maven2/{path}/maven-metadata.xml"


class VersionsTest(unittest.TestCase):
    """The pins, the order of versions, the stable releases, the findings, the rewrite, and the command."""

    def test_pins(self) -> None:
        """Each form of pin is read with its file, its name, its version, where its version starts, its registry,
        and the URL of its list of releases: a Scala library under its name for Scala 3, a Java library under its
        own. A library whose version is `scalaVersion.value` follows the Scala version and holds no pin of its own,
        and a line of another form, or a .sbt file of sbt's plugins, holds no pin."""
        texts = {
            ".pre-commit-config.yaml": "additional_dependencies: [ruff==0.1.0]\n",
            "build.sbt": (
                'scalaVersion := "3.8.1"\n'
                "libraryDependencies ++= Seq(\n"
                '  "org.scala-lang" %% "scala3-tasty-inspector" % scalaVersion.value,\n'
                '  "org.typelevel" %% "cats-core" % "2.13.0",\n'
                '  "org.slf4j" % "slf4j-api" % "2.0.17",\n'
                ")\n"
            ),
            "checks.sbt": 'libraryDependencies += "org.typelevel" %% "cats-effect" % "3.6.0"\n',
            "project/plugins.sbt": 'addSbtPlugin("org.scalameta" % "sbt-scalafmt" % "2.5.4")\n',
            "project/build.properties": "sbt.version = 2.1.2\n",
            "pyproject.toml": 'requires-python = ">=3.15"\n',
        }
        pins = [pin for path, text in texts.items() for pin in versions.pins_in(path, text)]
        self.assertEqual(
            [(pin.path, pin.name, pin.version, pin.url) for pin in pins],
            [
                (".pre-commit-config.yaml", "ruff", "0.1.0", "https://pypi.org/pypi/ruff/json"),
                ("build.sbt", "scala", "3.8.1", maven("org/scala-lang/scala3-compiler_3")),
                ("build.sbt", "org.typelevel:cats-core_3", "2.13.0", maven("org/typelevel/cats-core_3")),
                ("build.sbt", "org.slf4j:slf4j-api", "2.0.17", maven("org/slf4j/slf4j-api")),
                ("checks.sbt", "org.typelevel:cats-effect_3", "3.6.0", maven("org/typelevel/cats-effect_3")),
                ("project/build.properties", "sbt", "2.1.2", maven("org/scala-sbt/sbt")),
            ],
        )
        self.assertEqual([pin.registry for pin in pins], [Registry.PYPI] + [Registry.MAVEN] * 5)
        self.assertEqual([pin.start for pin in pins], [texts[pin.path].index(pin.version) for pin in pins])

    def test_order(self) -> None:
        """Versions compare as PEP 440 orders them: by the numbers of their releases, each compared as a number and
        a missing one counting as 0, then a post-release after its release and before the next release."""
        ascending = ["0.9.9", "1", "1.2", "1.2.post0", "1.2.post1", "1.2.post10", "1.2.1", "1.10", "2"]
        for lower, higher in itertools.pairwise(ascending):
            self.assertLess(versions.version_of(lower), versions.version_of(higher), f"{lower} < {higher}")
        for text, same in [("1.2", "1.2.0"), ("1.2.post1", "1.2.0.post1"), ("1", "1.0.0")]:
            self.assertEqual(versions.version_of(text), versions.version_of(same), f"{text} = {same}")

    def test_latest_stable(self) -> None:
        """The latest stable release skips pre-releases, yanked releases and nightlies, and is the latest in the
        order of versions. Of Maven Central's metadata, only the list of versions is read. A package without a
        stable release has none."""
        [pin] = versions.pins_in("pyproject.toml", 'dependencies = ["numpy==1.2.0"]\n')
        self.assertEqual(versions.latest_stable(pin, fetch), "1.10.0.post1")
        scala = versions.pins_in("build.sbt", BUILD)[0]
        self.assertEqual(versions.latest_stable(scala, fetch), "3.10.1")
        self.assertIsNone(versions.latest_stable(pin, lambda _url: UNRELEASED))

    def test_findings(self) -> None:
        """The files of the four names are read wherever they are. A pin with a newer stable release is reported,
        and one at the latest is not. A pin that is not stable is reported as such, and the pins after it are still
        read. A version that ends with `.postN` is stable on PyPI, but not on Maven Central."""
        with repository(PINNED) as root:
            self.assertEqual(
                [str(finding) for finding in versions.findings(root, fetch)],
                [
                    ".pre-commit-config.yaml: ruff 1.2.0.post1 -> 1.10.0.post1",
                    "build.sbt: scala 3.9.0 -> 3.10.1",
                    "build.sbt: org.typelevel:cats-core_3 3.9.0 -> 3.10.1",
                    "project/build.properties: sbt 3.9.0.post1: not a stable release, left alone",
                    "pyproject.toml: jax 0.5.0rc1: not a stable release, left alone",
                    "pyproject.toml: numpy 1.2.0 -> 1.10.0.post1",
                ],
            )

    def test_apply(self) -> None:
        """Each newer version is written in place of its pin, and nothing else of the files changes: their lines
        still end with `\\n` alone, on Windows too, and no temporary file is left beside them. Afterwards, only the
        pins that are not stable are found."""
        with repository(PINNED) as root:
            found = versions.findings(root, fetch)
            versions.apply(root, found)
            written = {path: (root / path).read_bytes() for path in PINNED}
            self.assertEqual(common.listed_files(root), sorted(PINNED))
            self.assertEqual(versions.findings(root, fetch), [finding for finding in found if finding.latest is None])
        expected = {
            **PINNED,
            ".pre-commit-config.yaml": "additional_dependencies: [ruff==1.10.0.post1]\n",
            "build.sbt": BUILD.replace("3.9.0", "3.10.1"),
            "pyproject.toml": 'dependencies = ["jax==0.5.0rc1", "numpy==1.10.0.post1", "scipy==1.10.0.post1"]\n',
        }
        self.assertEqual(written, {path: text.encode() for path, text in expected.items()})

    def test_apply_interrupted(self) -> None:
        """A rewrite that stops partway, as when the disk is full, leaves the file as it was."""
        text = 'dependencies = ["numpy==1.2.0"]\n'

        def interrupted(file: pathlib.Path, written: bytes) -> int:
            """Writes the first half of `written` to `file`, then fails."""
            with file.open("wb") as opened:
                opened.write(written[: len(written) // 2])
            raise OSError("No space left on device")

        with repository({"pyproject.toml": text}) as root:
            found = versions.findings(root, fetch)
            with mock.patch.object(pathlib.Path, "write_bytes", interrupted), self.assertRaises(OSError):
                versions.apply(root, found)
            self.assertEqual((root / "pyproject.toml").read_bytes(), text.encode())

    def test_main(self) -> None:
        """The command prints each finding, then the number of pins with a newer stable release, and changes no
        file; with `--apply`, it rewrites those pins and prints their number. Either way, it exits with the status
        0, which only a registry that cannot be read prevents."""
        text = 'dependencies = ["numpy==1.2.0", "jax==0.5.0rc1"]\n'
        printed = io.StringIO()
        with repository({"pyproject.toml": text}) as root, mock.patch.object(versions, "fetch_url", fetch):
            with contextlib.redirect_stdout(printed):
                self.assertEqual(versions.main([str(root)]), 0)
                listed = (root / "pyproject.toml").read_text()
                self.assertEqual(versions.main(["--apply", str(root)]), 0)
            applied = (root / "pyproject.toml").read_text()
        found = [
            "pyproject.toml: numpy 1.2.0 -> 1.10.0.post1",
            "pyproject.toml: jax 0.5.0rc1: not a stable release, left alone",
        ]
        lines = [*found, "1 pins with a newer stable release", *found, "1 pins rewritten"]
        self.assertEqual(printed.getvalue(), "".join(f"versions.py: {line}\n" for line in lines))
        self.assertEqual([listed, applied], [text, text.replace("1.2.0", "1.10.0.post1")])

    def test_fetch_url(self) -> None:
        """A URL's text is asked for under a user agent of the tool's own rather than urllib's, with a time limit,
        and read as UTF-8. A stand-in for urllib's `urlopen` answers in place of the network."""
        url = "https://pypi.org/pypi/ruff/json"
        body = '{"info": {"summary": "résumé"}}'
        with mock.patch.object(urllib.request, "urlopen", return_value=io.BytesIO(body.encode())) as opened:
            self.assertEqual(versions.fetch_url(url), body)
        [request] = opened.call_args.args
        self.assertEqual(request.full_url, url)
        self.assertIsNotNone(request.get_header("User-agent"))
        self.assertGreater(opened.call_args.kwargs["timeout"], 0)


if __name__ == "__main__":
    unittest.main()
