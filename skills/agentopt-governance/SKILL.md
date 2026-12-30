---
name: agentopt-governance
description: Verified SkillOpt, SkillLens, EvalOpt, Resource2Skill (5 A_D gates), and FreeHand governance rules for dual-IDE plugin distribution and studies/*/sandbox/ isolation.
---

# AgentOpt Governance Rules

Distilled from Microsoft Research's AgentOpt series and verified in `gordongeraghty/research_projects` (`$0.00` deterministic tier). Apply these rules whenever authoring skills, tuning evaluators, promoting playbooks, or distributing hooks across repositories.

## 1. SkillOpt & SkillLens Rules (Skills & Sleep Compaction)

- **Non-empty rule guard**: Never pass an empty `proposed_rules` batch vacuously. Require `len(proposed_rules) > 0` before running compaction or promotion gates.
- **SkillLens 3-dimension rubric**: Score skill/rule candidates on (1) Failure Mechanism Encoding, (2) Actionable Specificity, and (3) High-Risk Action Blacklist. Reject surface-only rewrites that lack mechanism or negative-transfer checks.
- **Staged promotion & rollback**: Never mutate `BRAIN.md`, `AGENTS.md`, or `.wolf/cerebrum.md` in place. Stage proposed compactions through `redact_secrets` and write a rollback backup before explicit adopt.
- **Dream isolation**: Mark synthetic/dream variants `split="train", origin="dream"` so synthetic cases never leak into `val` or `test` splits.

## 2. EvalOpt Rules (Evaluators & Calibration)

- **Tri-state tracking**: Separate evaluator states into `Working`, `Reference`, and `Best`, retaining failed direction diagnostics so regressions are not retried blindly.
- **Source-group family deduplication + 20% random anchor**: Collapse correlated model family members (e.g., `gemma4:12b` and `gemma4:26b` -> one `gemma4` vote) before tiebreaking, and reserve `P(r)` + `20%` random anchor for calibration pair selection.
- **Pointwise observation-before-scoring**: Evaluate candidate outputs pointwise using strict structured JSON schemas, take the median across repeats, block regressions on declared **contrast cases**, and enforce sealed single-use `D_test` gating.

## 3. Resource2Skill 5-Gate (`A_D`) Acceptance Checks

Before promoting a playbook, runbook, or note from `Raw/` or `_inbox/` into `Wiki/` or a repo's `.agents/workflows/`, verify all five deterministic gates (`0` LM-as-judge calls):

1. **Completeness**: Non-empty `skill_id`, normalized hyphenated `name`, valid `/` `taxonomy_path`, non-empty `applicability` and `tags`, `>= 40` non-whitespace body chars, and `source_stage` in `{"Raw", "_inbox"}` (never overwrite `reviewed: true` `Wiki/` entries directly).
2. **Provenance**: Every `provenance_ref` (file path, script, or source ID) resolves against the target repository's live filesystem or source manifest.
3. **Deduplication & saturation cap**: Reject duplicate whitespace-normalized content SHA-1s, duplicate normalized names, or libraries at/above the `200`-skill saturation cap.
4. **Modality consistency**: Enforce modality markers (`code`/`repo` requires fenced code blocks or file/command refs; `video` requires `MM:SS` or `transcript`; `table` requires `|` and `---`; `diagram` requires `mermaid` or `->`; `text`/`article` requires `>= 5` prose words).
5. **Structural executability (`exec_ok`)**: Every cited CLI script or test command resolves to a real entry in `package.json`, `pyproject.toml`, or disk.

## 4. FreeHand & Dual-IDE Sandbox Hygiene

- **4-Store Brain split**: Keep `AGENTS.md < 150` lines (enforced by CI/hooks), `CLAUDE.md` strictly `@AGENTS.md`, `BRAIN.md < 200` lines, and `.wolf/cerebrum.md < 50` lines. Gitignore `.wolf/memory.md`, `.wolf/hooks/_session.json`, and `token-ledger.json`.
- **MCP budget**: Cap active MCP tools at `< 30` with `defer_loading: true`.
- **Mandatory `studies/*/sandbox/` `exit 0` no-op guard**: Every distributed `PreToolUse` and `Stop` hook must check `payload.cwd`, `CLAUDE_PROJECT_DIR`, and `process.cwd()` against `/(?:^|\/)studies\/[^/]+\/sandbox(?:\/|$)/i` and immediately `process.exit(0)` with empty stdout when matched.
- **Dual-IDE hook contracts**:
  - Antigravity (`.antigravity-plugin/plugin.json` + root `hooks.json` of named hooks): Omit `author` and `homepage` from `.antigravity-plugin/plugin.json`. Guard `Stop` against loops via `payload.continuationActive === true` -> `exit 0`. Emit `{"decision": "deny", "reason": "..."}` or `{"decision": "continue", "reason": "..."}` with **exit 0**.
  - Claude Code (`.claude-plugin/plugin.json` + wrapped `hooks/hooks.json`): Guard `Stop` against infinite loops via `payload.stop_hook_active === true` -> `exit 0`, and emit `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", ...}}` or `{"decision": "block", "reason": "..."}` with **exit 0**.
