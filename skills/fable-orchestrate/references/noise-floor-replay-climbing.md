# Noise-Floor Replay Climbing for Performance Optimization Tasks

This reference defines the execution contract for `fable-orchestrate` and `fable-loop` when an agent optimizes runtime latency, main-thread blocking, memory footprint, or throughput. It adapts the persistent replay-harness loop documented by [Perplexity Engineering](https://www.perplexity.ai/hub/blog/how-perplexity-made-sessions-faster) alongside the SHA-pinned replay task rules in `open-factory-spec-mapping.md`.

## 1. Why Performance Tasks Fail Without a Noise-Floor Gate

Standard unit tests assert binary functional correctness, not latency distribution. When a coding agent attempts performance work without a pinned replay harness:

1. **Multi-variable confounding:** Stacking three optimizations in one diff hides whether change B regressed half of the gain from change A.
2. **Jitter false positives:** Single-run wall-clock timings routinely fluctuate by `5%` to `20%` due to OS page-cache warmth, GC pauses, and background CPU scheduling, causing agents to commit dead weight.
3. **Silent output drift:** Aggressive caching, lazy pagination, or skipped renders improve speed by subtly dropping required UI state or metadata.

## 2. The 4-Stage Performance Climbing Protocol

When dispatching a performance wave in `fable-orchestrate` (or iterating inside `fable-loop`), enforce these four stages in order:

| Stage | Owner | Required Artifact & Acceptance Rule |
| :--- | :--- | :--- |
| **1. Metric Selection** | Orchestrator / Human | Name `1` to `2` user-facing metrics (for example initial content load `p50`/`p95` and post-render main-thread blocking window) plus an output-parity oracle. |
| **2. Harness & Noise Floor** | Worker (Setup) | Commit or stage a deterministic replay script pinned to fixed synthetic/anonymized fixtures. Run `N >= 6` alternating cold/warm trials before editing production code to record baseline `median` and `IQR` (the noise floor). |
| **3. Single-Variable Climb** | Worker (Loop) | Apply **strictly one logical optimization per iteration**. Re-run the exact same `N >= 6` workload. Keep the diff only if output parity passes `100%` and the median delta clears the measured noise band. Otherwise `git checkout` / revert immediately and test the next hypothesis. |
| **4. Regression Ratchet** | Judge / CI Audit | `fable-judge` (running on an independent scorer model) verifies single-variable attribution, checks before-and-after receipts, and promotes any confirmed production regression into a permanent replay fixture. |

## 3. Dispatch Contract Template (`ACCEPT` & `VERIFY` Fields)

Include these constraints verbatim in `fable-orchestrate` dispatch blocks for latency or rendering tickets:

- `CONSTRAINTS`: Measure baseline median and run-to-run variance across at least 6 alternating runs before modifying target files. Test one isolated hypothesis per commit. Revert any change whose delta sits inside baseline variance or alters functional output.
- `ACCEPT`: Attach a before-and-after table reporting `N`, `p50`, `p95`, and variance for each kept commit, plus proof of output parity.
- `VERIFY`: Replay harness exits `0` and target metric improves beyond the baseline noise floor without breaking existing test suites.

## 4. High-Yield Frontend Audit Checklist (React & Virtualized Views)

When profiling slow session loads or frame drops in browser and desktop React applications, prioritize these empirically verified bottlenecks in order:

1. **Bound initial pagination:** Load only the visible first page (for example `20` items instead of `100+`) and fetch older pages strictly on upward user scroll while restoring `[anchorId, pixelOffset]` on prepend.
2. **Decouple sidebar/panel summaries:** Serve auxiliary panels (file lists, citations, summary stats) from an independent lightweight endpoint or query rather than scanning full history arrays on the main thread.
3. **Prefetch on intentional hover (`~100 ms`):** Start route/data fetches after a `100 ms` pointer hover using the identical query-cache key so click navigation adopts the in-flight request (skipping slow or data-saver connections).
4. **Preserve virtualizer height caches on append:** Never wipe measured row heights when new items arrive; `ResizeObserver` does not re-fire on unchanged existing rows.
5. **Eliminate fresh inline object identities:** Hoist or memoize `{ __html: css }` objects passed to `dangerouslySetInnerHTML` (which otherwise force full-page WebKit/Chromium style recalculations on every render) and read rapidly streaming state via `useRef` inside toolbar click handlers rather than shared context dependencies.
