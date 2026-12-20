# DebugBench-Agent

[![Test DebugBench](https://github.com/rushipatil1318-boop/DebugBench-Agent/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/rushipatil1318-boop/DebugBench-Agent/actions/workflows/ci.yml)

**When an AI patch makes an error disappear, did it actually fix the bug?**

I built DebugBench to find out. It’s a Python test harness that replays real failures from [BugsInPy](THIRD_PARTY.md), checks the model’s patch and tracks what happens to every test that used to pass.

**[Explore the live Azure report](https://debugbench-rushikesh.azurewebsites.net/)** · [Read the ten case notes](evidence/README.md) · [Run one bug](docs/setup.md) · [How scoring works](docs/method.md) · [मराठीत सुरुवात](START-HERE-MR.md)

## Results on 42 reproducible bugs

I screened 48 BugsInPy cases and ran seven conditions per eligible bug in Docker. With Qwen2.5-Coder 1.5B on CPU, **one patch passed the original assertion without losing an existing pass**. It came from S2 on [youtube-dl-37](evidence/docker/README.md#why-the-unicode-fix-worked). The model encoded a regex match as bytes before decoding a Unicode escape.

| Strategy | Patches tested | Verified fixes | Median time |
|---|---:|---:|---:|
| S1 · Log only | 5 | 0/42 | 5.44 s |
| S2 · Code context | 10 | 1/42 | 11.77 s |
| S3 · Agent | 5 | 0/42 | 11.42 s |

The agent never called a tool with all four available. Removing one tool at a time produced no additional fixes. With a single model and one success, there is too little evidence to recommend a strategy.

[Read the full Docker results](evidence/docker/README.md) · [Explore 294 attempts](site/ollama.csv) · [Check the test outcomes](evidence/docker/outcomes.json)

## A patch that lost 12 hours

In [youtube-dl-5](evidence/README.md#youtube-dl-5), a date parser crashed on `May 16, 2016 11:15 PM`. It called a method that doesn't exist on a tuple. Given just the traceback, the model suggested this one-line change.

```diff
-        return calendar.timegm(timetuple.timetuple())
+        return calendar.timegm(timetuple)
```

The parser now returned a timestamp, but it treated **11:15 PM as 11:15 AM**. All 80 previously passing tests still passed. The original failing test caught the mistake.

| Code under test | Result for the same input | Tests passing |
|---|---|---:|
| Original code | `AttributeError` | 80 |
| Model patch | `1463397300` · 12 hours early | 80 |
| Upstream fix | `1463440500` · correct | 81 |

That’s why the [scoring function](debugbench/runner.py) checks the original assertion as well as regressions. A skipped or missing test that used to pass also counts as a regression.

## Earlier pilot on ten bugs

I checked 48 bugs from youtube-dl, tqdm and PySnooper. **42 reproduced** in the test environment. I picked ten of those and gave the same ten to Qwen2.5-Coder 1.5B through Ollama on a CPU, once per strategy.

| Strategy | What the model could use | Edits that applied | Verified fixes |
|---|---|---:|---:|
| S1 · Log only | Failing test and traceback | 2/10 | 0/10 |
| S2 · Code context | S1 plus related functions and likely calls from Python’s syntax tree | 1/10 | 0/10 |
| S3 · Agent | S1 plus tools to read, search, rerun tests and inspect a failure with pdb | 1/10 | 0/10 |

Of 30 proposals, **14 tried to change tests** and 12 were invalid. I reviewed and replayed the four remaining edits in a separate Python environment. All four still failed the original test. Three of the four came from the same [subtitle bug](evidence/README.md#youtube-dl-16).

![Outcomes for ten bugs per strategy and median time to produce an edit](evidence/pilot.png)

The agent chose to answer immediately on all ten bugs. In a [follow-up run](evidence/README.md#did-the-agent-use-its-tools), I required it to investigate first. The harness blocked nine of ten reads because eight targeted tests and one targeted a dependency. I’d next check whether showing the production file paths helps the model find the right code.

This earlier pilot measured patch proposals. The full Docker evaluation above used fresh model responses. A hosted model comparison is still pending.

## Reproduce one failure

With Python 3.12 and Docker running, try this from the repository root on Linux, macOS or WSL2. The first run downloads two source snapshots. You don't need a model or API key.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-lock.txt
python -m debugbench controls --cases youtube-dl-5 --out runs/first
```

Open `runs/first/report.html`. **Eligible** means the test caught the bug and passed on the upstream fix. To try the model yourself, follow the [Ollama setup](docs/setup.md#run-locally-with-ollama).

## Where to look in the code

| Question | Start here |
|---|---|
| How does each attempt get the same failing test? | [Source snapshots](debugbench/data.py) and [experiment loop](debugbench/experiment.py) |
| How does the agent decide what to inspect? | [Model turns](debugbench/agent.py), [AST search](debugbench/context.py) and [MCP tools](debugbench/tools.py) |
| What prevents the model from rewriting the test? | [Edit validation](debugbench/edits.py) and [policy tests](tests/test_harness.py) |
| How do I compare time, tokens, cost and tool use? | [Report generator](debugbench/report.py), [attempt history](site/ollama.csv) and [paired comparison](tools/compare.py) |

[GitHub Actions](.github/workflows/ci.yml) runs unit tests and a Docker integration test, then checks three real bugs. The [Docker report build](https://github.com/rushipatil1318-boop/DebugBench-Agent/actions/runs/50680388334) passed 43 tests and reproduced all three cases. CI checks the harness and the published evidence. Model performance is measured separately.

For a separate debugging exercise, see [ten C programs with GDB](extensions/c/README.md). The [Azure guide](docs/azure.md) covers the public results site and the optional VM setup. The benchmark ran in GitHub Actions. Azure App Service hosts the report.
