"""Check that a patch cannot skip a regression, rewrite tests or leave its package."""

import io
import json
import tarfile

import pytest

from debugbench import runner
from debugbench.context import Index
from debugbench.data import ROOT, catalog, fingerprint, unpack
from debugbench.edits import Rejected, code_file, materialize, plan
from debugbench.runner import Result, decode, verdict


@pytest.fixture
def tree(tmp_path):
    base = tmp_path / "source"
    folder = base / "youtube_dl"
    folder.mkdir(parents=True)
    (folder / "utils.py").write_text("def one():\n    return two()\n\ndef two():\n    return 2\n")
    return base


def edit(old="return 2", new="return 3"):
    return [{"path": "youtube_dl/utils.py", "old": old, "new": new}]


def test_catalog_is_pinned():
    cases = catalog()
    assert len({c.id for c in cases}) == len(cases) == 48
    assert {c.package for c in cases} == {"tqdm", "pysnooper", "youtube_dl"}
    assert all(c.buggy != c.fixed and c.tests and not c.test_file.startswith("/") for c in cases)
    hashes = json.loads((ROOT / "data/trees.json").read_text())
    assert {sha for c in cases for sha in [c.buggy, c.fixed]} == set(hashes)
    assert all(len(key) == 40 and len(value) == 64 for key, value in hashes.items())


def test_no_archive_traversal(tmp_path):
    path = tmp_path / "test.tgz"
    with tarfile.open(path, "w:gz") as stream:
        item = tarfile.TarInfo("top/../../outside")
        item.size = 1
        stream.addfile(item, io.BytesIO(b"x"))
    with pytest.raises(ValueError, match="Bad archive"):
        fingerprint(path)
    with pytest.raises(ValueError, match="Invalid path"):
        unpack(path, tmp_path / "unpacked")


@pytest.mark.parametrize(
    "path",
    [
        "../other.py",
        "/tmp/x.py",
        "youtube_dl/../file.py",
        "test/test_utils.py",
        "youtube_dl/conftest.py",
        "youtube_dl/tests/e.py",
        "setup.py",
        "youtube_dl/t.py;echo",
        "youtube_dl/.env",
        "youtube_dl/a\\b.py",
    ],
)
def test_edit_denied(tree, path):
    with pytest.raises(Rejected):
        code_file(tree, "youtube_dl", path)


def test_no_symlinks(tree):
    (tree / "youtube_dl/link.py").symlink_to(tree / "youtube_dl/utils.py")
    with pytest.raises(Rejected):
        code_file(tree, "youtube_dl", "youtube_dl/link.py")


def test_file_copy_is_independent(tree, tmp_path):
    changes, diff = plan(tree, "youtube_dl", edit())
    assert "+    return 3" in diff
    candidate = materialize(tree, tmp_path / "patched", changes)
    assert "return 2" in (tree / "youtube_dl/utils.py").read_text()
    assert "return 3" in (candidate / "youtube_dl/utils.py").read_text()


@pytest.mark.parametrize(
    ("old", "new"), [("", ""), ("no", "x"), ("return", "x"), ("return 2", "if :"), ("def", "def")]
)
def test_bad_anchors_or_syntax(tree, old, new):
    with pytest.raises(ValueError):
        plan(tree, "youtube_dl", edit(old, new))


def test_size_cap(tree):
    with pytest.raises(Rejected):
        plan(tree, "youtube_dl", edit(new="pass\n" * 105))


def test_call_graph_from_log(tree):
    index = Index(tree, "youtube_dl")
    ctx = index.describe("youtube_dl/utils.py:2: in one")
    assert "one calls two" in ctx and "def two()" in ctx
    assert "utils.py:4" in index.search("def two")
    assert index.read("youtube_dl/utils.py", 4, 1) == "def two():"


def test_regression_including_missing_or_skipped():
    case = catalog()[0]
    target = case.tests[0]
    before = Result({target: "failed", "keeper": "passed", "old": "failed"}, {})
    for status in ("failed", "skipped", None):
        results = {target: "passed"}
        if status:
            results["keeper"] = status
        assert verdict(case, before, Result(results, {}))["status"] == "regression"
    assert (
        verdict(case, before, Result({**before.outcomes, target: "passed"}, {}))["status"]
        == "fixed"
    )
    assert verdict(case, before, before)["status"] == "target_failed"


def test_both_targets_required():
    case = next(c for c in catalog() if len(c.tests) > 1)
    result = Result({case.tests[0]: "passed", case.tests[1]: "failed"}, {})
    assert verdict(case, result, result)["status"] == "target_failed"


def test_fail_closed_on_unusable_reports():
    with pytest.raises(RuntimeError):
        decode(0, "no report")
    for outcomes in ({}, {"a": "error"}, {"a": "failed"}):
        with pytest.raises(RuntimeError):
            decode(0, "\nDB_REPORT " + json.dumps(dict(status=0, outcomes=outcomes)))


def test_sandbox_arguments(tree):
    cmd = runner.docker_command("name", tree, ["one"], True)
    assert {
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--user=65534:65534",
        "--security-opt=no-new-privileges",
        "--pids-limit=96",
    } <= set(cmd)
    assert "docker.sock" not in repr(cmd) and "API_KEY" not in repr(cmd)
    assert cmd[-1] == "one" and ",readonly" in repr(cmd)


@pytest.mark.docker
def test_docker_with_real_case(tmp_path):
    from debugbench.data import prepare

    runner.check_docker()
    case = catalog()[0]
    buggy, fixed = prepare(case, tmp_path)
    before, after, row = runner.controls(case, buggy, fixed)
    assert row["status"] == "eligible"
    assert verdict(case, before, after)["status"] == "fixed"
    assert "(Pdb)" in runner.run(buggy, case.tests, debug=True).debug
    changes = {"youtube_dl/utils.py": (fixed / "youtube_dl/utils.py").read_text()}
    candidate = materialize(buggy, tmp_path / "candidate", changes)
    assert verdict(case, before, runner.run(candidate, case.suite(buggy)))["status"] == "fixed"
