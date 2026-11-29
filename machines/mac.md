# Machine: Martin's Mac

| What | Path |
|---|---|
| Code (this repo) | `/Users/martinjagodic/Development/studioai` |
| Python environment | `/Users/martinjagodic/Development/studioai/.venv` (gitignored) |
| Test audio for audio-model evals | `audio-test/audio/` in the repo (gitignored, local only) |
| REAPER resource folder | `/Users/martinjagodic/Library/Application Support/REAPER` |
| Bridge exchange folder | `/Users/martinjagodic/Library/Application Support/REAPER/StudioAI-bridge` |

## Bands

Each band's knowledge lives in its own Dropbox folder, with an `AGENTS.md` at its root. The repo links to it as `bands/<band>` (symlink, gitignored).

| Band | Folder | Link in repo |
|---|---|---|
| Armaroth | `/Users/martinjagodic/Library/CloudStorage/Dropbox/Recordings/Armaroth` | `bands/armaroth` |

Create a link with:

```bash
mkdir -p ~/Development/studioai/bands
ln -s ~/Library/CloudStorage/Dropbox/Recordings/Armaroth ~/Development/studioai/bands/armaroth
```

## Plugins available

Draft mixes only. Final mixing happens on the Plc PC.

- REAPER stock: ReaEQ, ReaComp, ReaXcomp, ReaLimit, ReaGate, ReaVerb, ReaDelay, ReaTune
- EZdrummer (Toontrack): the drum source for all MIDI drum parts
- Other free plugins: *to be listed*

## MCP clients configured on this machine

- OpenCode (global config): `reaper` server
- Claude Desktop: `reaper` server (development assistant only, not part of the product)
