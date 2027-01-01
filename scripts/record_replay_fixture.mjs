#!/usr/bin/env node
/**
 * Deterministic replay-fixture recorder for fable-judge regression evaluation.
 * Zero external dependencies (Node >= 18 ESM).
 *
 * Flags:
 *   --self-test                  Run built-in verification checks and print SELF_TEST_OK
 *   --input <path>               Read JSON object or JSONL trace from file (default: stdin)
 *   --output <path>              Write JSONL fixture output to file (default: stdout)
 *   --created-by <str>           Actor or harness identifier
 *   --creation-source <enum>     One of: human | mcp | subagent | scheduled
 *   --sender-thread-id <str>     Optional parent orchestration thread/session id
 *   --clean-room                 Strip <think>...</think> blocks recursively from strings
 *   --help                       Show usage summary
 */

import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const FIXTURE_SCHEMA = "fable-replay-fixture.v1";
export const VALID_CREATION_SOURCES = new Set(["human", "mcp", "subagent", "scheduled"]);

const THINK_BLOCK_RE = /<think>[\s\S]*?<\/think>\s*/gi;
const BEARER_TOKEN_RE = /\bBearer\s+[A-Za-z0-9._~+/=-]+/gi;
const SECRET_TOKEN_PATTERNS = [
  /\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{4,}/g,
  /\bAIza[A-Za-z0-9_-]{4,}/g,
  /\bghp_[A-Za-z0-9_]{4,}/g,
  /\bgithub_pat_[A-Za-z0-9_]{4,}/g,
  /\boc_[A-Za-z0-9_-]{4,}/g,
];

/**
 * Redact known API key and bearer token patterns from a string.
 */
export function redactSecrets(value) {
  let result = value.replace(BEARER_TOKEN_RE, "Bearer [REDACTED]");
  for (const re of SECRET_TOKEN_PATTERNS) {
    result = result.replace(re, "[REDACTED]");
  }
  return result;
}

/**
 * Recursively sanitize strings (optional <think> stripping + secret redaction)
 * and canonicalize object keys in sorted lexicographical order.
 */
export function sanitizeAndCanonicalize(value, options = {}) {
  const { cleanRoom = false } = options;

  if (typeof value === "string") {
    const cleaned = cleanRoom ? value.replace(THINK_BLOCK_RE, "") : value;
    return redactSecrets(cleaned);
  }
  if (Array.isArray(value)) {
    return value.map((item) => sanitizeAndCanonicalize(item, options));
  }
  if (value !== null && typeof value === "object") {
    const sorted = {};
    for (const key of Object.keys(value).sort()) {
      const next = value[key];
      if (next === undefined) continue;
      Object.defineProperty(sorted, key, {
        value: sanitizeAndCanonicalize(next, options),
        enumerable: true,
        configurable: true,
        writable: true,
      });
    }
    return sorted;
  }
  return value;
}

/**
 * Build a single deterministic sorted-key fixture record.
 */
export function buildFixtureRecord(rawPayload, meta = {}) {
  const createdBy = meta.created_by ? String(meta.created_by) : "unknown";
  const creationSource = meta.creation_source ? String(meta.creation_source) : "human";
  if (!VALID_CREATION_SOURCES.has(creationSource)) {
    throw new Error(
      `Invalid creation_source "${creationSource}". Expected one of: ${Array.from(VALID_CREATION_SOURCES).join(", ")}`
    );
  }
  const senderThreadId =
    meta.sender_thread_id === undefined || meta.sender_thread_id === null || meta.sender_thread_id === ""
      ? null
      : String(meta.sender_thread_id);
  const recordedAt = meta.recorded_at ? String(meta.recorded_at) : new Date().toISOString();
  const cleanRoom = Boolean(meta.clean_room);

  const canonicalPayload = sanitizeAndCanonicalize(rawPayload, { cleanRoom });
  const payloadSha256 = crypto
    .createHash("sha256")
    .update(JSON.stringify(canonicalPayload), "utf8")
    .digest("hex");

  return {
    created_by: createdBy,
    creation_source: creationSource,
    payload: canonicalPayload,
    payload_sha256: payloadSha256,
    recorded_at: recordedAt,
    schema: FIXTURE_SCHEMA,
    sender_thread_id: senderThreadId,
  };
}

/**
 * Parse a single JSON value or newline-delimited JSONL records.
 */
export function parseTraceInput(text) {
  const trimmed = String(text ?? "").trim();
  if (!trimmed) {
    throw new Error("Input trace is empty");
  }
  try {
    return [JSON.parse(trimmed)];
  } catch {
    const records = [];
    const lines = trimmed.split(/\r?\n/);
    for (let i = 0; i < lines.length; i += 1) {
      const line = lines[i].trim();
      if (!line) continue;
      try {
        records.push(JSON.parse(line));
      } catch (err) {
        throw new Error(`Invalid JSON on line ${i + 1}: ${err.message}`);
      }
    }
    if (records.length === 0) {
      throw new Error("Input trace contains no JSON records");
    }
    return records;
  }
}

