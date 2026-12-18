"""Run the same tests before and after a patch, then compare individual outcomes."""

import json
import os
import shutil
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from .data import ROOT

IMAGE = "debugbench-tests:py38"
TIMEOUT = 100
OUTPUT_LIMIT = 2_000_000


@dataclass
class Result:
    outcomes: dict[str, str]
    errors: dict[str, str]
    debug: str = ""

    def passed(self):
        return {node for node, status in self.outcomes.items() if status == "passed"}

    def failures(self, case):
        return "\n".join(
            f"{test}\n{self.errors[test]}" for test in case.tests if test in self.errors
        )[:7500]


def check_docker():
    if not shutil.which("docker"):
        raise RuntimeError("Docker is required to evaluate model edits. See docs/setup.md.")
    subprocess.run(["docker", "info"], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["docker", "build", "-t", IMAGE, str(ROOT / "sandbox")], check=True)
    return subprocess.check_output(
        ["docker", "image", "inspect", "-f", "{{.Id}}", IMAGE], text=True
    ).strip()


def docker_command(name, tree, tests, debug):
    cmd = [
        "docker",
        "run",
        "--rm",
        "--name",
        name,
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=96",
        "--cpus=2",
        "--memory=1g",
        "--memory-swap=1g",
        "--user=65534:65534",
        "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=160m,mode=1777",
        "--mount",
        f"type=bind,src={tree.resolve()},dst=/src,readonly",
        "-w",
        "/src",
    ]
    if debug:
        cmd.extend(["-e", "DB_PDB=1"])
    return [*cmd, IMAGE, *tests]


def execute(command, cwd, env, container=None):
    """Stream instead of accepting an unbounded log from a candidate."""
    with subprocess.Popen(
        command,
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    ) as proc:
        output = bytearray()

        def drain():
            while chunk := proc.stdout.read(65536):
                output.extend(chunk)
                if len(output) > OUTPUT_LIMIT:
                    proc.kill()
                    break

        reader = threading.Thread(target=drain, daemon=True)
        reader.start()
        try:
            proc.wait(timeout=TIMEOUT)
        except subprocess.TimeoutExpired as exc:
            proc.kill()
            raise RuntimeError("Test time limit reached") from exc
        finally:
            reader.join(2)
            if container and (proc.returncode is None or proc.returncode < 0):
                subprocess.run(["docker", "rm", "-f", container], timeout=15, capture_output=True)
        if len(output) > OUTPUT_LIMIT:
            raise RuntimeError("Test log exceeded limit")
        return decode(proc.returncode, output.decode("utf-8", "replace"))


def decode(code, log):
    body, sep, payload = log.rpartition("\nDB_REPORT ")
    if not sep or code not in (0, 1):
        raise RuntimeError(f"Test runner exited {code}: {(body or log)[-1000:]}")
    data = json.loads(payload)
    if not isinstance(data, dict) or not isinstance(data.get("outcomes"), dict):
        raise RuntimeError("Invalid test report")
    outcomes = data["outcomes"]
    if (
        not outcomes
        or data["status"] != code
        or any(v not in {"passed", "failed", "skipped"} for v in outcomes.values())
        or bool(code) != ("failed" in outcomes.values())
    ):
        raise RuntimeError(f"Unusable or incomplete test report: {body[-700:]}")
    return Result(outcomes, data["errors"], data["debug"])


def run(tree, tests, debug=False):
    if not tests:
        raise ValueError("No test selection")
    # A restrictive host umask must not hide source from the unprivileged container.
    tree.chmod(0o755)
    for path in tree.rglob("*"):
        path.chmod(0o755 if path.is_dir() else 0o644)
    name = "db-" + uuid.uuid4().hex
    return execute(docker_command(name, tree, tests, debug), ROOT, None, name)


def trusted_probe(tree, tests, python, debug=False):
    """Only for the two verified upstream snapshots, never for a candidate."""
    env = {
        "HOME": str(tree.parent),
        "PATH": os.defpath,
        "PYTHONHASHSEED": "0",
        "TZ": "UTC",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "LANG": "C.UTF-8",
    }
    if debug:
        env["DB_PDB"] = "1"
    command = [str(Path(python).absolute()), "-B", str(ROOT / "sandbox/probe.py"), *tests]
    return execute(command, tree, env)


def controls(case, buggy, fixed, python=None):
    start = time.monotonic()
    probe = run if not python else lambda tree, tests: trusted_probe(tree, tests, python)
    suite = case.suite(buggy)
    if not suite or case.test_file not in suite:
        raise RuntimeError("Test module missing")
    before = probe(buggy, suite)
    after = probe(fixed, suite)
    missing = set(case.tests) - before.outcomes.keys()
    if missing:
        raise RuntimeError(f"Missing target tests: {sorted(missing)}")
    if not any(before.outcomes[t] == "failed" for t in case.tests):
        reason = "unreproduced"
    elif not set(case.tests) <= after.passed():
        reason = "reference_failed"
    elif not before.passed() - set(case.tests):
        reason = "no_regression_coverage"
    else:
        reason = "eligible"
    return (
        before,
        after,
        dict(
            case=case.id,
            status=reason,
            suite=suite,
            buggy_pass=len(before.passed()),
            fixed_pass=len(after.passed()),
            target_buggy=[before.outcomes[t] for t in case.tests],
            target_fixed=[after.outcomes.get(t, "missing") for t in case.tests],
            reference_regressions=sorted(before.passed() - after.passed()),
            elapsed_s=round(time.monotonic() - start, 3),
        ),
    )


def verdict(case, before, result):
    # A new pass can hide a lost one in the total. Compare test IDs instead.
    lost = sorted(before.passed() - result.passed())
    target = set(case.tests) <= result.passed()
    new_failures = sorted(
        k
        for k, v in result.outcomes.items()
        if v == "failed" and before.outcomes.get(k) != "failed"
    )
    if not target:
        status = "target_failed"
    elif lost or new_failures:
        status = "regression"
    else:
        status = "fixed"
    return dict(status=status, lost_tests=lost, new_failures=new_failures, target_pass=target)
