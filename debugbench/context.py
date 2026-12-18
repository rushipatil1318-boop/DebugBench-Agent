"""Find functions near a traceback. Matching names can link unrelated methods."""

import ast
import re
import warnings
from dataclasses import dataclass
from functools import cached_property

from .edits import Rejected, code_file


@dataclass
class Function:
    path: str
    name: str
    first: int
    last: int
    calls: set[str]


class Index:
    def __init__(self, tree, package):
        self.tree = tree
        self.package = package

    @cached_property
    def files(self):
        names = []
        for path in sorted((self.tree / self.package).rglob("*.py")):
            name = path.relative_to(self.tree).as_posix()
            try:
                code_file(self.tree, self.package, name)
            except (Rejected, ValueError):
                continue
            names.append(name)
        return names

    def read(self, path, start=1, count=65):
        source = code_file(self.tree, self.package, path).read_text(encoding="utf-8")
        lines = source.splitlines()
        return "\n".join(lines[max(0, start - 1) : max(0, start - 1) + min(100, max(1, count))])[
            :4800
        ]

    def search(self, query):
        if not 2 <= len(query) <= 100:
            return "Use 2 to 100 characters"
        hits = []
        for name in self.files:
            for n, line in enumerate(
                (self.tree / name).read_text(encoding="utf-8").splitlines(), 1
            ):
                if query in line:
                    hits.append(f"{name}:{n}: {line[:170]}")
                    if len(hits) == 12:
                        return "\n".join(hits)
        return "\n".join(hits) or "No matches"

    @cached_property
    def functions(self):
        items = []
        for name in self.files:
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", SyntaxWarning)
                    tree = ast.parse((self.tree / name).read_text(encoding="utf-8"))
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    calls = set()
                    for child in ast.walk(node):
                        if isinstance(child, ast.Call):
                            if isinstance(child.func, ast.Name):
                                calls.add(child.func.id)
                            elif isinstance(child.func, ast.Attribute):
                                calls.add(child.func.attr)
                    items.append(Function(name, node.name, node.lineno, node.end_lineno, calls))
        return items

    def related(self, log):
        frames = re.findall(r"([\w/.-]+\.py):(\d+): in (\w+)", log)
        calls = set(re.findall(r"\b([\w]+)\s*\(", log))
        hints = {name.removeprefix("test_") for _, _, name in frames}

        # Prefer an exact stack frame over a name guessed from a test or a call.
        def score(f):
            if any(
                path.endswith(f.path) and f.first <= int(line) <= f.last for path, line, _ in frames
            ):
                return 10
            if f.name in calls:
                return 6
            if f.name in hints:
                return 4
            return 0

        direct = sorted((f for f in self.functions if score(f)), key=score, reverse=True)[:4]
        edges = {f.name for f in direct}
        called = {name for f in direct for name in f.calls}
        nearby = [
            f
            for f in self.functions
            if f not in direct
            and (f.name in called or f.calls & edges)
            and f.path in {d.path for d in direct}
        ]
        return direct + nearby[:3]

    def describe(self, log):
        parts = []
        for f in self.related(log):
            parts.append(
                f"{f.path}:{f.first}  {f.name} calls {', '.join(sorted(f.calls)[:16])}\n"
                + self.read(f.path, f.first, f.last - f.first + 1)
            )
        return "\n\n".join(parts)[:10500]
