"""Checks build.py without the network, a JDK or the Scala compiler: build.sbt's settings and libraries read, coursier's
cache found, the files located in it and fetched into it against their published SHA-1, the cached build of the Scala
version chosen, an artifact's jars
with those of its dependencies, read from POM files, a JDK chosen, its release read, and a JDK fetched from Adoptium,
the source sets compiled again only when they change, the checks found, and the commands. A scratch folder holds the
machine's home, the cache and the project; stand-ins answer for the network and for the programs started, and a
script stands in for java where its answer is read."""

from __future__ import annotations

import contextlib
import email.message
import hashlib
import io
import json
import os
import pathlib
import platform
import subprocess
import sys
import tarfile
import tempfile
import threading
import types
import unittest
import urllib.error
import urllib.request
from collections.abc import Generator, Mapping
from dataclasses import dataclass, replace
from unittest import mock

from ouroboros import build, common

CENTRAL = "https://repo1.maven.org/maven2"
"""Maven Central's address."""

MIRROR = "https://repo.maven.apache.org/maven2"
"""The address of a mirror of Maven Central."""

NIGHTLIES = "https://repo.scala-lang.org/artifactory/maven-nightlies"
"""The address of the repository of Scala's nightly builds."""

LIBRARY = "org/scala-lang/scala3-library_3/3.9.0/scala3-library_3-3.9.0"
"""The path of the files of Scala's library 3.9.0 within a repository, without their extension."""

SCALA2 = "org/scala-lang/scala-library/2.13.16/scala-library-2.13.16"
"""The path of the files of the library of Scala 2.13.16, on which Scala 3's depends, without their extension."""

ADOPTIUM = "https://api.adoptium.net/v3/assets/latest/25/hotspot?architecture={}&image_type=jdk&os=linux&vendor=eclipse"
"""The address at which Adoptium's API lists its newest JDK of the release 25 for Linux, given the name of an
architecture as Adoptium names it."""

PACKAGE = "https://github.com/adoptium/temurin25-binaries/releases/download/jdk-25.0.1%2B8/jdk.tar.gz"
"""The address of a package of that JDK."""

BUILD_SBT = """lazy val root = (project in file("."))
  .settings(
    // the version
    scalaVersion := "3.9.0",
    scalacOptions ++= Seq(
      "-deprecation",
      "-release:25",
    ),
    Test / javaOptions ++= Seq("-XX:TieredStopAtLevel=1"),
  )
"""
"""The build.sbt of the project of a scratch machine, in the layout of Ouroboros's own."""

SETTINGS = build.Settings(
    version="3.9.0", options=["-deprecation", "-release:25"], libraries=[], check_options=["-XX:TieredStopAtLevel=1"]
)
"""The settings of BUILD_SBT."""

INSPECTOR = build.Module("org.scala-lang", "scala3-tasty-inspector_3", "3.9.0")
"""The TASTy inspector of Scala 3.9.0, a library published with the compiler."""

TOOLS = build.Toolchain(
    scala="3.9.0",
    options=SETTINGS.options,
    java="jdk/bin/java",
    compiler=["compiler.jar", "interfaces.jar"],
    library=["library.jar"],
    libraries=[],
    check_options=["-XX:ActiveProcessorCount=2", "-XX:TieredStopAtLevel=1"],
)
"""A toolchain for SETTINGS whose files are only named, since stand-ins alone read them."""

CHECKS = ["ouroboros.ACheck", "shapes.BCheck"]
"""The checks of a project, by their fully qualified names."""


def compiler(version: str) -> str:
    """The path of the files of the Scala compiler of `version` within a repository, without their extension."""
    return f"org/scala-lang/scala3-compiler_3/{version}/scala3-compiler_3-{version}"


def needed(coordinates: str, **fields: str) -> dict[str, str]:
    """The fields of a dependency in a POM file: the group, the artifact and the version of `coordinates`, written
    GROUP:ARTIFACT:VERSION, the version absent where `coordinates` has none, then `fields`, such as its scope."""
    return dict(zip(("groupId", "artifactId", "version"), coordinates.split(":"), strict=False)) | fields


def pom(*dependencies: Mapping[str, str]) -> bytes:
    """A POM file, in Maven's namespace, that declares `dependencies`, each by its fields."""
    listed = "".join(
        "<dependency>" + "".join(f"<{name}>{value}</{name}>" for name, value in fields.items()) + "</dependency>"
        for fields in dependencies
    )
    return (
        f'<project xmlns="http://maven.apache.org/POM/4.0.0"><dependencies>{listed}</dependencies></project>'.encode()
    )


def tarball(*names: str) -> bytes:
    """A gzipped tar archive, the form of Adoptium's packages, holding an empty file at each of `names`."""
    packed = io.BytesIO()
    with tarfile.open(fileobj=packed, mode="w:gz") as archive:
        for name in names:
            archive.addfile(tarfile.TarInfo(name), io.BytesIO())
    return packed.getvalue()


def written(file: pathlib.Path, data: bytes = b"") -> pathlib.Path:
    """`file`, written with `data`, its folders made first."""
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(data)
    return file


def http_error(address: str, code: int, reason: str) -> urllib.error.HTTPError:
    """A server's answer at `address` with an HTTP error, as urllib raises it, with a body that stays open until it is
    closed."""
    return urllib.error.HTTPError(address, code, reason, email.message.Message(), io.BytesIO())


def finished(command: list[str], status: int, check: bool) -> subprocess.CompletedProcess[str]:
    """What subprocess.run gives for a program that ran `command` and exited with `status`: an error, raised where
    `check` asks for success, as subprocess.run raises it."""
    if check and status != 0:
        raise subprocess.CalledProcessError(status, command)
    return subprocess.CompletedProcess(command, status)


def java(folder: pathlib.Path, printed: str, status: int) -> str:
    """A script in `folder` that stands in for java: asked its version, it prints `printed` on its standard error,
    as java does, and exits with `status`; asked anything else, it fails without a word."""
    if sys.platform == "win32":
        script = folder / "java.cmd"
        lines = ['@if not "%~1"=="-version" exit /b 2', f"@echo {printed} 1>&2", f"@exit /b {status}"]
    else:
        script = folder / "java"
        lines = ["#!/bin/sh", '[ "$1" = -version ] || exit 2', f"echo '{printed}' >&2", f"exit {status}"]
    script.write_text("\n".join(lines) + "\n", newline="\n")
    script.chmod(0o755)
    return str(script)


