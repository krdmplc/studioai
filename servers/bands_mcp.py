#!/usr/bin/env python3
"""StudioAI band-knowledge MCP server.

Gives a chat app (Cherry Studio on the Plc PC, or any MCP client) safe access to the bands
linked in the repo's bands/ folder:
  - start_session: the assistant instructions (prompts/chat-assistant.md) plus the band's AGENTS.md
  - list_files / read_file: browse and read the band's text documents (.md, .txt, .docx, ...)
  - summarize_projects: tempo, sections, tracks and FX of REAPER projects (tools/rpp_summary.py)
  - save_note: write a NEW .md/.txt file, only inside the band's _studioai/ folder
  - reascript_lookup: search the ReaScript API reference (reference/reascript-api.html)

Nothing can be deleted, moved or overwritten through this server.
"""
import html
import os
import re
import sys
from pathlib import Path

from mcp.server.mcpserver import MCPServer   # MCP Python SDK 2.x

REPO = Path(__file__).resolve().parent.parent
BANDS = REPO / "bands"
INSTRUCTIONS = REPO / "prompts" / "chat-assistant.md"
REASCRIPT_REF = REPO / "reference" / "reascript-api.html"
sys.path.insert(0, str(REPO / "tools"))
import rpp_summary  # noqa: E402

READABLE = {".md", ".txt", ".csv", ".json", ".lrc", ".srt", ".docx"}
WRITABLE = {".md", ".txt"}
MAX_CHARS = 60_000
MAX_ENTRIES = 300
MAX_PROJECTS = 60

mcp = MCPServer("bands", instructions="Band knowledge for StudioAI. Call start_session first in every conversation.")


def available_bands() -> dict:
    if not BANDS.is_dir():
        return {}
    return {p.name.lower(): p for p in BANDS.iterdir() if p.is_dir() and not p.name.startswith(".")}


def band_root(band: str) -> Path:
    bands = available_bands()
    root = bands.get(band.strip().lower())
    if root is None:
        raise ValueError(f"Unknown band '{band}'. Available: {', '.join(sorted(bands)) or 'none'}")
    return Path(os.path.realpath(root))


def inside(root: Path, rel: str) -> Path:
    """Resolve rel inside root and refuse anything that escapes it (.., absolute paths, links out)."""
    target = os.path.realpath(os.path.join(root, rel or "."))
    a, b = os.path.normcase(str(root)), os.path.normcase(target)
    if os.path.commonpath([a, b]) != a:
        raise ValueError("The path must stay inside the band's folder.")
    return Path(target)


def size_text(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}"
        n /= 1024
    return f"{n:.0f} TB"


def clip(text: str) -> str:
    if len(text) <= MAX_CHARS:
        return text
    return text[:MAX_CHARS] + f"\n\n[... truncated: {len(text) - MAX_CHARS} more characters]"


@mcp.tool()
def list_bands() -> str:
    """List the bands available on this computer."""
    return "\n".join(sorted(available_bands())) or "No bands are linked on this computer."


@mcp.tool()
def start_session(band: str) -> str:
    """Call this FIRST in every conversation. Returns the StudioAI assistant instructions and the
    band's own AGENTS.md (members, catalog, where things are, style, rules). Follow both."""
    root = band_root(band)
    instructions = INSTRUCTIONS.read_text(encoding="utf-8") if INSTRUCTIONS.exists() else ""
    agents = root / "AGENTS.md"
    knowledge = agents.read_text(encoding="utf-8") if agents.exists() else "(This band has no AGENTS.md yet.)"
    return clip(f"{instructions}\n\n---\n\n# Band knowledge: {root.name}\n\n{knowledge}")


@mcp.tool()
def list_files(band: str, folder: str = "") -> str:
    """List files and folders in the band's folder, or in a subfolder (e.g. "02 w2/Swan song")."""
    d = inside(band_root(band), folder)
    if not d.is_dir():
        raise ValueError(f"Not a folder: {folder}")
    lines = []
    for e in sorted(d.iterdir(), key=lambda e: (not e.is_dir(), e.name.lower())):
        if e.name.startswith("."):
            continue
        if len(lines) >= MAX_ENTRIES:
            lines.append("[... more entries not shown]")
            break
        lines.append(f"[DIR]  {e.name}/" if e.is_dir() else f"[FILE] {e.name} ({size_text(e.stat().st_size)})")
    return "\n".join(lines) or "(empty)"


