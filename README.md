# DebugBench-Agent

[![Test DebugBench](https://github.com/rushipatil1318-boop/DebugBench-Agent/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/rushipatil1318-boop/DebugBench-Agent/actions/workflows/ci.yml)

**If a model is shown more code, does it fix more real bugs?** I tested this on 42 of them. GPT-4.1 mini fixed **3 with only the traceback, 7 with related code and 2 with optional tools**. The small local model, Qwen2.5-Coder 1.5B, fixed just one, with related code. I also expected the models to use the tools. In the main agent run, neither of them called one.

[Explore the live Azure report](https://debugbench-rushikesh.azurewebsites.net/) · [Compare the models](site/paired_models.csv) · [Read ten failure notes](evidence/README.md)

A patch can look right and still be wrong, so I built DebugBench to run model patches against real [BugsInPy](THIRD_PARTY.md) tests. Before asking a model for anything, it runs the buggy code and the developer’s own fix. I count a bug as fixed only if the failing tests now pass, the tests that passed before still pass, and nothing new breaks in the selected suite.

## Results on 42 reproducible bugs

I started with 48 bugs and had to drop six: five gave unusable test reports and one already passed. Each model then tried every remaining bug once with each of three strategies and four variations of the agent. The [Docker controls](https://github.com/rushipatil1318-boop/DebugBench-Agent/actions/runs/51064115106) matched across runs.

| What the model saw | GPT-4.1 mini | Qwen 1.5B | Azure median | Local median | Azure cost |
|---|---:|---:|---:|---:|---:|
| S1 · Traceback | 3/42 | 0/42 | 4.21 s | 5.44 s | $0.0108 |
| S2 · Related code | 7/42 | 1/42 | 6.90 s | 11.77 s | $0.0242 |
| S3 · Optional tools | 2/42 | 0/42 | 4.29 s | 11.42 s | $0.0166 |

Each cost covers 42 attempts. The **588 attempts** include four more conditions that remove one tool at a time. Estimated Azure token cost was **$0.1154 for the 294 scored attempts** and **$0.1954 overall**, including an initial check and a batch that had to be repeated. Timings include verification but exclude time between jobs. Local compute and electricity were outside the cost comparison.

[Azure results and accounting](evidence/azure/README.md) · [Ollama results](evidence/docker/README.md) · [Scoring method](docs/method.md) · [Azure CSV](site/azure.csv) · [Ollama CSV](site/ollama.csv)

## Why the surrounding code helped

In [youtube-dl-29](evidence/azure/youtube-dl-29.diff), an unrecognized date produced the string `"None"`. The test expected the Python value `None`. With the function in view, GPT-4.1 mini spotted the conversion at the very end.

```diff
-    return compat_str(upload_date)
+    return None if upload_date is None else compat_str(upload_date)
```

[All 64 previous passes held](evidence/azure/youtube-dl-29.json), and the failing date test passed too. More context didn't always help. On `youtube-dl-33` the traceback-only patch passed, while the context-based edit was invalid. Please read these numbers with care: each is a single run, and 35 of the 42 bugs come from youtube-dl.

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

In the hosted run GPT-4.1 mini [took the first nine fields of the tuple](evidence/azure/youtube-dl-5.diff). That change produced the same 12-hour error. That’s why the [scoring function](debugbench/runner.py) checks the original assertion as well as regressions. A skipped or missing test that used to pass also counts as a regression.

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

To recheck the archived GPT-4.1 mini patches without a model key, run `make replay` from a fresh checkout. [Replay instructions](docs/setup.md#replay-the-published-azure-patches-without-an-api-key).

Open `runs/first/report.html`. **Eligible** means the test caught the bug and passed on the upstream fix. To try the model yourself, follow the [Ollama setup](docs/setup.md#run-locally-with-ollama).

## Where to look in the code

| Question | Start here |
|---|---|
| How does each attempt get the same failing test? | [Source snapshots](debugbench/data.py) and [experiment loop](debugbench/experiment.py) |
| How does the agent decide what to inspect? | [Model turns](debugbench/agent.py), [AST search](debugbench/context.py) and [MCP tools](debugbench/tools.py) |
| What prevents the model from rewriting the test? | [Edit validation](debugbench/edits.py) and [policy tests](tests/test_harness.py) |
| How do I compare time, tokens, cost and tool use? | [Report generator](debugbench/report.py), [attempt history](site/ollama.csv) and [paired comparison](tools/compare.py) |

[GitHub Actions](.github/workflows/ci.yml) runs unit tests and a Docker integration test, then checks three real bugs. The [workflow history](https://github.com/rushipatil1318-boop/DebugBench-Agent/actions/workflows/ci.yml) shows how the harness and published evidence were checked. Model runs are separate.

For a separate debugging exercise, see [ten C programs with GDB](extensions/c/README.md). The [Azure guide](docs/azure.md) covers the public results site and the optional VM setup. Azure OpenAI generated the hosted responses. GitHub Actions ran the Docker checks and local model. Azure App Service hosts the static report.
