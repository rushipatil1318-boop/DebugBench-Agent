"""Validate each replacement in memory before writing a separate copy for testing."""

import ast
import difflib
import re
import shutil
from pathlib import PurePosixPath


class Rejected(ValueError):
    """Policy violation, separate from a bad or ambiguous edit."""


def code_file(tree, package, name):
    if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_./-]{1,200}\.py", name):
        raise Rejected("Invalid source file")
    path = PurePosixPath(name)
    if (
        path.is_absolute()
        or name != str(path)
        or path.parts[0] != package
        or ".." in path.parts
        or path.name in ("setup.py", "conftest.py")
        or any(part.lower().startswith("test") for part in path.parts)
    ):
        raise Rejected("Only production Python files in the package are allowed")
    out = tree / path
    if out.resolve() != tree.resolve() / path:
        raise Rejected("Links are forbidden")
    if not out.is_file() or out.stat().st_size > 1_000_000:
        raise ValueError(f"Source file unavailable: {name}")
    return out


def plan(tree, package, edits):
    if not isinstance(edits, list) or not edits:
        raise ValueError("An edits array is required")
    if len(edits) > 5:
        raise Rejected("At most five replacements")
    originals, modified = {}, {}
    for entry in edits:
        if not isinstance(entry, dict) or set(entry) != {"path", "old", "new"}:
            raise ValueError("Expected path, old and new")
        name, old, new = entry["path"], entry["old"], entry["new"]
        file = code_file(tree, package, name)
        if name not in originals:
            originals[name] = modified[name] = file.read_text(encoding="utf-8")
        if not isinstance(old, str) or not isinstance(new, str) or not old or old == new:
            raise ValueError("Expected distinct strings with a nonempty anchor")
        if len(old) + len(new) > 12000:
            raise Rejected("Replacement exceeds the character limit")
        # A repeated snippet could silently change the wrong function.
        if modified[name].count(old) != 1:
            raise ValueError(f"Anchor must match exactly once in {name}")
        modified[name] = modified[name].replace(old, new, 1)
    if len(modified) > 2:
        raise Rejected("At most two source files")
    diff = []
    for path, content in modified.items():
        try:
            ast.parse(content, feature_version=(3, 8))
        except (SyntaxError, RecursionError) as exc:
            raise ValueError(f"Invalid Python in {path}") from exc
        diff.extend(
            difflib.unified_diff(
                originals[path].splitlines(True), content.splitlines(True), "a/" + path, "b/" + path
            )
        )
    if not diff:
        raise ValueError("Empty patch")
    if sum(line.startswith(("+", "-")) for line in diff) - 2 * len(modified) > 100:
        raise Rejected("Patch exceeds 100 changed lines")
    return modified, "".join(diff)


def materialize(tree, dest, changes):
    shutil.copytree(tree, dest)
    for name, source in changes.items():
        (dest / name).write_text(source, encoding="utf-8")
    return dest
