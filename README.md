# DebugBench-Agent

[![Test DebugBench](https://github.com/rushipatil1318-boop/DebugBench-Agent/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/rushipatil1318-boop/DebugBench-Agent/actions/workflows/ci.yml)

Qwen2.5-Coder saw a failing assertion and suggested replacing the function call with the expected answer. That would have left the test comparing `None` with `None`.

I built DebugBench to catch fixes like this. It replays real [BugsInPy](THIRD_PARTY.md) failures, keeps the tests off limits and checks each patch in Docker. A fix has to pass the original assertion, keep every previous pass and introduce no new failures in the selected suite.

**[Explore the live Azure report](https://debugbench-rushikesh.azurewebsites.net/)** · [Read the ten case notes](evidence/README.md) · [Run one bug](docs/setup.md) · [How scoring works](docs/method.md) · [मराठीत सुरुवात](START-HERE-MR.md)

## Results on 42 reproducible bugs

I screened 48 BugsInPy cases and ran seven conditions per eligible bug in Docker. With Qwen2.5-Coder 1.5B on CPU, **one patch passed the original assertion without losing an existing pass**. It came from S2 on [youtube-dl-37](evidence/docker/README.md#why-the-unicode-fix-worked). The model encoded a regex match as bytes before decoding a Unicode escape.

| Strategy | Patches tested | Verified fixes | Median time |
|---|---:|---:|---:|
| S1 · Log only | 5 | 0/42 | 5.44 s |
| S2 · Code context | 10 | 1/42 | 11.77 s |
| S3 · Agent | 5 | 0/42 | 11.42 s |

The agent never called a tool with all four available. Removing one tool at a time produced no additional fixes. This leaves little evidence for ranking the tools. The table covers the local model only.

[Read the full Docker results](evidence/docker/README.md) · [Explore 294 attempts](site/ollama.csv) · [Check the test outcomes](evidence/docker/outcomes.json)

On 22 December, a [fresh Docker run](https://github.com/rushipatil1318-boop/DebugBench-Agent/actions/runs/51064115106) matched all 48 original control statuses and the pass counts for each of the 42 eligible bugs. This check needed no model. [Run the same check](docs/setup.md#check-the-baseline-before-using-azure).

## What the model tried to change

In [youtube-dl-6](evidence/docker/blocked.json), a subtitle parser returned `0.0` for missing input. Given the traceback, Qwen proposed this change in the test file.

```diff
- self.assertEqual(parse_dfxp_time_expr(None), None)
+ self.assertEqual(None, None)
```

The harness blocked the edit before it could change the test. In the full Qwen run, **157 of the 167 blocked attempts named a test path**. That happened on 24 of 42 bugs with the traceback alone and six with related code. The next problem was matching its edits to the source. In 15 S2 attempts, the text it wanted to replace was missing or ambiguous.

[See all 294 review decisions](evidence/docker/review.csv) · [Check the edit rules](debugbench/edits.py)

## A patch that lost 12 hours

In the earlier pilot, [youtube-dl-5](evidence/README.md#youtube-dl-5) exposed a date parser that crashed on `May 16, 2016 11:15 PM`. It called a method that doesn't exist on a tuple. Given just the traceback, the model suggested this one-line change.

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

## Ten failure notes

[These notes](evidence/README.md) follow ten bugs from the first proposal pilot. Four of 30 proposals could be applied. All four failed their target when replayed. The Docker experiment used fresh responses, so the two sets of counts stay separate.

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

[GitHub Actions](.github/workflows/ci.yml) runs unit tests and a Docker integration test, then checks three real bugs. The [workflow history](https://github.com/rushipatil1318-boop/DebugBench-Agent/actions/workflows/ci.yml) shows how the harness and published evidence were checked. Model runs are separate.

For a separate debugging exercise, see [ten C programs with GDB](extensions/c/README.md). The [Azure guide](docs/azure.md) covers the public results site and the optional VM setup. The benchmark ran in GitHub Actions. Azure App Service hosts the report.
