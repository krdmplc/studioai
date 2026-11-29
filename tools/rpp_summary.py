#!/usr/bin/env python3
"""Summarize REAPER project files (.rpp) without opening REAPER.

REAPER projects are plain text. This reads one or more .rpp files (or a folder, recursively)
and prints a Markdown summary per project: tempo and time signature, tempo changes, sample rate,
markers/regions (song sections), and every track with its FX chain and item count.

Usage:
  python tools/rpp_summary.py "path/to/Song.rpp"
  python tools/rpp_summary.py "path/to/band folder"        # all projects, skipping backups
  python tools/rpp_summary.py --brief "path/to/band folder" # one line per project

Skipped automatically: Backups/ and AutoSaves/ folders, *.rpp-bak, *-PROX, *-NEWTEMP.
"""
import os
import shlex
import sys

SKIP_DIRS = {"backups", "autosaves", "peaks", "media", "stems"}
FX_TAGS = ("VST", "AU", "JS", "CLAP", "LV2", "DX", "VIDEO_EFFECT")


def find_projects(root):
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d.lower() not in SKIP_DIRS and not d.startswith("."))
        for f in sorted(filenames):
            if f.lower().endswith(".rpp"):
                found.append(os.path.join(dirpath, f))
    return found


def split(line):
    try:
        return shlex.split(line, posix=True)
    except ValueError:
        return line.split()


def parse(path):
    info = {"path": path, "version": "", "tempo": None, "timesig": None, "samplerate": None,
            "tempo_points": [], "markers": {}, "tracks": []}
    stack = []           # block names currently open
    track = None
    with open(path, encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            line = raw.strip()
            if not line:
                continue
            if line.startswith("<"):
                tag = line[1:].split(" ", 1)[0]
                if tag == "REAPER_PROJECT":
                    parts = split(line)
                    info["version"] = parts[2] if len(parts) > 2 else ""
                elif tag == "TRACK":
                    track = {"name": "", "fx": [], "items": 0, "folder": 0, "mute": False}
                    info["tracks"].append(track)
                elif tag == "ITEM" and track is not None:
                    track["items"] += 1
                elif tag in FX_TAGS and track is not None and "FXCHAIN" in stack:
                    parts = split(line)
                    if len(parts) > 1:
                        track["fx"].append(parts[1])
                stack.append(tag)
                continue
            if line == ">":
                if stack:
                    closed = stack.pop()
                    if closed == "TRACK":
                        track = None
                continue

            depth_tag = stack[-1] if stack else ""
            if depth_tag == "REAPER_PROJECT":
                if line.startswith("TEMPO ") and info["tempo"] is None:
                    p = line.split()
                    info["tempo"] = float(p[1])
                    info["timesig"] = f"{p[2]}/{p[3]}" if len(p) > 3 else None
                elif line.startswith("SAMPLERATE "):
                    info["samplerate"] = line.split()[1]
                elif line.startswith("MARKER "):
                    p = split(line)
                    if len(p) >= 4:
                        idx, pos, name = p[1], float(p[2]), p[3]
                        flags = int(p[4]) if len(p) > 4 and p[4].lstrip("-").isdigit() else 0
                        m = info["markers"].setdefault(idx, {"name": name, "start": pos, "end": None,
                                                             "region": bool(flags & 1)})
                        if m["start"] != pos:
                            m["end"] = pos
            elif depth_tag == "TEMPOENVEX" and line.startswith("PT "):
                p = line.split()
                if len(p) >= 3:
                    info["tempo_points"].append((float(p[1]), float(p[2])))
            elif depth_tag == "TRACK" and track is not None:
                if line.startswith("NAME ") and not track["name"]:
                    p = split(line)
                    track["name"] = p[1] if len(p) > 1 else ""
                elif line.startswith("ISBUS "):
                    track["folder"] = int(line.split()[1])
                elif line.startswith("MUTESOLO "):
                    track["mute"] = line.split()[1] == "1"
    return info


def mmss(seconds):
    return f"{int(seconds // 60)}:{seconds % 60:04.1f}"


def tempo_text(info):
    if info["tempo"] is None:
        return "tempo ?"
    text = f"{info['tempo']:g} BPM {info['timesig'] or ''}".strip()
    bpms = sorted({round(b, 2) for _, b in info["tempo_points"]})
    if len(bpms) > 1:
        text += f" (tempo map: {len(info['tempo_points'])} points, {bpms[0]:g}-{bpms[-1]:g} BPM)"
    return text


def brief(info, root):
    rel = os.path.relpath(info["path"], root) if root else info["path"]
    names = [t["name"] or "(unnamed)" for t in info["tracks"]]
    shown = ", ".join(names[:8]) + (f", +{len(names) - 8} more" if len(names) > 8 else "")
    return f"- `{rel}`: {tempo_text(info)}, {len(names)} tracks ({shown})"


def full(info, root):
    rel = os.path.relpath(info["path"], root) if root else info["path"]
    out = [f"## {rel}", "",
           f"- REAPER {info['version']}, {tempo_text(info)}, sample rate {info['samplerate'] or '?'}"]
    sections = sorted(info["markers"].values(), key=lambda m: m["start"])
    if sections:
        out.append("- Sections: " + ", ".join(
            f"{m['name']} {mmss(m['start'])}" + (f"-{mmss(m['end'])}" if m["end"] else "") for m in sections))
    out.append("")
    out.append("| # | Track | Items | FX |")
    out.append("|---|---|---|---|")
    for i, t in enumerate(info["tracks"], 1):
        name = (t["name"] or "(unnamed)") + (" (muted)" if t["mute"] else "") + (" [folder]" if t["folder"] == 1 else "")
        out.append(f"| {i} | {name} | {t['items']} | {', '.join(t['fx']) or '-'} |")
    out.append("")
    return "\n".join(out)


def main():
    args = sys.argv[1:]
    short = "--brief" in args
    args = [a for a in args if a != "--brief"]
    if not args:
        sys.exit(__doc__)
    for target in args:
        root = target if os.path.isdir(target) else None
        paths = find_projects(target) if root else [target]
        for p in paths:
            try:
                info = parse(p)
            except OSError as e:
                print(f"- `{p}`: could not read ({e})")
                continue
            print(brief(info, root) if short else full(info, root))


if __name__ == "__main__":
    main()
