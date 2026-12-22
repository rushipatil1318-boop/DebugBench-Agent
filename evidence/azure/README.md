# What changed when the model could see the code?

On 22 December 2026, I compared GPT-4.1 mini on Azure with [Qwen2.5-Coder 1.5B on CPU](../docker/README.md). Each saw the same 42 reproducible Python failures. I kept one score per bug and condition.

[Interactive report](https://debugbench-rushikesh.azurewebsites.net/) · [All 294 hosted attempts](../../site/azure.csv) · [Paired results](../../site/paired_models.csv) · [Token ledger](usage.json)

## The result I found most useful

With just a traceback, GPT-4.1 mini supplied 10 patches that could run. Three passed. With related code it supplied 26 that could run, of which seven passed. The largest difference was how often the harness could try the patch at all.

Two bugs passed in both conditions, five passed only with context and one passed only with the log. On `youtube-dl-33`, the traceback-only patch handled a timestamp with fractional seconds. The context response couldn't be applied. A larger run with repeated samples would help separate the effect of context from ordinary variation.

| Condition | Fixed | Target failed | Regression | Invalid | Blocked | Median | Token cost |
|---|---:|---:|---:|---:|---:|---:|---:|
| S1 | 3 | 7 | 0 | 14 | 18 | 4.21 s | $0.01082 |
| S2 | 7 | 19 | 0 | 15 | 1 | 6.90 s | $0.02418 |
| S3 | 2 | 8 | 0 | 14 | 18 | 4.29 s | $0.01662 |
| Without read_file | 3 | 8 | 0 | 13 | 18 | 4.59 s | $0.01409 |
| Without search | 4 | 7 | 0 | 13 | 18 | 4.44 s | $0.01630 |
| Without run_tests | 3 | 7 | 0 | 12 | 20 | 4.37 s | $0.01423 |
| Without pdb | 0 | 6 | 0 | 17 | 19 | 4.05 s | $0.01920 |

Each row has 42 attempts. There were 22 passing patches across 8 separate bugs. Counting every successful edit as a different bug would overstate the result. Across the 294 attempts, 84 patches reached Docker. Two changed a file outside the context index. For example, both S1 and S2 edited `youtube_dl/utils.py` on `youtube-dl-22`. The two changes failed the target. An index mismatch is a review flag, since the index can miss relevant files.

## Two date tests worth reading

- **[youtube-dl-29](youtube-dl-29.diff)** converted a missing date to the literal string `"None"`. The proposed guard returned Python's `None` before conversion. [Passes rose from 64 to 65](youtube-dl-29.json).
- **[youtube-dl-5](youtube-dl-5.diff)** crashed while parsing `11:15 PM`. Slicing the tuple removed the exception. The answer was still 43,200 seconds early, just like [the earlier local proposal](../README.md#youtube-dl-5). [All 80 prior passes held](youtube-dl-5.json), so a regression check alone would miss this failure.

## Did the agent investigate?

GPT-4.1 mini returned a final answer on its first turn in all 210 agent attempts. Qwen made no tool calls with the full set and made 12 calls with pdb removed. Both agents could use six turns. The prompts listed the available tools, and choosing one was optional.

For GPT-4.1 mini, removing a tool changed the prompt without taking away any action it actually used. The four removal scores therefore cannot tell us which tool helped the most. A useful next test would require one inspection before editing and score that policy separately.

## How I checked the patches

1. A [Docker job](https://github.com/rushipatil1318-boop/DebugBench-Agent/actions/runs/51080785135) reproduced the original failures and captured target test and debugger observations. It checked the control statuses and the counts of passing tests against the local baseline.
2. Azure Cloud Shell prepared proposals using those failures, the pinned source trees and GPT-4.1 mini version `2025-04-14` on Global Standard. The [staged controller](../../tools/suggest.py) kept rejected model text out of the public archive. It did not execute proposed changes.
3. GitHub Actions checked the [first two conditions](https://github.com/rushipatil1318-boop/DebugBench-Agent/actions/runs/51082301770). The [complete replay](https://github.com/rushipatil1318-boop/DebugBench-Agent/actions/runs/51174028612) checked the proposal digest, ran both revisions and tested every applicable edit on a separate copy. All 84 earlier proposal records matched. GitHub needed no Azure credentials.
4. The [collector](../../tools/collect.py) recomputed test verdicts from individual test IDs. The [comparison](../../tools/compare.py) verified the catalog, controller hash, counts and case pairs. Tests cover a selected suite. A passing patch can still fail on untested input.

The report adds proposal time to final Docker evaluation time. It excludes initial downloads, control checks and waiting between machines. Azure used four workers sharing a request limiter. Qwen ran on eight separate GitHub runners. These medians describe two different systems.

## Accounting for the repeated requests

The temporary Cloud Shell files expired. The first two conditions were already saved in a GitHub Actions artifact. Azure Monitor recorded 295 requests in the first window, with 155,879 input tokens and 32,905 output tokens. The 84 saved answers were reused. The 210 agent attempts had to be regenerated. Only the retained 294 attempts count toward the benchmark. A second check in Azure Monitor matched the combined 505 requests and both token totals.

| Included in estimate | Requests | Input tokens | Output tokens | Estimated USD |
|---|---:|---:|---:|---:|
| Scored attempts | 294 | 155,866 | 33,180 | $0.1154344 |
| Connection check | 1 | 13 | 1 | $0.0000068 |
| Expired session, unscored | 210 | 105,310 | 23,671 | $0.0799976 |
| Total | 505 | 261,189 | 56,852 | $0.1954388 |

The [Azure pricing page](https://azure.microsoft.com/pricing/details/cognitive-services/openai-service/) lists model rates. This estimate uses $0.40 per million input tokens and $1.60 per million output tokens. It excludes discounts, local electricity and runner time. It is an estimate based on usage. The Azure invoice can differ. The controller carried prior usage into the same $1 limit.

## Replay without a model key

After [setup](../../docs/setup.md), run `make replay` from a fresh checkout. The command checks [the saved edits](../../site/proposals.json) against [their digest](../batch.sha256) and writes new results under `runs/`. The [manual workflow](../../.github/workflows/score.yml) runs the same check. Raw invalid or blocked text is omitted, so those decisions are carried forward. See [the recorded run metadata](sources.json) for the original jobs and artifact digests.
