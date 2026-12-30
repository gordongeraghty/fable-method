# `ag-brain-core` Dual-IDE Plugin Kit (`plugins/ag-brain-core/`)

Drop-in, cross-platform (Windows NTFS + WSL2 Linux + macOS) hub assets packaged inside `gordongeraghty/fable-method` (`v1.6.0`):

- **`../../.antigravity-plugin/plugin.json`** + **`../../hooks.json`**: Antigravity manifest of named hooks (omits `author`/`homepage`; `exit 0` JSON decisions; `continuationActive` loop guard).
- **`../../.claude-plugin/plugin.json`** + **`../../hooks/hooks.json`**: Claude Code wrapped hook manifest (`CLAUDE_PLUGIN_ROOT` paths; `stop_hook_active` loop guard).
- **`../../hooks/pre_tool_guard.mjs`**: Node ESM `PreToolUse` & `--git-staged` guard blocking `OLLAMA_KV_CACHE_TYPE=q4_0`, destructive SQL (`DROP`/`TRUNCATE`/`DELETE` without `WHERE`), `truth_layer` direct mutations, and `spec_lock.json` edits (unless `SPEC_UNLOCK=1`), with automatic `studies/*/sandbox/` `exit 0` no-op isolation.
- **`../../hooks/stop_hygiene_gate.mjs`**: Fast (`<1s`) `Stop` hygiene gate checking root scratch `.py` pollution, merge conflict markers, `AGENTS.md < 150` lines, and `CLAUDE.md == @AGENTS.md`, with automatic `studies/*/sandbox/` `exit 0` no-op isolation.
- **`gitignore.ai-brain-v2.snippet`**: Universal `.gitignore` rules keeping `.wolf/memory.md`, `_session.json`, `token-ledger.json`, `.gitnexus/`, `.archify/`, and `graphify-out/cache/` out of Git.

## 30-Second Per-Repo Cutover

```powershell
# PowerShell (Windows NTFS)
# The next line replaces CLAUDE.md: move its content into AGENTS.md first
"@AGENTS.md" | Set-Content -Encoding utf8 CLAUDE.md
Add-Content .gitignore ""
Get-Content path\to\fable-method\plugins\ag-brain-core\gitignore.ai-brain-v2.snippet | Add-Content .gitignore
git rm --cached -f --ignore-unmatch .wolf/memory.md .wolf/hooks/_session.json token-ledger.json .wolf/token-ledger.json
```