@contextlib.contextmanager
def linux(machine: str, java_on_path: int) -> Generator[None]:
    """Linux, on a machine that `platform.machine` names `machine`, where the `java` found on the PATH is of the
    release `java_on_path`, and no other java runs."""

    def release(java: str) -> int:
        return java_on_path if java == "java" else 0

    with (
        mock.patch.object(sys, "platform", "linux"),
        mock.patch.object(platform, "machine", return_value=machine),
        mock.patch.object(build, "java_release", release),
    ):
        yield


@dataclass(frozen=True, slots=True)
class Started:
    """A program that build.py started: its `command`, the folder `cwd` that it ran in, None for build.py's own, and
    the `variables` of its environment."""

    command: list[str]
    cwd: pathlib.Path | None
    variables: Mapping[str, str]


@dataclass(frozen=True, slots=True)
class Outcome:
    """What a command of build.py did: its exit `status`, what it `printed`, the programs that it `started`, whether
    it `built` the code, once, with the toolchain at hand, and the `settings` with which it chose that toolchain or
    fetched, one entry per choice or fetch."""

    status: object
    printed: str
    started: list[Started]
    built: bool
    settings: list[build.Settings]


class Machine(unittest.TestCase):
    """A test on a scratch machine: a folder holds its home, coursier's cache and the project, whose build.sbt is
    BUILD_SBT. Its environment holds COURSIER_CACHE alone, and reads names with their case, as systems other than
    Windows do. A stand-in network serves `served`, and keeps in `refused` each HTTP error 404 that it raises; no
    program starts."""

    def setUp(self) -> None:
        """Sets the machine up, for the test alone."""
        self.root = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.home = self.root / "home"
        self.home.mkdir()
        self.served: dict[str, bytes | Exception | None] = {}
        self.asked: list[str] = []
        self.refused: list[urllib.error.HTTPError] = []
        self.addCleanup(self.close_errors)
        project = self.root / "project"
        written(project / "build.sbt", BUILD_SBT.encode())
        sources = {kind: project / "src" / kind / "scala" for kind in ("main", "test")}
        self.enterContext(mock.patch.object(os, "environ", {"COURSIER_CACHE": str(self.root / "cache")}))
        self.enterContext(mock.patch.object(pathlib.Path, "home", return_value=self.home))
        self.enterContext(mock.patch.object(urllib.request, "urlopen", self.answer))
        self.enterContext(mock.patch.object(subprocess, "run", side_effect=AssertionError("a program started")))
        self.enterContext(mock.patch.object(build, "ROOT", project))
        self.enterContext(mock.patch.object(build, "SOURCES", sources))
        self.enterContext(mock.patch.object(build, "OUT", project / "out" / "scala"))

    def answer(self, request: urllib.request.Request, timeout: float) -> io.BytesIO:
        """The stand-in network's answer to `request`, which bears a user agent of build.py's own, rather than
        urllib's, and a time limit: the file that `served` holds at its address, or the failure held there, else the
        answer of a server that lacks the file, an HTTP error 404."""
        self.assertIsNotNone(request.get_header("User-agent"))
        self.assertGreater(timeout, 0)
        self.asked.append(request.full_url)
        match self.served.get(request.full_url):
            case bytes() as data:
                return io.BytesIO(data)
            case Exception() as failure:
                raise failure
            case None:
                self.refused.append(http_error(request.full_url, 404, "Not Found"))
                raise self.refused[-1]

    def close_errors(self) -> None:
        """Closes, after the test, the body of every HTTP error that the stand-in network served or raised. Code that
        fails before it closes one, as a mutant of build.py may, would otherwise leave it open, and Python warns of a
        body left open when it collects the error, during whatever runs then."""
        for held in (*self.refused, *self.served.values()):
            match held:
                case urllib.error.HTTPError():
                    held.close()
                case _:
                    pass

    def publish(self, address: str, path: str, data: bytes) -> None:
        """Serves `data` as the file at `path` of the repository at `address`, beside its SHA-1."""
        self.served[f"{address}/{path}"] = data
        self.served[f"{address}/{path}.sha1"] = hashlib.sha1(data).hexdigest().encode()

    def cached(self, address: str, path: str) -> pathlib.Path:
        """Where coursier's cache keeps the file at `path` of the repository at `address`: in a folder named by the
        address's protocol, then by its host and its path."""
        return self.root / "cache" / address.replace("://", "/") / path

    def keep(self, address: str, path: str, data: bytes = b"") -> None:
        """Puts `data` in coursier's cache as the file at `path` of the repository at `address`."""
        written(self.cached(address, path), data)


