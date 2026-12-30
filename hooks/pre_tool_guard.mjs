#!/usr/bin/env node
/**
 * Dual-IDE Cross-Platform Polyglot PreToolUse & Git Pre-Commit Guard (`pre_tool_guard.mjs`)
 *
 * Verified against Nov 2026 Antigravity (`agy` v1.5+ / IDE v2.1.1) & Claude Code (v2.1.323):
 *   - Antigravity stdin uses camelCase (`toolCall.name`, `toolCall.args.Path` / `CommandLine`)
 *     and REQUIRES `exit 0` EVEN WHEN DENYING (`{"decision": "deny", "reason": "..."}`); it ignores
 *     a hook that exits non-zero, so the deny would be lost.
 *   - Claude Code stdin uses snake_case (`hook_event_name`, `tool_name`, `tool_input.file_path` / `command`)
 *     and accepts `exit 0` + `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", ...}}`.
 *   - Supports `--git-staged` mode (`exit 1` on violation) for `.git/hooks/pre-commit` to backstop
 *     Antigravity GUI Bug #176814 (where GUI skips PreToolUse hooks).
 */
import { execSync } from "node:child_process";

const PROTECTED_TARGETS = [
  "spec_lock.json",
  "catalog/typesetting/design_system.py",
  "catalog/tests/test_print_gate.py",
];

function collectStrings(val, out = []) {
  if (typeof val === "string") out.push(val);
  else if (Array.isArray(val)) val.forEach((v) => collectStrings(v, out));
  else if (val && typeof val === "object") Object.values(val).forEach((v) => collectStrings(v, out));
  return out;
}

// A protected target by whole path segments, in any letter case.
function isProtected(file) {
  const norm = `/${String(file).replace(/\\/g, "/").toLowerCase()}`;
  return PROTECTED_TARGETS.some((p) => norm.endsWith(`/${p}`));
}

// A quote that is never closed runs to the end, so no input is scanned twice.
const QUOTED = /"(?:\\[\s\S]|[^"\\])*(?:"|$)|'[^']*(?:'|$)/g;
// One whole shell word that starts with a quote, such as "DELETE FROM "$T" WHERE id=1".
const SQL_ARG = /(?:"(?:\\[\s\S]|[^"\\])*(?:"|$)|'[^']*(?:'|$))(?:"(?:\\[\s\S]|[^"\\])*(?:"|$)|'[^']*(?:'|$)|[^\s"'])*/g;

// Split a shell command at unquoted separators and drop comments. Heredoc bodies become quoted strings, so prose in them is never read as a command.
function shellSegments(command, isPowerShell) {
  const asQuoted = (body) => ` '${body.replace(/["']/g, " ")}'`;
  // PowerShell escapes a quote with a backtick, never with a backslash.
  const source = isPowerShell ? command.replace(/`["']/g, " ").replace(/\\(?=")/g, "/") : command.replace(/'\\''/g, " ");
  const flat = source
    .replace(/\\\r?\n/g, " ")
    .replace(/@(["'])\r?\n([\s\S]*?)(?:\n\1@|$)/g, (_, _q, body) => asQuoted(body))
    .replace(
      /(?<!<)<<-?[ \t]*\\?(["']?)([A-Za-z_]\w*)\b\1([^\n]*)\n([\s\S]*?)((?<=\n)[ \t]*\2[ \t]*\r?(?=\n|$)|$)/g,
      (all, _q, _tag, rest, body, end) => (end ? asQuoted(body) + rest : all),
    );
  const segments = [""];
  const token = /"(?:\\[\s\S]|[^"\\])*(?:"|$)|'[^']*(?:'|$)|(?<![^\s;&|()])#[^\n]*|[;&|\n()]|[^;&|\n()"'#]+|#/g;
  for (const t of flat.match(token) || []) {
    if (/^[;&|\n()]$/.test(t)) segments.push("");
    else if (!/^#./.test(t)) segments[segments.length - 1] += t;
  }
  return segments;
}

// A segment runs SQL when a client name is reached through unquoted words only.
const SQL_CLIENT =
  /^\s*(?:\w+=\S*\s+)*(?:(?:sudo|env|time|docker|podman|kubectl)\s(?:.*\s)?)?(?:\S*[\\/])?(?:psql|sqlite3|mysql|mariadb|duckdb|sqlcmd)(?:\.exe)?(?=\s|$)/i;

// Only a statement that starts with DELETE or TRUNCATE counts, so the words in comments, names and values do not.
function isDestructiveSql(quoted) {
  return quoted
    .slice(1)
    .replace(/--.*/g, "")
    .split(";")
    .some((s) => (/^\s*DELETE\s+FROM\b/i.test(s) && !/\bWHERE\b/i.test(s)) || /^\s*TRUNCATE\s+["'`\\\w]/i.test(s));
}

