"""Turn saved attempts into a report that distinguishes proposals from verified fixes."""

import base64
import html
import io
import json
from pathlib import Path

import pandas as pd
from matplotlib.figure import Figure


def summarize(rows, pilot):
    results = []
    for (backend, model, label), g in rows.groupby(["backend", "model", "condition"], sort=True):
        scored = g[g.status != "provider_error"]
        success = (scored.status == ("applicable" if pilot else "fixed")).sum()
        tokens = g.input_tokens + g.output_tokens
        price = g.cost_usd.sum(min_count=len(g))
        results.append(
            dict(
                backend=backend,
                model=model,
                condition=label,
                attempts=len(g),
                scored=len(scored),
                provider_errors=len(g) - len(scored),
                test_errors=int((g.status == "test_error").sum()),
                **({"applicable": int(success)} if pilot else {"fixed": int(success)}),
                rate_pct=round(100 * success / len(scored), 1) if len(scored) else None,
                blocked=int((g.status == "rejected").sum()),
                invalid=int((g.status == "invalid").sum()),
                flagged=int(g.off_context.eq(True).sum()),
                blocked_previews=int(g.blocked_previews.sum()),
                median_s=round(g.elapsed_s.median(), 2),
                mean_steps=round(g.steps.mean(), 2),
                tokens_known=int(tokens.count()),
                median_tokens=tokens.median() if tokens.count() else None,
                estimated_usd=round(price, 6) if pd.notna(price) else None,
            )
        )
    return pd.DataFrame(results)


def paired(rows, pilot=False):
    """Compare S3 with a missing tool only on cases both versions attempted."""
    positive = "applicable" if pilot else "fixed"
    records = []
    clean = rows.loc[rows.status != "provider_error"]
    for (backend, model), group in clean.groupby(["backend", "model"]):
        matrix = group.pivot(index="case", columns="condition", values="status")
        if "S3" not in matrix:
            continue
        for label in sorted(c for c in matrix if c.startswith("S3-without-")):
            pair = matrix[["S3", label]].dropna()
            if pair.empty:
                continue
            full, ablated = pair.S3.eq(positive), pair[label].eq(positive)
            records.append(
                dict(
                    backend=backend,
                    model=model,
                    removed=label.removeprefix("S3-without-"),
                    pairs=len(pair),
                    full_only=int((full & ~ablated).sum()),
                    ablated_only=int((ablated & ~full).sum()),
                    delta_pp=round(100 * (full.mean() - ablated.mean()), 2),
                )
            )
    return pd.DataFrame(records)


def plot(summary, pilot):
    fig = Figure(figsize=(10.5, max(2.4, 1.3 + 0.48 * len(summary))), layout="constrained")
    ax, speed = fig.subplots(1, 2, gridspec_kw={"width_ratios": [1.25, 1]})
    names = [f"{r.backend} / {r.condition}" for r in summary.itertuples()]
    for axis, key, label, color in [
        (ax, "rate_pct", "Applicable edits (%)" if pilot else "Fix rate (%)", "#137867"),
        (speed, "median_s", "Median seconds", "#3956ae"),
    ]:
        values = pd.to_numeric(summary[key], errors="coerce")
        bars = axis.barh(range(len(names)), values.fillna(0), color=color, height=0.54)
        axis.set_yticks(range(len(names)), names if axis == ax else [""] * len(names))
        axis.invert_yaxis()
        axis.set_xlim(0, 115 if axis == ax else max(1, values.max() * 1.25))
        axis.bar_label(bars, labels=[f"{v:g}" if pd.notna(v) else "n/a" for v in values], padding=5)
        axis.set_title(label, loc="left", fontsize=12, weight="bold", pad=12)
        axis.spines[:].set_visible(False)
        axis.tick_params(length=0, labelsize=10, pad=6)
        axis.set_xticks([])
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=145, bbox_inches="tight")
    return buf.getvalue()


def load_attempts(files):
    records = []
    for path in sorted(files):
        item = json.loads(path.read_text(encoding="utf-8"))
        item["tool_calls"] = sum("tool" in event for event in item.pop("turns", []))
        item["condition"] = item["strategy"] + (
            "-without-" + item["omitted"] if item.get("omitted") else ""
        )
        records.append(item)
    rows = pd.DataFrame(records)
    for key in [
        "cost_usd",
        "input_tokens",
        "output_tokens",
        "steps",
        "elapsed_s",
        "blocked_previews",
        "off_context",
    ]:
        if key not in rows:
            rows[key] = None
        if key != "off_context":
            rows[key] = pd.to_numeric(rows[key], errors="coerce")
    return rows


