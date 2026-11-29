import sys, librosa, numpy as np
y, sr = librosa.load(sys.argv[1], sr=None, mono=True)
print(f"duration: {len(y)/sr:.2f}s")
tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
print(f"tempo: {float(np.atleast_1d(tempo)[0]):.1f} BPM")
f0, voiced, _ = librosa.pyin(y, fmin=50, fmax=2000, sr=sr)
if np.any(voiced):
    hz = np.nanmedian(f0[voiced]); print(f"pitch: {hz:.1f} Hz ({librosa.hz_to_note(hz)})")