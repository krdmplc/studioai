-- StudioAI bridge for REAPER
-- Runs Lua code sent by the StudioAI MCP server (reaper_mcp.py), one request at a time.
--
-- Start: Actions > Show action list > New action > Load ReaScript... > pick this file > Run.
--        (Optional: run it automatically from Scripts/__startup.lua with dofile.)
-- Stop:  run it again and choose "Terminate instances", or quit REAPER.
--
-- Guard rails (not a security boundary):
--   * AI code runs in a restricted environment: no io, no os.execute/remove/rename, no require/dofile.
--   * reaper.ExecProcess and SWS shell functions are blocked.
--   * Every changing script is wrapped in one undo block named "AI: <description>", so Ctrl+Z reverts it.

local DIR = reaper.GetResourcePath() .. "/StudioAI-bridge"
local REQ = DIR .. "/request.lua"
local RESP = DIR .. "/response.txt"
local TMP = DIR .. "/response.tmp"
local HEARTBEAT = DIR .. "/heartbeat.txt"
reaper.RecursiveCreateDirectory(DIR, 0)
os.remove(REQ)   -- never run a stale request left over from an earlier session

local BLOCKED = {
  ExecProcess = true,          -- runs shell commands
  CF_ShellExecute = true,      -- SWS: opens files/URLs with the OS
  CF_LocateInExplorer = true,  -- SWS: opens Finder/Explorer
}

local function dump(v, indent, depth)
  indent, depth = indent or "", depth or 0
  if type(v) ~= "table" then return tostring(v) end
  if depth >= 4 then return "{...}" end
  local lines = { "{" }
  for k, val in pairs(v) do
    lines[#lines + 1] = indent .. "  " .. tostring(k) .. " = " .. dump(val, indent .. "  ", depth + 1)
  end
  lines[#lines + 1] = indent .. "}"
  return table.concat(lines, "\n")
end

local function make_env(out)
  local function capture(...)
    local parts = {}
    for i = 1, select("#", ...) do parts[#parts + 1] = tostring((select(i, ...))) end
    out[#out + 1] = table.concat(parts, "\t")
  end
  local safe_reaper = setmetatable({}, {
    __index = function(_, k)
      if BLOCKED[k] then error("reaper." .. k .. " is blocked by the StudioAI bridge", 2) end
      if k == "ShowConsoleMsg" then
        return function(s) out[#out + 1] = (tostring(s):gsub("\n$", "")) end
      end
      return reaper[k]
    end,
    __newindex = function() error("the reaper table is read-only", 2) end,
  })
  return {
    reaper = safe_reaper, print = capture,
    math = math, string = string, table = table, utf8 = utf8,
    pairs = pairs, ipairs = ipairs, next = next, select = select, type = type,
    tostring = tostring, tonumber = tonumber, pcall = pcall, xpcall = xpcall,
    error = error, assert = assert, setmetatable = setmetatable, getmetatable = getmetatable,
    rawget = rawget, rawset = rawset, rawequal = rawequal, rawlen = rawlen,
    os = { time = os.time, clock = os.clock, date = os.date, difftime = os.difftime },
  }
end

local function run(code, description, changes)
  local out = {}
  local fn, err = load(code, "=ai", "t", make_env(out))
  if not fn then return "ERR", "syntax error: " .. tostring(err), out end
  if changes then
    reaper.Undo_BeginBlock2(0)
    reaper.PreventUIRefresh(1)
  end
  local ok, result = xpcall(fn, debug.traceback)
  if changes then
    reaper.PreventUIRefresh(-1)
    reaper.Undo_EndBlock2(0, "AI: " .. description, -1)
    reaper.UpdateArrange()
    reaper.TrackList_AdjustWindows(false)
  end
  return ok and "OK" or "ERR", result, out
end

local last_beat = 0
local function tick()
  local now = reaper.time_precise()
  if now - last_beat > 2 then
    local h = io.open(HEARTBEAT, "w")
    if h then h:write(tostring(os.time())); h:close() end
    last_beat = now
  end

  local f = io.open(REQ, "r")
  if f then
    local code = f:read("a"); f:close(); os.remove(REQ)
    local id = code:match("^%-%- id: (%S+)") or "?"
    local desc = code:match("\n%-%- desc: ([^\n]*)") or "script"
    local changes = code:match("\n%-%- mode: read") == nil
    local status, result, out = run(code, desc, changes)
    local w = io.open(TMP, "w")
    if w then
      w:write("id: ", id, "\nstatus: ", status, "\n--- output\n", table.concat(out, "\n"),
              "\n--- result\n", dump(result), "\n")
      w:close()
      os.remove(RESP)          -- Windows can't rename over an existing file
      os.rename(TMP, RESP)
    end
  end
  reaper.defer(tick)
end

reaper.atexit(function() os.remove(HEARTBEAT) end)
reaper.ShowConsoleMsg("StudioAI bridge running (" .. DIR .. ")\n")
tick()
