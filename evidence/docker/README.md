# A Docker replay across the full catalog

On 20 December 2026, eight GitHub-hosted runners screened all 48 cases. Five controls produced unusable reports. PySnooper-1 already passed on the buggy revision. That left 42 reproducible bugs for Qwen2.5-Coder 1.5B (Q4_K_M) on CPU through Ollama 0.11.10.

[All attempts as CSV](../../site/ollama.csv) · [Controls and image IDs](../../site/ollama.json) · [Job links and artifact checksums](sources.json)

| Condition | Fixed | Target still failed | Invalid | Blocked | Median time | Tool calls |
|---|---:|---:|---:|---:|---:|---:|
| Log only | 0 | 5 | 10 | 27 | 5.44 s | 0 |
| Code context | 1 | 9 | 25 | 7 | 11.77 s | 0 |
| Agent | 0 | 5 | 9 | 28 | 11.42 s | 0 |
| Agent without file reading | 0 | 3 | 10 | 29 | 8.77 s | 0 |
| Agent without search | 0 | 5 | 13 | 24 | 9.81 s | 0 |
| Agent without test execution | 0 | 6 | 12 | 24 | 7.84 s | 0 |
| Agent without pdb | 0 | 5 | 9 | 28 | 6.67 s | 12 |

Each row covers the same 42 bugs. The harness rejected 167 attempts on policy grounds. Another 88 could not be parsed or applied. Docker evaluated the remaining 39 patches. Ollama reported both token counts for 269 of 294 attempts. They sum to 177,992 tokens. Blank counts are unknown. The local model has no per-token API charge. Wall times exclude controls and model setup and can vary across runners.

## Why the Unicode fix worked

In youtube-dl-37, the regex matches an ASCII escape such as `\U0001d550`. Python 3 returns the match as a string, so calling `decode` directly raises an AttributeError. The [S2 reply](attempt.json) [encoded the match as bytes](candidate.diff) before decoding it. The assertion then returned the expected character 𝕐.

The [27 test outcomes](outcomes.json) match the developer's fixed revision. Passes rose from 23 to 24 and three unrelated failures in test_InfoExtractor stayed unchanged. Verification covers these tests only.

## What the agent actually did

S3 could use four tools for up to six turns. It submitted an answer on the first turn in all 42 cases. Removing pdb elicited 12 calls on three cases, with two blocked previews and no fixes. A single run with so little tool use cannot establish which tool matters most. This experiment and the earlier [ten-case proposal pilot](../README.md) use different execution settings. Their counts should stay separate.

## Reproduce the run

Use the [local setup](../../docs/setup.md) with the default model. Each runner handled every eighth case in catalog order. Five batches in the [initial run](https://github.com/rushipatil1318-boop/DebugBench-Agent/actions/runs/50665291420) stopped before inference because the server was starting. [Only those five](https://github.com/rushipatil1318-boop/DebugBench-Agent/actions/runs/50665498845) were retried with a readiness check. The model digest and harness hash matched across all eight completed batches. Job artifacts have limited retention.

```bash
python -m debugbench run --models ollama --ablations --steps 6 --out runs/ollama
python -m tools.collect runs/ollama --out runs/audit
```

The [manual workflow](../../.github/workflows/ollama.yml) runs the eight batches. To audit downloaded artifacts, pass each extracted `local` directory to the collector in batch order. It recalculates verdicts from the before/after test records and refuses missing cases, duplicate cases or mixed configurations. Reruns can vary with hardware, model revisions and runtime.
