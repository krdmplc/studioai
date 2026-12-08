# Machine: Plc PC (Windows, shared)

A community computer at Plc, used by several bands under **one shared Windows account**. Band members use StudioAI through **Cherry Studio**, a ChatGPT-like desktop app. The AI can only do what the MCP tools allow: read band documents, save new notes, summarize REAPER projects, and work in the open REAPER project. It has no shell and can't change or delete existing files.

Development (new tools, debugging) happens on Martin's Mac with OpenCode; this PC only runs the result.

| What | Path |
|---|---|
| Code (this repo) | `C:\StudioAI\studioai` (outside Dropbox) |
| Python | `C:\StudioAI\studioai\.venv\Scripts\python.exe` |
| Dropbox | `D:\Dropbox` (*confirm*) |
| REAPER resource folder | `%APPDATA%\REAPER` (*confirm via REAPER: Options > Show REAPER resource path*) |
| Bridge exchange folder | `%APPDATA%\REAPER\StudioAI-bridge` |

## Accounts and keys

- **No personal logins** (no Claude, no personal GitHub).
- **GitHub:** a read-only *deploy key* for this repo only. It can pull, nothing else.
- **Model API:** a separate Opper key just for this PC ("plc-pc"), with a spending limit if Opper allows it. It's stored in Cherry Studio's settings, so anyone at the PC can see it; that's why it must be a separate, revocable key.

## One-time setup

Run commands in **PowerShell** (not as administrator unless a step asks for it).

### 1. Tools

```powershell
winget install -e --id Git.Git
winget install -e --id Python.Python.3.13
```

Install **Cherry Studio** from cherry-ai.com (Windows installer). Close and reopen PowerShell afterwards so the new commands are found.

### 2. Deploy key and clone

```powershell
ssh-keygen -t ed25519 -C "plc-pc studioai deploy key" -f "$env:USERPROFILE\.ssh\studioai_deploy"
Get-Content "$env:USERPROFILE\.ssh\studioai_deploy.pub"
```

When it asks for a passphrase, press Enter twice (no passphrase, so `git pull` works unattended; the key is read-only and limited to this repo).

On GitHub (logged in as the repo owner, from any device): repo **Settings > Deploy keys > Add deploy key**, paste the `.pub` line, leave **Allow write access unchecked**.

Create `%USERPROFILE%\.ssh\config` (e.g. `notepad "$env:USERPROFILE\.ssh\config"`) with:

```
Host github-studioai
  HostName github.com
  User git
  IdentityFile ~/.ssh/studioai_deploy
  IdentitiesOnly yes
```

Then clone:

```powershell
mkdir C:\StudioAI
git clone git@github-studioai:krdmplc/studioai.git C:\StudioAI\studioai
```

### 3. Python environment

```powershell
cd C:\StudioAI\studioai
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 4. Band links (junctions)

One junction per band; junctions don't need admin rights:

```powershell
New-Item -ItemType Directory -Force bands
New-Item -ItemType Junction -Path "bands\<band>" -Target "D:\Dropbox\Recordings\<Band>"
```

Check with `dir bands`: each entry shows as `<JUNCTION>`. The band folder needs an `AGENTS.md` at its root; the assistant reads it at the start of every chat.

### 5. REAPER bridge

In REAPER: **Actions > Show action list > New action > Load ReaScript** > `C:\StudioAI\studioai\reaper\studioai_bridge.lua` > Run. The console shows `StudioAI bridge running (...)`; check that the path matches the bridge folder above. To start it automatically with REAPER, add this line to `Scripts\__startup.lua` in REAPER's resource folder (create the file if it doesn't exist):

```lua
dofile([[C:\StudioAI\studioai\reaper\studioai_bridge.lua]])
```

Optional but recommended: in REAPER, **Help > ReaScript documentation**, save the page as `C:\StudioAI\studioai\reference\reascript-api.html`. The assistant uses it to look up function names.

### 6. Cherry Studio: model provider

**Settings > Model Provider > Add**:

- Name: `Opper`, type: **OpenAI** (OpenAI-compatible)
- API key: the Plc-only key
- API address: `https://api.opper.ai/v3/compat/` *(with the trailing slash, so Cherry Studio doesn't insert `/v1`; the preview under the field must end in `/v3/compat/chat/completions`)*
- Models: add the model ID (e.g. `glm-5.3`, exactly as Opper lists it), then edit the model and **turn on tool use / function calling**. Without it the assistant can't call the tools.

### 7. Cherry Studio: MCP servers

**Settings > MCP Servers > Add Server**, twice, type **STDIO**:

| Name | Command | Arguments |
|---|---|---|
| `bands` | `C:\StudioAI\studioai\.venv\Scripts\python.exe` | `C:\StudioAI\studioai\servers\bands_mcp.py` |
| `reaper` | `C:\StudioAI\studioai\.venv\Scripts\python.exe` | `C:\StudioAI\studioai\reaper\reaper_mcp.py` |

Enable both. If REAPER is a portable install, add an environment variable to the `reaper` server: `STUDIOAI_BRIDGE_DIR` = `<REAPER resource folder>\StudioAI-bridge`.

### 8. Cherry Studio: one assistant per band

**Assistants > Add**:

- Name: e.g. `Armaroth studio`
- Model: the Opper model from step 6
- MCP servers: `bands` and `reaper` enabled
- Prompt (replace the band name; it must match the folder name in `bands\`):

  ```
  You are the StudioAI studio assistant for the band "<band>".
  At the start of every conversation, before anything else, call the tool
  start_session with band "<band>", and follow the instructions it returns.
  ```

The prompt stays this short on purpose: the real instructions (`prompts/chat-assistant.md`) and the band knowledge (`bands\<band>\AGENTS.md`) are loaded by `start_session`, so they update with `git pull` and Dropbox without touching Cherry Studio.

### 9. Check

With a project open in REAPER and the bridge running, open the band's assistant and ask: *"What do you know about us, and what's open in REAPER right now?"* It should call `start_session`, then `project_summary`, and answer from both.

## Updating

```powershell
cd C:\StudioAI\studioai
git pull
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Then restart Cherry Studio (or toggle the MCP servers off and on) so the servers reload.

## Plugins available

Studio-grade plugins for final mixes. *To be listed* (REAPER's plugin cache is `reaper-vstplugins64.ini` in the resource folder).

## Bands linked on this machine

The junctions in `bands\` are the list (`dir bands`).

## Switching to a multi-user app later

If bands later want separate accounts, Open WebUI can replace Cherry Studio. The MCP servers stay the same; Open WebUI connects to them over HTTP (directly, or through the `mcpo` proxy).
