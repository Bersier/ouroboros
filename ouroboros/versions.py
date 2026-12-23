"""Lists the pinned versions that have a newer stable release, and rewrites them on request.

    py -3.15 -m ouroboros.versions [--apply] [FOLDER]

FOLDER is the repository's root, the current folder by default. The pins read are those of the files that git tracks,
or would track, under these names, wherever they are, so that Ouroboros's templates are read too:

- .pre-commit-config.yaml and pyproject.toml: each `name==version`, a Python package, looked up on PyPI;
- build.sbt and checks.sbt, the libraries of Ouroboros's shared checks: `scalaVersion := "version"`, and each library
  `"group" %% "name" % "version"`, or with `%` for a Java library, looked up on Maven Central; a library whose version
  is `scalaVersion.value` follows the Scala version;
- build.properties: `sbt.version = version`, looked up on Maven Central.

A release is stable, on PyPI, when its version is numbers and dots, possibly with `.postN`, and not every file of it
is yanked; on Maven Central, when its version is numbers and dots alone, without `-RC1`, `-M1`, `-SNAPSHOT` or a
nightly's `-bin-`. A pin is reported when the latest stable release is newer, in the order that PEP 440 gives
versions; a pin that is itself not stable, such as a nightly, is reported as such and left alone. With `--apply`, the
newer versions are written in place; the checks then show whether the project still passes with them. Python's
version and the JDK's are not read: a new one has to be installed on the machine first.
"""

from __future__ import annotations

import enum
import json
import pathlib
import re
import sys
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from xml.etree import ElementTree

from ouroboros import common

Fetch = Callable[[str], str]
"""Reads the text at a URL."""

PYTHON_PIN = re.compile(r"(?<![\w.-])([A-Za-z0-9][\w.-]*)==([0-9][\w.]*)")
"""A pinned Python package, `name==version`."""

SBT_VERSION = re.compile(r"(sbt\.version\s*=\s*)(\S+)")
"""The sbt version of a build.properties, its version the second group."""

SBT_FILES = ("build.sbt", "checks.sbt")
"""The names of the .sbt files whose Scala version and libraries are read: the project's build, and the libraries of
Ouroboros's shared checks. A .sbt file of sbt's plugins, under project/, is not read."""

STABLE_PYPI = re.compile(r"\d+(\.\d+)*(\.post\d+)?")
"""A stable version on PyPI: numbers and dots, possibly with `.postN`."""

STABLE_MAVEN = re.compile(r"\d+(\.\d+)*")
"""A stable version on Maven Central: numbers and dots alone."""


class Registry(enum.Enum):
    """A registry of packages and their releases: PyPI, for Python's, or Maven Central, for Scala's and Java's."""

    PYPI = enum.auto()
    MAVEN = enum.auto()

    @property
    def stable(self) -> re.Pattern[str]:
        """The form of a stable version on the registry."""
        match self:
            case Registry.PYPI:
                return STABLE_PYPI
            case Registry.MAVEN:
                return STABLE_MAVEN


@dataclass(frozen=True, slots=True)
class Pin:
    """A pinned version: in the file `path`, at the character `start` of its text, the version `version` of the package
    that `url` describes, on the registry `registry`; `name` names the package in reports."""

    path: str
    start: int
    name: str
    version: str
    registry: Registry
    url: str


@dataclass(frozen=True, slots=True, order=True)
class Version:
    """A stable version, ordered as PEP 440 orders the forms that versions.py reads: first by `release`, the numbers of
    its release without trailing zeros, so that 1.2.0 equals 1.2; then by `post`, the number of its `.postN`, or -1
    where it has none, so that 1.2.post1 comes after 1.2 and before 1.2.1."""

    release: tuple[int, ...]
    post: int


def version_of(text: str) -> Version:
    """The stable version written `text`."""
    release, _, post = text.partition(".post")
    numbers = [int(part) for part in release.split(".")]
    while numbers and numbers[-1] == 0:
        numbers.pop()
    return Version(release=tuple(numbers), post=int(post) if post else -1)


def maven_url(group: str, artifact: str) -> str:
    """The URL of the list of versions of the artifact `artifact` of the group `group` on Maven Central."""
    return f"https://repo1.maven.org/maven2/{group.replace('.', '/')}/{artifact}/maven-metadata.xml"


