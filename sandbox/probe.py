"""Run pytest under Python 3.8 and return the test IDs, failures and optional debugger output."""

import io
import json
import os
import pdb
import sys
import traceback

import pytest

sys.path.insert(0, os.getcwd())


class Recorder:
    def __init__(self):
        self.outcomes = {}
        self.errors = {}
        self.debug = ""

    def pytest_runtest_logreport(self, report):
        node = report.nodeid
        if report.failed:
            self.outcomes[node] = "failed" if report.when == "call" else "error"
            self.errors[node] = str(report.longrepr)[-4600:]
        elif report.skipped:
            self.outcomes[node] = "skipped"
        elif report.when == "call":
            self.outcomes[node] = "passed"

    def pytest_exception_interact(self, node, call, report):
        if not os.getenv("DB_PDB") or self.debug or report.when != "call":
            return
        # The command list is fixed. The model never gets a debugger prompt.
        # A fixed command list lets us inspect the failure without an interactive shell.
        stream = io.StringIO()
        debug = pdb.Pdb(
            stdin=io.StringIO("where\nargs\np sorted(locals())\nquit\n"),
            stdout=stream,
            readrc=False,
        )
        try:
            debug.reset()
            debug.interaction(None, call.excinfo.value.__traceback__)
        except Exception:
            traceback.print_exc(file=stream)
        self.debug = stream.getvalue()[-3200:]


if __name__ == "__main__":
    rec = Recorder()
    options = [
        "-q",
        "--tb=short",
        "--disable-warnings",
        "-p",
        "no:cacheprovider",
        "-o",
        "addopts=",
        "--color=no",
        *sys.argv[1:],
    ]
    status = pytest.main(options, plugins=[rec])
    print(
        "\nDB_REPORT "
        + json.dumps(
            dict(outcomes=rec.outcomes, errors=rec.errors, debug=rec.debug, status=int(status))
        ),
        flush=True,
    )
    sys.exit(status)
