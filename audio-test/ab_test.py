#!/usr/bin/env python3
"""Listening tests for audio-capable LLMs, against any OpenAI-compatible provider.

Modes:
  python ab_test.py --describe clip.wav ["question"]   # sanity check: does the model hear this file at all?
  python ab_test.py source.wav                         # A/B: auto-generated doctored variants of source
  python ab_test.py original.wav changed.wav           # A/B: one pair you rendered yourself (e.g. vocal +3 dB)

Provider / model come from environment variables (defaults = Opper + MiMo):
  AB_BASE_URL    default https://api.opper.ai/v3/compat
  AB_KEY_ENV     name of the env var holding the API key, default OPPER_API_KEY
  AB_MODEL       default mimo-v2.6-flash
  AB_MAX_TOKENS  default 4000
  THINKING       "off" (default) or "on"; only sent to MiMo models, which support the switch

Each A/B test plays the model ONE file by default: version A, 1.5 s silence, version B.
AB_FORMAT=separate instead sends A and B as two separate audio inputs in one message.
The identical "control" pair catches a model that invents differences.
Results are printed and saved to audio-test/results/<date>_<model>_<format>_thinking-<mode>.md.

Audio files are never committed (see .gitignore). Test audio lives locally in audio-test/audio/, e.g.
  python audio-test/ab_test.py audio-test/audio/section.wav

Optional: AB_SAMPLE_RATE=16000 resamples audio before sending (smaller requests; some providers
downsample to 16 kHz anyway).
"""
import base64, io, os, sys, time, warnings, wave
import numpy as np
import librosa
from scipy.signal import butter, sosfilt
from openai import OpenAI

warnings.filterwarnings("ignore", category=RuntimeWarning)   # harmless numba/librosa noise

BASE_URL = os.environ.get("AB_BASE_URL", "https://api.opper.ai/v3/compat")
KEY_ENV = os.environ.get("AB_KEY_ENV", "OPPER_API_KEY")
MODEL = os.environ.get("AB_MODEL", "mimo-v2.6-flash")
MAX_TOKENS = int(os.environ.get("AB_MAX_TOKENS", "4000"))
THINKING = os.environ.get("THINKING", "off")
TARGET_SR = int(os.environ.get("AB_SAMPLE_RATE", "0")) or None
AB_FORMAT = os.environ.get("AB_FORMAT", "concat")   # "concat" (one file) or "separate" (two audio inputs)
MAX_SECONDS = 12          # keep each version short; the combined A/B file is ~2x this
GAP_SECONDS = 1.5

DESCRIBE_QUESTION = ("Describe everything you hear in this clip. If there is no music, say so. "
                     "If you are unsure about anything, say unsure.")
AB_QUESTION = ("This clip contains two versions of the same music: version A from 0:00 to {a_end}, "
               "then silence, then version B from {b_start} to the end. "
               "The two versions may be identical, or they may differ. Are they identical? "
               "If they differ, describe the difference as precisely as you can: what changed and where. "
               "If unsure, say unsure.")
SEPARATE_QUESTION = ("You received two audio clips: version A (the first) and version B (the second), "
                     "two versions of the same music. They may be identical, or they may differ. Are they identical? "
                     "If they differ, describe the difference as precisely as you can: what changed and where. "
                     "If unsure, say unsure.")


def load(path, duration=MAX_SECONDS):
    y, sr = librosa.load(path, sr=None, mono=True, duration=duration)
    return y.astype(np.float32), sr


def variants(y, sr):
    """Doctored copies with a known difference. Name -> (signal, truth)."""
    t = np.arange(len(y)) / sr
    peak = float(np.max(np.abs(y))) or 1.0
    lowpass = butter(4, 3000, btype="low", fs=sr, output="sos")
    noise = np.random.default_rng(0).standard_normal(len(y)).astype(np.float32)
    return {
        "control":    (y.copy(), "identical"),
        "quieter":    (y * 10 ** (-3 / 20), "B is 3 dB quieter overall"),
        "hum":        (y + 0.05 * peak * np.sin(2 * np.pi * 50 * t), "B has added 50 Hz mains hum"),
        "noise":      (y + 0.02 * peak * noise, "B has added hiss / noise floor"),
        "dull":       (sosfilt(lowpass, y), "B is low-passed at 3 kHz (dull, no top end)"),
        "clipping":   (np.clip(y * 4, -peak, peak), "B is hard-clipped / distorted"),
        "pitch":      (librosa.effects.pitch_shift(y, sr=sr, n_steps=0.3), "B is pitched up 30 cents"),
    }