@mcp.tool()
def read_file(band: str, path: str) -> str:
    """Read a text document from the band's folder: .md, .txt, .csv, .json, .lrc, .srt or .docx.
    For REAPER projects use summarize_projects instead. Audio can't be read."""
    p = inside(band_root(band), path)
    ext = p.suffix.lower()
    if not p.is_file():
        raise ValueError(f"No such file: {path}")
    if ext not in READABLE:
        raise ValueError(f"Can't read {ext} files. Readable: {', '.join(sorted(READABLE))}.")
    if ext == ".docx":
        import docx  # python-docx
        d = docx.Document(str(p))
        parts = [par.text for par in d.paragraphs]
        for table in d.tables:
            for row in table.rows:
                parts.append(" | ".join(cell.text for cell in row.cells))
        return clip("\n".join(parts))
    return clip(p.read_text(encoding="utf-8", errors="replace"))


@mcp.tool()
def summarize_projects(band: str, path: str = "", detail: bool = False) -> str:
    """Summarize REAPER projects without opening REAPER: tempo, time signature, sections, tracks and FX.
    `path` is a .rpp file or a folder inside the band folder (backups are skipped).
    detail=False gives one line per project; detail=True gives the full track table."""
    p = inside(band_root(band), path)
    if p.is_dir():
        root, paths = str(p), rpp_summary.find_projects(str(p))
    elif p.suffix.lower() == ".rpp" and p.is_file():
        root, paths = None, [str(p)]
    else:
        raise ValueError(f"Not a REAPER project or folder: {path}")
    if not paths:
        return "No REAPER projects found there."
    out = []
    for f in paths[:MAX_PROJECTS]:
        info = rpp_summary.parse(f)
        out.append(rpp_summary.full(info, root) if detail else rpp_summary.brief(info, root))
    if len(paths) > MAX_PROJECTS:
        out.append(f"[... {len(paths) - MAX_PROJECTS} more projects; ask about a subfolder]")
    return clip("\n".join(out))


@mcp.tool()
def save_note(band: str, path: str, content: str) -> str:
    """Save a NEW .md or .txt file inside the band's _studioai/ folder,
    e.g. path="lyrics/swan-song-2026-12-08.md". Never overwrites: if the file exists, pick a new name."""
    root = band_root(band)
    notes = root / "_studioai"
    target = inside(notes, path) if notes.exists() else inside(root, os.path.join("_studioai", path))
    a, b = os.path.normcase(os.path.realpath(notes)), os.path.normcase(str(target))
    if os.path.commonpath([a, b]) != a or a == b:
        raise ValueError("Notes can only be saved inside _studioai/.")
    if target.suffix.lower() not in WRITABLE:
        raise ValueError("Only .md and .txt files can be saved.")
    if target.exists():
        raise ValueError(f"{path} already exists. Pick a new file name (add the date or a version).")
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "x", encoding="utf-8") as fh:   # "x" = fail if it appeared meanwhile
        fh.write(content)
    return f"Saved: _studioai/{Path(path).as_posix()}"


@mcp.tool()
def reascript_lookup(query: str, max_results: int = 20) -> str:
    """Search REAPER's ReaScript API reference for a function name or keyword (e.g. "TrackFX_SetParam",
    "MIDI note"). Use it before writing Lua for run_lua instead of guessing function names."""
    if not REASCRIPT_REF.exists():
        return ("The ReaScript reference isn't installed (reference/reascript-api.html). "
                "Be careful with function names and test with small read-only scripts first.")
    text = REASCRIPT_REF.read_text(encoding="utf-8", errors="replace")
    text = re.sub(r"<(br|/div|/p|/tr|/h\d)[^>]*>", "\n", text, flags=re.I)
    lines = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", l))).strip() for l in text.splitlines()]
    q = query.lower()
    hits = [l for l in lines if l and q in l.lower() and len(l) < 400]
    return "\n".join(hits[:max_results]) or f"No matches for '{query}'."


if __name__ == "__main__":
    mcp.run()