class SettingsTest(Machine):
    """The build's settings, read from the .sbt files at the root."""

    def test_settings(self) -> None:
        """The settings are build.sbt's Scala version and the strings of its compiler's options, read at each call, so
        that a change to the file shows; the release is the one that the option `-release:N` names, else 17. A
        build.sbt without the version or without the options stops the command, naming build.sbt and both settings
        as sbt spells them."""
        self.assertEqual(build.settings(), SETTINGS)
        self.assertEqual(SETTINGS.release, 25)
        sbt = self.root / "project" / "build.sbt"
        sbt.write_text(BUILD_SBT.replace('"3.9.0"', '"3.9.1"').replace('      "-release:25",\n', ""), newline="\n")
        changed = build.settings()
        self.assertEqual(changed, replace(SETTINGS, version="3.9.1", options=["-deprecation"]))
        self.assertEqual(changed.release, 17)
        for setting in ("scalaVersion", "scalacOptions"):
            sbt.write_text(BUILD_SBT.replace(setting, "name"), newline="\n")
            with self.assertRaises(SystemExit) as stop:
                build.settings()
            for name in ("build.sbt", "scalaVersion", "scalacOptions"):
                self.assertIn(name, str(stop.exception.code))

    def test_libraries(self) -> None:
        """The libraries are those that the .sbt files at the root declare, in the order of the files' names and of
        the lines within each, as sbt names them: a Scala library's artifact, declared with `%%`, ends with `_3`, a
        Java library's, declared with `%`, does not, and a version written `scalaVersion.value` is build.sbt's Scala
        version. A .sbt file below the root is not read."""
        declared = (
            "    libraryDependencies ++= Seq(\n"
            '      "org.scala-lang" %% "scala3-tasty-inspector" % scalaVersion.value,\n'
            '      "org.slf4j" % "slf4j-api" % "2.0.17",\n'
            "    ),\n"
            "    scalacOptions"
        )
        (self.root / "project" / "build.sbt").write_text(BUILD_SBT.replace("    scalacOptions", declared), newline="\n")
        checks = 'libraryDependencies += "org.typelevel" %% "cats-core" % "2.13.0"\n'
        (self.root / "project" / "checks.sbt").write_text(checks, newline="\n")
        (self.root / "project" / "project").mkdir(exist_ok=True)
        (self.root / "project" / "project" / "plugins.sbt").write_text(checks.replace("cats", "dogs"), newline="\n")
        expected = [
            INSPECTOR,
            build.Module("org.slf4j", "slf4j-api", "2.0.17"),
            build.Module("org.typelevel", "cats-core_3", "2.13.0"),
        ]
        self.assertEqual(build.settings(), replace(SETTINGS, libraries=expected))

    def test_check_options(self) -> None:
        """build.sbt may give Java options for the checks, by `Test / javaOptions`, or none."""
        sbt = self.root / "project" / "build.sbt"
        lines = BUILD_SBT.splitlines(keepends=True)
        sbt.write_text("".join(line for line in lines if "javaOptions" not in line), newline="\n")
        self.assertEqual(build.settings(), replace(SETTINGS, check_options=[]))


class CacheTest(Machine):
    """coursier's cache, the Scala version found in it, and the jars of an artifact."""

    def test_cache(self) -> None:
        """The cache is COURSIER_CACHE where set, else coursier's default on the system: in the local application
        data on Windows, in the user's library on macOS, and elsewhere under XDG_CACHE_HOME, by default ~/.cache."""
        home = self.home.as_posix()
        cases = [
            ("win32", {"COURSIER_CACHE": "/cache", "LOCALAPPDATA": "C:/Local"}, "/cache"),
            ("linux", {"COURSIER_CACHE": "/cache", "XDG_CACHE_HOME": "/xdg"}, "/cache"),
            ("win32", {"LOCALAPPDATA": "C:/Users/a/AppData/Local"}, "C:/Users/a/AppData/Local/Coursier/cache/v1"),
            ("darwin", dict[str, str](), f"{home}/Library/Caches/Coursier/v1"),
            ("linux", {"XDG_CACHE_HOME": "/xdg"}, "/xdg/coursier/v1"),
            ("linux", dict[str, str](), f"{home}/.cache/coursier/v1"),
        ]
        for system, variables, expected in cases:
            with mock.patch.object(sys, "platform", system), mock.patch.object(os, "environ", variables):
                self.assertEqual(build.cache().as_posix(), expected, (system, variables))

    def test_cached_version(self) -> None:
        """build.sbt's Scala version is used where its compiler is cached; else the newest cached build of the same
        version, by the date in its name, with a notice that names both, a build whose compiler's jar is not cached
        left out, and so is a version whose name only starts with this one's, as 3.7.10 with 3.7.1. Where there is
        none, the build stops, saying how to fetch the version."""
        nightly = "3.8.0-RC1-bin-202501{}-0123abc-NIGHTLY".format
        self.keep(CENTRAL, f"{compiler('3.7.0')}.jar")
        self.keep(CENTRAL, f"{compiler('3.7.10')}.jar")
        for day in ("05", "20", "12"):
            self.keep(NIGHTLIES, f"{compiler(nightly(day))}.jar")
        self.keep(NIGHTLIES, f"{compiler(nightly('28'))}.pom")
        notices = io.StringIO()
        with contextlib.redirect_stderr(notices):
            self.assertEqual(build.cached_version("3.7.0"), "3.7.0")
            self.assertEqual(build.cached_version(nightly("05")), nightly("05"))
            self.assertEqual(notices.getvalue(), "")
            self.assertEqual(build.cached_version(nightly("15")), nightly("20"))
            with self.assertRaises(SystemExit):
                build.cached_version("3.7.1")
            with self.assertRaises(SystemExit) as stop:
                build.cached_version("3.9.0")
        self.assertIn(nightly("15"), notices.getvalue())
        self.assertIn(nightly("20"), notices.getvalue())
        self.assertIn("build.py fetch", str(stop.exception.code))

    def test_jars(self) -> None:
        """An artifact's jars are its own, then, depth first, those of its dependencies of compile scope, read from
        the POM files, each artifact once, even where two depend on each other. Dependencies of test or provided
        scope, optional ones, and those whose version is a property or missing are left out. A jar missing from the
        cache stops the build, naming the artifact and how to fetch it."""
        poms = {
            "a/a/1/a-1": pom(
                needed("b:b:1", scope="compile"),
                needed("t:t:1", scope="test"),
                needed("p:p:1", scope="provided"),
                needed("o:o:1", optional="true"),
                needed("v:v:${v.version}"),
                needed("e:e:"),
                needed("n:n"),
                needed("c:c:1", optional="false"),
            ),
            "b/b/1/b-1": pom(needed("a:a:1"), needed("d:d:1")),
            "d/d/1/d-1": pom(needed("b:b:2")),
        }
        for path, text in poms.items():
            self.keep(CENTRAL, f"{path}.pom", text)
        order = ["a/a/1/a-1", "b/b/1/b-1", "d/d/1/d-1", "c/c/1/c-1"]
        for path in order:
            self.keep(CENTRAL, f"{path}.jar")
        expected = [str(self.cached(CENTRAL, f"{path}.jar")) for path in order]
        self.assertEqual(build.jars("a", "a", "1", build.located), expected)
        with self.assertRaises(SystemExit) as stop:
            build.jars("b", "b", "2", build.located)
        self.assertIn("b:b:2", str(stop.exception.code))
        self.assertIn("build.py fetch", str(stop.exception.code))


