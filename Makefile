PYTHON ?= python
.PHONY: setup test controls sample benchmark evidence c replay
setup:
	$(PYTHON) -m pip install -r requirements-lock.txt
test:
	$(PYTHON) -m pytest -q -m "not docker"
controls:
	$(PYTHON) -m debugbench controls
sample:
	$(PYTHON) -m debugbench run --cases sample --steps 3 --out runs/sample
# This target sends requests to a paid API. Use sample for a local run.
benchmark:
	$(PYTHON) -m debugbench run --models ollama api --allow-api --ablations --steps 6 --out runs/full
evidence:
	$(PYTHON) -m tools.evidence
c:
	$(PYTHON) extensions/c/run.py --symbols

# Verify the archived proposals in Docker without sending anything to a model.
replay:
	$(PYTHON) -m tools.score_batch evidence/azure/proposals.json "$$(cat evidence/batch.sha256)"
	$(PYTHON) -m tools.collect runs/azure --out runs/export/azure
	$(PYTHON) -m tools.compare runs/azure
