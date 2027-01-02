"""Repo consistency checks, run by CI and locally: python .github/checks.py"""
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile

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
    (".antigravity-plugin/plugin.json", ["name", "description", "version"]),
    ("hooks.json", ["fable-pre-tool-guard", "fable-stop-hygiene-gate"]),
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

# 3. Every folder in skills/ has frontmatter name + description and Codex metadata
skills_dir = os.path.join(ROOT, "skills")
for skill in sorted(n for n in os.listdir(skills_dir) if os.path.isdir(os.path.join(skills_dir, n))):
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
        if not f.endswith((".md", ".js", ".mjs", ".json", ".py", ".sh", ".ps1", ".yml", ".yaml", ".csv")):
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

# 7. Every scenario directory has its answer sheet
scen_dir = os.path.join(ROOT, "eval", "scenarios")
for name in sorted(os.listdir(scen_dir)):
    entries = os.listdir(os.path.join(scen_dir, name))
    if "GROUND-TRUTH.md" not in entries:
        fail(f"eval/scenarios/{name}: missing GROUND-TRUTH.md")
    else:
        ok(f"eval/scenarios/{name} ({len(entries)} entries)")

# 8. Dual-IDE Node hooks exist and enforce studies/*/sandbox/ exit-0 no-op guard
# The hooks read these variables, so drop them: the result must not depend on where the checks run.
HOOK_VARS = ("SINGLE_WRITER_AUTHORIZED", "SPEC_UNLOCK", "CLAUDECODE", "CLAUDE_PROJECT_DIR")
guard_env = {k: v for k, v in os.environ.items() if k not in HOOK_VARS}

# Antigravity tools that run commands, change files or call MCP servers, retired names included
ANTIGRAVITY_TOOLS = (
    "run_command", "manage_task", "write_file", "edit_file", "write_to_file", "replace_file_content",
    "multi_replace_file_content", "call_mcp_tool", "mcp_fs_write_file",
)

# Antigravity skips a whole hooks.json it cannot parse, so check its shape, the scripts named and the skill list
try:
    texts = {}
    for rel in ("hooks.json", "hooks/hooks.json", ".antigravity-plugin/plugin.json"):
        with io.open(os.path.join(ROOT, rel), encoding="utf-8") as f:
            texts[rel] = f.read()
    problems = []
    named = json.loads(texts["hooks.json"])
    # Direct lookups: a missing or misspelt key raises, and the except below reports it
    group = named["fable-pre-tool-guard"]["PreToolUse"][0]
    stop = named["fable-stop-hygiene-gate"]["Stop"][0]
    unmatched = [t for t in ANTIGRAVITY_TOOLS if not re.fullmatch(group["matcher"], t)]
    if unmatched:
        problems.append(f"the PreToolUse matcher misses {unmatched}")
    if "hooks/pre_tool_guard.mjs" not in group["hooks"][0]["command"]:
        problems.append("PreToolUse does not run the guard")
    if "hooks/stop_hygiene_gate.mjs" not in stop["command"]:
        problems.append("Stop does not run the hygiene gate")
    if '"timeoutMs"' in texts["hooks.json"]:
        problems.append("use 'timeout' in seconds, not 'timeoutMs'")
    for rel in re.findall(r"hooks/\w+\.mjs", texts["hooks.json"] + texts["hooks/hooks.json"]):
        if not os.path.isfile(os.path.join(ROOT, rel)):
            problems.append(f"missing script {rel}")
    skills_dir = os.path.join(ROOT, "skills")
    folders = [f"./skills/{n}" for n in os.listdir(skills_dir) if os.path.isdir(os.path.join(skills_dir, n))]
    listed = json.loads(texts[".antigravity-plugin/plugin.json"])["skills"]
    if sorted(listed) != sorted(folders):
        problems.append(f"Antigravity skills differ from skills/: {sorted(set(listed) ^ set(folders))}")
    if problems:
        fail(f"Antigravity manifests: {problems}")
    else:
        ok("hooks.json shape, hook scripts and Antigravity skill list verified")
