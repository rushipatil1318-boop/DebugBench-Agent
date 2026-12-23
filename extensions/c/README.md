# Debugging ten small C programs

One program found the right median and still failed. When all three inputs were equal, [median-1c2bb3a4.c](median-1c2bb3a4.c) printed the answer three times. The checker expected one answer. That explains why one input marked positive in the original dataset failed here.

These ten [IntroClass](../../THIRD_PARTY.md) submissions cover four assignments. Each has two [recorded inputs and expected answers](cases.json). GCC compiled all ten. The checker compared the sequence of answers while ignoring prompts. **Nine of 20 checks matched** and eleven differed. The [saved results](../../evidence/c.json) include the expected and observed answers.

## Inspect a mismatch

Run from the repository root on a disposable Linux machine with Python and GCC. These commands compile and execute the supplied programs directly on the host. A timeout limits each execution. The last two commands also need GDB.

```bash
python extensions/c/run.py
python extensions/c/run.py --symbols --out runs/c-symbols.json
python extensions/c/run.py --gdb --out runs/c-live.json
```

The first command prints two outcomes per program in input order. Use `--symbols` to locate `main` without tracing a process. That worked for all eleven mismatches with GDB 16.3. Use `--gdb` on a machine that permits tracing to inspect the stack and local variables just after the final input read. The [live run](https://github.com/rushipatil1318-boop/DebugBench-Agent/actions/runs/51175115499) captured [stack frames and local variables](../../evidence/c-live.json) for all eleven mismatches.

For example, the first failure in `smallest-2694af73.c` stopped with `a = b = c = 2` and `d = 3`. Strict comparisons ruled out all three tied minima, so the program printed no answer.

Use the [manual workflow](../../.github/workflows/gdb.yml) to repeat the run.

This exercise uses the [original submissions and license](LICENSE). It runs independently of the Python model comparison.
