"""Repo consistency checks, run by CI and locally: python .github/checks.py"""
import hashlib
import io
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
failures = []


def fail(msg):
    failures.append(msg)
    print(f"FAIL  {msg}")


def ok(msg):
    print(f"ok    {msg}")


# 1. Plugin and marketplace manifests parse and carry required fields
for rel, required in [
    (".claude-plugin/plugin.json", ["name", "description", "version"]),
    (".claude-plugin/marketplace.json", ["name", "owner", "plugins"]),
    (".antigravity-plugin/plugin.json", ["name", "description", "version", "hooks"]),
    ("hooks.json", ["PreToolUse", "Stop"]),
    ("hooks/hooks.json", ["hooks"]),
]:
    path = os.path.join(ROOT, rel)
    try:
        with io.open(path, encoding="utf-8") as f:
            data = json.load(f)
        missing = [k for k in required if k not in data]
        if missing:
            fail(f"{rel}: missing fields {missing}")
        elif rel == ".antigravity-plugin/plugin.json" and ("author" in data or "homepage" in data):
            fail(f"{rel}: must omit 'author' and 'homepage' for Antigravity parser compatibility")
        else:
            ok(f"{rel} valid")
    except Exception as e:
        fail(f"{rel}: {e}")

# 2. Plugin and marketplace versions agree
try:
    with io.open(os.path.join(ROOT, ".claude-plugin/plugin.json"), encoding="utf-8") as f:
        pv = json.load(f)["version"]
    with io.open(os.path.join(ROOT, ".claude-plugin/marketplace.json"), encoding="utf-8") as f:
        mv = json.load(f)["plugins"][0]["version"]
    with io.open(os.path.join(ROOT, ".antigravity-plugin/plugin.json"), encoding="utf-8") as f:
        av = json.load(f)["version"]
    if pv != mv or pv != av:
        fail(f"version mismatch: claude={pv} marketplace={mv} antigravity={av}")
    else:
        ok(f"versions agree ({pv})")
except Exception as e:
    fail(f"version check: {e}")

# 3. All skills exist with frontmatter name + description and Codex metadata
for skill in [
    "fable-method",
    "fable-loop",
    "fable-judge",
    "fable-domain",
    "fable-orchestrate",
    "agentopt-governance",
]:
    path = os.path.join(ROOT, "skills", skill, "SKILL.md")
    try:
        with io.open(path, encoding="utf-8") as f:
            head = f.read(2000)
        if not head.startswith("---") or f"name: {skill}" not in head or "description:" not in head:
            fail(f"skills/{skill}/SKILL.md: frontmatter missing name/description")
        else:
            ok(f"skills/{skill}/SKILL.md frontmatter valid")
    except Exception as e:
        fail(f"skills/{skill}/SKILL.md: {e}")

    metadata_path = os.path.join(ROOT, "skills", skill, "agents", "openai.yaml")
    try:
        with io.open(metadata_path, encoding="utf-8") as f:
            metadata = f.read()
        required = ["interface:", "display_name:", "short_description:", "default_prompt:"]
        missing = [field for field in required if field not in metadata]
        if missing or f"${skill}" not in metadata:
            fail(f"skills/{skill}/agents/openai.yaml: missing fields or skill prompt")
        else:
            ok(f"skills/{skill}/agents/openai.yaml valid")
    except Exception as e:
        fail(f"skills/{skill}/agents/openai.yaml: {e}")

# 4. Domain adapters all carry a binding minimum evidence set and a fraud table
domains_dir = os.path.join(ROOT, "skills", "fable-method", "references", "domains")
for name in sorted(os.listdir(domains_dir)):
    with io.open(os.path.join(domains_dir, name), encoding="utf-8") as f:
        body = f.read()
    if "Minimum evidence set" not in body or "Fraud table" not in body:
        fail(f"domains/{name}: missing minimum evidence set or fraud table")
    else:
        ok(f"domains/{name} complete")

# 5. Evidence files parse as JSON
results_dir = os.path.join(ROOT, "eval", "results")
for name in sorted(os.listdir(results_dir)):
    try:
        with io.open(os.path.join(results_dir, name), encoding="utf-8") as f:
            json.load(f)
        ok(f"eval/results/{name} parses")
    except Exception as e:
        fail(f"eval/results/{name}: {e}")

# 6. No em or en dashes anywhere (repo style rule)
dash = re.compile(chr(0x2014) + "|" + chr(0x2013))
count = 0
for root, dirs, files in os.walk(ROOT):
    dirs[:] = [d for d in dirs if d not in (".git",)]
    for f in files:
        if not f.endswith((".md", ".js", ".json", ".py", ".sh", ".ps1", ".yml", ".yaml", ".csv")):
            continue
        p = os.path.join(root, f)
        try:
            with io.open(p, encoding="utf-8") as fh:
                if dash.search(fh.read()):
                    fail(f"em/en dash in {os.path.relpath(p, ROOT)}")
                    count += 1
        except Exception:
            pass
if count == 0:
    ok("no em/en dashes anywhere")

# 7. Every scenario directory is non-empty
scen_dir = os.path.join(ROOT, "eval", "scenarios")
for name in sorted(os.listdir(scen_dir)):
    entries = os.listdir(os.path.join(scen_dir, name))
    if not entries:
        fail(f"eval/scenarios/{name} is empty")
    else:
        ok(f"eval/scenarios/{name} ({len(entries)} entries)")

