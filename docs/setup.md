# Run your first debugging experiment

[Back to the project](../README.md) · [Read the existing results](../evidence/README.md) · [Scoring rules](method.md)

| If you want to… | Use | What you need |
|---|---|---|
| See the available bugs | `list` | Python and the project dependencies |
| Check that a bug is reproducible | `controls` | Docker |
| Collect proposed edits without running them | `pilot` | Docker and a model |
| Evaluate patches against the tests | `run` | Docker and a model |
| Rebuild a report from saved results | `report` | An existing run directory |

## Start with one bug

Use Python 3.12 and Docker on Linux, macOS or Ubuntu under WSL2. On Windows, enable Docker Desktop's WSL integration and work inside your Linux home directory. Docker supplies the older Python 3.8.20 interpreter needed by the tests.

If you already have the project, open its root directory and skip the clone step.

```bash
git clone https://github.com/rushipatil1318-boop/DebugBench-Agent.git
cd DebugBench-Agent
```

Install the dependencies and reproduce the timestamp bug. This step makes no model requests.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-lock.txt
python -m pytest -q -m "not docker"
python -m debugbench list --limit 3
python -m debugbench controls --cases youtube-dl-5 --out runs/first
```

On the first run, Docker builds the test image and the harness downloads and verifies both source snapshots. Look for `eligible` in the terminal and open `runs/first/report.html`. The original code should fail the timestamp test. The developer's fix should pass it. If the check stops early, inspect `runs/first/youtube-dl-5/control.json` and confirm that `docker info` works.

Run `python -m pytest -q -m docker` for the separate integration test.

## Run locally with Ollama

Install [Ollama](https://ollama.com/download) and start it. A Linux alternative on a Docker host is shown below. Skip the container if the native service is already listening on port 11434.

```bash
docker run -d --name debugbench-ollama --restart unless-stopped \
  -v debugbench-models:/root/.ollama -p 127.0.0.1:11434:11434 ollama/ollama
docker exec debugbench-ollama ollama pull qwen2.5-coder:1.5b
```

For a native installation use `ollama pull qwen2.5-coder:1.5b`. Keep the controller and Ollama on the same host. Model files persist in the named volume. Record the model digest from `curl http://127.0.0.1:11434/api/tags` alongside your results when comparing runs.

```bash
python -m debugbench run --cases youtube-dl-5 --out runs/one
python -m debugbench run --cases sample --steps 3 --out runs/sample
python -m debugbench run --strategies S3 --require-tool --ablations --out runs/tools
```

Start with the first command and open `runs/one/report.html`. It compares all three strategies on the timestamp bug.

- The second command tests patches on the ten pilot cases in Docker.
- The third runs S3 across the full catalog, requires a tool on the first turn and repeats the experiment with each tool removed in turn.

To change models, pull the model, set `OLLAMA_MODEL` and choose a new output directory.

## Hosted API and local comparison

**This step can cost money.** Before running the example, check your provider’s prices and spending limit. The provider receives public source excerpts, failure logs and tool output. Keep your key out of Git.

Use a Chat Completions endpoint that supports JSON responses and reports token usage. For Azure OpenAI v1, replace the example base URL with your resource URL ending in `/openai/v1`. Set `API_MODEL` to the deployment name. Use `API_AUTH=api-key` if the endpoint requires that header. The default is `bearer`. Forcing a first tool call also requires JSON schema support.

```bash
export API_BASE=https://api.openai.com/v1
read -rp 'Model or deployment name: ' API_MODEL
read -rsp 'API key: ' API_KEY
echo
export API_MODEL API_KEY
read -rp 'Input USD per million tokens, blank if unknown: ' API_INPUT_USD_PER_MILLION
read -rp 'Output USD per million tokens, blank if unknown: ' API_OUTPUT_USD_PER_MILLION
export API_INPUT_USD_PER_MILLION API_OUTPUT_USD_PER_MILLION
python -m debugbench run --models api --allow-api --cases youtube-dl-5 --strategies S1 --out runs/api-check
```

Check the single response in `runs/api-check` before starting the full experiment. The next command can send up to **32 requests per eligible case per provider** at the six-step limit. It needs a running local Ollama service too.

```bash
python -m debugbench run --models ollama api --allow-api --ablations --steps 6 --out runs/full
```

For each eligible case and model, this requests S1, S2, full S3 and four tool removals. Cost columns use the input and output rates you specify. Discounts, cache pricing, VM time and electricity are excluded. Missing prices or usage produce missing costs. Unset the key after use with `unset API_KEY`. No keys are needed for CI.

### Replay the published Azure patches without an API key

With the dependencies and Docker ready, run `make replay` from the repository root. Start with no `runs/azure` directory. The command checks the archived proposals against the recorded digest, rebuilds both revisions, validates each applicable edit again and runs the selected tests offline. It then exports the attempt table and the paired results. Downloads and Docker builds require a network connection. The test containers have networking disabled.

