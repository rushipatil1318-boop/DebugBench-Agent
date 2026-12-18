# Where the examples come from

The repository stores the Python [commit pairs and test names](data/cases.json). It downloads the corresponding source code when you run a case. The C examples are included with their original license.

## Benchmarks

- [BugsInPy](https://github.com/soarsmu/BugsInPy/tree/11c5f1eea954a42132cfd06bf257766a7963e0fd) supplies project metadata, commit pairs and test selectors. See Widyasari et al., *BugsInPy: A Database of Existing Bugs in Python Programs to Enable Controlled Testing and Debugging Studies*, ESEC/FSE 2020.
- The controller downloads source from [youtube-dl](https://github.com/ytdl-org/youtube-dl), [tqdm](https://github.com/tqdm/tqdm) and [PySnooper](https://github.com/cool-RR/PySnooper) at the revisions listed in the dataset manifest. Each project's original terms apply. Short diagnostic excerpts and diffs are retained to explain outcomes.
- The C submissions, test pairs and license come from [BugZooOrg/IntroClass](https://github.com/BugZooOrg/IntroClass/tree/3f7125320fbe9f1a20fb65ff7dadad6d6ac37289). See Le Goues et al., *The ManyBugs and IntroClass Benchmarks for Automated Repair of C Programs*, IEEE TSE 2015, DOI 10.1109/TSE.2015.2454513. See [the original license](extensions/c/LICENSE).

## Models and implementation references

- The pilot uses [Qwen2.5-Coder](https://ollama.com/library/qwen2.5-coder) through [Ollama](https://docs.ollama.com/api/chat). No weights are distributed.
- Implementation references include [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk), [Docker run](https://docs.docker.com/engine/containers/run/), [Docker networking](https://docs.docker.com/engine/network/drivers/none/), [OpenAI Chat Completions](https://platform.openai.com/docs/api-reference/chat/create) and [Azure OpenAI v1](https://learn.microsoft.com/azure/ai-foundry/openai/api-version-lifecycle).
