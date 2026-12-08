# StudioAI — Findings & Decisions

Last updated: 2026-11-29. Living document: append new findings, don't rewrite history.

## Goal

An AI assistant for bands' creative and recording work in REAPER, covering two kinds of help:

- **Operational:** humanize drums, color tracks, naturalize vocals, edit, mix, master, assess recording quality.
- **Creative:** suggest drum parts for a riff, find a fitting synth/preset, suggest lyrics, learn each band's taste.

First user: Martin, on his Mac. Later: the Plc PC (shared by the Plc bands, has paid studio plugins).

## Decisions so far

| Topic | Decision | Why |
|---|---|---|
| DAW | REAPER, not a fork of any DAW | Already used at Plc; best scripting API (Lua/Python/EEL + C++ SDK). Forking a DAW = maintaining a huge C++ codebase for no gain; the intelligence lives outside the DAW. |
| DAW control | A persistent Lua bridge inside REAPER that runs code sent by the agent (`run_lua`), every action wrapped in one undo block | The agent writes and runs scripts itself — no manual "import and run this script". |
| Models | Open-weight models via API. **No Claude in the system.** | Claude subscription is personal; vendor independence. |
| Gateway | **Opper** (Stockholm): one account, one invoice, OpenAI-compatible, 300+ models, EU routes per model | European company; cheaper fee than OpenRouter. |
| Harness (Mac) | **OpenCode** (desktop/TUI) for development | It writes and runs code itself, reads AGENTS.md, supports MCP and any OpenAI-compatible provider. Developer tool: right for building, wrong for band members. |
| Front end (Plc PC) | **Cherry Studio** (desktop chat app, one shared Windows account), decided 2026-12-08. The AI there has **MCP tools only, no shell**: `servers/bands_mcp.py` (band knowledge, project summaries, new notes in `_studioai/`) and `reaper/reaper_mcp.py`. One Cherry Studio assistant per band whose prompt calls `start_session`, which loads `prompts/chat-assistant.md` + the band's `AGENTS.md` | Band members need a ChatGPT-like app, not a coding agent. Everyone at Plc already shares one Windows account and all other accounts, so per-user logins add nothing yet. Tools-only is safer on a shared PC. Instructions live in the repo and Dropbox, not in the app, so they update with `git pull`. If separate accounts are ever needed, Open WebUI can replace it with the same MCP servers (over HTTP / `mcpo`). |
| Architecture | **One brain model + tools.** Other models (audio "ear", transcription, drum generation) live inside tools, not as peer agents. | Multi-agent hand-offs lose context and add failure modes, especially with open models. Add a second LLM only when a test shows a specific weakness. |
| Data | **Markdown files in each band's own Dropbox folder**, no database yet. Each band folder has an `AGENTS.md` (band knowledge) and a `_studioai/` folder for AI output | Least moving parts, and band knowledge stays next to the band's projects (Martin's preference). Frontmatter = future schema. Next step when needed: SQLite (+ sqlite-vec) generated from the Markdown; Supabase only for a shared web rating app. |
| Drums | **EZdrummer** renders; the AI writes/edits MIDI | Removes the biggest bottleneck. Needs the EZdrummer MIDI note map in a reference file (hi-hat articulations etc.). EZdrummer's own Bandmate already matches grooves to riffs. |
| Mixing portability | Store mix decisions as **intent** ("cut ~300 Hz −3 dB on rhythm guitars"), apply via per-machine plugin maps | Mac has free plugins + REAPER stock (ReaEQ, ReaComp…); Plc PC has paid plugins. Mac mixes = drafts; final mixing at Plc. |
| Numbers | **Numbers always come from measurement code or the REAPER project, never from an audio model** | See test results below. Tempo, key, length come from the project; measurement checks deviations from them. |
| Code vs. data | **Code in a private GitHub repo** (`~/Development/studioai`, `.venv` inside, gitignored); **band knowledge in the bands' own Dropbox folders**, linked into the repo as `bands/<band>` symlinks (gitignored). The separate Dropbox `/StudioAI` folder was dissolved on 2026-11-29. **The repo contains no band-specific data**; bands appear only as examples, and `bands/` itself is the list of bands available on a machine | Version history and rollback for code the agent edits; `git pull` to deploy on the Plc PC. A git repo inside Dropbox risks corrupting `.git`. Audio never goes into git. Symlinks let OpenCode load each band's `AGENTS.md` as part of the project (OpenCode 2's `instructions` config field isn't loaded yet). Keeping band data out of the repo keeps it generic and keeps each band's material in the band's hands. |
| Claude | Claude (Desktop, with the `reaper` MCP server) is Martin's **development assistant** only: testing the bridge, debugging Lua, writing vetted tools | The product the bands use stays on open-weight models. |

### Rejected / postponed

- **Forking Ardour.** Open source (GPL), Lua scripting, and since 9.5 (May 2026) an opt-in built-in MCP server. But a fork means C++ maintenance, and upstream doesn't accept LLM-generated patches. REAPER wins on API and on already being in use.
- **Hourly GPU rental** for self-hosting models: rejected (setup/teardown every session).
- **LibreChat / Open WebUI** multi-user front end: not needed while Plc shares one account (2026-12-08). Open WebUI is the preferred upgrade path (no Docker, native MCP over Streamable HTTP, admin-held API key); LibreChat needs Docker + MongoDB on Windows. The branding clause in Open WebUI's license only matters for a fork.
- **OpenCode on the Plc PC:** rejected 2026-12-08. A developer tool with shell access is wrong for band members on a shared PC.
- **Supabase / Postgres:** postponed until Markdown stops being enough.
- **Google Lyria 3.5 (music generation):** not part of the core system. It only takes text/image input (it can't build on your riff or recording) and outputs a finished mixed MP3, with no stems or MIDI. Possible later as an optional `sketch` tool for mood and arrangement ideas, or for generating test material.

### Model candidates

- **Brain:** start with **GLM-5.3** (Z.ai, Aug 2026; same base as GLM-5.2 with better post-training; Terminal-Bench 2.1 88.2, about 115 tokens/s, about $1.35/$4.25 per M tokens). Compare against **Kimi K3** (top independent open-weight coding scores, but about 40 tokens/s and pricier) and **DeepSeek V4.1 Flash** (MIT, cheap) on the same REAPER tasks. The real test is writing working ReaScript Lua through the bridge.
- **Ear:** none. MiMo, Nemotron and Gemini all failed the A/B test (closed 2026-11-29); the `ears` server uses measurements only.
- **Creative, symbolic:** MIDI-RWKV (small, open, infilling + few-sample style adaptation) for drum parts against a riff, later.

## Audio model evaluation (2026-11-29)

Test scripts live in the repo under `audio-test/`, with results in `audio-test/results/` and test audio in `audio-test/audio/` (gitignored, local only):

- `test_audio.py`: first sanity checks.
- `measure.py`: librosa duration, tempo and pitch.
- `make_tone.py`: generates a 440 Hz test tone.
- `ab_test.py`: the main harness. It has a `--describe` mode and an A/B mode with doctored variants, and works with any provider via env vars.

### Opper + MiMo V2.6 Flash: describing single clips

| Test | Truth | MiMo | Verdict |
|---|---|---|---|
| speech.wav, leading question ("what instruments play underneath?") | macOS voice only, no music | Correct transcript, but **invented** "synthesizer and electric piano" | ❌ confabulates when the question presupposes something |
| speech.wav, neutral question ("if no music, say so") | same | Correct transcript, "no music" | ✅ |
| test.mp3 (6 s electronic + percussion, macOS voice says "banana") | heard as "man up" even by a human | "Electronic music, steady beat, voice says 'man up' at 0:02, ends 0:06" | ✅ matches human perception |
| tone.wav (440 Hz sine, 5 s) | A4 | "Steady sine tone, 5 s", but pitch "~1000 Hz, C6" | 🟡 right kind of sound, number wrong by more than an octave |
| drums.mp3 (EZdrummer, 110/220 BPM, 8.7 s) | 110 BPM | Correct instruments; tempo "171 BPM", said 5 s long, then an endless counting loop (ran out of tokens) | ❌ numbers fabricated |
| long.wav ("apple … orange … cherry", 15.5 s) | words at 0, 7, 14 s | All three words, correct times | ✅ no truncation of audio |

### Opper + MiMo: A/B detection (12 s section, version A + gap + version B in one file)

| Variant | Run 1 (thinking on) | Run 2 (thinking off) |
|---|---|---|
| control (identical) | ✅ identical | ✅ identical |
| −3 dB quieter | no answer (token limit) | ❌ "identical" |
| 50 Hz hum | no answer | 🟡 "different", but "missing crash cymbal" |
| hiss / noise | 🟡 different, wrong description | 🟡 different, wrong (reversed) description |
| low-pass 3 kHz | 🟡 different, "lighter acoustic kick" | no answer |
| hard clipping | no answer | ❌ "identical… same volume" |
| +30 cents pitch | 🟡 different, "extra snare fill" | no answer |

**Verdict: MiMo (via Opper) is not usable as an ear for recording/mixing decisions.**

- Not one description of a change was correct in either run.
- It confidently called hard clipping "identical".
- Whether it notices a change at all varies between runs.
- The positives: it doesn't invent differences between identical files, and it's fine for transcribing speech and rough content description.
- This matches MusicListenBench (2026): most open audio models can't reliably tell two clips apart. The best commercial model at the time (Gemini 2.5 Pro) scored 74.2% vs. 87.0% for humans.

### NVIDIA API + Nemotron 3 Nano Omni (30B-A3B reasoning): A/B detection

Via `https://integrate.api.nvidia.com/v1`, model `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning`, max_tokens 8000. The audio does arrive here: `prompt_tokens=423` for a 25.5 s file, versus 0 via Opper.

| Variant | Result |
|---|---|
| control (identical) | ❌ **"not identical"**: invented that B is truncated after two beats |
| −3 dB quieter | ❌ "identical" |
| 50 Hz hum | ❌ invented "B repeats the pattern many times" |
| hiss / noise | ❌ invented "B repeats the whole segment twice" (described B as running to 37.5 s in a 25.5 s file) |
| low-pass 3 kHz | ❌ invented "B is shorter, ~4.5 s" |
| hard clipping | no answer (token limit, 90 s) |
| +30 cents pitch | ❌ invented "B has no synth pad" |

**Verdict: worse than MiMo. It fails the control**, inventing differences between identical files, which disqualifies it on its own. It also hallucinates structure and durations (repeats, truncations, time ranges beyond the end of the file), so it can't reliably follow two segments in one clip. Caveat: the one-file A/B format (A + gap + B) may be harder for it than two separate audio inputs, but a model that misdescribes the timeline of a single 25 s file isn't fit for mix feedback either way.

### Google API + Gemini 3.8 Flash

**Run 1 (free tier): inconclusive.** Every request failed: four timeouts (180 s plus one retry) and three HTTP 503 errors ("service unavailable"); a retry of `--describe speech.wav` (one tiny request) also returned 503 after 184 s. Google's forum answer for gemini-3.8-flash 503s is that its services are temporarily overloaded, and it says paid-tier requests are prioritized.

**Run 2 (billing enabled, $5 prepaid, same day): works technically, hears no differences.** About 35 s per request, `prompt_tokens=724` per 25.5 s file, so the audio arrives.

| Variant | Result |
|---|---|
| control (identical) | "identical" (meaningless here, see below) |
| −3 dB quieter | ❌ "identical" |
| 50 Hz hum | ❌ "identical" |
| hiss / noise | ❌ "identical" |
| low-pass 3 kHz | ❌ "identical" |
| hard clipping | ❌ "identical" |
| +30 cents pitch | ❌ "identical" |

**Verdict: Gemini said "identical" to all seven pairs**, including the hum, noise, dull and clipping that any human hears at once, each time with confident boilerplate ("no differences in instrumentation, rhythm, pitch, tempo or mixing"). Passing the control means nothing when every answer is "identical". Google's documented downsampling (16 Kbps mono) can't explain all of it, because hum, hiss and hard clipping survive that easily. One fairness check remains: the same test with A and B as two separate audio inputs (`AB_FORMAT=separate`) instead of one concatenated file.

**Run 3 (paid, `AB_FORMAT=separate`, 16 kHz): more sensitive, but invents differences.**

| Variant | Result |
|---|---|
| control (identical) | ❌ **"not identical"**: invented "hi-hat removed in B" |
| −3 dB quieter | ❌ invented "hi-hats missing in B" |
| 50 Hz hum | ❌ invented "B omits the synth bassline" |
| hiss / noise | ✅ "B has a continuous rain/white-noise layer across the whole track; A is clean" |
| low-pass 3 kHz | 🟡 correctly identified an EQ/brightness difference and even "a low-pass filter", but **swapped A and B** |
| hard clipping | ❌ invented a different kick pattern |
| +30 cents pitch | ❌ invented "hi-hats missing in B" |

The "hi-hats missing in B" story appears three times, including on the identical control, which suggests a positional bias (the second clip is perceived as thinner) rather than listening.

### Verdict on audio LLMs (closed 2026-11-29)

Across five runs (MiMo concat with thinking on and off, Nemotron concat, Gemini concat and separate), **no audio LLM passed**. Each one either invented differences between identical files (Nemotron, Gemini separate), heard nothing (Gemini concat), or noticed changes but described them wrongly (MiMo). Out of 30 doctored comparisons, exactly one was detected and described correctly: Gemini on added noise. **The evaluation is closed.** The `ears` server is built on measurements only. Revisit when a new audio model claims strong results on MusicListenBench-style pair discrimination; `ab_test.py` makes a re-test a 5-minute job.

### Observed gateway / model behaviour

- **Opper's `prompt_tokens` doesn't count audio** for MiMo (it stayed at 32–124 tokens even for 15 s clips). Real audio cost isn't visible in responses; watch the bill.
- **Opper or the upstream provider seems to inject text** into the prompt: MiMo's reasoning mentioned a given transcript ("00:00 The test number is 42") and "the prompt has Chinese". It probably adds automatic speech-to-text and/or a caption before the model sees anything.
- **Opper's playground has no audio upload**, and its model capability icons never show audio input.
- **MiMo thinking mode** (on by default) loops ("let me listen again…") and often hits the token limit. Xiaomi's switch is `extra_body={"thinking": {"type": "disabled"}}`. Opper may ignore it: `finish=length` still occurred with it set.
- **Nemotron 3 Nano Omni via Opper:** text works (served by OVHcloud), but **audio requests return `prompt_tokens=0` and empty content**. The audio never reaches the model on that route. Not a model problem.
- **OpenCode doesn't list every Opper model** (it uses the Models.dev catalog). Missing models can be added in `opencode.jsonc` under `providers.<id>.models`. This only matters for the brain; the ear is called from tool code.

### librosa measurements

- Pitch of the 440 Hz tone: **441.3 Hz (A4)** ✅
- Duration: always correct ✅
- Drum tempo: **148 BPM instead of 110** ❌. It locked onto a triplet-feel pulse (220 × ⅔ ≈ 147). Unguided BPM detection is unreliable; take tempo from the REAPER project instead.
- Pitch on drums ("F2") and on speech ("C6") is meaningless. **Pitch detection only belongs on vocals/bass, timing analysis only on drums.**

## Design rules derived from the tests

1. Numbers (pitch, tempo, loudness, duration, timing) come from measurement code or the REAPER project, never from an audio model.
2. Audio-model questions must be neutral, must allow "none" and "unsure", and must never presuppose an answer.
3. Audio-model answers are opinions to cross-check against measurements, never facts.
4. Choose the measurement per material (vocals → pitch; drums → timing vs. grid; mix → loudness, spectrum, clipping, noise, hum).
5. The first `ears` server ships with **measurements only**. An audio model gets added as a `listen` tool only after it passes `ab_test.py` (control + most of the obvious variants with correct descriptions).

## Next steps

1. ~~Nemotron 3 Nano Omni via NVIDIA's own API~~: done 2026-11-29, failed (see above).
2. ~~Gemini as the last yardstick~~: done 2026-11-29, failed in both formats. **Audio-LLM evaluation closed** (see verdict above).
3. **`ab_measure.py` (next):** the same seven A/B variants detected by measurement code, as the seed of the `ears` server.
4. ~~REAPER Lua bridge with a sandboxed `run_lua`~~: built and tested 2026-11-29 (`reaper/`). Verified via Claude Desktop: `project_summary`, a change (track color), the undo entry "AI: <description>", reverting with Undo, and the sandbox (`io`/`os.execute` absent, `reaper.ExecProcess` blocked). Later: a `studio-files` MCP server.
5. Test brain candidates on writing working ReaScript Lua (humanize drums, color tracks).
6. EZdrummer MIDI note map → `reference/ezdrummer-map.md`.