def to_wav_b64(y, sr):
    pcm = (np.clip(y, -1.0, 1.0) * 32767).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(pcm)
    return base64.b64encode(buf.getvalue()).decode()


def mmss(seconds):
    return f"{int(seconds // 60)}:{seconds % 60:04.1f}"


def build_pair(a, b, sr):
    n = min(len(a), len(b))
    a, b = a[:n], b[:n]
    gap = np.zeros(int(GAP_SECONDS * sr), dtype=np.float32)
    question = AB_QUESTION.format(a_end=mmss(n / sr), b_start=mmss(n / sr + GAP_SECONDS))
    return np.concatenate([a, gap, b]), question


def ask(client, clips, sr, question):
    """clips: list of (label or None, signal). Each becomes one audio input, preceded by its label."""
    content = []
    for label, y in clips:
        clip_sr = sr
        if TARGET_SR and sr != TARGET_SR:
            y, clip_sr = librosa.resample(y, orig_sr=sr, target_sr=TARGET_SR), TARGET_SR
        if label:
            content.append({"type": "text", "text": label})
        content.append({"type": "input_audio", "input_audio": {"data": to_wav_b64(y, clip_sr), "format": "wav"}})
    content.append({"type": "text", "text": question})
    extra = {}
    if "mimo" in MODEL.lower() and THINKING != "on":
        extra = {"thinking": {"type": "disabled"}}          # MiMo-specific switch
    r = client.chat.completions.create(model=MODEL, max_tokens=MAX_TOKENS, extra_body=extra,
                                       messages=[{"role": "user", "content": content}])
    c = r.choices[0]
    usage = getattr(r, "usage", None)
    tokens = f"prompt_tokens={usage.prompt_tokens}" if usage else "no usage info"
    return (c.message.content or f"(empty, finish={c.finish_reason})").strip(), tokens


def run(client, clips, sr, question):
    start = time.time()
    try:
        answer, tokens = ask(client, clips, sr, question)
    except Exception as e:
        answer, tokens = f"ERROR: {e}", "-"
    return answer, f"{time.time() - start:.0f}s, {tokens}"


def main():
    args = sys.argv[1:]
    if not args or len(args) > 3:
        sys.exit(__doc__)
    if KEY_ENV not in os.environ:
        sys.exit(f"Set the API key first: export {KEY_ENV}=...")
    client = OpenAI(base_url=BASE_URL, api_key=os.environ[KEY_ENV], timeout=180, max_retries=1)
    print(f"Provider: {BASE_URL}   Model: {MODEL}   Format: {AB_FORMAT}   Thinking: {THINKING}")

    if args[0] == "--describe":
        y, sr = load(args[1], duration=None)
        question = args[2] if len(args) > 2 else DESCRIBE_QUESTION
        answer, info = run(client, [(None, y)], sr, question)
        print(f"\n{answer}\n[{info}]")
        return

    a, sr = load(args[0])
    gain = 0.5 / (float(np.max(np.abs(a))) or 1.0)   # A peaks at -6 dBFS, so added hum/noise can't clip by accident
    a = a * gain
    if len(args) == 2:
        b, sr_b = load(args[1])
        if sr_b != sr:
            b = librosa.resample(b, orig_sr=sr_b, target_sr=sr)
        tests = {"your pair": (b * gain, "(you know what you changed)")}   # same gain: level differences survive
    else:
        tests = variants(a, sr)

    slug = MODEL.replace("/", "_")
    lines = [f"# A/B results: {MODEL} via {BASE_URL} (format {AB_FORMAT}, thinking {THINKING}) on {os.path.basename(args[0])}\n"]
    for name, (b, truth) in tests.items():
        if AB_FORMAT == "separate":
            n = min(len(a), len(b))
            clips, question = [("Version A:", a[:n]), ("Version B:", b[:n])], SEPARATE_QUESTION
        else:
            combined, question = build_pair(a, b, sr)
            clips = [(None, combined)]
        print(f"\n=== {name} — truth: {truth}\n(asking...)", flush=True)
        answer, info = run(client, clips, sr, question)
        print(f"{answer}\n[{info}]", flush=True)
        lines.append(f"## {name}\n**Truth:** {truth}\n\n**Model:** {answer}\n\n*{info}*\n")

    results_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
    os.makedirs(results_dir, exist_ok=True)
    out = os.path.join(results_dir, f"{time.strftime('%Y-%m-%d_%H%M')}_{slug}_{AB_FORMAT}_thinking-{THINKING}.md")
    with open(out, "w") as f:
        f.write("\n".join(lines))
    print(f"\nSaved to {out}")


if __name__ == "__main__":
    main()