except Exception as e:
    fail(f"Antigravity manifests: {e!r}")

# One sandbox folder holding a scratch file, so removing the guard from either hook produces output
sandbox_tmp = tempfile.TemporaryDirectory()
sandbox_dir = os.path.join(sandbox_tmp.name, "studies", "demo", "sandbox")
os.makedirs(sandbox_dir)
io.open(os.path.join(sandbox_dir, "fix_x.py"), "w").close()

for hook_rel in ["hooks/pre_tool_guard.mjs", "hooks/stop_hygiene_gate.mjs"]:
    hook_path = os.path.join(ROOT, hook_rel)
    if not os.path.isfile(hook_path):
        fail(f"missing hook script: {hook_rel}")
    else:
        sandbox_payload = json.dumps({
            "cwd": sandbox_dir,
            "toolCall": {"name": "Bash", "args": {"CommandLine": "DROP TABLE users;"}},
        })
        proc = subprocess.run(
            ["node", hook_path],
            input=sandbox_payload,
            text=True,
            capture_output=True,
            timeout=10,
            env=guard_env,
            cwd=ROOT,
        )
        if proc.returncode != 0 or proc.stdout.strip() != "":
            fail(f"{hook_rel}: studies/*/sandbox/ guard failed (rc={proc.returncode}, stdout={proc.stdout!r})")
        else:
            ok(f"{hook_rel} studies/*/sandbox/ exit-0 no-op guard verified")
sandbox_tmp.cleanup()

pre_hook = os.path.join(ROOT, "hooks", "pre_tool_guard.mjs")
if os.path.isfile(pre_hook):
    # CLAUDECODE is added back: an Antigravity payload must still get Antigravity's format.
    ag_proc = subprocess.run(
        ["node", pre_hook],
        input=json.dumps({
            "cwd": ROOT,
            "hookEventName": "PreToolUse",
            "toolCall": {"name": "run_command", "args": {"CommandLine": "DROP TABLE users;"}},
        }),
        text=True,
        capture_output=True,
        timeout=10,
        env={**guard_env, "CLAUDECODE": "1"},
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
        env=guard_env,
    )
    ag_ok = ag_proc.returncode == 0 and '"decision":"deny"' in ag_proc.stdout.replace(" ", "")
    ag_ok = ag_ok and "hookSpecificOutput" not in ag_proc.stdout
    cc_ok = cc_proc.returncode == 0 and '"permissionDecision":"deny"' in cc_proc.stdout.replace(" ", "")
    if not (ag_ok and cc_ok):
        fail(f"pre_tool_guard.mjs dual-IDE deny check failed (ag={ag_ok}, cc={cc_ok})")
    else:
        ok("pre_tool_guard.mjs dual-IDE exit-0 JSON deny verified")

# Shell command cases for the guard: (command, should_be_denied[, tool name]). Started together to keep this fast.
COMMIT_HEREDOC = """git commit -m "$(cat <<'EOF'
Guard: catch TRUNCATE users

psql and sqlite3 are covered
it's fine
> spec_lock.json is locked
EOF
)\""""