class FetchTest(Machine):
    """The files downloaded, and those fetched into the cache."""

    def test_download(self) -> None:
        """A download gives the file that the server answers with, and nothing where the server answers that it has
        none, by an HTTP error 404; any other failure is raised, such as an HTTP error 500. The body of an HTTP
        error's answer is closed either way."""
        found, failing = f"{CENTRAL}/{LIBRARY}.jar", f"{CENTRAL}/{LIBRARY}.pom"
        self.served[found] = b"library"
        self.served[failing] = http_error(failing, 500, "Internal Server Error")
        self.assertEqual(build.download(found), b"library")
        self.assertIsNone(build.download(f"{CENTRAL}/{SCALA2}.jar"))
        with self.assertRaises(urllib.error.HTTPError) as raised:
            build.download(failing)
        self.assertEqual(raised.exception.code, 500)
        self.assertEqual([error.fp.closed for error in (*self.refused, raised.exception)], [True, True])

    def test_fetched(self) -> None:
        """A file that the cache lacks is fetched into it, into its repository's folder, from the first repository
        that has it, then its SHA-1: an address that cannot be reached gives way to the repository's mirror, and a
        repository without the file to the next repository, its mirrors and the file's SHA-1 unasked. The SHA-1 may
        be published in capitals, followed by the file's name. Notices name the address that cannot be reached, and
        each file fetched with its address. A file in the cache is not fetched again, and a file that no repository
        has is not found."""
        jar = f"{LIBRARY}.jar"
        version = "3.8.0-RC1-bin-20250105-0123abc-NIGHTLY"
        nightly = f"{compiler(version)}.jar"
        self.served[f"{CENTRAL}/{jar}"] = urllib.error.URLError("unreachable")
        self.publish(MIRROR, jar, b"library")
        published = f"{hashlib.sha1(b'library').hexdigest().upper()}  scala3-library_3-3.9.0.jar\n"
        self.served[f"{MIRROR}/{jar}.sha1"] = published.encode()
        self.publish(NIGHTLIES, nightly, b"compiler")
        notices = io.StringIO()
        with contextlib.redirect_stderr(notices):
            library = build.fetched("org.scala-lang", "scala3-library_3", "3.9.0", "jar")
            self.assertEqual(self.asked, [f"{CENTRAL}/{jar}", f"{MIRROR}/{jar}", f"{MIRROR}/{jar}.sha1"])
            self.asked.clear()
            fetched = build.fetched("org.scala-lang", "scala3-compiler_3", version, "jar")
            asked = [f"{CENTRAL}/{nightly}", f"{NIGHTLIES}/{nightly}", f"{NIGHTLIES}/{nightly}.sha1"]
            self.assertEqual(self.asked, asked)
            self.asked.clear()
            self.assertEqual(build.fetched("org.scala-lang", "scala3-library_3", "3.9.0", "jar"), library)
            self.assertEqual(self.asked, [])
            self.assertIsNone(build.fetched("org.scala-lang", "scala3-library_3", "0.1.0", "jar"))
        self.assertEqual([library, fetched], [self.cached(CENTRAL, jar), self.cached(NIGHTLIES, nightly)])
        contents = [self.cached(CENTRAL, jar).read_bytes(), self.cached(NIGHTLIES, nightly).read_bytes()]
        self.assertEqual(contents, [b"library", b"compiler"])
        for named in (CENTRAL, jar, MIRROR, nightly, NIGHTLIES):
            self.assertIn(named, notices.getvalue())

    def test_refused(self) -> None:
        """A file whose SHA-1 is not the published one, or that has none published, stops the fetch, which names the
        file's address, and nothing is written in the cache."""
        jar = f"{LIBRARY}.jar"
        self.publish(CENTRAL, jar, b"library")
        for published in (hashlib.sha1(b"another").hexdigest().encode(), None):
            self.served[f"{CENTRAL}/{jar}.sha1"] = published
            with self.assertRaises(SystemExit) as stop:
                build.fetched("org.scala-lang", "scala3-library_3", "3.9.0", "jar")
            self.assertIn(f"{CENTRAL}/{jar}", str(stop.exception.code))
        self.assertFalse((self.root / "cache").exists())

    def test_fetch(self) -> None:
        """`fetch` puts in the cache the jars of the settings' Scala version, the compiler's and the library's, and
        those of the settings' libraries, each with those of its dependencies of compile scope, a JDK of the release
        being at hand in ~/.jdks, and a notice names the cache; the toolchain then finds them all there, offline, with
        that JDK. The compiler here does not depend on the library, so that the library is fetched for itself. The
        TASTy inspector depends on both, and the toolchain's libraries hold its jar and the compiler's, the library's
        jars being already on every classpath."""
        java_path = written(self.home / ".jdks" / "jdk-25.0.1+8" / "bin" / "java")
        inspector = "org/scala-lang/scala3-tasty-inspector_3/3.9.0/scala3-tasty-inspector_3-3.9.0"
        poms = {
            compiler("3.9.0"): pom(needed("junit:junit:4.13.2", scope="test")),
            LIBRARY: pom(needed("org.scala-lang:scala-library:2.13.16")),
            SCALA2: pom(),
            inspector: pom(
                needed("org.scala-lang:scala3-compiler_3:3.9.0"), needed("org.scala-lang:scala3-library_3:3.9.0")
            ),
        }
        for path, text in poms.items():
            self.publish(CENTRAL, f"{path}.jar", path.encode())
            self.publish(CENTRAL, f"{path}.pom", text)
        settings = replace(SETTINGS, libraries=[INSPECTOR])
        notices = io.StringIO()
        with contextlib.redirect_stderr(notices):
            self.assertEqual(build.fetch(settings), 0)
        self.assertIn(str(self.root / "cache"), notices.getvalue())
        self.served.clear()
        jars = [str(self.cached(CENTRAL, f"{path}.jar")) for path in poms]
        expected = build.Toolchain(
            scala="3.9.0",
            options=SETTINGS.options,
            java=str(java_path),
            compiler=jars[:1],
            library=jars[1:3],
            libraries=[jars[3], jars[0]],
            check_options=TOOLS.check_options,
        )
        self.assertEqual(build.toolchain(settings), expected)
        self.assertEqual(self.cached(CENTRAL, f"{LIBRARY}.jar").read_bytes(), LIBRARY.encode())