function parseCliArgs(argv) {
  const opts = {
    selfTest: false,
    help: false,
    input: null,
    output: null,
    createdBy: "unknown",
    creationSource: "human",
    senderThreadId: null,
    cleanRoom: false,
  };

  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    switch (arg) {
      case "--self-test":
        opts.selfTest = true;
        break;
      case "--help":
      case "-h":
        opts.help = true;
        break;
      case "--clean-room":
        opts.cleanRoom = true;
        break;
      case "--input":
        if (i + 1 >= argv.length) throw new Error("Missing value for --input");
        opts.input = argv[++i];
        break;
      case "--output":
        if (i + 1 >= argv.length) throw new Error("Missing value for --output");
        opts.output = argv[++i];
        break;
      case "--created-by":
        if (i + 1 >= argv.length) throw new Error("Missing value for --created-by");
        opts.createdBy = argv[++i];
        break;
      case "--creation-source":
        if (i + 1 >= argv.length) throw new Error("Missing value for --creation-source");
        opts.creationSource = argv[++i];
        break;
      case "--sender-thread-id":
        if (i + 1 >= argv.length) throw new Error("Missing value for --sender-thread-id");
        opts.senderThreadId = argv[++i];
        break;
      default:
        throw new Error(`Unknown flag: ${arg}`);
    }
  }
  return opts;
}

function printHelp() {
  process.stdout.write(
    [
      "Usage: node scripts/record_replay_fixture.mjs [options]",
      "",
      "Options:",
      "  --self-test                  Run built-in self-tests",
      "  --input <path>               Input JSON or JSONL file (default: stdin)",
      "  --output <path>              Output JSONL file (default: stdout)",
      "  --created-by <str>           Actor or harness identifier",
      "  --creation-source <enum>     human | mcp | subagent | scheduled",
      "  --sender-thread-id <str>     Parent thread or session identifier",
      "  --clean-room                 Strip <think>...</think> blocks recursively",
      "  --help                       Show this help message",
      "",
    ].join("\n")
  );
}

function runSelfTest() {
  const fixedTime = "2026-12-29T00:00:00.000Z";
  const secretSample = {
    z_tokens: [
      "sk-test1234567890",
      "sk-ant-api03-abcdef123456",
      "AIzaSyTestKey123456789",
      "ghp_1234567890abcdef",
      "github_pat_1234567890_abcdef",
      "oc_secret_token_12345",
      "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig",
    ],
    a_nested: {
      b: "<think>internal chain sk-hidden99999</think>\nfinal answer",
      a: "clean value",
    },
  };

  const reorderedSample = {
    a_nested: {
      a: "clean value",
      b: "<think>internal chain sk-hidden99999</think>\nfinal answer",
    },
    z_tokens: [...secretSample.z_tokens],
  };

  // 1. Clean-room stripping, redaction, deterministic key order, sha256
  const recA = buildFixtureRecord(secretSample, {
    created_by: "self-test-runner",
    creation_source: "subagent",
    sender_thread_id: "wave-01",
    recorded_at: fixedTime,
    clean_room: true,
  });
  const recB = buildFixtureRecord(reorderedSample, {
    created_by: "self-test-runner",
    creation_source: "subagent",
    sender_thread_id: "wave-01",
    recorded_at: fixedTime,
    clean_room: true,
  });

  const lineA = JSON.stringify(recA);
  const lineB = JSON.stringify(recB);

  assert.equal(lineA, lineB, "Reordered inputs must yield byte-identical JSONL");
  assert.equal(recA.schema, FIXTURE_SCHEMA);
  assert.deepEqual(Object.keys(recA), [
    "created_by",
    "creation_source",
    "payload",
    "payload_sha256",
    "recorded_at",
    "schema",
    "sender_thread_id",
  ]);
  assert.deepEqual(Object.keys(recA.payload), ["a_nested", "z_tokens"]);
  assert.deepEqual(Object.keys(recA.payload.a_nested), ["a", "b"]);

  // Verify no raw secrets remain
  for (const leak of [
    "sk-test1234567890",
    "sk-ant-api03-abcdef123456",
    "AIzaSyTestKey123456789",
    "ghp_1234567890abcdef",
    "github_pat_1234567890_abcdef",
    "oc_secret_token_12345",
    "eyJhbGciOiJIUzI1NiJ9",
    "sk-hidden99999",
  ]) {
    assert.ok(!lineA.includes(leak), `Secret leaked in output: ${leak}`);
  }
  assert.ok(recA.payload.z_tokens[6].includes("Bearer [REDACTED]"));

  // Verify <think> stripped when clean_room is true
  assert.equal(recA.payload.a_nested.b, "final answer");

  // Verify <think> preserved (but secret still redacted) when clean_room is false
  const recNoClean = buildFixtureRecord(secretSample, {
    created_by: "self-test-runner",
    creation_source: "mcp",
    recorded_at: fixedTime,
    clean_room: false,
  });
  assert.ok(recNoClean.payload.a_nested.b.includes("<think>"));
  assert.ok(!recNoClean.payload.a_nested.b.includes("sk-hidden99999"));
  assert.equal(recNoClean.sender_thread_id, null);

  // Verify payload_sha256 matches independent hash
  const expectedSha = crypto
    .createHash("sha256")
    .update(JSON.stringify(recA.payload), "utf8")
    .digest("hex");
  assert.equal(recA.payload_sha256, expectedSha);

  // Verify invalid creation_source rejection
  assert.throws(
    () => buildFixtureRecord({ ok: true }, { creation_source: "invalid_source" }),
    /Invalid creation_source/
  );

  // Verify JSONL parsing
  const parsedMulti = parseTraceInput('{"b":1}\n\n{"a":2}\n');
  assert.equal(parsedMulti.length, 2);
  const parsedPretty = parseTraceInput('{\n  "k": "v"\n}');
  assert.equal(parsedPretty.length, 1);

  // Verify __proto__ is preserved as an own enumerable key (no prototype pollution)
  const protoInput = JSON.parse('{"__proto__":{"a":1},"b":2}');
  const protoRec = buildFixtureRecord(protoInput, {
    created_by: "self-test-runner",
    creation_source: "human",
    recorded_at: fixedTime,
  });
  const protoLine = JSON.stringify(protoRec);
  assert.equal(Object.getPrototypeOf(protoRec.payload), Object.prototype);
  assert.equal(Object.prototype.hasOwnProperty.call(protoRec.payload, "__proto__"), true);
  assert.deepEqual(Object.keys(protoRec.payload), ["__proto__", "b"]);
  assert.ok(protoLine.includes('"__proto__":{"a":1}'), "Serialized JSONL must retain literal __proto__ key");

  // Verify isEntryPointPath across drive-letter casing, POSIX case sensitivity, and symlinks
  const mockRealpath = (p) => (p.includes("symlink-entry") ? "C:\\repo\\scripts\\record_replay_fixture.mjs" : p);
  assert.equal(
    isEntryPointPath(
      "c:\\repo\\scripts\\record_replay_fixture.mjs",
      "file:///C:/repo/scripts/record_replay_fixture.mjs",
      { platform: "win32", realpathFn: (p) => p }
    ),
    true,
    "win32 comparison should ignore drive-letter casing"
  );
  assert.equal(
    isEntryPointPath(
      "/repo/scripts/Record_Replay_Fixture.mjs",
      "file:///repo/scripts/record_replay_fixture.mjs",
      { platform: "linux", realpathFn: (p) => p }
    ),
    false,
    "linux comparison should remain case-sensitive"
  );
  assert.equal(
    isEntryPointPath(
      "C:\\bin\\symlink-entry.mjs",
      "file:///C:/repo/scripts/record_replay_fixture.mjs",
      { platform: "win32", realpathFn: mockRealpath }
    ),
    true,
    "symlinked entrypoint should match resolved realpath"
  );

  process.stdout.write("SELF_TEST_OK\n");
}

