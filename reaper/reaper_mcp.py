#!/usr/bin/env python3
"""StudioAI REAPER MCP server.

Lets an agent (OpenCode) run Lua inside REAPER through studioai_bridge.lua.
Communication is file-based, in REAPER's resource folder (outside Dropbox):
  macOS:   ~/Library/Application Support/REAPER/StudioAI-bridge
  Windows: %APPDATA%\\REAPER\\StudioAI-bridge
Override with the STUDIOAI_BRIDGE_DIR environment variable (e.g. for portable REAPER installs).
"""
import os
import sys
import time
import uuid
from pathlib import Path

from mcp.server.mcpserver import MCPServer   # MCP Python SDK 2.x (FastMCP was renamed to MCPServer)


def bridge_dir() -> Path:
    if os.environ.get("STUDIOAI_BRIDGE_DIR"):
        return Path(os.environ["STUDIOAI_BRIDGE_DIR"])
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / "REAPER"
    elif sys.platform.startswith("win"):
        base = Path(os.environ["APPDATA"]) / "REAPER"
    else:
        base = Path.home() / ".config" / "REAPER"
    return base / "StudioAI-bridge"


BRIDGE = bridge_dir()
TIMEOUT = float(os.environ.get("STUDIOAI_TIMEOUT", "60"))

PROJECT_SUMMARY_LUA = r'''
local num, den = reaper.TimeMap_GetTimeSigAtTime(0, 0)
print(("Project: %s | tempo %.2f BPM | %d/%d | length %.1f s | %d tracks"):format(
  reaper.GetProjectName(0), reaper.Master_GetTempo(), num, den,
  reaper.GetProjectLength(0), reaper.CountTracks(0)))
for i = 0, reaper.CountTracks(0) - 1 do
  local tr = reaper.GetTrack(0, i)
  local _, name = reaper.GetTrackName(tr)
  local c = reaper.GetTrackColor(tr)
  local color = "none"
  if c ~= 0 then
    local r, g, b = reaper.ColorFromNative(c)
    color = ("#%02x%02x%02x"):format(r, g, b)
  end
  local fx = {}
  for j = 0, reaper.TrackFX_GetCount(tr) - 1 do
    local _, fxname = reaper.TrackFX_GetFXName(tr, j)
    fx[#fx + 1] = fxname
  end
  local vol = reaper.GetMediaTrackInfo_Value(tr, "D_VOL")
  local db = vol > 0 and 20 * math.log(vol, 10) or -math.huge
  print(("%2d. %s | color %s | %d items | vol %.1f dB | folder depth %d | FX: %s"):format(
    i + 1, name, color, reaper.CountTrackMediaItems(tr), db,
    reaper.GetMediaTrackInfo_Value(tr, "I_FOLDERDEPTH"),
    #fx > 0 and table.concat(fx, ", ") or "-"))
end
'''

mcp = MCPServer("reaper", instructions="Control the open REAPER project through the StudioAI bridge. Call project_summary first.")


def bridge_alive() -> bool:
    hb = BRIDGE / "heartbeat.txt"
    try:
        return time.time() - hb.stat().st_mtime < 10
    except FileNotFoundError:
        return False


def send(code: str, description: str, changes: bool) -> str:
    if not bridge_alive():
        return ("ERROR: the StudioAI bridge is not running in REAPER. Ask the user to start "
                "studioai_bridge.lua from REAPER's action list, then try again.")
    req_id = uuid.uuid4().hex[:12]
    desc = " ".join(description.split())[:80] or "script"
    header = f"-- id: {req_id}\n-- desc: {desc}\n" + ("" if changes else "-- mode: read\n")
    tmp = BRIDGE / "request.tmp"
    tmp.write_text(header + code + "\n", encoding="utf-8")
    tmp.replace(BRIDGE / "request.lua")          # atomic: the bridge never sees a half-written file

    resp = BRIDGE / "response.txt"
    deadline = time.time() + TIMEOUT
    while time.time() < deadline:
        try:
            text = resp.read_text(encoding="utf-8")
        except FileNotFoundError:
            text = ""
        if text.startswith(f"id: {req_id}\n"):
            return text.split("\n", 1)[1].rstrip()
        time.sleep(0.05)
    return (f"ERROR: no response from REAPER within {TIMEOUT:.0f} s. REAPER may be busy, a dialog may be "
            "open, or the script may still be running. Don't resend blindly; check the project state first.")


@mcp.tool()
def run_lua(code: str, description: str, changes_project: bool = True) -> str:
    """Run Lua (ReaScript) code inside the open REAPER project and return its output.

    - The full `reaper.*` ReaScript API is available. Use print(...) to report information;
      a `return` value is reported too.
    - changes_project=True (default): the whole script becomes ONE undo step named
      "AI: <description>", so the user can revert it with Ctrl+Z. Don't add your own undo blocks.
    - changes_project=False: for read-only queries; no undo step is created.
    - Sandboxed: no io, no os.execute, no reaper.ExecProcess. Work only on the REAPER project.
    - Look up exact function names and signatures in reference/reascript-api.html instead of guessing.
    - Keep scripts small: query first, then change, then verify with another query.
    """
    return send(code, description, changes_project)


@mcp.tool()
def project_summary() -> str:
    """Read-only overview of the open REAPER project: name, tempo, time signature, length, and every
    track with its name, color, item count, volume, folder depth and FX. Call this before changing anything."""
    return send(PROJECT_SUMMARY_LUA, "read project summary", changes=False)


if __name__ == "__main__":
    mcp.run()
