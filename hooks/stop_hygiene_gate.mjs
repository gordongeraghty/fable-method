#!/usr/bin/env node
/**
 * Dual-IDE Fast (<1s) Cross-Platform Stop Hygiene Gate (`stop_hygiene_gate.mjs`)
 *
 * Verified against Nov 2026 Antigravity & Claude Code Stop contracts:
 *   - Short-circuits immediately if `payload.stop_hook_active === true` (Claude Code) or
 *     `payload.continuationActive === true` (Antigravity), to prevent an infinite Stop loop.
 *   - Resolves workspace root via `payload.cwd || process.env.CLAUDE_PROJECT_DIR || process.cwd()`
 *     (since Antigravity plugin hooks execute with `cwd = <plugin_root>`).
 *   - Checks: (1) root scratch `.py` pollution, (2) unresolved Git merge-conflict markers on dirty files,
 *     (3) `AGENTS.md < 150` lines, and (4) `CLAUDE.md == @AGENTS.md`.
 *   - Inverted verb handling on violation (`exit 0` in both):
 *       * Claude Code: `{"decision": "block", "reason": "..."}`
 *       * Antigravity: `{"decision": "continue", "reason": "..."}` (keeps agent working to fix hygiene).
 */
import { execSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const chunks = [];
if (!process.stdin.isTTY) {
  for await (const chunk of process.stdin) {
    chunks.push(chunk);
  }
}
const raw = Buffer.concat(chunks).toString("utf8").trim();
let payload = {};
if (raw) {
  try {
    payload = JSON.parse(raw);
  } catch {
    payload = {};
  }
}

// Mandatory infinite-loop breaker. Antigravity also reports turns the user cancelled or that hit an error or a limit: let those end.
if (
  payload.stop_hook_active === true ||
  payload.continuationActive === true ||
  /^(?:USER_CANCELED|ERROR|MAX_\w+)$/.test(payload.terminationReason)
) {
  process.exit(0);
}

function isInsideStudySandbox(dirPath) {
  return /(?:^|\/)studies\/[^/]+\/sandbox(?:\/|$)/i.test(String(dirPath || "").replace(/\\/g, "/"));
}

if ([payload.cwd, process.env.CLAUDE_PROJECT_DIR, process.cwd()].some(isInsideStudySandbox)) {
  process.exit(0);
}

// CLAUDECODE is inherited by anything started from Claude Code, so an Antigravity-shaped payload outranks it.
const isClaude = Boolean(payload.hook_event_name || (process.env.CLAUDECODE && !payload.hookEventName));
const root = payload.cwd || process.env.CLAUDE_PROJECT_DIR || process.cwd();
const violations = [];

if (fs.existsSync(root)) {
  const bannedRootPatterns = [/^(dummy|fix|fix_test|patch_test|get_diff|temp|scratch).*\.py$/i];
  for (const entry of fs.readdirSync(root)) {
    if (bannedRootPatterns.some((re) => re.test(entry))) {
      violations.push(`Root scratch file detected: ${entry} (move scratch scripts outside repo root).`);
    }
  }

  // Fast merge-conflict marker scan over modified/untracked files (`<<<<<<<`, `>>>>>>>`)
  if (fs.existsSync(path.join(root, ".git"))) {
    try {
      const dirtyLines = execSync("git status --porcelain", { cwd: root, encoding: "utf8" })
        .split(/\r?\n/)
        .filter(Boolean);
      // A bare ======= is also a Markdown heading underline, so only the outer markers count.
      const conflictRe = /^(<{7}\s|>{7}\s)/m;
      for (const line of dirtyLines) {
        const relFile = line.slice(3).trim().replace(/^"(.*)"$/, "$1");
        const fullPath = path.join(root, relFile);
        if (fs.existsSync(fullPath) && fs.statSync(fullPath).isFile() && fs.statSync(fullPath).size < 2_000_000) {
          const content = fs.readFileSync(fullPath, "utf8");
          if (conflictRe.test(content)) {
            violations.push(`Unresolved Git merge-conflict markers detected in ${relFile}.`);
          }
        }
      }
    } catch {
      // Ignore git CLI errors in non-standard sandboxes
    }
  }

  const agentsPath = path.join(root, "AGENTS.md");
  if (fs.existsSync(agentsPath)) {
    const parts = fs.readFileSync(agentsPath, "utf8").split(/\r?\n/);
    // A line break at the end of the file does not start another line.
    const lines = parts.at(-1) === "" ? parts.length - 1 : parts.length;
    if (lines >= 150) {
      violations.push(`AGENTS.md has ${lines} lines (must stay strictly < 150 lines).`);
    }
  }

  const claudePath = path.join(root, "CLAUDE.md");
  if (fs.existsSync(claudePath) && fs.existsSync(agentsPath)) {
    const claudeTxt = fs.readFileSync(claudePath, "utf8").trim();
    if (claudeTxt !== "@AGENTS.md") {
      violations.push(`CLAUDE.md drifted from '@AGENTS.md' (found ${claudeTxt.length} chars).`);
    }
  }
}

if (violations.length > 0) {
  const reason = "STOP HYGIENE GATE FAILED:\n- " + violations.join("\n- ");
  if (isClaude) {
    process.stdout.write(JSON.stringify({ decision: "block", reason }) + "\n");
  } else {
    process.stdout.write(JSON.stringify({ decision: "continue", reason }) + "\n");
  }
  process.exit(0);
}

process.exit(0);
