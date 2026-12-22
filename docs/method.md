# How DebugBench decides whether a patch worked

A model can change an exception into a wrong answer. It can also make the failing test pass by breaking something else. I keep three questions separate when I read a run.

1. **Can I reproduce the bug?** Run the same tests on the original code and the upstream fix.
2. **Can I apply the edit?** Check the proposed files, exact text and resulting Python syntax.
3. **Did the edit fix the bug?** Rerun the tests on a fresh copy. Compare individual test IDs, including the ones that used to pass.

[Walk through an example](../evidence/README.md#youtube-dl-5) · [Run the experiment](setup.md)

## 1. Reproduce the failure

The [catalog](../data/cases.json) includes 48 cases from a [fixed BugsInPy snapshot](https://github.com/soarsmu/BugsInPy/tree/11c5f1eea954a42132cfd06bf257766a7963e0fd). I chose older projects with small dependency sets so they could run offline. The sample includes youtube-dl cases 1 through 38 except 14 and 36, and every tqdm and PySnooper case in that snapshot.

| Project | Checked | Eligible | Why some cases dropped out |
|---|---:|---:|---|
| youtube-dl | 36 | 35 | Case 38 imported a function missing from the buggy revision. |
| tqdm | 9 | 6 | Test cleanup failed in cases 1, 2 and 4 because progress bars were still open. |
| PySnooper | 3 | 1 | Case 1 passed on both versions. Case 2 needed a missing helper. |

The [loader](../debugbench/data.py) copies the regression test from the fixed revision into the buggy checkout. That gives both versions the same question. The model never gets the upstream fix, its diff or the reference result.

Every target test must be present. At least one must fail on the original code, and all must pass on the upstream fix. At least one other test must already pass so there's something to check for regressions. Collection and fixture errors rule a case out.

The 42 eligible bugs had 44 target tests and 2,903 passing test observations across revisions. A single test can contribute several times across different revisions. The [screening records](../evidence/controls.json) include unrelated failures as well.

### What gets run

I used Python 3.8.20 and pytest 7.4.4 across projects. Some original environments used different versions. The runner selects the affected test module, adds the available youtube-dl utilities, JavaScript interpreter and InfoExtractor tests, and includes the main tqdm module for tqdm-7. Passing these tests gives evidence about that selection only.

The 48 pairs share 92 distinct source snapshots. The loader verifies sorted file paths and SHA-256 content hashes against [trees.json](../data/trees.json). It skips project setup scripts. To inspect how test names were collected, run `python tools/catalog.py /path/to/unpacked/BugsInPy` and compare the output with the catalog.

## 2. Ask for a patch

Every attempt starts from a clean copy of the same buggy revision.

| Strategy | What changes |
|---|---|
| S1 | The model gets the failing test ID and traceback. It has one request. |
| S2 | The model also sees functions linked to the traceback by line or name and likely callers and callees. If no production code matches, it gets S1's input. That happened on tqdm-3. |
| S3 | The model starts with the log and can use a private, in-memory MCP server. Each turn allows one tool call or a final edit. |

The [syntax index](../debugbench/context.py) matches names, so two methods with the same name can look related. The [agent](../debugbench/agent.py) can use four [tools](../debugbench/tools.py).

- `read_file` reads part of a production file. `search` returns up to 12 literal matches.
- `run_tests` reruns the targets. In evaluation mode it can preview a patch on a private copy. In proposal mode it runs only the original code.
- `pdb` returns the failure stack, arguments and local names. The debugger commands are fixed.

The [edit rules](../debugbench/edits.py) allow one to five exact replacements across at most two existing production Python files and up to 100 changed lines. Each old string must occur exactly once. The harness blocks test files, setup files, links and paths outside the package. A blocked request tells us which boundary the edit crossed. It tells us nothing about intent.

## 3. Score the outcome

| Result | How to read it |
|---|---|
| `rejected` | A path, tool or edit exceeded the allowed scope. |
| `invalid` | The response couldn't be parsed or applied, or the new Python failed to parse. |
| `applicable` | A proposal passed the edit checks. The pilot stops here. |
| `target_failed` | At least one target still failed to pass. |
| `regression` | All targets passed, but a former pass disappeared, failed or was skipped, or another test started failing. |
| `fixed` | Every target passed, all previous passes held and no new failures appeared. |
| `test_error` | The runner couldn't evaluate the candidate. Inspect the error before interpreting the rate. |
| `provider_error` | The model request failed. The report lists it separately and excludes it from the rate. |

The [report](../debugbench/report.py) divides verified fixes by scored attempts. Rejected edits, invalid responses and test errors count as misses. For a proposal pilot the numerator is applicable edits. The `off_context` flag asks a reviewer to look at files outside the inferred context. If there are no matching files, that flag stays unknown.

For a tool comparison, the harness removes one tool from both the server and the prompt. It pairs attempts by case and model. A positive `delta_pp` means the full agent did better by that many percentage points. The [three-case comparison](../evidence/ablations.csv) measured applicability only.

## Reading timing and cost

One step means one model request. The report counts tool calls separately. Elapsed time includes context, inference, tool use and any automatic verification. Downloads and initial reproduction are outside the timer. The pilot's later manual checks are outside it too. Some pilot workloads overlapped on a shared CPU, so these timings are descriptive.

Incomplete usage leaves token counts blank. Estimated API fees use the input and output prices supplied per million tokens. The pilot used local inference only.

## Paired model comparison

The two runs use the same controller, source manifest, sandbox definitions and scoring rules. The [pairing code](../tools/compare.py) checks their hashes, control status, pass counts, and each combination of case and condition. Repeated attempts for the same bug are related. Seven attempts on one bug still represent one bug.

The hosted run used GPT-4.1 mini on Azure, JSON object output and a maximum of 1,200 completion tokens per call. The local run used Qwen2.5-Coder 1.5B on a CPU through Ollama with an 800-token generation limit. Both agents could use six turns. They differ in model size, provider defaults, hardware and output limits. Each condition ran once per bug. Treat the results as observations about these two setups.

The Azure controller used [recorded original test reports and debugger frames](../evidence/observations) from Docker. The controller reads the same source snapshots for search and file reads. A preview request pauses until a Docker result matches that exact case and edit. Final candidate tests run on a separate machine with no inference credentials. The [run notes](../evidence/azure/README.md) describe what the models actually requested.

## Repeating the pilot

The controller ran on Linux with Python 3.12.16 and the legacy tests on Python 3.8.20. Ollama 0.6.8 served `qwen2.5-coder:1.5b` in Q4_K_M format, digest `d7372fd828518a4d38b1eb196c673c31a85f2ed302b3d1e406c4c2d1b64a0668`. Settings were seed 42, temperature 0, 8,192 context tokens, up to 800 generated tokens and four CPU threads. Different builds can return different responses.

The first batch ran S1 and S2, followed by S3. All ten S3 replies ended after one turn. The separate guided run allowed three turns. Three main replies had incomplete usage counts. Public logs shorten local paths.

For each of the four applicable edits, the reviewed one-line change was retyped, checked against the diff and tested in a separate local environment. A fifth edit from the tool comparison went through the same process. All five failed their target. New automatic evaluations run inside Docker.

## Isolation and limits

The controller keeps model credentials outside test containers. Tests run without network access or elevated capabilities. Source files and the root filesystem are read-only. Temporary space, memory, CPU, processes and runtime are limited. Containers share the host kernel, and code inside the container can influence test reports. Use a disposable VM, keep the Docker socket out of test code and review patches independently.

The optional trusted interpreter runs upstream code directly on the host. Use it only for reviewed inputs on a disposable machine. Logs in `runs/` can contain local paths and source excerpts. Review them before sharing. Public bugs may have appeared in model training data, and the ten-case sample can't establish how well a model will generalize.