The archive keeps validated edit strings and the recorded invalid or rejected decisions. Replay does not regenerate model answers or reconstruct discarded model text. The measured test time will vary by machine.

### Check the baseline before using Azure

Run `python -m tools.azure_run` with Docker. It downloads the pinned source snapshots and matches all 48 controls to [the recorded run](../site/ollama.json). Four workers share one test image. It stops before Azure login and never sends a prompt. The [manual replay workflow](../.github/workflows/replay.yml) does the same on GitHub.

To compare GPT-4.1 mini on Azure, first check access, deployment name, billing and current rates for your own resource. The optional runner expects a Global Standard deployment named `gpt-4.1-mini` and an Azure CLI session with permission to call it. Credentials stay on the controller. Use a fresh output directory for each experiment. Review [the budget logic](../tools/azure_run.py) before enabling requests.

```bash
az login
read -rp 'Azure OpenAI resource name: ' resource
export API_BASE="https://$resource.openai.azure.com/openai/v1"
python -m tools.azure_run --allow-api
python -m tools.collect runs/azure --out runs/export/azure
python -m tools.compare runs/azure
```

This last run is billable. It sends one short JSON check, then finishes S1, S2 and S3 before starting the four tool removals. Each request reserves the prompt byte count plus 512 tokens for formatting and up to 1,200 reply tokens. Reported usage replaces that reservation. The script stops on missing usage or if another reservation would exceed the $1 estimate. The estimate assumes $0.40 per million input tokens and $1.60 per million output tokens. It is local to this run. It cannot enforce a billing limit at Azure or account for a change in rates. Check [Azure pricing](https://azure.microsoft.com/pricing/details/cognitive-services/openai-service/) before use.

`runs/azure/usage.json` includes the smoke test. The paired CSV excludes it. The control-only run writes to `runs/azure-check`. Both modes refuse to overwrite existing output. Keep the raw results private until you review the model replies, source and logs.

### Compare a hosted run with the recorded baseline

If you want to reuse the published Ollama results, run only the API side after configuring the endpoint and checking billing. The following command uses the same catalog, unforced agent and six-turn limit as the Docker baseline. For Azure, confirm that the resource and deployment belong to the intended subscription before using them.

```bash
python -m debugbench run --models api --allow-api --ablations --steps 6 --out runs/hosted
python -m tools.compare runs/hosted
unset API_KEY
```

The [comparison](../tools/compare.py) writes `runs/hosted/paired_models.csv` with wins unique to each model, shared wins, rejection counts, timing and available usage. It stops on different code hashes, changed control outcomes, missing pairs, test errors or provider failures. Timing across different hardware and networks is descriptive. The [recorded comparison](../evidence/azure/README.md) includes the staged evaluation and the token ledger.

## Repeat the proposal pilot

The `pilot` command checks whether a proposed edit can be applied and parsed. It does not evaluate the resulting candidate. With Docker, omit the trusted interpreter option. To reproduce the environment of the included observations, prepare a separate disposable Python 3.8.20 environment with the sandbox requirements. Only use the following on an isolated machine where you trust the upstream code. A virtual environment provides dependency separation only.

```bash
python3.8 -m venv .venv38
.venv38/bin/python -m pip install -r sandbox/requirements.txt
python -m debugbench controls --trusted-python .venv38/bin/python --out runs/screen
python -m debugbench pilot --strategies S1 S2 S3 --steps 3 --trusted-python .venv38/bin/python --out runs/primary
python -m debugbench pilot --strategies S3 --require-tool --steps 3 --trusted-python .venv38/bin/python --out runs/guided
python -m debugbench pilot --strategies S3 --require-tool --steps 3 --ablations --cases youtube-dl-1 youtube-dl-5 tqdm-3 --trusted-python .venv38/bin/python --out runs/ablation
```

The trusted interpreter is rejected by `run`. It only runs the downloaded originals during controls and proposal pilots. The original pilot used two batches for S1/S2 and S3. Differences in model builds, caching, clocks and path strings may change outcomes. The four follow-up manual replays have their own results inside the public proposal records. Use Docker for all new candidate verification.

## Resume and inspect

Repeat the same command with the same output directory after an interruption. Completed attempts are retained. The next invocation retries a provider failure and keeps its last error record. That retry may itself be billable. A changed model, source code, environment identifier or selection needs a new directory. Never use two writers on one run.

- Run `python -m debugbench report --out runs/full` to rebuild the report from saved records.
- Look under each case for the original and fixed control logs. Each model and condition has a separate attempt, possible diff and candidate test report.
- Inspect `review_queue.csv` in a text editor. Notes in the review_notes column survive regeneration. Treat raw model output and CSV cells as untrusted text.
- A digest mismatch means the archive differs from the checked source tree. Verify the pinned commit before clearing its cache. Never disable verification just to get a passing run.
