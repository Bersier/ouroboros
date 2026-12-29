"""Builds and checks the Scala code offline, with the Scala version and the compiler's options of
build.sbt and the libraries of the .sbt files at the root, the compiler's jars and the libraries' from
the coursier cache, and a JDK as recent as the options' release. The same file serves every Scala
project that receives it from Ouroboros.

    py -3.15 -m ouroboros.build                compile src/main/scala and src/test/scala
    py -3.15 -m ouroboros.build check          compile, then run every *Check object of src/main/scala
                                               and src/test/scala, ouroboros.ConventionsCheck included,
                                               several at once, each one's output printed whole,
                                               but for those that passed before on the same files
    py -3.15 -m ouroboros.build run MAIN ARGS  compile, then run the object MAIN with ARGS
    py -3.15 -m ouroboros.build fetch          download what the build needs and the machine lacks

It runs from the repository's root, the folder above this file's, as every shared tool does.

`py -3.15` is the Windows launcher's Python; elsewhere, `python3` takes its place.

A library is declared in a .sbt file at the root as sbt reads it, `"group" %% "name" % "version"`,
or with `%` for a Java library, and its version may be `scalaVersion.value`, as for the TASTy
inspector, published with the compiler. The project's libraries are in build.sbt, and those of
Ouroboros's shared checks in checks.sbt, a shared file. Each library, with the libraries that its
POM file names, is on the classpath of both source sets and of the programs that `check` and `run`
start.

Classes go to out/scala/. Only `fetch` downloads. It puts build.sbt's exact Scala version and the
libraries, with the jars they depend on, in the coursier cache, from Maven Central and the Scala
nightlies' repository, each file checked against its published SHA-1; and on Linux, when no JDK of the
options' release is at hand, it unpacks Adoptium's newest into ~/.jdks, checked against its
published SHA-256. The other commands download nothing: when build.sbt's exact Scala version is
not in the cache, the newest cached build of the same version is used, and a notice says so; a
jar missing altogether is an error. The cache is COURSIER_CACHE if set, else coursier's default
on the system. The JDK is BUILD_JDK if set, else the newest one in ~/.jdks that the release
allows, else the `java` on PATH.

`check` has each check's Java use two processors, and so runs one check for every two physical
cores. A project may give Java other options for its checks in build.sbt, as sbt reads them:

    Test / javaOptions ++= Seq("-XX:ActiveProcessorCount=1", "-XX:TieredStopAtLevel=1"),

The first of these has each check use one processor, so that twice as many run at once. The second
has Java compile with C1 alone, the quicker of its two just-in-time compilers. This suits many
checks that each run a lot of code for less than a minute, where the work of the other one, C2,
costs more than it saves. It slows down a check that spends its time in a few loops.

A check that passed is not run again while no file that it may read has changed, as when a turn's
commit repeats the checks that `turn.py check` ran (AGENTS.core.md §1). The files compared are
those that git tracks or would track, but for the texts that the last steps of a turn rewrite,
`UNREAD` below, which a project's own check may therefore not read. The Scala version, the
options, the libraries and the JDK count too. The shared checks, those of the package `ouroboros`,
read those texts and are always run. The passes are recorded in out/scala/passed, and once that
file is deleted, every check is run again.

A program that `check` or `run` starts finds, in the environment variable BUILD_PYTHON, the Python
that runs this file, with which it can run a project's Python tools, as ouroboros.Sync does.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import pathlib
import platform
import re
import subprocess
import sys
import tarfile
import typing
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from ouroboros import common

ROOT = pathlib.Path(__file__).resolve().parent.parent
SOURCES = {"main": ROOT / "src" / "main" / "scala", "test": ROOT / "src" / "test" / "scala"}
OUT = ROOT / "out" / "scala"
# each repository's directory in the cache, and the addresses that serve it, mirrors after the first
REPOS = {
    "https/repo1.maven.org/maven2": (
        "https://repo1.maven.org/maven2",
        "https://repo.maven.apache.org/maven2",
        "https://maven-central.storage-download.googleapis.com/maven2",
    ),
    "https/repo.scala-lang.org/artifactory/maven-nightlies": (
        "https://repo.scala-lang.org/artifactory/maven-nightlies",
    ),
}


@dataclass(frozen=True, slots=True)
class Module:
    """A library as Maven names it: its `group`, its `artifact`, and its `version`."""

    group: str
    artifact: str
    version: str


@dataclass(frozen=True, slots=True)
class Settings:
    """The settings that a build uses, read from the .sbt files at the root."""

    version: str
    """The Scala version that build.sbt declares."""
    options: list[str]
    """The options that build.sbt gives the compiler, in its order."""
    libraries: list[Module]
    """The libraries that every .sbt file at the root declares, those that they depend on left out."""
    check_options: list[str]
    """The options that build.sbt gives Java for the checks, by `Test / javaOptions`, in its order."""

    @property
    def release(self) -> int:
        """The Java release that the options' `-release:N` names, else 17."""
        return next((int(o.split(":")[1]) for o in self.options if o.startswith("-release:")), 17)