def table(frame, name=""):
    labels = {
        "condition": "Strategy",
        "model_s": "Model time (s)",
        "elapsed_s": "Total time (s)",
        "median_s": "Median time (s)",
        "known_tokens": "Attempts with token counts",
        "tokens_known": "Attempts with token counts",
        "delta_pp": "Difference (percentage points)",
        "target_buggy": "Original target tests",
        "target_fixed": "Upstream target tests",
        "buggy_pass": "Original passes",
        "fixed_pass": "Upstream passes",
        "ablated_only": "Only without tool",
        "rate_pct": "Rate (%)",
        "estimated_usd": "Estimated API cost (USD)",
        "cost_usd": "API cost (USD)",
        "replay": "Test after review",
    }
    # Keep the original field names in CSV files for scripts that read them.
    frame = frame.rename(columns=lambda key: labels.get(key, key.replace("_", " ").capitalize()))
    return (
        '<div class="table">'
        + frame.to_html(
            index=False, border=0, escape=True, na_rep="–", table_id=name or None, justify="left"
        )
        + "</div>"
    )


def report(root):
    root = Path(root)
    config = json.loads((root / "run.json").read_text())
    pilot = config["mode"] == "pilot"
    controls = pd.DataFrame(
        [json.loads(f.read_text()) for f in sorted(root.glob("*/control.json"))]
    )
    if controls.empty:
        print("No completed controls.")
        return
    controls.to_csv(root / "controls.csv", index=False)
    eligible = int(controls.status.eq("eligible").sum())
    counts = (
        f"{eligible} of {len(controls)} screened bugs eligible · {len(config['cases'])} planned"
    )
    rows = load_attempts(root.glob("*/*/*/attempt.json"))
    sections = []
    title = {
        "controls": "Reproduction checks",
        "pilot": "Patch proposals",
        "run": "Repair evaluation",
    }[config["mode"]]
    if not rows.empty:
        summary = summarize(rows, pilot)
        rows.to_csv(root / "attempts.csv", index=False)
        summary.to_csv(root / "summary.csv", index=False)
        png = plot(summary, pilot)
        (root / "comparison.png").write_bytes(png)
        desc = (
            "An applicable edit matched the source and parsed as Python. Run the tests to find out if it works."
            if pilot
            else "A fix passes every target, keeps all earlier passes and introduces no new failures."
        )
        sections.append(
            f"<p>{desc} The rate excludes provider failures. Blocked edits, invalid responses and test errors count as misses.</p>"
        )
        sections.append(
            '<img alt="Comparison of rates and median latency" src="data:image/png;base64,'
            + base64.b64encode(png).decode()
            + '">'
        )
        sections.append("<h2>Strategy comparison</h2>" + table(summary))
        sections.append(
            "<p>A dash means usage or prices were unavailable. Cost estimates cover API fees only. Review flagged edits to see why the model changed a file outside the suggested context.</p>"
        )
        ablations = paired(rows, pilot)
        if not ablations.empty:
            ablations.to_csv(root / "ablations.csv", index=False)
            sections.append(
                "<h2>Did removing a tool change the outcome?</h2><p>Positive values favor the full agent. Each row compares only bugs attempted both with and without the tool.</p>"
                + table(ablations)
            )
        failures = rows.loc[~rows.status.isin(["fixed", "applicable"])].copy()
        failures["review_notes"] = ""
        reviews = root / "review_queue.csv"
        if reviews.exists():
            previous = pd.read_csv(reviews, keep_default_na=False)
            keys = ["case", "backend", "condition"]
            notes = dict(zip(map(tuple, previous[keys].values), previous.review_notes, strict=True))
            failures["review_notes"] = [notes.get(tuple(k), "") for k in failures[keys].values]
        failures.to_csv(reviews, index=False)
        sections.append(
            '<h2>Attempt log</h2><input placeholder="Filter by case, strategy or status" aria-label="Filter attempts" oninput="filterRows(this.value)">'
        )
        sections.append(
            table(
                rows[
                    [
                        "case",
                        "model",
                        "condition",
                        "status",
                        "steps",
                        "tool_calls",
                        "input_tokens",
                        "output_tokens",
                        "elapsed_s",
                        "cost_usd",
                    ]
                ],
                "attempts",
            )
        )
    sections.append(
        "<h2>Which bugs could we reproduce?</h2>"
        "<p>Eligible means a target failed on the original code and all targets passed on "
        "the upstream fix. At least one other test passed on the original code. "
        "These checks happen before the model sees the failure.</p>"
        + table(
            controls.reindex(
                columns=[
                    "case",
                    "status",
                    "buggy_pass",
                    "fixed_pass",
                    "target_buggy",
                    "target_fixed",
                ]
            )
        )
    )
    template = (Path(__file__).with_name("report.html")).read_text(encoding="utf-8")
    page = (
        template.replace("@title@", html.escape(title))
        .replace("@counts@", counts)
        .replace("@body@", "".join(sections))
    )
    (root / "report.html").write_text(page, encoding="utf-8")
    print(counts, root / "report.html")