class JdkTest(Machine):
    """The JDK chosen, and the one fetched from Adoptium where the machine lacks one."""

    def test_jdk(self) -> None:
        """The JDK is BUILD_JDK's where set; else the newest in ~/.jdks, by the numbers of its version, among those
        as recent as the release that hold a java executable, named as on Windows or as elsewhere; else the `java`
        on the PATH."""
        programs = {
            "jdk-17.0.9": "bin/java",
            "jdk-21": "bin/java",
            "temurin-21.0.9": "bin/java",
            "temurin-21.0.10": "bin/java.exe",
            "jdk-25": "release",
            "lib": "bin/java",
        }
        for folder, program in programs.items():
            written(self.home / ".jdks" / folder / program)
        newest = (self.home / ".jdks" / "temurin-21.0.10" / "bin" / "java").as_posix()
        found = [pathlib.Path(build.jdk(release)).as_posix() for release in (17, 21)]
        self.assertEqual([*found, build.jdk(22)], [newest, newest, "java"])
        os.environ["BUILD_JDK"] = "/opt/jdk"
        self.assertEqual(pathlib.Path(build.jdk(21)).as_posix(), "/opt/jdk/bin/java")

    def offer(self, archive: bytes, checksum: str) -> None:
        """Has Adoptium offer `archive` as its newest JDK 25 for Linux on x64, `checksum` as its published SHA-256."""
        package = {"link": PACKAGE, "checksum": checksum, "name": "OpenJDK25U-jdk_x64_linux_hotspot_25.0.1_8.tar.gz"}
        self.served[ADOPTIUM.format("x64")] = json.dumps([{"binary": {"package": package}}]).encode()
        self.served[PACKAGE] = archive

    def test_fetch_jdk(self) -> None:
        """On Linux, where neither ~/.jdks nor the PATH holds a JDK as recent as the release, Adoptium's newest JDK
        of the release is unpacked into ~/.jdks, as a notice says, naming both. It is found there from then on, so
        that it is not fetched again."""
        archive = tarball("jdk-25.0.1+8/bin/java", "jdk-25.0.1+8/release")
        self.offer(archive, hashlib.sha256(archive).hexdigest())
        notices = io.StringIO()
        with linux("x86_64", 21), contextlib.redirect_stderr(notices):
            build.fetch_jdk(25)
            self.asked.clear()
            build.fetch_jdk(25)
        self.assertEqual(self.asked, [])
        self.assertEqual(build.jdk(25), str(self.home / ".jdks" / "jdk-25.0.1+8" / "bin" / "java"))
        self.assertIn("OpenJDK25U-jdk_x64_linux_hotspot_25.0.1_8.tar.gz", notices.getvalue())
        self.assertIn(str(self.home / ".jdks"), notices.getvalue())

    def test_fetch_jdk_refused(self) -> None:
        """A JDK whose SHA-256 is not the published one is refused, its address named, and so is one with an entry
        outside its folder, from the root or above it, the entry named, before anything is unpacked."""
        self.offer(tarball("jdk-25.0.1+8/bin/java"), hashlib.sha256(b"another").hexdigest())
        with linux("x86_64", 21), self.assertRaises(SystemExit) as stop:
            build.fetch_jdk(25)
        self.assertIn(PACKAGE, str(stop.exception.code))
        for entry in ("/etc/profile", "jdk-25.0.1+8/../../.profile"):
            archive = tarball("jdk-25.0.1+8/bin/java", entry)
            self.offer(archive, hashlib.sha256(archive).hexdigest())
            with linux("x86_64", 21), self.assertRaises(SystemExit) as stop:
                build.fetch_jdk(25)
            self.assertIn(entry, str(stop.exception.code))
        self.assertEqual([path.name for path in self.home.rglob("*")], [".jdks"])

    def test_fetch_jdk_elsewhere(self) -> None:
        """Adoptium is asked for the machine's architecture by Adoptium's name for it, x64 for x86_64 or AMD64, and
        the fetch stops where Adoptium offers none. A `java` on the PATH as recent as the release is kept, and
        another machine or system stops the fetch, saying how to provide a JDK; neither asks Adoptium."""
        for machine, architecture in (("x86_64", "x64"), ("AMD64", "x64"), ("aarch64", "aarch64")):
            with linux(machine, 21), self.assertRaises(SystemExit) as stop:
                build.fetch_jdk(25)
            self.assertEqual(self.asked[-1], ADOPTIUM.format(architecture))
            self.assertIn(architecture, str(stop.exception.code))
        self.asked.clear()
        with linux("x86_64", 25):
            build.fetch_jdk(25)
        for system, machine in (("linux", "riscv64"), ("win32", "AMD64"), ("darwin", "arm64")):
            with linux(machine, 21), mock.patch.object(sys, "platform", system), self.assertRaises(SystemExit) as stop:
                build.fetch_jdk(25)
            self.assertIn("BUILD_JDK", str(stop.exception.code))
        self.assertEqual(self.asked, [])


class JavaReleaseTest(unittest.TestCase):
    """The release of a JDK, read from the version that its java executable prints, a script standing in for java."""

    def test_java_release(self) -> None:
        """The release is the version's first number, or its second where the first is 1, as Java 8 and older are
        numbered; it is 0 where java prints no version, as when it fails, or does not run."""
        printed = {
            'openjdk version "21.0.2" 2024-01-16': 21,
            'java version "1.8.0_392"': 8,
            'openjdk version "25" 2025-09-16': 25,
            'openjdk version "26-ea" 2026-03-17': 26,
        }
        with tempfile.TemporaryDirectory() as name:
            folder = pathlib.Path(name)
            found = {version: build.java_release(java(folder, version, 0)) for version in printed}
            failing = build.java_release(java(folder, "Error: could not create the Java Virtual Machine.", 1))
            missing = build.java_release(str(folder / "missing" / "java"))
        self.assertEqual(found, printed)
        self.assertEqual([failing, missing], [0, 0])


