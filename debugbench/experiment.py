"""Run each strategy on a clean copy and save enough detail to resume a stopped run."""

import asyncio
import hashlib
import json
import platform
import tarfile
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
from mcp.shared.memory import create_connected_server_and_client_session

from . import runner
from .agent import solve
from .context import Index
from .data import ROOT, prepare
from .edits import Rejected, materialize
from .tools import TOOLS, create_server


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def describe_run(args, cases, chats, image):
    # Resuming with different code could mix results from two experiments.
    digest = hashlib.sha256()
    for folder in ("debugbench", "sandbox", "data"):
        for path in sorted((ROOT / folder).glob("*")):
            if path.is_file():
                digest.update(path.read_bytes())
    return dict(
        mode=args.command,
        cases=[c.id for c in cases],
        host=platform.python_version(),
        code_sha256=digest.hexdigest(),
        image=image,
        steps=args.steps,
        require_tool=args.require_tool,
        strategies=args.strategies,
        ablations=args.ablations,
        models=[dict(backend=c.backend, name=c.model, base=c.base, rates=c.rates) for c in chats],
    )


def conditions(strategies, ablations):
    for strategy in strategies:
        yield strategy, None
        if strategy == "S3" and ablations:
            for tool in TOOLS:
                yield strategy, tool


async def propose(
    chat, index, case, log, strategy, omit, trace, steps, trusted_python=None, pilot=False
):
    if strategy != "S3":
        return await solve(chat, index, log, strategy, trace, steps)
    server = create_server(index, case, omit, trace, trusted_python, previews=not pilot)
    # Leave the SDK context normally so invalid model JSON stays a single ValueError.
    error = None
    async with create_connected_server_and_client_session(server) as session:
        try:
            return await solve(chat, index, log, strategy, trace, steps, session)
        except Exception as exc:
            error = exc
    raise error


def attempt(
    case, before, chat, index, strategy, omit, directory, steps, pilot=False, trusted_python=None
):
    started = time.monotonic()
    record = dict(
        case=case.id,
        backend=chat.backend,
        model=chat.model,
        strategy=strategy,
        omitted=omit,
        blocked_previews=0,
        policy_rejected=False,
        off_context=None,
        mode="proposal" if pilot else "evaluation",
    )
    directory.mkdir(parents=True, exist_ok=True)
    log = before.failures(case)
    phase = "model"
    try:
        changes, diff = asyncio.run(
            propose(chat, index, case, log, strategy, omit, record, steps, trusted_python, pilot)
        )
        (directory / "candidate.diff").write_text(diff, encoding="utf-8")
        record["changed_files"] = sorted(changes)
        # A change in another file can be legitimate. Flag it for review without blocking it.
        nearby = {f.path for f in index.related(log)}
        record["off_context"] = bool(set(changes) - nearby) if nearby else None
        if pilot:
            record["status"] = "applicable"
        else:
            phase = "test"
            with TemporaryDirectory() as tmp:
                candidate = materialize(index.tree, Path(tmp) / "candidate", changes)
                result = runner.run(candidate, case.suite(index.tree))
                write_json(directory / "test.json", vars(result))
                record.update(runner.verdict(case, before, result))
    except Rejected as exc:
        record.update(status="rejected", policy_rejected=True, reason=str(exc))
    except (ValueError, TypeError) as exc:
        record.update(status="invalid" if phase == "model" else "test_error", reason=str(exc)[:500])
    except (httpx.HTTPError, KeyError, RuntimeError, OSError) as exc:
        record.update(
            status="provider_error" if phase == "model" else "test_error", reason=str(exc)[:500]
        )
    record["elapsed_s"] = round(time.monotonic() - started, 3)
    write_json(directory / "attempt.json", record)
    return record


def execute(args, cases, chats, image):
    root = args.out
    meta = describe_run(args, cases, chats, image)
    path = root / "run.json"
    if path.exists():
        if json.loads(path.read_text()) != json.loads(json.dumps(meta)):
            raise ValueError("Run configuration changed. Choose a new --out directory.")
    elif root.exists() and any(root.iterdir()):
        raise ValueError("Choose an empty output directory")
    write_json(path, meta)
    for case in cases:
        folder = root / case.id
        print(f"Checking {case.id}", flush=True)
        with TemporaryDirectory() as temp:
            try:
                buggy, fixed = prepare(case, Path(temp))
                control = folder / "control.json"
                if control.exists() and json.loads(control.read_text())["status"] != "error":
                    row = json.loads(control.read_text())
                    before = runner.Result(**json.loads((folder / "before.json").read_text()))
                else:
                    before, after, row = runner.controls(case, buggy, fixed, args.trusted_python)
                    write_json(folder / "before.json", vars(before))
                    write_json(folder / "reference.json", vars(after))
                    write_json(control, row)
            except (OSError, RuntimeError, ValueError, KeyError, tarfile.TarError) as exc:
                write_json(
                    folder / "control.json",
                    dict(case=case.id, status="error", detail=str(exc)[:1200]),
                )
                print(f"  excluded: {str(exc)[:160]}", flush=True)
                continue
            if row["status"] != "eligible" or not chats:
                print(" ", row["status"], flush=True)
                continue
            index = Index(buggy, case.package)
            for chat in chats:
                for strategy, omit in conditions(args.strategies, args.ablations):
                    label = strategy + ("-without-" + omit if omit else "")
                    target = folder / chat.backend / label
                    saved = target / "attempt.json"
                    if saved.exists():
                        old = json.loads(saved.read_text(encoding="utf-8"))
                        if old.get("status") != "provider_error":
                            continue
                        saved.replace(target / "last_provider_error.json")
                    result = attempt(
                        case,
                        before,
                        chat,
                        index,
                        strategy,
                        omit,
                        target,
                        args.steps,
                        args.command == "pilot",
                        args.trusted_python,
                    )
                    print(f"  {chat.backend} {label}: {result['status']}", flush=True)
                    if result["status"] == "provider_error":
                        raise RuntimeError(f"Provider stopped. Inspect {target}/attempt.json")
