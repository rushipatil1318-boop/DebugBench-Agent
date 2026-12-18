# IntroClass debugging lab

Ten real submissions from four C assignments use one positive and one negative black-box input per submission. See cases.json for input, expected output and upstream paths. Original source and tests come from [IntroClass](https://github.com/BugZooOrg/IntroClass/tree/3f7125320fbe9f1a20fb65ff7dadad6d6ac37289) under the bundled BSD license.

Run the following from the repository root on a disposable Linux system. The script compiles the bundled sources with debug information and executes them on the host with a timeout. It never applies a model edit.

```bash
python extensions/c/run.py
python extensions/c/run.py --symbols --out runs/c-symbols.json
python extensions/c/run.py --gdb --out runs/c-live.json
```

The local checker compares extracted answer sequences to avoid false differences in prompts. A repeated answer is considered a mismatch. This differs from some of the original graders. In median-1c2bb3a4, the input with three equal values printed the same answer three times. This explains why 20 checks produced nine matches and eleven differences. All ten submissions compiled. Offline GDB 16.3 symbol lookup worked on every mismatch. The current environment blocked live process tracing. The live mode is intended for a machine with debugger access and stops just after the last input read to inspect the stack and local variables.

These results describe a separate C debugging exercise. They are excluded from Python repair statistics.