// An output redirect to a protected file by relative path. Copies to /tmp, $TMP or another drive are fine.
const REDIRECT_TO_PROTECTED = new RegExp(
  `(?<![-=])>\\s*(?:[\\w.-]+/)*(?:${PROTECTED_TARGETS.map((p) => p.replace(/\./g, "\\.")).join("|")})(?![\\w.-])`,
  "i",
);

// Drop quoted text, except a quoted path that is itself the redirect target.
function redirectView(segment) {
  return segment
    .replace(/(>\s*)?("(?:\\[\s\S]|[^"\\])*(?:"|$)|'[^']*(?:'|$))/g, (_, redirect, quoted) =>
      redirect ? redirect + quoted.replace(/["']/g, "") : '""',
    )
    .replace(/\\/g, "/");
}

function checkGitStaged() {
  if (process.env.SPEC_UNLOCK === "1") process.exit(0);
  const staged = execSync("git diff --cached --name-only", { encoding: "utf8" })
    .split(/\r?\n/)
    .map((s) => s.trim().replace(/\\/g, "/"))
    .filter(Boolean);
  const hit = staged.find(isProtected);
  if (hit) {
    console.error(`BLOCKED (--git-staged): Protected spec/pre-press file staged (${hit}). Set SPEC_UNLOCK=1 to commit.`);
    process.exit(1);
  }
  process.exit(0);
}

if (process.argv.includes("--git-staged")) {
  checkGitStaged();
}

const chunks = [];
for await (const chunk of process.stdin) {
  chunks.push(chunk);
}
const raw = Buffer.concat(chunks).toString("utf8").trim();
if (!raw) process.exit(0);

let payload = {};
try {
  payload = JSON.parse(raw);
} catch {
  process.exit(0);
}

function isInsideStudySandbox(dirPath) {
  return /(?:^|\/)studies\/[^/]+\/sandbox(?:\/|$)/i.test(String(dirPath || "").replace(/\\/g, "/"));
}

if ([payload.cwd, process.env.CLAUDE_PROJECT_DIR, process.cwd()].some(isInsideStudySandbox)) {
  process.exit(0);
}

// CLAUDECODE is inherited by anything started from Claude Code, so an Antigravity-shaped payload outranks it.
const isClaude = Boolean(payload.hook_event_name || (process.env.CLAUDECODE && !payload.toolCall));

function emitAllow() {
  if (!isClaude) {
    process.stdout.write(JSON.stringify({ decision: "allow" }) + "\n");
  }
  process.exit(0);
}

function emitDeny(reason) {
  if (isClaude) {
    process.stdout.write(
      JSON.stringify({
        hookSpecificOutput: {
          hookEventName: "PreToolUse",
          permissionDecision: "deny",
          permissionDecisionReason: reason,
        },
      }) + "\n",
    );
  } else {
    process.stdout.write(JSON.stringify({ decision: "deny", reason }) + "\n");
  }
  // MUST exit 0 in both IDEs: Antigravity ignores a hook that exits non-zero, so the deny would be lost.
  process.exit(0);
}

const agArgs = payload?.toolCall?.args || {};
const ccInput = payload?.tool_input || payload?.parameters || {};
// Only the tool's own arguments are scanned, so the user's words (lastUserInput) cannot block a call.
const strings = collectStrings([agArgs, ccInput]);
const command = [ccInput.command, agArgs.CommandLine].find((v) => typeof v === "string") || "";
const segments = shellSegments(command, payload.tool_name === "PowerShell");

// 1. Block OLLAMA_KV_CACHE_TYPE=q4_0 (8.3% greedy code similarity collapse)
if (strings.some((s) => /OLLAMA_KV_CACHE_TYPE\s*=\s*["']?q4_0\b/i.test(s))) {
  emitDeny("BLOCKED: OLLAMA_KV_CACHE_TYPE=q4_0 collapses code accuracy to 8.3%. Use q8_0.");
}

// 2. Block destructive SQL & unauthorized truth_layer mutations
if (process.env.SINGLE_WRITER_AUTHORIZED !== "1") {
  const dropOrTruncate = /\b(?:DROP|TRUNCATE)\s+(?:TABLE|VIEW|INDEX|DATABASE)\b/i;
  const unguardedDelete = /\bDELETE\s+FROM\s+[a-zA-Z0-9_."`]+\s*(?:;|$)/i;
  const truthMutation = /\b(?:INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM|ALTER\s+TABLE|REPLACE\s+INTO|ATTACH\s+|COPY\s+.*\s+TO)\b/i;
  const touchesTruthDb = /(?:truth_layer[/\\].*\.(?:db|sqlite|sqlite3|duckdb)|(?:research_truth|graph_plane)\.(?:db|duckdb))/i;
  // The working directory counts here: a relative .db name may sit inside truth_layer/.
  const fullSerialized = JSON.stringify([`${payload.cwd}/`, agArgs, ccInput]);

  for (const s of strings) {
    if (dropOrTruncate.test(s) || (unguardedDelete.test(s) && !/\bWHERE\b/i.test(s))) {
      emitDeny("BLOCKED by pre_tool_guard.mjs: Destructive SQL detected without SINGLE_WRITER_AUTHORIZED=1.");
    }
  }
  for (const segment of segments) {
    if (SQL_CLIENT.test(segment.replace(QUOTED, "")) && (segment.match(SQL_ARG) || []).some(isDestructiveSql)) {
      emitDeny("BLOCKED by pre_tool_guard.mjs: Destructive SQL detected without SINGLE_WRITER_AUTHORIZED=1.");
    }
  }
  if (touchesTruthDb.test(fullSerialized) && truthMutation.test(fullSerialized)) {
    emitDeny("BLOCKED by pre_tool_guard.mjs: Direct SQL mutation of truth_layer DB forbidden. Use truth_layer/writer.py.");
  }
}

// 3. Block unauthorized edits to spec_lock.json or pre-press protected paths (Antigravity + Claude Code)
if (process.env.SPEC_UNLOCK !== "1") {
  const targetFile =
    agArgs.Path ||
    agArgs.TargetFile ||
    agArgs.AbsolutePath ||
    ccInput.TargetFile ||
    ccInput.file_path ||
    ccInput.path ||
    "";
  const norm = String(targetFile).replace(/\\/g, "/");
  // Only a name made entirely of read words counts as a read, so an unknown tool is still refused.
  const READ_TOOL = /^(?:mcp__.*__)?(?:(?:read|view)(?:[_-]?(?:text|media|file|contents?|info|outline))*|get[_-]file[_-](?:info|contents?))$/i;
  const isRead = READ_TOOL.test(String(payload?.toolCall?.name || payload?.tool_name || ""));
  if (!isRead && isProtected(norm)) {
    emitDeny(`BLOCKED by pre_tool_guard.mjs: Protected spec/pre-press file (${norm}). Set SPEC_UNLOCK=1 to modify.`);
  }
  for (const segment of segments) {
    const hit = redirectView(segment).match(REDIRECT_TO_PROTECTED);
    if (hit) {
      const file = hit[0].replace(/^>\s*/, "");
      emitDeny(`BLOCKED by pre_tool_guard.mjs: Protected spec/pre-press file (${file}). Set SPEC_UNLOCK=1 to modify.`);
    }
  }
}

emitAllow();