function main() {
  const opts = parseCliArgs(process.argv.slice(2));
  if (opts.help) {
    printHelp();
    return;
  }
  if (opts.selfTest) {
    runSelfTest();
    return;
  }
  if (!VALID_CREATION_SOURCES.has(opts.creationSource)) {
    throw new Error(
      `Invalid --creation-source "${opts.creationSource}". Expected one of: ${Array.from(VALID_CREATION_SOURCES).join(", ")}`
    );
  }

  const rawInput = opts.input
    ? fs.readFileSync(opts.input, "utf8")
    : fs.readFileSync(0, "utf8");
  const traces = parseTraceInput(rawInput);
  const recordedAt = new Date().toISOString();

  const lines = traces.map((payload) => {
    const rec = buildFixtureRecord(payload, {
      created_by: opts.createdBy,
      creation_source: opts.creationSource,
      sender_thread_id: opts.senderThreadId,
      recorded_at: recordedAt,
      clean_room: opts.cleanRoom,
    });
    return JSON.stringify(rec);
  });
  const output = `${lines.join("\n")}\n`;

  if (opts.output) {
    fs.mkdirSync(path.dirname(path.resolve(opts.output)), { recursive: true });
    fs.writeFileSync(opts.output, output, "utf8");
  } else {
    process.stdout.write(output);
  }
}

/**
 * Check whether argvPath resolves to moduleUrl, handling symlinks and Windows casing.
 */
export function isEntryPointPath(
  argvPath,
  moduleUrl,
  { platform = process.platform, realpathFn = fs.realpathSync } = {}
) {
  if (!argvPath) return false;
  const rawModulePath =
    platform === process.platform
      ? fileURLToPath(moduleUrl)
      : decodeURIComponent(new URL(moduleUrl).pathname);
  const normalize = (target) => {
    let resolved;
    try {
      resolved = realpathFn(target);
    } catch {
      resolved = path.resolve(target);
    }
    const text = String(resolved);
    if (platform === "win32") {
      return text.replace(/^\/([A-Za-z]:)/, "$1").replace(/\//g, "\\").toLowerCase();
    }
    return text;
  };
  return normalize(argvPath) === normalize(rawModulePath);
}

if (isEntryPointPath(process.argv[1], import.meta.url)) {
  try {
    main();
  } catch (err) {
    process.stderr.write(`Error: ${err?.message || String(err)}\n`);
    process.exit(1);
  }
}