class BuildTest(Machine):
    """The source sets compiled, by a stand-in for the Scala compiler, and the checks found among them."""

    def setUp(self) -> None:
        """Sets the machine up, with a stand-in for the Scala compiler, which exits with `status`."""
        super().setUp()
        self.status = 0
        self.commands: list[list[str]] = []
        self.out = self.root / "project" / "out" / "scala"
        self.enterContext(mock.patch.object(subprocess, "run", side_effect=self.run_compiler))

    def run_compiler(self, command: list[str], *, check: bool) -> subprocess.CompletedProcess[str]:
        """Stands in for the Scala compiler that `command` runs: writes into the folder of classes a class for each
        source, and exits with `status`. The command is kept as the compiler reads it, each source named in the file
        that its last argument gives after an `@` taking that argument's place, without its quotes."""
        listing = pathlib.Path(command[-1].removeprefix("@")).read_text().splitlines()
        sources = [str(pathlib.Path(line.strip('"'))) for line in listing]
        self.commands.append([*command[:-1], *sources])
        classes = pathlib.Path(command[command.index("-d") + 1])
        for source in sources:
            (classes / pathlib.Path(source).with_suffix(".class").name).write_bytes(b"")
        return finished(command, self.status, check)

    def source(self, path: str, time: int, text: str = "object A\n") -> pathlib.Path:
        """A file at `path` of the project's src/, holding `text`, last changed at `time`, in seconds since 1970."""
        file = written(self.root / "project" / "src" / path, text.encode())
        os.utime(file, (time, time))
        return file

    def built(self, tools: build.Toolchain = TOOLS) -> list[str]:
        """The source sets that a build compiles, by the names of their folders of classes."""
        start = len(self.commands)
        build.build(tools)
        return [pathlib.Path(command[command.index("-d") + 1]).name for command in self.commands[start:]]

    def classes(self, kind: str) -> list[str]:
        """The names of the classes in the folder of the source set `kind`."""
        return sorted(path.name for path in (self.out / kind).rglob("*") if path.is_file())

    def test_build(self) -> None:
        """A build compiles the main sources with the toolchain's compiler and build.sbt's options, every warning an
        error, then the test sources against the main classes, and gives the classpath that runs them. A source set
        is compiled again only when its sources, the Scala version or the options change, the test set also when the
        main set is compiled again."""
        main = self.source("main/scala/a/A.scala", 1000)
        other = self.source("main/scala/b/B.scala", 1000)
        test = self.source("test/scala/T.scala", 1000)
        classpath = build.build(TOOLS)
        self.assertEqual(classpath.split(os.pathsep), [str(self.out / "main"), str(self.out / "test"), "library.jar"])
        compiling = [TOOLS.java, "-cp", os.pathsep.join(TOOLS.compiler), "dotty.tools.dotc.Main", "-d"]
        options = ["-deprecation", "-release:25", "-Werror"]
        against = os.pathsep.join(["library.jar", str(self.out / "main")])
        expected = [
            [*compiling, str(self.out / "main"), "-classpath", "library.jar", *options, str(main), str(other)],
            [*compiling, str(self.out / "test"), "-classpath", against, *options, str(test)],
        ]
        self.assertEqual(self.commands, expected)
        self.assertEqual([self.classes("main"), self.classes("test")], [["A.class", "B.class"], ["T.class"]])
        self.assertEqual(self.built(), [])
        os.utime(test, (2000, 2000))
        self.assertEqual(self.built(), ["test"])
        os.utime(main, (3000, 3000))
        self.assertEqual(self.built(), ["main", "test"])
        newer = replace(TOOLS, scala="3.9.1")
        self.assertEqual(self.built(newer), ["main", "test"])
        self.assertEqual(self.built(replace(newer, options=["-deprecation"])), ["main", "test"])

    def test_libraries(self) -> None:
        """Both source sets are compiled against the jars of build.sbt's libraries, after the standard library's, and
        the classpath that runs them holds those jars too; both are compiled again when the libraries change."""
        main = self.source("main/scala/A.scala", 1000)
        test = self.source("test/scala/T.scala", 1000)
        tools = replace(TOOLS, libraries=["inspector.jar", "compiler.jar"])
        classpath = build.build(tools)
        jars = ["library.jar", "inspector.jar", "compiler.jar"]
        self.assertEqual(classpath.split(os.pathsep), [str(self.out / "main"), str(self.out / "test"), *jars])
        against = [command[command.index("-classpath") + 1].split(os.pathsep) for command in self.commands]
        self.assertEqual(against, [jars, [*jars, str(self.out / "main")]])
        self.assertEqual([command[-1] for command in self.commands], [str(main), str(test)])
        self.assertEqual(self.built(tools), [])
        self.assertEqual(self.built(), ["main", "test"])

    def test_cleared(self) -> None:
        """A source set is compiled into a folder emptied first, so that no class remains of a source since deleted,
        and a set without sources leaves no class. A compile that fails stops the build, naming the set. Sources then
        restored as they were are compiled again, the emptied folder not taken as up to date."""
        deleted = self.source("main/scala/a/A.scala", 1000)
        main = self.source("main/scala/b/B.scala", 2000)
        test = self.source("test/scala/T.scala", 1000)
        self.built()
        deleted.unlink()
        self.assertEqual(self.built(), ["main", "test"])
        self.assertEqual(self.classes("main"), ["B.class"])
        os.utime(main, (3000, 3000))
        self.status = 1
        with self.assertRaises(SystemExit) as stop:
            build.build(TOOLS)
        self.assertIn("main", str(stop.exception.code))
        self.status = 0
        os.utime(main, (2000, 2000))
        self.assertEqual(self.built(), ["main"])
        test.unlink()
        self.assertEqual([self.built(), self.built(), self.classes("test")], [[], [], []])
        self.source("test/scala/T.scala", 1000)
        self.assertEqual(self.built(), ["test"])

    def test_check_objects(self) -> None:
        """The checks are the objects whose names end with Check, at the top level of the Scala files of either
        source set, in any folder, each named with the package that its file declares, and given with the digest of
        its file; those of src/main/scala come first, each set in the order of its files' paths."""
        files = {
            "main/scala/Laws.scala": "object LawsCheck extends App\nobject LawsChecker\n",
            "main/scala/ouroboros/Scanner.scala": (
                "// The scanner.\npackage ouroboros\n\nobject Scanner\nobject ConventionsCheck:\n  object InnerCheck\n"
            ),
            "test/scala/ouroboros/Sync.scala": "package ouroboros.sync\n\nobject SyncCheck extends App\n",
            "test/scala/Notes.md": "object NotesCheck\n",
        }
        for path, text in files.items():
            self.source(path, 1000, text)
        texts = {name: hashlib.sha256(text.encode()).hexdigest() for name, text in files.items()}
        expected = {
            "LawsCheck": texts["main/scala/Laws.scala"],
            "ouroboros.ConventionsCheck": texts["main/scala/ouroboros/Scanner.scala"],
            "ouroboros.sync.SyncCheck": texts["test/scala/ouroboros/Sync.scala"],
        }
        self.assertEqual(list(build.check_objects().items()), list(expected.items()))


