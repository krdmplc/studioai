# StudioAI

An AI studio assistant for bands working in REAPER: operational help (editing, humanizing, mixing, checking recordings) and creative help (drum parts, sounds, lyrics), built on open-weight models.

Two ways to use it:

- **Plc PC (band members):** Cherry Studio, a chat app with MCP tools only. Setup: `machines/plc.md`.
- **Martin's Mac (development):** OpenCode, a coding agent that builds and tests the tools. Setup below.

Contents:

- **`AGENTS.md`**: instructions for the coding agent (OpenCode reads this automatically).
- **`prompts/chat-assistant.md`**: instructions for the chat assistant, loaded by the `start_session` tool.
- **`servers/`**: `bands_mcp.py`, the band-knowledge MCP server (read band docs, summarize projects, save new notes).
- **`FINDINGS.md`**: decisions, test results and design rules. Read this before changing direction.
- **`reaper/`**: `studioai_bridge.lua` runs inside REAPER; `reaper_mcp.py` is the MCP server agents connect to.
- **`audio-test/`**: listening tests for audio-capable models (`ab_test.py`) and measurement scripts, plus `results/`.
- **`machines/`**: per-machine paths and available plugins.
- **`reference/`**: ReaScript API docs, EZdrummer note map.
- **`tools/`**: vetted scripts, e.g. `rpp_summary.py` (summarizes REAPER projects without opening REAPER).

Band knowledge is **not** in this repo. Each band keeps it in its own Dropbox folder with an `AGENTS.md` at the root, linked into the repo as `bands/<band>` (a gitignored symlink). Audio is never committed.

## Setup (macOS)

For the Windows Plc PC, follow `machines/plc.md` instead.

```bash
cd ~/Development/krdm/studioai
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

1. **Band links:** for each band, `mkdir -p bands && ln -s "<path to the band's Dropbox folder>" bands/<band>` (see `machines/mac.md`).
2. **REAPER:** Actions > Show action list > New action > Load ReaScript > `reaper/studioai_bridge.lua` > Run. The console shows "StudioAI bridge running".
3. **OpenCode:** register the MCP server globally (paths are machine-specific):
   ```bash
   opencode mcp add reaper --global -- ~/Development/krdm/studioai/.venv/bin/python ~/Development/krdm/studioai/reaper/reaper_mcp.py
   opencode mcp add bands --global -- ~/Development/krdm/studioai/.venv/bin/python ~/Development/krdm/studioai/servers/bands_mcp.py
   ```
   Then start OpenCode in the repo: `cd ~/Development/krdm/studioai && opencode`. Adding `bands` on the Mac lets you test the chat tools before they reach the Plc PC.
4. **Claude Desktop** (optional, development only): add to `mcpServers` in `~/Library/Application Support/Claude/claude_desktop_config.json`:
   ```json
   "reaper": {
     "command": "/Users/martinjagodic/Development/krdm/studioai/.venv/bin/python",
     "args": ["/Users/martinjagodic/Development/krdm/studioai/reaper/reaper_mcp.py"]
   }
   ```
