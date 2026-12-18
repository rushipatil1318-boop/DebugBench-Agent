"""Rebuild the chart, spreadsheets and offline report from the saved pilot runs."""

import base64
import html
import json
from collections import Counter

import pandas as pd
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator

from debugbench.data import ROOT
from debugbench.report import paired, table

DATA = ROOT / "evidence"


def read(name):
    return json.loads((DATA / (name + ".json")).read_text(encoding="utf-8"))


def condense(data):
    records = []
    for row in data:
        label = row["strategy"] + ("-without-" + row["omitted"] if row.get("omitted") else "")
        records.append(
            dict(
                case=row["case"],
                condition=label,
                backend=row["backend"],
                model=row["model"],
                status=row["status"],
                steps=row["steps"],
                tool_calls=sum("tool" in t for t in row["turns"]),
                input_tokens=row.get("input_tokens"),
                output_tokens=row.get("output_tokens"),
                model_s=row["model_s"],
                elapsed_s=row["elapsed_s"],
                replay=row.get("reviewed_replay", {}).get("status", "—"),
            )
        )
    return pd.DataFrame(records)


def draw(frame):
    fig = Figure(figsize=(10.8, 3.8), layout="constrained")
    ax, speed = fig.subplots(1, 2, gridspec_kw={"width_ratios": [1.25, 1]})
    counts = pd.crosstab(frame.condition, frame.status)
    names = ["S1   Log only", "S2   AST context", "S3   Optional tools"]
    left = [0] * 3
    for status, color, title in [
        ("rejected", "#b45428", "Blocked"),
        ("invalid", "#596784", "Invalid"),
        ("applicable", "#117967", "Applicable"),
    ]:
        values = counts[status].tolist()
        bars = ax.barh(names, values, left=left, height=0.52, color=color, label=title)
        ax.bar_label(bars, label_type="center", color="white", weight="bold")
        left = [offset + v for offset, v in zip(left, values, strict=True)]
    medians = frame.groupby("condition").elapsed_s.median()
    bars = speed.barh(["S1", "S2", "S3"], medians, color="#3456a3", height=0.52)
    speed.bar_label(bars, labels=[f"{t:.2f} s" for t in medians], padding=6)
    speed.set_xlim(0, medians.max() * 1.28)
    for axis, title in [(ax, "Where proposals stopped"), (speed, "Median proposal time")]:
        axis.invert_yaxis()
        axis.spines[:].set_visible(False)
        axis.set_axisbelow(True)
        axis.xaxis.set_major_locator(MaxNLocator(integer=True, nbins=5))
        axis.grid(axis="x", color="#e7edf3")
        axis.tick_params(length=0, pad=8, colors="#233959")
        axis.set_title(title, loc="left", pad=16, color="#11223f", weight="bold", size=13)
    ax.legend(ncol=3, loc="lower center", bbox_to_anchor=(0.5, -0.35), frameon=False, fontsize=9)
    fig.savefig(DATA / "pilot.png", dpi=150, bbox_inches="tight")
    return base64.b64encode((DATA / "pilot.png").read_bytes()).decode()


def main():
    controls = pd.DataFrame(read("controls"))
    trials = condense(read("proposals"))
    guided = condense(read("guided"))
    c = read("c")
    assert len(controls) == 48 and controls.status.eq("eligible").sum() == 42
    assert len(trials) == 30 and trials.replay.eq("target_failed").sum() == 4
    image = draw(trials)
    trials.to_csv(DATA / "pilot.csv", index=False)
    overview = (
        trials.groupby("condition")
        .agg(
            attempts=("case", "size"),
            median_s=("elapsed_s", "median"),
            known_tokens=("input_tokens", "count"),
            tool_calls=("tool_calls", "sum"),
        )
        .reset_index()
    )
    overview["median_s"] = overview.median_s.round(2)
    summary = overview.merge(pd.crosstab(trials.condition, trials.status), on="condition")
    parts = [
        "<p><b>Four of 30 edits applied. None fixed the bug.</b> I tried Qwen2.5-Coder 1.5B on the same ten bugs with three different kinds of help. I checked the four edits that applied by rerunning the original tests in a separate Python 3.8 environment.</p>",
        "<aside><strong>One change lost 12 hours.</strong> In youtube-dl-5, the patch stopped "
        "the date parser from crashing. It read 11:15 PM as 11:15 AM. The original assertion "
        "caught the error even though all 80 previously passing tests still passed.</aside>",
        "<p>S1 saw the traceback. S2 also saw nearby functions when available. "
        "S3 could read code, search, rerun tests and inspect the failure in a debugger.</p>",
        f'<img alt="Proposal outcomes and median seconds by strategy" src="data:image/png;base64,{image}">',
        "<h2>Same ten bugs, three strategies</h2>" + table(summary),
        "<p>The harness blocked 14 proposals that tried to change tests. Another 12 had invalid formatting, unmatched source text or invalid Python. Times cover proposal generation only. Some runs shared a CPU, so treat timing differences as approximate.</p>",
        "<h2>What changed when the agent had to investigate?</h2>",
        f"<p>S3 chose no tools in the main pilot. A second run required a tool on turn one, capped at three turns. It made {guided.tool_calls.sum()} calls across {len(guided)} cases. It requested a source read followed by a search each time. Eight reads targeted tests and one targeted an installed dependency. Only one read reached project code. None of the final edits applied.</p>",
    ]
    if (DATA / "ablation.json").is_file():
        reduced = condense(read("ablation"))
        pairs = paired(reduced, pilot=True)
        pairs.to_csv(DATA / "ablations.csv", index=False)
        parts.append(
            "<h2>Removing one tool at a time</h2><p>I compared three bugs per tool. Positive differences favor the full agent. The only edit that applied was a return type annotation proposed without file reads. The test still failed. These numbers measure whether a patch applied and cannot rank tools by fixes.</p>"
            + table(pairs)
        )
    parts.append("<h2>Why each attempt fell short</h2>")
    for review in read("reviews"):
        key = review["case"]
        sample = trials[trials.case.eq(key)]
        parts.append(
            '<details style="border-top:1px solid #d5dfe8;padding:12px 0"><summary style="cursor:pointer"><b>'
            + html.escape(key + "  ·  " + review["title"])
            + "</b></summary><p>"
            + html.escape(review["text"])
            + "</p>"
            + table(sample[["condition", "status", "replay", "model_s"]])
            + "</details>"
        )
    checks = Counter(test["passed"] for row in c for test in row["tests"])
    parts.append(
        f"<h2>C extension</h2><p>GCC compiled {len(c)} IntroClass submissions. {checks[True]} checks matched and {checks[False]} differed under the local output comparison. Offline GDB symbol lookup worked. Live process tracing was unavailable.</p>"
    )
    parts.append(
        '<h2>Attempt log</h2><input placeholder="Filter by case, strategy or status" aria-label="Filter attempts" oninput="filterRows(this.value)">'
        + table(trials.drop(columns=["backend", "model"]), "attempts")
    )
    parts.append(
        "<h2>All screened cases</h2><p>Five cases had collection or fixture errors. One target already passed on the buggy revision. Test counts refer to the selected offline modules.</p>"
        + table(
            controls[["case", "status", "buggy_pass", "fixed_pass", "target_buggy", "target_fixed"]]
        )
    )
    template = (ROOT / "debugbench/report.html").read_text(encoding="utf-8")
    page = (
        template.replace("@title@", "Can a small model fix a real bug?")
        .replace("@counts@", "48 screened · 42 reproducible · 10 in the model pilot")
        .replace("@body@", "".join(parts))
    )
    (DATA / "DebugBench-Pilot.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main()