class MainTest(Machine):
    """The commands of build.py, stand-ins answering for its toolchain, its build, its fetch and the programs that it
    starts."""

    def setUp(self) -> None:
        """Sets the machine up, with a project whose files are those of `listed`, and with a clock, `seconds`, which
        each check that runs moves by a second. The file of each check has a digest that `sources` gives, else "0".
        Where both checks run, the first one ends after the second if `is_first_last`."""
        super().setUp()
        self.seconds = 0.0
        self.sources: dict[str, str] = {}
        self.listed = ["README.md", "LALIMA_ANSWER.md", "lalima/STATE.md"]
        for path in self.listed:
            self.change(path)
        build.OUT.mkdir(parents=True)
        self.enterContext(mock.patch.object(common, "listed_files", self.files))
        self.is_first_last = False

    def files(self, _root: pathlib.Path) -> list[str]:
        """Stands in for common.listed_files, in a folder that is no git repository."""
        return self.listed

    def change(self, path: str, text: str = "") -> None:
        """Writes `text` in the project's file at `path`."""
        written(self.root / "project" / path, text.encode())

    def commanded(self, argv: list[str], statuses: Mapping[str, int] | None = None) -> Outcome:
        """What build.py does given `argv`, where the toolchain chosen is TOOLS, the build gives the classpath
        "classes", the checks are CHECKS, a fetch exits with the status 7, the machine has 8 physical cores, and each
        program started exits with the status that `statuses` gives the main class that its command names, else 0. A
        program whose output build.py reads writes the last word of its command. The programs started are in the order
        of their commands, since the checks start at once."""
        exits = statuses or {}
        second_ended = threading.Event()

        def program(command: list[str], *, check: bool, **options: object) -> subprocess.CompletedProcess[str]:
            """Stands in for subprocess.run."""
            if self.is_first_last and command[-1] == CHECKS[0]:
                self.assertTrue(second_ended.wait(timeout=10))
            done = finished(command, next((exits[part] for part in command if part in exits), 0), check)
            if options.get("stdout") == subprocess.PIPE:
                done.stdout = f"{command[-1]} ran\n"
                self.seconds += 1
            if command[-1] == CHECKS[1]:
                second_ended.set()
            return done

        printed = io.StringIO()
        checks = {name: self.sources.get(name, "0") for name in CHECKS}
        with (
            mock.patch.object(build, "toolchain", return_value=TOOLS) as chosen,
            mock.patch.object(build, "build", return_value="classes") as built,
            mock.patch.object(build, "check_objects", return_value=checks),
            mock.patch.object(build, "time", types.SimpleNamespace(monotonic=lambda: self.seconds)),
            mock.patch.object(build, "fetch", return_value=7) as fetching,
            mock.patch.object(common, "physical_cores", return_value=8),
            mock.patch.object(subprocess, "run", side_effect=program) as run,
            contextlib.redirect_stdout(printed),
        ):
            try:
                status: object = build.main(argv)
            except SystemExit as stop:
                status = stop.code
        calls = sorted(run.call_args_list, key=lambda call: call.args[0])
        started = [Started(call.args[0], call.kwargs.get("cwd"), call.kwargs["env"]) for call in calls]
        settings = [call.args[0] for call in (*chosen.call_args_list, *fetching.call_args_list)]
        return Outcome(status, printed.getvalue(), started, built.call_args_list == [mock.call(TOOLS)], settings)

    def variables(self) -> dict[str, str]:
        """The environment of a program that build.py starts: build.py's own, with BUILD_PYTHON naming the Python
        that runs build.py."""
        return {"COURSIER_CACHE": str(self.root / "cache"), "BUILD_PYTHON": sys.executable}

    def test_build_alone(self) -> None:
        """Without a command, build.py builds the code with the toolchain of build.sbt's settings, starts nothing, and
        succeeds."""
        self.assertEqual(self.commanded([]), Outcome(0, "", [], True, [SETTINGS]))

    def test_check(self) -> None:
        """`check` runs the checks at once, each on the classes built, with a fourth of the programs' heap on 8 cores,
        in the repository's root. It prints each one's output in the checks' order, whichever ends first, then names
        the checks that fail, and fails if one does."""
        self.is_first_last = True
        options = ["-XX:MaxRAMPercentage=15", *TOOLS.check_options, *build.UTF8, "-cp", "classes"]
        started = [Started([TOOLS.java, *options, name], build.ROOT, self.variables()) for name in CHECKS]
        outputs = "".join(f"{name} ran\n" for name in CHECKS)
        failing = self.commanded(["check"], {"shapes.BCheck": 1})
        failed = outputs + "failed: shapes.BCheck\n"
        self.assertEqual(failing, Outcome(1, failed, started, True, [SETTINGS]))
        self.assertEqual(self.commanded(["check"]), Outcome(0, outputs, started, True, [SETTINGS]))

    def checks_run(self, statuses: Mapping[str, int] | None = None) -> list[str]:
        """The checks that `check` runs, each exiting with the status that `statuses` gives it, else 0."""
        return [started.command[-1] for started in self.commanded(["check"], statuses).started]

    def test_passed_before(self) -> None:
        """A check that passed is not run again, as a line says, while the files that it may read stay the same; a
        shared check always is. The texts that the last steps of a turn rewrite do not count. A file changed or added
        has every check run again, and so has another toolchain."""
        self.assertEqual([self.checks_run(), self.checks_run()], [CHECKS, CHECKS[:1]])
        said = "ouroboros.ACheck ran\nbuild.py: checks that passed before on the same files, not run again: 1\n"
        self.assertEqual(self.commanded(["check"]).printed, said)
        self.change("LALIMA_ANSWER.md", "changed")
        self.change("lalima/STATE.md", "changed")
        self.assertEqual(self.checks_run(), CHECKS[:1])
        self.change("README.md", "changed")
        self.assertEqual([self.checks_run(), self.checks_run()], [CHECKS, CHECKS[:1]])
        self.change("added.txt")
        self.listed.append("added.txt")
        self.assertEqual([self.checks_run(), self.checks_run()], [CHECKS, CHECKS[:1]])
        with mock.patch.dict(globals(), TOOLS=replace(TOOLS, scala="3.9.1")):
            self.assertEqual(self.checks_run(), CHECKS)

    def test_not_recorded(self) -> None:
        """A check that failed is run again, and so is one that ran while a file changed, whose pass may be of the
        file as it was or as it became."""
        failing = {CHECKS[1]: 1}
        self.assertEqual([self.checks_run(failing), self.checks_run(failing), self.checks_run()], [CHECKS] * 3)
        self.assertEqual(self.checks_run(), CHECKS[:1])
        self.change("README.md", "first")
        digests = [build.state_digest(TOOLS), "changed"]
        with mock.patch.object(build, "state_digest", side_effect=digests):
            self.assertEqual(self.checks_run(), CHECKS)
        self.assertEqual(self.checks_run(), CHECKS)

    def test_failed_while_changed(self) -> None:
        """A check that failed while a file changed has no pass left, so that it runs whatever the time."""
        self.assertEqual(self.checks_run(), CHECKS)
        self.change("README.md", "first")
        with mock.patch.object(build, "state_digest", side_effect=[build.state_digest(TOOLS), "changed"]):
            self.assertEqual(self.checks_run({CHECKS[1]: 1}), CHECKS)
        with mock.patch.object(build, "LIMIT", 0.0):
            self.assertEqual(self.checks_run(), CHECKS)

    def test_limit(self) -> None:
        """Once the limit has passed, no check starts that passed before the files changed, as a line says. The next
        run starts with those that passed longest ago, so that each runs in turn. A run on the same files starts none
        of those left, unless it is asked for all."""
        own = [f"shapes.{letter}Check" for letter in "BCDEF"]
        shared = CHECKS[:1]
        with (
            mock.patch.dict(globals(), CHECKS=[*shared, *own]),
            mock.patch.object(build, "LIMIT", 3.0),
            mock.patch.object(build, "checks_at_once", return_value=1),
        ):
            self.assertEqual(self.checks_run(), [*shared, *own])
            for turn, expected in enumerate(([0, 1], [2, 3], [0, 4], [1, 2])):
                self.change("README.md", str(turn))
                self.assertEqual(self.checks_run(), [*shared, *(own[i] for i in expected)], turn)
            passed = "build.py: checks that passed before on the same files, not run again: 2\n"
            left = "build.py: checks left to later runs, which passed before the files changed: 3\n"
            self.assertEqual(self.commanded(["check"]).printed, f"{shared[0]} ran\n{passed}{left}")
            whole = [started.command[-1] for started in self.commanded(["check", "--all"]).started]
            self.assertEqual(whole, [*shared, own[0], own[3], own[4]])
            self.assertEqual(self.checks_run(), shared)

    def test_needed(self) -> None:
        """Whatever the time, a check runs that has no pass on record: a new one, one whose own file changed, and one
        that failed when it last ran, on the same files too. A record of an earlier form holds no pass."""
        names = [*CHECKS, "shapes.CCheck", "shapes.DCheck"]
        with mock.patch.object(build, "LIMIT", 0.0):
            self.assertEqual(self.checks_run(), CHECKS)
            with mock.patch.dict(globals(), CHECKS=names):
                self.assertEqual(self.checks_run({"shapes.DCheck": 1}), [names[0], *names[2:]])
                self.assertEqual(self.checks_run(), [names[0], names[3]])
                self.sources["shapes.CCheck"] = "1"
                self.change("README.md", "changed")
                self.assertEqual(self.checks_run(), [names[0], names[2]])
                state = build.state_digest(TOOLS)
                (build.OUT / "passed").write_text("".join(f"{line}\n" for line in [state, *names]))
                self.assertEqual(self.checks_run(), names)

    def test_at_once(self) -> None:
        """As many checks run at once as have, each, as many physical cores as the last option on processors gives
        Java, and at least one; the programs that run at once share 60 % of the memory."""
        two, one = "-XX:ActiveProcessorCount=2", "-XX:ActiveProcessorCount=1"
        for cores, checks in ((1, 1), (2, 1), (3, 1), (8, 4), (16, 8)):
            with mock.patch.object(common, "physical_cores", return_value=cores):
                self.assertEqual(build.checks_at_once([two, "-Xss8m"]), checks)
                self.assertEqual(build.checks_at_once([two, one]), cores)
        shares = ["-XX:MaxRAMPercentage=60", "-XX:MaxRAMPercentage=15", "-XX:MaxRAMPercentage=7.5"]
        self.assertEqual([build.heap(programs) for programs in (1, 4, 8)], shares)

    def test_run(self) -> None:
        """`run` runs the object that it names, with the arguments that follow, if any, in the current folder, and
        exits with its status. A program started, here or by `check`, finds in BUILD_PYTHON the Python that runs
        build.py, beside the variables of build.py's environment."""
        for arguments in ([], ["x", "--y"]):
            outcome = self.commanded(["run", "app.Main", *arguments], {"app.Main": 3})
            command = [TOOLS.java, "-XX:MaxRAMPercentage=60", "-cp", "classes", "app.Main", *arguments]
            self.assertEqual(outcome, Outcome(3, "", [Started(command, None, self.variables())], True, [SETTINGS]))

    def test_fetch_and_usage(self) -> None:
        """`fetch` fetches for build.sbt's settings, without building, and exits with the fetch's status; `run`
        without an object, and any other command, print the usage, which is build.py's docstring, and exit with the
        status 2, before anything is built or fetched."""
        self.assertEqual(self.commanded(["fetch"]), Outcome(7, "", [], False, [SETTINGS]))
        for argv in (["run"], ["checks"], ["fetch", "now"]):
            self.assertEqual(self.commanded(argv), Outcome(2, f"{build.__doc__}\n", [], False, []), argv)


if __name__ == "__main__":
    unittest.main()
