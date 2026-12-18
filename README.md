# DebugBench-Agent

**Can a small coding model fix a real bug without breaking a passing test?**

A debugging benchmark for Python that compares a traceback, static code context and an agent with tools. It keeps reproduction failures, rejected edits, execution errors and successful repairs separate. You can inspect every attempted edit and see what the original tests did.

**[Pilot report](evidence/DebugBench-Pilot.html)** · [Quick start](docs/setup.md) · [Experiment design](docs/method.md) · [Azure deployment](docs/azure.md) · [मराठी मार्गदर्शक](START-HERE-MR.md)

Download and open the HTML report locally. It works offline and includes ten case reviews.

## What happened in the pilot

Of 48 pinned BugsInPy cases, **42 reproduced** on Python 3.8.20. The target failed on the buggy checkout and passed on the upstream fixed checkout. The three projects contributed 35 youtube-dl cases, six tqdm cases and one PySnooper case. The other six cases remain visible in the [screening records](evidence/controls.json).

The pilot used the same ten eligible cases for each condition, running Qwen2.5-Coder 1.5B on a CPU through Ollama. Four proposals matched the source and produced valid Python. Each of those four one-line changes was reviewed and replayed individually in a separate local Python environment. **All four still failed the target.** The automated Docker evaluation, larger-model comparison and hosted API experiment remain to be run.

| Condition | Attempts | Blocked test edits | Invalid edits | Applied | Verified repairs | Median proposal time |
|---|---:|---:|---:|---:|---:|---:|
| S1 · Traceback only | 10 | 6 | 2 | 2 | 0 | 2.85 s |
| S2 · AST context | 10 | 2 | 7 | 1 | 0 | 10.33 s |
| S3 · Optional MCP tools | 10 | 6 | 3 | 1 | 0 | 3.87 s |

![Observed edit outcomes and proposal times](evidence/pilot.png)

The most useful example was youtube-dl-5. The suggested patch removed a call to a nonexistent tuple method. The exception disappeared. The timestamp came back **43,200 seconds early** because the PM adjustment was still missing. Checking for a clean process exit or a changed exception would miss that distinction.

S3 made zero tool calls when left to choose. A separate [guided run](evidence/guided.json) required a tool on the first turn and produced 20 calls across ten bugs. Nine reads requested protected test files. No guided proposal applied. In a separate three-case [tool-removal check](evidence/ablations.csv), the only applicable proposal added a type annotation. The original assertion still failed. These small samples cannot rank tools or models.

## Try it

Use Python 3.12 and Docker on Linux, macOS or WSL2. Start with a control that needs no API key or model.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-lock.txt
python -m pytest -q -m "not docker"
python -m debugbench controls --cases youtube-dl-1 --out runs/first
```

With a local Ollama service, run a small repair experiment.

```bash
ollama pull qwen2.5-coder:1.5b
python -m debugbench run --cases sample --steps 3 --out runs/sample
```

After [configuring the API and spending limits](docs/setup.md), `make benchmark` runs both backends, all three strategies and four S3 tool removals over the panel. This command can incur API fees. The CLI defaults to local inference. To regenerate only the public pilot report, use `python -m tools.evidence`.

## How the parts fit

| Component | Responsibility |
|---|---|
| [Dataset loader](debugbench/data.py) | Verify source trees at pinned commits and copy the fixed revision's regression test into the buggy checkout. |
| [Test runner](debugbench/runner.py) | Run controls and candidate tests in separate containers. Compare individual test IDs, including newly skipped tests. |
| [Context builder](debugbench/context.py) | Find enclosing functions and likely callers and callees from Python syntax trees. |
| [Agent](debugbench/agent.py) and [MCP tools](debugbench/tools.py) | Limit turns, expose a restricted tool list, log observations and remove one tool per ablation. |
| [Edit policy](debugbench/edits.py) | Only accept unique replacements in existing production files. Generate a reviewable diff. |
| [Report](debugbench/report.py) | Write CSV, a PNG chart and a filterable HTML report. Pair ablations by bug and model. |
| [C extension](extensions/c/README.md) | Compile ten IntroClass submissions and check real black-box inputs with optional GDB diagnostics. |

## Boundaries

The offline panel covers selected test modules. Passing the panel cannot prove semantic correctness or full-project compatibility. Static call relationships are approximate. Public bugs may have been seen during training. The pilot used one small model on ten cases with partially overlapping CPU workloads. Cost and speed comparisons need a fresh, controlled run.

The [CI workflow](.github/workflows/ci.yml) includes unit tests and a Docker integration check. Local validation passed 40 non-Docker tests. Docker was unavailable during the pilot. The [Azure scripts](azure/deploy.sh) passed syntax and offline plan checks. They have not been tested against a live subscription.

[Data sources and attribution](THIRD_PARTY.md) · [Per-attempt CSV](evidence/pilot.csv) · [Model responses and replay results](evidence/proposals.json) · [Failure analysis](evidence/reviews.json)
