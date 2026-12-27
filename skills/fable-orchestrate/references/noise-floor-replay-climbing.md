# Example: dispatching a performance task

This is an example. It adds no rule, and none of the skill's trap tests measure it. The rules are in [../SKILL.md](../SKILL.md).

It shows one way to write a contract when the goal is speed: less latency, less main-thread blocking, less memory or more throughput. The idea is to replay the same workload before and after each change, and to keep a change only when the gain is larger than the normal variation between runs (the "noise floor").

Source, opened 28 December 2026: [How Perplexity made sessions faster](https://www.perplexity.ai/hub/blog/how-perplexity-made-sessions-faster). It describes a replay harness, a baseline with a noise floor, one change at a time, and a check that the output stays identical. The dispatch steps and the contract below are this repo's own adaptation.

## Why unit tests are not enough

- **Mixed changes.** With three optimizations in one diff, a gain from one can hide a loss from another.
- **Noise.** Timings vary between runs because of caches, garbage collection and other work on the machine. A single faster run proves little.
- **Changed output.** Caching, paging or skipping work can look faster because something is now missing.

## One way to run it

| Step | Who | What comes back |
|---|---|---|
| 1. Choose the metric | Orchestrator, with the user | One or two numbers a user would notice, and a way to check that the output is unchanged |
| 2. Measure the noise | Executor | A replay script on fixed, synthetic data, and the median and spread of repeated runs, before any production code changes. Name the spread you use, for example the interquartile range |
| 3. Try one change | Executor | The same replay, before and after one change. Keep it if the output is identical and the gain is larger than the spread. Otherwise undo that change and return it as a `dead_end` (rule 11) |
| 4. Check | Verifier, not the executor | The replay run again by someone else, one kept change at a time. The orchestrator still re-runs the gates itself (rule 10) |

Choose the number of runs from the spread you measure: the noisier the workload, the more runs it needs. State the number in the report. Keep cold and warm runs apart, because they answer different questions.

## Example contract

The file names and numbers are invented.

```
FILES: src/session/load.ts, bench/replay-session.mjs
ACCEPT: median cold load over 10 runs improves by more than the baseline spread;
  the rendered output is identical to the baseline; the report has the diff of each
  kept change and a before-and-after table with its number of runs, median, p95 and
  spread (interquartile range)
CONSTRAINTS: <the standing prohibitions, fable-method Step 4 rule 8, pasted in full>;
  measure the baseline before editing src/; one change per iteration; undo only your
  own change when it fails, and return dead_end: true, file_sha256 and a short reason
  for it; stop after three failed changes; touch no other file
MODEL: mid tier
VERIFY: node bench/replay-session.mjs --runs 10, which also compares the rendered
  output with the baseline; then the existing test suite; paste both outputs
```

## Ideas to try in web apps

The article describes these changes in its own app, some with separate measurements and some without. Treat each one as a guess to measure in yours.

- Load only the first page of a long history. Fetch older entries when the user scrolls up, and restore the scroll position afterwards.
- Give side panels their own small request, so they do not need the full history.
- Start loading when the user hovers over a link for about 100 ms, and let the click reuse that request.
- Keep the measured row heights in a virtualized list when new rows arrive.
- Do not create a new object for `dangerouslySetInnerHTML` on every render. In the article, this made WebKit recalculate styles across the page.
