"""Rebuild the candidate list from an unpacked, pinned BugsInPy snapshot."""

import json
import re
import sys
from pathlib import Path

REVISION = "11c5f1eea954a42132cfd06bf257766a7963e0fd"
SAMPLE = {
    "youtube-dl": [n for n in range(1, 39) if n not in (14, 36)],
    "tqdm": list(range(1, 10)),
    "PySnooper": [1, 2, 3],
}


def fields(file):
    return dict(re.findall(r'(\w+)\s*=\s*"([^"]+)"', file.read_text(encoding="utf-8-sig")))


def collect(root):
    for project, ids in SAMPLE.items():
        folder = root / "projects" / project
        repo = fields(folder / "project.info")["github_url"].split("github.com/")[1]
        for number in ids:
            case = folder / "bugs" / str(number)
            meta = fields(case / "bug.info")
            tests = []
            for line in (case / "run_test.sh").read_text().splitlines():
                if not line.strip():
                    continue
                if "unittest -q " in line:
                    for selector in line.split("-q ")[1].split():
                        module, cls, method = selector.rsplit(".", 2)
                        tests.append(module.replace(".", "/") + ".py::" + cls + "::" + method)
                else:
                    tests.append(line.split()[-1])
            assert all(t.split("::")[0] == meta["test_file"] for t in tests)
            yield dict(
                id=f"{project}-{number}",
                repo=repo,
                buggy=meta["buggy_commit_id"],
                fixed=meta["fixed_commit_id"],
                tests=tests,
                original_python=meta["python_version"],
            )


if __name__ == "__main__":
    print(json.dumps({"revision": REVISION, "cases": list(collect(Path(sys.argv[1])))}, indent=2))
