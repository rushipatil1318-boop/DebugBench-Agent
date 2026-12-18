"""Expose only the tools allowed for this attempt through a private MCP server."""

from pathlib import Path
from tempfile import TemporaryDirectory

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.server import Settings

from . import runner
from .edits import Rejected, materialize, plan

TOOLS = ("read_file", "search", "run_tests", "pdb")


def create_server(index, case, omit=None, audit=None, trusted_python=None, *, previews=True):
    if omit is not None and omit not in TOOLS:
        raise ValueError(f"Unknown tool: {omit}")
    # Resolve the SDK lifespan type before Pydantic loads its settings.
    Settings.model_rebuild()
    server = FastMCP("DebugBench", log_level="ERROR")

    def original(debug=False):
        if trusted_python:
            return runner.trusted_probe(index.tree, case.tests, trusted_python, debug=debug)
        return runner.run(index.tree, case.tests, debug=debug)

    def read_file(path: str, start: int = 1, count: int = 65) -> str:
        """Read a production Python file, starting at a 1-based line number."""
        return index.read(path, start, count)

    def search(query: str) -> str:
        """Find a literal string in production code. Return paths and lines."""
        return index.search(query)

    def original_tests() -> str:
        """Run the original failing tests. No edits are executed in the proposal pilot."""
        result = original()
        return str(result.outcomes) + "\n" + result.failures(case)

    def run_tests(edits: list[dict[str, str]] | None = None) -> str:
        """Run target tests on original code or preview edits with path, old and new."""
        with TemporaryDirectory() as temp:
            tree = index.tree
            if edits:
                try:
                    changes, _ = plan(tree, index.package, edits)
                except Rejected:
                    if audit is not None:
                        audit["blocked_previews"] += 1
                    raise
                tree = materialize(tree, Path(temp) / "preview", changes)
            result = runner.run(tree, case.tests)
            return str(result.outcomes) + "\n" + result.failures(case)

    def pdb() -> str:
        """Show the original failure stack, arguments and local names via post-mortem pdb."""
        return original(debug=True).debug or "No debug frame"

    # Keep the same public tool name when the pilot can only replay the original failure.
    if trusted_python or not previews:
        original_tests.__name__ = "run_tests"
    for fn in (
        read_file,
        search,
        original_tests if (trusted_python or not previews) else run_tests,
        pdb,
    ):
        if fn.__name__ != omit:
            server.add_tool(fn)
    return server
