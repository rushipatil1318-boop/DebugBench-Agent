# Experiment design and limitations

## Cases and reproduction

The catalog contains 36 youtube-dl, nine tqdm and three PySnooper defects from a fixed [BugsInPy revision](https://github.com/soarsmu/BugsInPy/tree/11c5f1eea954a42132cfd06bf257766a7963e0fd). This is a convenience sample favoring older projects with small dependency sets. It covers neither all projects nor all categories of defect. The sample includes youtube-dl IDs 1–38 except 14 and 36. It includes all available IDs in the other two selected projects at this revision.

The manifest records the original interpreter, buggy commit, fixed commit, repository and exact test selectors. To inspect how they were derived, run `python tools/catalog.py /path/to/unpacked/BugsInPy` and compare the output to data/cases.json. Source digests are computed from the sorted file names and SHA-256 content hashes. The 48 pairs share a few commits, leaving 92 distinct trees. No upstream setup scripts or shell commands are evaluated.

The buggy checkout receives the designated test file from the fixed revision, following the benchmark's core construction. The controller normalizes unittest selectors to pytest IDs. It uses a common Python 3.8.20, pytest 7.4.4 environment, a departure from the original per-case environments. It runs the whole affected test module, adds available youtube-dl utility, JS interpreter and InfoExtractor modules, and adds tqdm's main test module for tqdm-7. The test image has no network. The non-container control pass selected these same modules on a local interpreter.

An eligible case must have at least one failing target, all target IDs present, all reference targets passing and at least one previously passing non-target test. Collection and fixture errors are disqualifying. The 42 eligible defects have 44 target selectors and 2,903 previously passing test observations across revisions. The same test can appear in many revisions. Existing unrelated failures are recorded.

| Excluded case | Observed reason |
|---|---|
| youtube-dl-38 | The designated test imports urlencode_postdata, absent on the buggy revision. Collection failed. |
| tqdm-1, tqdm-2, tqdm-4 | Old test fixtures reported leaked progress-bar instances, producing teardown errors alongside assertion failures. |
| PySnooper-1 | The new test passed on both versions in this environment. |
| PySnooper-2 | The imported mini_toolbox helper was missing in the older checkout. |

## Conditions

Each attempt starts from a fresh unmodified buggy tree. A model sees the failing selector and traceback. It never sees the fixed source, upstream patch or the outcome of the reference run. S1 gets only this log. S2 adds a bounded context of enclosing functions, name matches and likely callers and callees. When there is no match it falls back to the same input as S1. For example, the tqdm-3 log exposed only test helpers to the index. S3 starts from the log and an MCP tool inventory and chooses actions by JSON. The official MCP Python SDK connects the controller to a private in-memory server.

- read_file reads a bounded production source range. search performs a literal search, capped at 12 matches.
- run_tests reruns only the target selectors. In a Docker evaluation it can preview a proposed edit on a separate copy. In a proposal pilot it only runs the original code.
- pdb collects a post-mortem stack, arguments and local names from the original failure using fixed debugger commands. It accepts no code from the model.
- Each ablation removes a tool from the actual MCP server and its prompt. The comparison uses the same cases observed in both arms. Positive delta means the full agent did better.

## Measurement

A proposal must supply one to five exact string replacements affecting at most two production Python files and 100 changed lines. The policy blocks path escapes, links, tests, configuration and out-of-scope files. A rejection is a policy event, not an assertion of malicious intent. A syntactically valid but unrelated change can still pass this gate. off_context is a coarse review flag for changes outside the inferred files. Missing context is unknown. The type-only ablation edit demonstrates why human review remains necessary.

A repair requires all original targets to pass, every previously passing test to remain passing and no new failing IDs. Dropped or skipped former passes count as regressions. Provider failures are reported separately and excluded from the scored denominator. Invalid output, blocked edits and test execution errors count as misses. A failed container can be an infrastructure problem, so inspect test_errors before interpreting rates. The guided ablation pilot measures applicability only. No repair rate is inferred from those columns.

One step is one model request. The tool-call count is separate. Elapsed time spans context construction, inference, tool calls and final validation when enabled. Control setup and download time are excluded. The initial pilot measured proposal generation only, with an independent manual replay of every applicable change. Token totals are missing if any call lacks usage. API cost is an estimate based on supplied per-million rates. No cloud API was called for the pilot.

## Pilot provenance

The controller ran on Linux with Python 3.12.16 and the legacy test environment on Python 3.8.20. The model was Ollama 0.6.8, qwen2.5-coder:1.5b, Q4_K_M, digest `d7372fd828518a4d38b1eb196c673c31a85f2ed302b3d1e406c4c2d1b64a0668`. The requests used seed 42, temperature zero, 8,192 context tokens, up to 800 generated tokens and four CPU threads. The seed does not guarantee identical outputs on other builds. All main S3 responses ended on their first turn. Guided attempts were limited to three turns. Three main replies had incomplete usage counts. Absolute local paths were shortened in public logs.

The initial proposal driver collected S1 and S2 first, then S3. For each of the four applicable proposals a separately typed, reviewed one-line replacement was checked for identical diff and tested against the same panel. A single additional annotation from the ablation pilot was checked the same way. All five failed their target. No automatic model-code execution on the host is supported by this repository. Use Docker for new runs.

## Isolation and trust

The orchestrator owns credentials. Containers receive only the source snapshot and selected tests, run without elevated capabilities or network, and use a read-only root and source mount, a bounded temporary directory, resource limits and a wall-clock timeout. Source diff validation does not establish that arbitrary Python is safe. A container shares the host kernel. Use a disposable VM and never expose the Docker socket to test code. Test results are reported from inside the container. A deliberately deceptive program could manipulate test behavior. Independently review fixes before using them.

The legacy Python environment is for historical reproduction only. The optional trusted controls execute upstream code on the machine. Only use them on a disposable system where you have reviewed the inputs. Raw logs can contain local paths and upstream excerpts. Results stay under ignored runs/ until deliberately curated. The bundled snapshot omits keys, credentials and full source archives.
