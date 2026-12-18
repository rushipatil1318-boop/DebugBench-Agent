PYTHON ?= python
.PHONY: setup test controls sample benchmark evidence c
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