GUARD_CASES = [
    ("psql -c 'DELETE FROM users'", True),
    ('psql -c "DELETE FROM users"', True),
    ('sqlite3 a.db "DELETE FROM users" && echo ok', True),
    ("docker exec db psql -c 'DELETE FROM users;'", True),
    ("psql -c 'TRUNCATE users'", True),
    ('psql -c "SELECT 1 FROM a WHERE x=1; DELETE FROM users"', True),
    ("echo {} > spec_lock.json", True),
    ("echo {} > SPEC_LOCK.JSON", True),
    ("cat x >> catalog/typesetting/design_system.py", True),
    ("cat <<EOF > spec_lock.json\n{}\nEOF", True),
    ('echo {} > "spec_lock.json"', True),
    ("PGPASSWORD=\"x\" psql -c 'DELETE FROM users'", True),
    ("psql <<EOF\nTRUNCATE users;\nEOF", True),
    ("psql -c 'DELETE FROM users WHERE id=1'", False),
    ('psql -c "SELECT 1; DELETE FROM users WHERE id=1" && echo ok', False),
    ("psql <<EOF\nDELETE FROM users\nWHERE id=1;\nEOF", False),
    ('git commit -m "truncate the log"', False),
    ('git commit -m "psql: explain DELETE FROM users" && git push', False),
    ('git commit -m "rename a -> spec_lock.json"', False),
    ("truncate -s 0 file.log", False),
    ("psql -c 'SELECT 1' && truncate -s 0 file.log", False),
    ("cat spec_lock.json", False),
    ("jq . spec_lock.json > out.json", False),
    ("cp spec_lock.json x && echo hi > spec_lock.json.bak", False),
    ('git commit -m "guard: catch TRUNCATE users in SQL clients (psql, sqlite3)"', False),
    (COMMIT_HEREDOC, False),
    ('git commit -m "refuse a redirect (> spec_lock.json)"', False),
    ('rg "DELETE FROM" src | grep psql', False),
    ('git checkout -b psql-fix && git commit -m "truncate the log"', False),
    ('psql -f load.sql && echo "truncate done"', False),
    ('psql -c "REVOKE TRUNCATE ON users FROM anon"', False),
    ("psql -c 'delete from users where id=1'", False),
    ("psql -c \"SELECT date_trunc('day', ts) -- truncate to day\nFROM events\"", False),
    ("psql <<EOF\n-- Old jobs used to delete from staging here\nSELECT 1;\nEOF", False),
    ("sqlite3 tasks.db \"SELECT id FROM issues WHERE title LIKE '%truncate long names%'\"", False),
    ("sqlite3 tasks.db \"INSERT INTO todo(title) VALUES ('Truncate long names')\"", False),
    ("psql <<'EOF'\nCREATE FUNCTION f() RETURNS trigger AS $$\nBEGIN\n  IF TG_OP = 'TRUNCATE' THEN\n    RETURN NULL;\n"
     "  END IF;\n  RETURN NEW;\nEND\n$$ LANGUAGE plpgsql;\nEOF", False),
    ("psql <<EOF\nDELETE FROM sessions -- expired only; keep live ones\nWHERE expires_at < now();\nEOF", False),
    (r"git commit -m 'guard: don'\''t allow echo x > spec_lock.json'", False),
    ("# don't edit the lock by hand\ngit commit -m 'docs: explain why echo > spec_lock.json is refused'", False),
    ("# never do: echo {} > spec_lock.json\ncat spec_lock.json", False),
    ("git commit -F - <<\\EOF\npsql -c TRUNCATE users is refused\nEOF", False),
    ("git commit -m 'handle <<EOF bodies\nblock > spec_lock.json'", False),
    ("git commit -m \"a\n# don't\" -m \"b > spec_lock.json\"", False),
    ("git show origin/main:spec_lock.json > /tmp/spec_lock.json", False),
    ('git show HEAD:spec_lock.json > "$TMP/spec_lock.json"', False),
    (r'Set-Location "C:\repo\"; git commit -m "deny > spec_lock.json"', False, "PowerShell"),
    (r'git commit -m "refuse `"echo x > spec_lock.json`" writes"', False, "PowerShell"),
    ("# don't keep old rows\npsql -c 'DELETE FROM users'", True),
    ("psql -c 'DELETE FROM users' # no WHERE", True),
    ('psql -c "DELETE FROM users" -c "SELECT 1 FROM a WHERE x=1"', True),
    ("echo $((1 << 4))\npsql -c 'TRUNCATE users'", True),
    ('psql --command="TRUNCATE users"', True),
    (r'cd "C:\repo\"; psql -c "TRUNCATE users"', True, "PowerShell"),
    ("echo {} > ./spec_lock.json", True),
    ('psql -c "DELETE FROM "$TABLE" WHERE id=1"', False),
    ("psql -c \"DELETE FROM sessions \"'WHERE id=1'", False),
    ('psql -c "DELETE FROM ""Users"" WHERE id=1"', False, "PowerShell"),
    ("echo $((1 << 4))\ncat > notes.md <<'EOF'\nNever run: echo {} > spec_lock.json\nEOF", False),
    ('psql -c "DELETE FROM "$TABLE', True),
]

