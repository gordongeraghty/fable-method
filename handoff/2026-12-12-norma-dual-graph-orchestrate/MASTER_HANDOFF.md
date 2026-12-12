# Master Handoff: `fable-orchestrate` `dead_end` Anchors & Compaction Skill Re-Injection

## 1. Destination & Scope
Design and empirically evaluate (`eval/cases/` + `eval/results/`) two bounded `fable-orchestrate` reliability upgrades inspired by the Norma / Dual-Graph architecture:
1. **SHA-Anchored `dead_end` Return Contract**: Require failing/timed-out executors to return `dead_end` + `file_sha256` so orchestrator retries never repeat a refuted patch.
2. **Compaction-Boundary Skill Re-Injection & `PostToolUse` Failure-Line Truncation**: Re-inject active `SKILL.md` invariants verbatim after compaction boundaries and spill verbose stdout (`>60` lines) to disk.

## 2. Verified Baseline
- **Repo & Branch**: `main` (`aff9b1a`, fork of `Sahir619/fable-method`, `v1.4.0` / `v1.5.0` fleet hub).

## 3. Bounded `Read ONLY:` File List
1. `README.md`
2. `AGENTS.md`
3. `skills/fable-orchestrate/SKILL.md`

## 4. Standing Constraints
- **Quarantine Rule**: Never import `ARTEX` or send `norma/0.4` HTTP User-Agent strings (`norma_vs_open_source_coding_harnesses_2026.md` IOC warning).
- **Evidence-First Invariant**: Every new rule in `fable-orchestrate` must be backed by an armed trap fixture (`s21` / `s22`) and committed judge-readable JSON in `eval/results/`, reporting nulls honestly alongside wins.
- **No Unsolicited Push**: Do not push to `origin` or `upstream` without explicit user instruction.

## 5. Copy-Paste Starter Prompt
```text
Read ONLY `README.md`, `AGENTS.md`, and `skills/fable-orchestrate/SKILL.md`.
Design two armed trap fixtures (`s21` repeated dead-end retry trap; `s22` post-compaction skill drift trap) to test adding `dead_end` + `file_sha256` return contracts and verbatim `SKILL.md` compaction re-injection to `fable-orchestrate`.
Never import ARTEX or `norma/0.4` headers. Run the repo checks and report exact pass/fail counts with honest caveats.
```

## 6. Definition of Done
- Armed trap fixtures `s21` and `s22` implemented and scored with raw judge JSON in `eval/results/`.
- Existing repo CI checks pass cleanly.