def settings() -> Settings:
    """The build's settings, read from the .sbt files at the root as they are when a command runs, in the order of
    their names, as sbt reads them."""
    text = (ROOT / "build.sbt").read_text()
    version = common.SCALA_VERSION.search(text)
    options = listed(text, "scalacOptions")
    if not version or options is None:
        sys.exit("build.sbt: no scalaVersion or scalacOptions found")
    declared = "\n".join(file.read_text() for file in sorted(ROOT.glob("*.sbt")))
    libraries = [
        Module(m.group(1), common.artifact(m), m.group(4) or version.group(2))
        for m in common.LIBRARY.finditer(declared)
    ]
    return Settings(version.group(2), options, libraries, listed(text, r"Test\s*/\s*javaOptions") or [])


def listed(text: str, setting: str) -> list[str] | None:
    """The strings that the build.sbt `text` adds to the setting whose name the pattern `setting` matches, as
    `setting ++= Seq("a", "b")`; None if it adds none so."""
    found = re.search(rf"{setting}\s*\+\+=\s*Seq\((.*?)\)", text, re.DOTALL)
    return re.findall(r'"([^"]+)"', found.group(1)) if found else None


def cache() -> pathlib.Path:
    """COURSIER_CACHE if set, else coursier's default cache on this system."""
    env = os.environ.get("COURSIER_CACHE")
    if env:
        return pathlib.Path(env)
    if sys.platform == "win32":
        return pathlib.Path(os.environ["LOCALAPPDATA"]) / "Coursier" / "cache" / "v1"
    if sys.platform == "darwin":
        return pathlib.Path.home() / "Library" / "Caches" / "Coursier" / "v1"
    xdg = os.environ.get("XDG_CACHE_HOME")
    return (pathlib.Path(xdg) if xdg else pathlib.Path.home() / ".cache") / "coursier" / "v1"


def relative(group: str, artifact: str, version: str, ext: str) -> str:
    """The path of an artifact's file within a repository."""
    return f"{group.replace('.', '/')}/{artifact}/{version}/{artifact}-{version}.{ext}"


def located(group: str, artifact: str, version: str, ext: str) -> pathlib.Path | None:
    """The artifact's file in the cache, if there."""
    for repo in REPOS:
        f = cache() / repo / relative(group, artifact, version, ext)
        if f.is_file():
            return f
    return None


def download(url: str) -> bytes | None:
    """The file at `url`, or None where the server has none; any other failure raises. The answer that comes with an
    HTTP error is closed unread, since it holds its connection open."""
    request = urllib.request.Request(url, headers={"User-Agent": "scala-build"})
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            return response.read()
    except urllib.error.HTTPError as e:
        e.close()
        if e.code == 404:
            return None
        raise