# (hook payload fields, should be denied): which tools may give a protected file as their path.
def mcp_case(tool, key="path"):
    return {"tool_name": tool, "tool_input": {key: "spec_lock.json"}}


def agy_case(tool, key, path="C:/x/spec_lock.json"):
    return {"toolCall": {"name": tool, "args": {key: path}}}


PATH_CASES = [
    (mcp_case("mcp__fs__read_file"), False),
    (mcp_case("mcp__fs__read_text_file"), False),
    (mcp_case("mcp__fs__get_file_info"), False),
    (agy_case("view_file", "AbsolutePath"), False),
    (agy_case("view_file_outline", "AbsolutePath", "C:/x/catalog/typesetting/design_system.py"), False),
    (mcp_case("Edit", "file_path"), True),
    (mcp_case("mcp__fs__write_file"), True),
    (mcp_case("mcp__fs__edit_file"), True),
    (mcp_case("mcp__fs__read_write_file"), True),
    (mcp_case("mcp__sftp__get_file"), True),
    (mcp_case("mcp__read_file__delete"), True),
    (agy_case("write_to_file", "TargetFile"), True),
    (agy_case("replace_file_content", "TargetFile"), True),
    ({"tool_input": {"path": "spec_lock.json"}}, True),
    ({"tool_name": "mcp__fs__read_file", "tool_input": {"path": "a.txt", "sql": "DROP TABLE users;"}}, True),
    (agy_case("write_file", "Path"), True),
    (agy_case("edit_file", "Path"), True),
    (agy_case("read_file", "Path"), False),
    (agy_case("write_to_file", "TargetFile", r"C:\x\SPEC_LOCK.JSON"), True),
    (agy_case("write_to_file", "TargetFile", "C:/x/my_spec_lock.json"), False),
    ({**agy_case("read_file", "Path", "a.txt"), "lastUserInput": "DROP TABLE users;"}, False),
    ({"cwd": "C:/repo/truth_layer", "tool_input": {"command": 'sqlite3 prices.db "UPDATE t SET x=1"'}}, True),
]

if os.path.isfile(pre_hook):
    cases = [
        ({"tool_name": tool[0] if tool else "Bash", "tool_input": {"command": command}}, deny)
        for command, deny, *tool in GUARD_CASES
    ] + PATH_CASES
    running = []
    for fields, deny in cases:
        proc = subprocess.Popen(
            ["node", pre_hook],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=guard_env,
        )
        proc.stdin.write(json.dumps({"cwd": ROOT, "hook_event_name": "PreToolUse", **fields}))
        proc.stdin.close()
        proc.stdin = None
        running.append((fields, deny, proc))
    wrong = 0
    for fields, deny, proc in running:
        try:
            out = proc.communicate(timeout=10)[0]
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            wrong += 1
            fail(f"pre_tool_guard.mjs timed out on {fields!r}")
            continue
        denied = '"permissionDecision":"deny"' in out
        if proc.returncode != 0 or denied != deny or (not deny and out.strip()):
            wrong += 1
            fail(f"pre_tool_guard.mjs should {'deny' if deny else 'allow'} {fields!r} (rc={proc.returncode})")
    if not wrong:
        ok(f"pre_tool_guard.mjs command cases ({len(GUARD_CASES)}) and path cases ({len(PATH_CASES)})")

