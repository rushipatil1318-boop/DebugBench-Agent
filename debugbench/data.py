"""Reconstruct BugsInPy checkouts without running the projects' setup scripts."""

import hashlib
import json
import re
import shutil
import tarfile
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache" / "sources"
PACKAGES = {"youtube-dl": "youtube_dl", "tqdm": "tqdm", "PySnooper": "pysnooper"}


@dataclass(frozen=True)
class Case:
    id: str
    repo: str
    buggy: str
    fixed: str
    tests: list[str]
    original_python: str

    @property
    def package(self):
        return PACKAGES[self.id.rsplit("-", 1)[0]]

    @property
    def test_file(self):
        return self.tests[0].split("::")[0]

    def suite(self, tree):
        # Include nearby regression tests that can run with networking disabled.
        files = [self.test_file]
        if self.package == "youtube_dl":
            files += [f"test/test_{name}.py" for name in ("utils", "jsinterp", "InfoExtractor")]
        elif self.id == "tqdm-7":
            files.append("tqdm/tests/tests_tqdm.py")
        return list(dict.fromkeys(f for f in files if (tree / f).is_file()))


def catalog():
    source = json.loads((ROOT / "data/cases.json").read_text())
    return [Case(**item) for item in source["cases"]]


def fingerprint(archive):
    """Hash file names and bytes independently of gzip settings and archive timestamps."""
    entries = {}
    total = 0
    with tarfile.open(archive, "r:gz") as bundle:
        for item in bundle:
            if not item.isfile():
                continue
            path = PurePosixPath(item.name)
            total += item.size
            if (
                path.is_absolute()
                or ".." in path.parts
                or len(path.parts) < 2
                or "\\" in item.name
                or total > 100_000_000
                or item.name in entries
            ):
                raise ValueError(f"Bad archive entry: {item.name}")
            entries[item.name] = hashlib.sha256(bundle.extractfile(item).read()).hexdigest()
    if not entries:
        raise ValueError("Empty archive")
    return hashlib.sha256(json.dumps(entries, sort_keys=True).encode()).hexdigest()


def source(repo, sha, cache=CACHE):
    if not re.fullmatch(r"[a-zA-Z0-9._-]+/[a-zA-Z0-9._-]+", repo) or not re.fullmatch(
        "[0-9a-f]{40}", sha
    ):
        raise ValueError("Invalid source reference")
    cache.mkdir(exist_ok=True, parents=True)
    file = cache / f"{sha}.tar.gz"
    expected = json.loads((ROOT / "data/trees.json").read_text())[sha]
    if not file.exists():
        url = f"https://codeload.github.com/{repo}/tar.gz/{sha}"
        for attempt in range(3):
            temp = None
            try:
                with NamedTemporaryFile(dir=cache, delete=False) as tmp:
                    temp = Path(tmp.name)
                    with urllib.request.urlopen(url, timeout=60) as stream:
                        data = stream.read(20_000_001)
                        if len(data) > 20_000_000:
                            raise ValueError("Archive too large")
                        tmp.write(data)
                if fingerprint(temp) != expected:
                    raise ValueError(f"Source digest mismatch for {sha}")
                temp.replace(file)
                return file
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(2**attempt)
            finally:
                if temp is not None:
                    temp.unlink(missing_ok=True)
    if fingerprint(file) != expected:
        raise ValueError(f"Corrupt cache file: {file}")
    return file


def unpack(archive, dest):
    # Only ordinary files are copied. Links, devices and ownership never cross over.
    dest.mkdir(parents=True, exist_ok=False)
    with tarfile.open(archive, "r:gz") as bundle:
        for item in bundle:
            if not item.isfile():
                continue
            path = PurePosixPath(item.name)
            if path.is_absolute() or ".." in path.parts or "\\" in item.name:
                raise ValueError("Invalid path")
            out = dest.joinpath(*path.parts[1:])
            out.parent.mkdir(exist_ok=True, parents=True)
            with out.open("xb") as target:
                shutil.copyfileobj(bundle.extractfile(item), target)


def prepare(case, base):
    """Give the original and fixed revisions the same regression test."""
    buggy, fixed = base / "buggy", base / "fixed"
    for folder, sha in [(buggy, case.buggy), (fixed, case.fixed)]:
        unpack(source(case.repo, sha), folder)
    # The newer regression test is the only file taken from the fixed tree.
    dest = buggy / case.test_file
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(fixed / case.test_file, dest)
    return buggy, fixed