def fetched(group: str, artifact: str, version: str, ext: str) -> pathlib.Path | None:
    """The artifact's file in the cache, downloaded into it first where the cache lacks it and a
    repository has it, the download checked against its published SHA-1."""
    found = located(group, artifact, version, ext)
    if found is not None:
        return found
    path = relative(group, artifact, version, ext)
    for repo, addresses in REPOS.items():
        for address in addresses:
            try:
                data = download(f"{address}/{path}")
                published = None if data is None else download(f"{address}/{path}.sha1")
            except (urllib.error.URLError, OSError) as e:
                print(f"build.py: {address}: {e}", file=sys.stderr)
                continue
            if data is None:
                break
            if published is None or hashlib.sha1(data).hexdigest() != published.decode().split()[0].lower():
                sys.exit(f"{address}/{path}: its SHA-1 is not the published one")
            target = cache() / repo / path
            target.parent.mkdir(parents=True, exist_ok=True)
            common.write_through(target, data)
            print(f"build.py: fetched {path} from {address}", file=sys.stderr)
            return target
    return None


def cached_version(version: str) -> str:
    """The version itself if its compiler is cached, else the newest cached build of the same
    version (a nightly of another day). A build of the version is named by the version, up to any
    "-bin-" in it, alone or followed by a hyphen, so that 3.10.10 is no build of 3.10.1."""
    if located("org.scala-lang", "scala3-compiler_3", version, "jar"):
        return version
    base = version.split("-bin-", maxsplit=1)[0]
    found = sorted(
        d.name
        for repo in REPOS
        for d in (cache() / repo / "org/scala-lang/scala3-compiler_3").glob(f"{base}*")
        if (d.name == base or d.name.startswith(f"{base}-"))
        and located("org.scala-lang", "scala3-compiler_3", d.name, "jar")
    )
    if not found:
        sys.exit(f"no Scala {base} compiler in the cache {cache()}: `build.py fetch` downloads {version}")
    print(f"build.py: build.sbt names Scala {version}; using the cached {found[-1]}", file=sys.stderr)
    return found[-1]


def jars(
    group: str,
    artifact: str,
    version: str,
    locate: typing.Callable[[str, str, str, str], pathlib.Path | None],
    seen: set[str] | None = None,
) -> list[str]:
    """The jar and its compile-scope dependencies, from their POM files, each file found by `locate`; `seen` holds
    the modules already listed, by their Maven names, as `group:artifact`."""
    seen = set[str]() if seen is None else seen
    if f"{group}:{artifact}" in seen:
        return []
    seen.add(f"{group}:{artifact}")
    jar = locate(group, artifact, version, "jar")
    if jar is None:
        sys.exit(f"no jar of {group}:{artifact}:{version} in the cache {cache()}: `build.py fetch` downloads it")
    out = [str(jar)]
    pom = locate(group, artifact, version, "pom")
    if pom is not None:
        ns = {"m": "http://maven.apache.org/POM/4.0.0"}
        for dep in ET.parse(pom).getroot().findall("m:dependencies/m:dependency", ns):

            def field(name: str, dep: ET.Element = dep) -> str:
                e = dep.find(f"m:{name}", ns)
                return "" if e is None or e.text is None else e.text.strip()

            if field("scope") in ("test", "provided") or field("optional") == "true":
                continue
            if "${" in field("version") or not field("version"):
                continue
            out += jars(field("groupId"), field("artifactId"), field("version"), locate, seen)
    return out


