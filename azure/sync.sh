#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
bash azure/connect.sh 'cloud-init status --wait && mkdir -p ~/DebugBench-Agent'
# Only source, public evidence, docs and lock files belong in the upload.
tar --exclude='__pycache__' --exclude='*.pyc' -czf - \
    debugbench data sandbox extensions/c tools tests pyproject.toml Makefile \
    requirements.txt requirements-dev.txt requirements-lock.txt README.md docs \
    THIRD_PARTY.md START-HERE-MR.md evidence/README.md evidence/*.json evidence/docker site \
    | bash azure/connect.sh 'tar -xzf - -C ~/DebugBench-Agent'
bash azure/connect.sh 'set -eu
cd ~/DebugBench-Agent
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-lock.txt
.venv/bin/python -m tools.evidence
docker build -t debugbench-tests:py38 sandbox
.venv/bin/python -m debugbench controls --limit 1 --out runs/azure-check'
echo "SSH with bash azure/connect.sh. See docs/azure.md for the model and experiment commands."