# The Stop gate's AGENTS.md limit: a line break at the end of the file is not an extra line
stop_hook = os.path.join(ROOT, "hooks", "stop_hygiene_gate.mjs")
if os.path.isfile(stop_hook):
    # (AGENTS.md lines, payload fields, expected decision). The Antigravity payloads run with CLAUDECODE set.
    for count, fields, decision in (
        (149, {"hook_event_name": "Stop"}, None),
        (150, {"hook_event_name": "Stop"}, "block"),
        (150, {"hookEventName": "Stop"}, "continue"),
        (150, {"hookEventName": "Stop", "continuationActive": True}, None),
        (150, {"hookEventName": "Stop", "terminationReason": "NO_TOOL_CALL"}, "continue"),
        (150, {"hookEventName": "Stop", "terminationReason": "USER_CANCELED"}, None),
        (150, {"hookEventName": "Stop", "terminationReason": "ERROR"}, None),
        (150, {"hookEventName": "Stop", "terminationReason": "MAX_INVOCATIONS"}, None),
    ):
        with tempfile.TemporaryDirectory() as tmp:
            with io.open(os.path.join(tmp, "AGENTS.md"), "w", encoding="utf-8", newline="\n") as f:
                f.write("x\n" * count)
            proc = subprocess.run(
                ["node", stop_hook],
                input=json.dumps({"cwd": tmp, **fields}),
                text=True,
                capture_output=True,
                timeout=10,
                env={**guard_env, "CLAUDECODE": "1"} if "hookEventName" in fields else guard_env,
            )
        out = proc.stdout.strip()
        right = f'"decision":"{decision}"' in out if decision else not out
        if proc.returncode != 0 or not right:
            fail(f"stop_hygiene_gate.mjs should answer {decision or 'nothing'} to {count} lines, {fields} (out={out!r})")
        else:
            ok(f"stop_hygiene_gate.mjs answers {decision or 'nothing'} to a {count}-line AGENTS.md, {sorted(fields)}")

    # A heading underline is not a merge conflict; the three real markers are
    for label, text, decision in (
        ("a heading underline", "Title\n=======\n", None),
        ("merge-conflict markers", "<<<<<<< HEAD\na\n=======\nb\n>>>>>>> other\n", "block"),
    ):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q"], cwd=tmp, check=True, timeout=10)
            with io.open(os.path.join(tmp, "notes.md"), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            proc = subprocess.run(
                ["node", stop_hook],
                input=json.dumps({"cwd": tmp, "hook_event_name": "Stop"}),
                text=True,
                capture_output=True,
                timeout=10,
                env=guard_env,
            )
        out = proc.stdout.strip()
        right = f'"decision":"{decision}"' in out if decision else not out
        if proc.returncode != 0 or not right:
            fail(f"stop_hygiene_gate.mjs should answer {decision or 'nothing'} to {label} (out={out!r})")
        else:
            ok(f"stop_hygiene_gate.mjs answers {decision or 'nothing'} to {label}")

# The git pre-commit mode matches protected files by whole name, in any letter case
if os.path.isfile(pre_hook):
    for name, code in (("SPEC_LOCK.JSON", 1), ("my_spec_lock.json", 0)):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q"], cwd=tmp, check=True, timeout=10)
            io.open(os.path.join(tmp, name), "w").close()
            subprocess.run(["git", "add", name], cwd=tmp, check=True, timeout=10)
            proc = subprocess.run(
                ["node", pre_hook, "--git-staged"],
                cwd=tmp,
                text=True,
                capture_output=True,
                timeout=10,
                env=guard_env,
            )
        if proc.returncode != code:
            fail(f"pre_tool_guard.mjs --git-staged should exit {code} for {name} (rc={proc.returncode})")
        else:
            ok(f"pre_tool_guard.mjs --git-staged exits {code} for {name}")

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

# 11. clean-room-vericoding skill SHA-256 parity gate (manifest + optional sibling fusion-bridge)
crv_dir = os.path.join(ROOT, "skills", "clean-room-vericoding")
crv_manifest_path = os.path.join(crv_dir, "parity_manifest.json")
try:
    with io.open(crv_manifest_path, encoding="utf-8") as f:
        crv_manifest = json.load(f)
    crv_files = crv_manifest.get("files", {})
    if crv_manifest.get("schema") != "skill-parity-manifest.v1" or not crv_files:
        fail("clean-room-vericoding/parity_manifest.json: invalid schema or empty files map")
    else:
        crv_errors = []
        for rel_path, expected_hash in sorted(crv_files.items()):
            local_file = os.path.join(crv_dir, rel_path)
            if not os.path.isfile(local_file):
                crv_errors.append(f"missing local {rel_path}")
                continue
            with io.open(local_file, "rb") as fh:
                actual_hash = hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()
            if actual_hash != expected_hash:
                crv_errors.append(f"manifest drift in {rel_path}: expected={expected_hash} actual={actual_hash}")

        sibling_candidates = []
        env_fb_root = os.environ.get("FUSION_BRIDGE_ROOT", "").strip()
        if env_fb_root:
            sibling_candidates.append(os.path.join(env_fb_root, "skills", "clean-room-vericoding"))
        sibling_candidates.append(os.path.join(os.path.dirname(ROOT), "fusion-bridge", "skills", "clean-room-vericoding"))
        sibling_candidates.append(os.path.join("C:\\GitHub", "fusion-bridge", "skills", "clean-room-vericoding"))
        sibling_crv = next((p for p in sibling_candidates if os.path.isdir(p)), None)
        if sibling_crv:
            for rel_path, expected_hash in sorted(crv_files.items()):
                sib_file = os.path.join(sibling_crv, rel_path)
                if not os.path.isfile(sib_file):
                    crv_errors.append(f"missing sibling {rel_path} in {sibling_crv}")
                    continue
                with io.open(sib_file, "rb") as fh:
                    sib_hash = hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()
                if sib_hash != expected_hash:
                    crv_errors.append(f"sibling drift in {rel_path}: expected={expected_hash} sibling={sib_hash}")
        if crv_errors:
            fail(f"clean-room-vericoding parity gate failed: {'; '.join(crv_errors)}")
        else:
            note = f" + sibling {sibling_crv}" if sibling_crv else " (manifest only)"
            ok(f"clean-room-vericoding SHA-256 parity verified ({len(crv_files)} files{note})")
except Exception as e:
    fail(f"clean-room-vericoding parity gate: {e}")

# 12. The clean-room smoke check passes its own cases and refuses to run on nothing
gate = os.path.join(ROOT, "skills", "clean-room-vericoding", "scripts", "verify_clean_room_gate.py")
try:
    run = [sys.executable, "-I", "-B", gate]
    test = subprocess.run([*run, "--self-test"], capture_output=True, text=True, timeout=30)
    empty = subprocess.run(run, capture_output=True, text=True, timeout=30)
    if test.returncode != 0 or "SELF_TEST_OK" not in test.stdout:
        fail(f"verify_clean_room_gate.py --self-test failed (rc={test.returncode}): {test.stdout}{test.stderr}")
    elif empty.returncode != 2 or "no files given" not in empty.stderr:
        fail(f"verify_clean_room_gate.py with no files should exit 2 with usage (rc={empty.returncode})")
    else:
        ok("verify_clean_room_gate.py self-test passes and no files exits 2")
except Exception as e:
    fail(f"verify_clean_room_gate.py: {e}")

print()
if failures:
    print(f"{len(failures)} check(s) failed")
    sys.exit(1)
print("all checks passed")