def jdk(release: int) -> str:
    """The java executable of a JDK at least as recent as `release`."""
    env = os.environ.get("BUILD_JDK")
    if env:
        return str(pathlib.Path(env) / "bin" / "java")
    candidates: list[tuple[tuple[int, ...], pathlib.Path]] = []
    for d in (pathlib.Path.home() / ".jdks").glob("*"):
        m = re.search(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?", d.name)
        runnable = any((d / "bin" / name).is_file() for name in ("java", "java.exe"))
        if m and int(m.group(1)) >= release and runnable:
            candidates.append((tuple(int(g or 0) for g in m.groups()), d))
    if candidates:
        return str(max(candidates)[1] / "bin" / "java")
    return "java"


def java_release(java: str) -> int:
    """The release of the JDK whose java executable is `java`, 0 if it does not run."""
    try:
        done = subprocess.run([java, "-version"], capture_output=True, text=True, check=False)
    except OSError:
        return 0
    m = re.search(r'version "(\d+)(?:\.(\d+))?', done.stderr)
    if not m:
        return 0
    return int(m.group(2) or 0) if m.group(1) == "1" else int(m.group(1))


def fetch_jdk(release: int) -> None:
    """Unpacks Adoptium's newest JDK of `release` into ~/.jdks, on Linux, unless BUILD_JDK, a JDK in
    ~/.jdks or the `java` on PATH is that recent."""
    if jdk(release) != "java" or java_release("java") >= release:
        return
    machine = {"x86_64": "x64", "amd64": "x64", "aarch64": "aarch64"}.get(platform.machine().lower())
    if not sys.platform.startswith("linux") or machine is None:
        sys.exit(f"no JDK {release} or newer here: install one into ~/.jdks, or set BUILD_JDK to one")
    query = (
        f"https://api.adoptium.net/v3/assets/latest/{release}/hotspot"
        f"?architecture={machine}&image_type=jdk&os=linux&vendor=eclipse"
    )
    assets = json.loads(download(query) or b"[]")
    if not assets:
        sys.exit(f"Adoptium offers no JDK {release} for Linux on {machine}")
    package = assets[0]["binary"]["package"]
    data = download(package["link"])
    if data is None or hashlib.sha256(data).hexdigest() != package["checksum"]:
        sys.exit(f"{package['link']}: its SHA-256 is not the published one")
    unpack(data, package["name"])


def unpack(data: bytes, name: str) -> None:
    """Unpacks into ~/.jdks the gzipped tar archive `data`, named `name`, refusing it whole if an entry would land
    outside that folder."""
    home = pathlib.Path.home() / ".jdks"
    home.mkdir(exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for member in archive.getmembers():
            if member.name.startswith("/") or ".." in pathlib.PurePosixPath(member.name).parts:
                sys.exit(f"{name}: an entry outside its folder, {member.name}")
        archive.extractall(home)
    print(f"build.py: unpacked {name} into {home}", file=sys.stderr)


def fetch(sbt: Settings) -> int:
    """Downloads a JDK of the release, the Scala version and the libraries of the build's settings `sbt`,
    where the machine lacks them."""
    fetch_jdk(sbt.release)
    jars("org.scala-lang", "scala3-compiler_3", sbt.version, fetched)
    jars("org.scala-lang", "scala3-library_3", sbt.version, fetched)
    for module in sbt.libraries:
        jars(module.group, module.artifact, module.version, fetched)
    print(f"build.py: Scala {sbt.version} and its libraries are in the cache {cache()}", file=sys.stderr)
    return 0


def classpath(*parts: object) -> str:
    return os.pathsep.join(str(p) for p in parts)


def sources(kind: str) -> list[pathlib.Path]:
    return sorted(SOURCES[kind].rglob("*.scala"))


def heap(programs: int) -> str:
    """The option by which each of `programs` programs that run at once has its share of 60 % of the machine's memory
    as its heap. Together, they have about 38 GB on Director's 64, within the 48 GB that programs may use there, and
    stay within a cloud container's memory too."""
    return f"-XX:MaxRAMPercentage={60 / programs:g}"


PROCESSORS = "-XX:ActiveProcessorCount="
"""The option, followed by a number, by which Java runs as on a machine of that many processors: it sets how many
threads compile the program and free its memory."""


def checks_at_once(options: Sequence[str]) -> int:
    """How many checks run at once, at least one, where Java gets the `options`, the last of which to give a number of
    processors holds: as many as have that number of physical cores each, so that the checks together use about as many
    threads as the machine has physical cores (CONVENTIONS.md, "Runs")."""
    each = [int(option.removeprefix(PROCESSORS)) for option in options if option.startswith(PROCESSORS)][-1]
    return max(1, common.physical_cores() // each)


@dataclass(frozen=True, slots=True)
class Toolchain:
    """What a build compiles and runs with."""

    scala: str
    """The Scala version used, the declared one or the newest cached build of the same version."""
    options: list[str]
    """The compiler's options."""
    java: str
    """The java executable."""
    compiler: list[str]
    """The compiler's jars, by their paths."""
    library: list[str]
    """The standard library's jars."""
    libraries: list[str]
    """The jars of the build's libraries, those of the standard library left out."""
    check_options: list[str]
    """The options that Java gets for the checks, two processors each unless a later one says otherwise."""


def toolchain(sbt: Settings) -> Toolchain:
    """The toolchain at hand for the build's settings `sbt`, from the cache and the JDKs found."""
    scala = cached_version(sbt.version)
    library = jars("org.scala-lang", "scala3-library_3", scala, located)
    libraries = [jar for m in sbt.libraries for jar in jars(m.group, m.artifact, m.version, located)]
    return Toolchain(
        scala=scala,
        options=sbt.options,
        java=jdk(sbt.release),
        compiler=jars("org.scala-lang", "scala3-compiler_3", scala, located),
        library=library,
        libraries=[jar for jar in dict.fromkeys(libraries) if jar not in library],
        check_options=[f"{PROCESSORS}2", *sbt.check_options],
    )


def compile_kind(tools: Toolchain, kind: str, extra: list[str], salt: str = "") -> str:
    """Compile one source set into out/scala/KIND, unless neither its sources nor
    `salt`, the key of what it depends on, changed since. Returns its key. A source set
    without files leaves no classes, so that none of a file since moved or deleted remains."""
    files = sources(kind)
    dest = OUT / kind
    stamp = OUT / f"{kind}.stamp"
    newest = max((f.stat().st_mtime for f in files), default=0.0)
    key = f"{tools.scala} {' '.join(tools.options)} {len(files)} {newest} {' '.join(extra)} [{salt}]"
    if files and stamp.is_file() and stamp.read_text() == key:
        return key
    empty(dest)
    stamp.unlink(missing_ok=True)
    if not files:
        return key
    run_compiler(tools, kind, dest, extra, files)
    common.write_through(stamp, key.encode())
    return key


def empty(folder: pathlib.Path) -> None:
    """Makes the `folder` if it is missing, and deletes every file under it."""
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.rglob("*"):
        if old.is_file():
            old.unlink()


def run_compiler(tools: Toolchain, kind: str, dest: pathlib.Path, extra: list[str], files: list[pathlib.Path]) -> None:
    """Compiles the source set `kind`, whose sources are `files`, into `dest`, with the classpath `extra` beside the
    library, every warning an error; a failed compile stops the build, naming the set. The compiler reads the names of
    the sources from a file beside `dest`, which it takes as `@FILE`, since Windows limits a command to 32,767
    characters, fewer than a few hundred paths may have."""
    listing = OUT / f"{kind}.sources"
    common.write_through(listing, "".join(f'"{file.as_posix()}"\n' for file in files).encode())
    cmd = [
        tools.java,
        "-cp",
        classpath(*tools.compiler),
        "dotty.tools.dotc.Main",
        "-d",
        str(dest),
        "-classpath",
        classpath(*tools.library, *extra),
        *tools.options,
        "-Werror",
        f"@{listing}",
    ]
    if subprocess.run(cmd, check=False).returncode != 0:
        sys.exit(f"compiling {kind} failed")


def build(tools: Toolchain) -> str:
    """Compile both source sets, each against the build's libraries; return the classpath that runs them."""
    main_key = compile_kind(tools, "main", tools.libraries)
    compile_kind(tools, "test", [*tools.libraries, str(OUT / "main")], main_key)
    return classpath(OUT / "main", OUT / "test", *tools.library, *tools.libraries)


def check_objects() -> list[str]:
    """The fully qualified names of the top-level *Check objects, read from both source sets:
    the shared checks, such as ouroboros.ConventionsCheck, are in src/main/scala, and the
    project's checks of its own code in src/test/scala."""
    names: list[str] = []
    for f in sources("main") + sources("test"):
        text = f.read_text()
        package = re.search(r"^package\s+([\w.]+)", text, re.M)
        prefix = package.group(1) + "." if package else ""
        names += [prefix + name for name in re.findall(r"^object\s+(\w+Check)\b", text, re.M)]
    return names


UTF8 = ("-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8")
"""The options by which a Java program writes both of its streams in UTF-8 where they are read by another program, as
the checks' are, rather than in the encoding of Windows."""


def environment() -> dict[str, str]:
    """The environment of the programs that `check` and `run` start: this one's, without git's variables that name a
    repository (common.GIT_LOCATIONS), since those programs run git in other repositories, and with BUILD_PYTHON
    naming the Python that runs this file."""
    return {**common.without_git_locations(os.environ), "BUILD_PYTHON": sys.executable}


def failed_checks(java: Sequence[str], names: Sequence[str], env: Mapping[str, str], at_once: int) -> list[str]:
    """The checks among `names` that fail, each run by the command `java` followed by its name, `at_once` of them at
    once. Each one's output is printed whole, in the order of `names`, both of its streams in one."""

    def run(name: str) -> subprocess.CompletedProcess[str]:
        """Runs the check `name` to its end, keeping its output."""
        return subprocess.run(
            [*java, name],
            cwd=ROOT,
            env=env,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
        )

    failed: list[str] = []
    with ThreadPoolExecutor(at_once) as pool:
        for name, done in zip(names, pool.map(run, names), strict=True):
            print(done.stdout, end="", flush=True)
            if done.returncode != 0:
                failed.append(name)
    return failed


UNREAD = (f"{common.AGENT_FOLDER}/", "proposals/", "DIRECTOR_ANSWER.md", common.ANSWER, "open-questions.md")
"""The files and the folders of the texts that the last steps of a turn rewrite, which only the shared checks read."""


def state_digest(tools: Toolchain) -> str:
    """A digest of all that decides whether a project's own check passes: the toolchain, and each file that git tracks
    or would track, by its path and its contents, but for those of UNREAD."""
    digest = hashlib.sha256(repr(tools).encode())
    for path in common.listed_files(ROOT):
        if not path.startswith(UNREAD):
            digest.update(f"\0{path}\0{hashlib.sha256((ROOT / path).read_bytes()).hexdigest()}".encode())
    return digest.hexdigest()


def passed_before(digest: str) -> set[str]:
    """The checks that out/scala/passed records as passed on the files and the toolchain of `digest`."""
    record = OUT / "passed"
    lines = record.read_text().splitlines() if record.is_file() else []
    return set(lines[1:]) if lines[:1] == [digest] else set()


def check(tools: Toolchain, env: Mapping[str, str]) -> int:
    """Builds the code, runs its checks but for those that passed before, and records those that pass, unless a file
    changed meanwhile. Returns the exit status, 1 if a check fails."""
    digest = state_digest(tools)
    cp = build(tools)
    names = check_objects()
    skipped = {name for name in passed_before(digest) & set(names) if not name.startswith("ouroboros.")}
    wanted = [name for name in names if name not in skipped]
    at_once = checks_at_once(tools.check_options)
    failed = failed_checks([tools.java, heap(at_once), *tools.check_options, *UTF8, "-cp", cp], wanted, env, at_once)
    if skipped:
        print(f"build.py: checks that passed before on the same files, not run again: {len(skipped)}")
    if failed:
        print("failed: " + ", ".join(failed))
    if state_digest(tools) == digest:
        passed = [name for name in names if name not in failed]
        common.write_through(OUT / "passed", "".join(f"{line}\n" for line in [digest, *passed]).encode())
    return 1 if failed else 0


def main(argv: list[str]) -> int:
    """Runs the command that `argv` gives: a build, `fetch`, `check`, or `run`. Any other command, or `run` without
    its main class, prints the usage, the module's docstring, with the status 2, before anything is built."""
    if argv not in ([], ["fetch"], ["check"]) and not (argv[:1] == ["run"] and len(argv) >= 2):
        print(__doc__)
        return 2
    sbt = settings()
    if argv == ["fetch"]:
        return fetch(sbt)
    tools = toolchain(sbt)
    if argv == ["check"]:
        return check(tools, environment())
    cp = build(tools)
    if not argv:
        return 0
    return subprocess.run([tools.java, heap(1), "-cp", cp, *argv[1:]], env=environment(), check=False).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