def pins_in(path: str, text: str) -> list[Pin]:
    """The pins of the file at `path`, whose text is `text`, by the forms its name takes."""
    name = pathlib.PurePosixPath(path).name
    if name in (".pre-commit-config.yaml", "pyproject.toml"):
        return [
            Pin(path, m.start(2), m.group(1), m.group(2), Registry.PYPI, f"https://pypi.org/pypi/{m.group(1)}/json")
            for m in PYTHON_PIN.finditer(text)
        ]
    if name in SBT_FILES:
        compiler_url = maven_url("org.scala-lang", "scala3-compiler_3")
        found = [
            Pin(path, m.start(2), "scala", m.group(2), Registry.MAVEN, compiler_url)
            for m in common.SCALA_VERSION.finditer(text)
        ]
        for m in common.LIBRARY.finditer(text):
            group, version, artifact = m.group(1), m.group(4), common.artifact(m)
            if version is not None:
                found.append(
                    Pin(path, m.start(4), f"{group}:{artifact}", version, Registry.MAVEN, maven_url(group, artifact))
                )
        return found
    if name == "build.properties":
        return [
            Pin(path, m.start(2), "sbt", m.group(2), Registry.MAVEN, maven_url("org.scala-sbt", "sbt"))
            for m in SBT_VERSION.finditer(text)
        ]
    return []


def latest_stable(pin: Pin, fetch: Fetch) -> str | None:
    """The latest stable release of the package of `pin`, read through `fetch`, or None if it has none."""
    text = fetch(pin.url)
    match pin.registry:
        case Registry.PYPI:
            releases: dict[str, list[dict[str, object]]] = json.loads(text)["releases"]
            released = [version for version, files in releases.items() if not all(file.get("yanked") for file in files)]
        case Registry.MAVEN:
            released = [element.text for element in ElementTree.fromstring(text).iter("version") if element.text]
    stable = [version for version in released if pin.registry.stable.fullmatch(version)]
    return max(stable, key=version_of, default=None)


@dataclass(frozen=True, slots=True)
class Finding:
    """What versions.py found of the pin `pin`: `latest`, a newer stable release, or None if `pin` is not stable."""

    pin: Pin
    latest: str | None

    def __str__(self) -> str:
        where = f"{self.pin.path}: {self.pin.name} {self.pin.version}"
        return f"{where}: not a stable release, left alone" if self.latest is None else f"{where} -> {self.latest}"


def findings(root: pathlib.Path, fetch: Fetch) -> list[Finding]:
    """The pins of the repository at `root` that are not stable or have a newer stable release."""
    names = {".pre-commit-config.yaml", "pyproject.toml", *SBT_FILES, "build.properties"}
    paths = [path for path in common.listed_files(root) if pathlib.PurePosixPath(path).name in names]
    found: list[Finding] = []
    for path in paths:
        for pin in pins_in(path, (root / path).read_text()):
            if not pin.registry.stable.fullmatch(pin.version):
                found.append(Finding(pin, None))
                continue
            latest = latest_stable(pin, fetch)
            if latest is not None and version_of(latest) > version_of(pin.version):
                found.append(Finding(pin, latest))
    return found


def apply(root: pathlib.Path, found: Sequence[Finding]) -> None:
    """Writes each newer version of `found` in place of its pin, in the files of the repository at `root`."""
    for path in sorted({finding.pin.path for finding in found}):
        file = root / path
        text = file.read_text()
        newer = sorted((f for f in found if f.pin.path == path and f.latest), key=lambda f: -f.pin.start)
        for finding in newer:
            start = finding.pin.start
            text = text[:start] + str(finding.latest) + text[start + len(finding.pin.version) :]
        common.write_through(file, text.encode())


def fetch_url(url: str) -> str:
    """The text at `url`, read from the network."""
    request = urllib.request.Request(url, headers={"User-Agent": "versions.py"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode()


def main(argv: Sequence[str]) -> int:
    """Lists the outdated pins of the repository that `argv` names, or the current folder, rewriting them with
    `--apply`; it fails only if a registry cannot be read. With another option, it prints its usage."""
    invocation = common.folder_and_flags(argv, {"--apply"}, __doc__ or "")
    root, flags = invocation.root, invocation.flags
    found = findings(root, fetch_url)
    for finding in found:
        print(f"versions.py: {finding}")
    if "--apply" in flags:
        apply(root, found)
        print(f"versions.py: {sum(1 for f in found if f.latest)} pins rewritten")
    else:
        print(f"versions.py: {sum(1 for f in found if f.latest)} pins with a newer stable release")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
