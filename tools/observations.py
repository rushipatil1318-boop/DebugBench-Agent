"""Capture read-only observations from the buggy revision in Docker."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from debugbench import runner
from debugbench.data import ROOT, catalog
from debugbench.experiment import write_json
from tools.azure_run import reproduce
from tools.collect import read


def capture(case):
    control = read(ROOT / "site/ollama.json")["controls"][case.id]
    with TemporaryDirectory() as temp:
        result = reproduce(case, Path(temp), control, ROOT / "runs/controls")
        if not result:
            return
        _, before, index = result
        tests = runner.run(index.tree, case.tests)
        debug = runner.run(index.tree, case.tests, debug=True)
        if tests.outcomes != debug.outcomes:
            raise RuntimeError(f"Different debugger result for {case.id}")
        write_json(
            ROOT / "runs/observations" / f"{case.id}.json",
            dict(
                failure=before.failures(case),
                outcomes=tests.outcomes,
                errors=tests.errors,
                debug=debug.debug,
            ),
        )


if __name__ == "__main__":
    print(runner.check_docker())
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(capture, catalog()))
    print("All controls match the published run")
