# What went wrong in the ten debugging cases?

[Back to the project](../README.md) · [30 attempts](pilot.csv) · [Model replies and diffs](proposals.json) · [Original test results](controls.json)

I ran each bug three ways. **S1** saw the failure log. **S2** also got nearby code when the syntax tree had a match. **S3** could ask for tools. Only two bugs produced any edits that could be tested. Start with those two to see why a patch can look convincing and still fail.

## youtube-dl-5

**The crash went away, but the parser lost the PM marker.** The date parser received a tuple and called `.timetuple()` on it. S1 removed that call. The test then got a valid Unix timestamp, 43,200 seconds too early.

```python
self.assertEqual(unified_timestamp('May 16, 2016 11:15 PM'), 1463440500)
```

| Attempt | What happened |
|---|---|
| S1 | The test reported `1463397300 != 1463440500`. All 80 previous passes held. |
| S2 | The proposed text to replace in `date_formats` didn't match the file. |
| S3 | The model started to make the same change as S1 but never finished the JSON string. |

I’d pair the same date at 11:15 AM and 11:15 PM in a follow-up test. Both should parse and the results should differ by exactly twelve hours.

[Original parser](https://github.com/ytdl-org/youtube-dl/blob/b02b960c6bba834d9e7199ac53430c7933079dc8/youtube_dl/utils.py#L1118) · [Regression test](https://github.com/ytdl-org/youtube-dl/blob/7dc2a74e0ac9cfa74cc9de6f586ffd5cc8bac0d9/test/test_utils.py#L311)

## youtube-dl-16

**All three edits applied to the subtitle converter. None made it through the test.** The converter tried to replace text in a byte string. S1 and S3 encoded both arguments, so execution reached the XML parser two lines later.

```python
dfxp_data = dfxp_data.replace(ns.encode(), k.encode())  # S1
dfxp = compat_etree_fromstring(dfxp_data.encode('utf-8'))
```

The second line tried to encode bytes again and raised `AttributeError`. S2 swapped the arguments, leaving the original type mismatch. The useful debugging question here is where the conversion between bytes and text should happen. Looking only at the first failing line misses the next use of the same value.

## Eight cases where no patch reached the tests

| Bug | What failed | What the model missed |
|---|---|---|
| youtube-dl-1 | A video with `is_live=False` matched the live filter. | S1 tried to reverse the assertion. The filter needs to distinguish an explicit false flag from a missing key. |
| youtube-dl-3 | An incomplete HTML entity hid a valid one just after it. | S1 changed the input. The parser needs to stop at the second ampersand. |
| youtube-dl-4 | The JavaScript interpreter couldn't handle `x()`. | S1 tried to use a constant. A general solution also needs to treat empty parentheses as zero arguments. |
| youtube-dl-6 | A missing subtitle time became `0.0`. | S1 put the expected answer at the test call site. A missing time and a subtitle starting at zero have different meanings. |
| youtube-dl-7 | The converter kept extra backslashes before apostrophes. | S1 tried to serialize the output again. The escaping happens earlier when reading the quoted string. |
| youtube-dl-11 | A regular expression received an integer. | S1 attempted another string operation. An integer can skip punctuation cleanup entirely. |
| tqdm-3 | Checking a progress bar as a Boolean raised a type error for a generator. | S1 and S2 edited the test helper. The progress bar needs to handle an unknown length. |
| PySnooper-3 | A nested writer tried to open a file using an undefined name. | The enclosing function already had the path as `output`. The proposals focused on the test. |

## Did the agent use its tools?

In the main pilot, S3 answered on the first turn in all ten cases. I ran a [second experiment](guided.json) requiring a tool on turn one. Each attempt requested a file and then searched the code. Eight reads targeted tests and one targeted an installed dependency. Only the read of `youtube_dl/jsinterp.py` succeeded. None of the ten proposals applied.

A [smaller comparison](ablations.csv) removed one tool at a time for three bugs. The only edit that applied added a return type annotation. The original assertion still failed. There are too few cases to rank the tools.

## Check the numbers

- [controls.json](controls.json) records the 48 original checks, including the six exclusions.
- [pilot.csv](pilot.csv) has one row per attempt. A blank token count means the provider didn't return complete usage. A dash in the replay column means there was no patch to run.
- [proposals.json](proposals.json) includes the four `reviewed_replay` records. The other proposals stopped before execution.
- [ablation.json](ablation.json) contains the tool comparison. [c.json](c.json) belongs to the separate [C exercise](../extensions/c/README.md).

Download [DebugBench-Pilot.html](DebugBench-Pilot.html) and open it locally to filter the results offline. To rebuild the report from these records, run `python -m tools.evidence` from the repository root after [setup](../docs/setup.md).