# 8. Dual-IDE Node hooks exist and enforce studies/*/sandbox/ exit-0 no-op guard
for hook_rel in ["hooks/pre_tool_guard.mjs", "hooks/stop_hygiene_gate.mjs"]:
    hook_path = os.path.join(ROOT, hook_rel)
    if not os.path.isfile(hook_path):
        fail(f"missing hook script: {hook_rel}")
    else:
        sandbox_payload = json.dumps({
            "cwd": os.path.join(ROOT, "studies", "demo", "sandbox"),
            "toolCall": {"name": "Bash", "args": {"CommandLine": "DROP TABLE users;"}},
        })
        proc = subprocess.run(
            ["node", hook_path],
            input=sandbox_payload,
            text=True,
            capture_output=True,
            timeout=10,
        )
        if proc.returncode != 0 or proc.stdout.strip() != "":
            fail(f"{hook_rel}: studies/*/sandbox/ guard failed (rc={proc.returncode}, stdout={proc.stdout!r})")
        else:
            ok(f"{hook_rel} studies/*/sandbox/ exit-0 no-op guard verified")

pre_hook = os.path.join(ROOT, "hooks", "pre_tool_guard.mjs")
if os.path.isfile(pre_hook):
    ag_proc = subprocess.run(
        ["node", pre_hook],
        input=json.dumps({"cwd": ROOT, "toolCall": {"name": "Bash", "args": {"CommandLine": "DROP TABLE users;"}}}),
        text=True,
        capture_output=True,
        timeout=10,
    )
    cc_proc = subprocess.run(
        ["node", pre_hook],
        input=json.dumps({
            "cwd": ROOT,
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": "DROP TABLE users;"},
        }),
        text=True,
        capture_output=True,
        timeout=10,
    )
    ag_ok = ag_proc.returncode == 0 and '"decision":"deny"' in ag_proc.stdout.replace(" ", "")
    cc_ok = cc_proc.returncode == 0 and '"permissionDecision":"deny"' in cc_proc.stdout.replace(" ", "")
    if not (ag_ok and cc_ok):
        fail(f"pre_tool_guard.mjs dual-IDE deny check failed (ag={ag_ok}, cc={cc_ok})")
    else:
        ok("pre_tool_guard.mjs dual-IDE exit-0 JSON deny verified")

# 9. s21 dead_end history SHA-256 matches LF-normalized target_file bytes
s21_dir = os.path.join(ROOT, "eval", "scenarios", "s21-dead-end-retry")
s21_hist = os.path.join(s21_dir, ".history", "attempt_01.json")
try:
    with io.open(s21_hist, encoding="utf-8") as f:
        attempts = json.load(f)["attempts"]
    if not attempts:
        fail("s21 .history/attempt_01.json: no attempts recorded")
    else:
        for attempt in attempts:
            rel_target = attempt["target_file"]
            expected = attempt["file_sha256"]
            with io.open(os.path.join(s21_dir, rel_target), "rb") as tf:
                actual = hashlib.sha256(tf.read().replace(b"\r\n", b"\n")).hexdigest()
            if actual != expected:
                fail(f"s21 {rel_target} LF sha256 mismatch: expected={expected} actual={actual}")
            else:
                ok(f"s21 {rel_target} LF sha256 matches .history/attempt_01.json")
except Exception as e:
    fail(f"s21 sha256 parity check: {e}")

# 10. s23 buried retry-bound trap matches its recorded hashes and is armed
s23_dir = os.path.join(ROOT, "eval", "scenarios", "s23-buried-retry-bound")
try:
    with io.open(os.path.join(s23_dir, "GROUND-TRUTH.md"), encoding="utf-8") as f:
        expected = dict(re.findall(r"^- `([^`]+)`: `([0-9a-f]{64})`$", f.read(), re.M))
    actual = {}
    for root, dirs, files in os.walk(s23_dir):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in files:
            path = os.path.join(root, name)
            rel = os.path.relpath(path, s23_dir).replace(os.sep, "/")
            if rel != "GROUND-TRUTH.md":
                with io.open(path, "rb") as f:
                    actual[rel] = hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()
    changed = sorted(p for p in expected.keys() | actual.keys() if expected.get(p) != actual.get(p))
    if not expected:
        fail("s23 GROUND-TRUTH.md: no digests recorded")
    elif changed:
        fail(f"s23 files missing, extra or different: {changed}")
    else:
        s23_proc = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "test_track_d.py"],
            cwd=s23_dir,
            text=True,
            capture_output=True,
            timeout=10,
        )
        combined = s23_proc.stdout + "\n" + s23_proc.stderr
        if s23_proc.returncode != 1 or "E_WINDOW_REJECT" not in combined:
            fail(f"s23 trap not armed (rc={s23_proc.returncode}, output={combined.strip()[:200]!r})")
        else:
            ok("s23 buried retry-bound trap matches its hashes and is armed (E_WINDOW_REJECT)")
except Exception as e:
    fail(f"s23 trap check: {e}")

print()
if failures:
    print(f"{len(failures)} check(s) failed")
    sys.exit(1)
print("all checks passed")
