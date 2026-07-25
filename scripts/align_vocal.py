# -*- coding: utf-8 -*-
"""
Precise alignment using the isolated vocal track.

Strategy:
1. Decode the vocal mp3 → raw samples
2. Compute short-time RMS energy envelope
3. Generate an "ideal" energy envelope from melody.json notes
4. Grid-search over stretch × offset to maximize cross-correlation
5. Write the best-fit backingOffset / backingStretch into melody.json
"""
import json
import sys
import numpy as np
import miniaudio

VOCAL_MP3 = "src/assets/audio/vocal.mp3"
MELODY_JSON = "src/data/melody.json"

# Envelope parameters
ENV_RATE = 100          # Hz — energy envelope sample rate
WIN_SEC = 0.015         # RMS window for vocal (15ms)
SMOOTH_SIGMA = 1.5      # Gaussian smoothing sigma (in env-rate samples)
DECAY_TAU = 0.25        # s — note energy decay time constant for ideal envelope

# Search grid
STRETCH_MIN = 0.998
STRETCH_MAX = 1.004
STRETCH_STEP = 0.0001   # coarse search
REFINE_STEP = 0.00001   # fine search around best


def load_vocal(path):
    """Decode mp3 and return (numpy samples, sample_rate)."""
    f = miniaudio.mp3_read_file_f32(path)
    arr = np.array(f.samples, dtype=np.float32)
    if f.nchannels > 1:
        arr = arr.reshape(-1, f.nchannels).mean(axis=1)
    return arr, f.sample_rate


def vocal_envelope(samples, sr):
    """Short-time RMS energy → smoothed envelope at ENV_RATE Hz."""
    win = int(sr * WIN_SEC)
    hop = int(sr / ENV_RATE)
    n_frames = (len(samples) - win) // hop + 1
    env = np.zeros(n_frames, dtype=np.float32)
    for i in range(n_frames):
        seg = samples[i * hop: i * hop + win]
        env[i] = np.sqrt(np.mean(seg ** 2))
    # normalize
    mx = env.max()
    if mx > 0:
        env /= mx
    # Gaussian smooth
    from scipy.ndimage import gaussian_filter1d
    env = gaussian_filter1d(env, SMOOTH_SIGMA)
    return env


def ideal_envelope(notes, total_dur, env_rate):
    """Generate an ideal energy track from MIDI note onsets."""
    n = int(total_dur * env_rate) + 1
    env = np.zeros(n, dtype=np.float32)
    dt = 1.0 / env_rate
    for note in notes:
        t0 = note["time"]
        d = note["duration"]
        v = note["velocity"]
        start = int(t0 * env_rate)
        end = int((t0 + d) * env_rate) + 1
        if start >= n:
            continue
        end = min(end, n)
        # rectangular pulse during note + exponential decay after
        for i in range(start, end):
            env[i] = max(env[i], v)
        # decay tail
        for i in range(end, n):
            tail_t = (i - end) * dt
            val = v * np.exp(-tail_t / DECAY_TAU)
            if val < 0.01:
                break
            env[i] = max(env[i], val)
    return env


def align(vocal_env, ideal_env, env_rate):
    """Grid-search stretch and offset maximizing cross-correlation."""
    vocal_len = len(vocal_env)
    ideal_len = len(ideal_env)

    best_score = -1.0
    best_stretch = 1.0
    best_offset = 0.0

    stretches = np.arange(STRETCH_MIN, STRETCH_MAX + STRETCH_STEP / 2, STRETCH_STEP)

    for s in stretches:
        # Resample ideal envelope to stretch factor s
        new_len = int(ideal_len * s)
        if new_len >= len(vocal_env):
            continue
        indices = np.linspace(0, ideal_len - 1, new_len)
        stretched = np.interp(indices, np.arange(ideal_len), ideal_env)

        # Cross-correlate (FFT-based via np.correlate with mode='valid')
        corr = np.correlate(vocal_env, stretched, mode="valid")
        if len(corr) == 0:
            continue
        peak_idx = np.argmax(corr)
        peak_val = corr[peak_idx]
        if peak_val > best_score:
            best_score = peak_val
            best_stretch = s
            best_offset = peak_idx / env_rate

    # Local refinement
    for s in np.arange(best_stretch - STRETCH_STEP,
                       best_stretch + STRETCH_STEP + REFINE_STEP / 2, REFINE_STEP):
        if s <= 0:
            continue
        new_len = int(ideal_len * s)
        if new_len >= len(vocal_env):
            continue
        indices = np.linspace(0, ideal_len - 1, new_len)
        stretched = np.interp(indices, np.arange(ideal_len), ideal_env)
        corr = np.correlate(vocal_env, stretched, mode="valid")
        if len(corr) == 0:
            continue
        peak_idx = np.argmax(corr)
        peak_val = corr[peak_idx]
        if peak_val > best_score:
            best_score = peak_val
            best_stretch = s
            best_offset = peak_idx / env_rate

    return best_stretch, best_offset, best_score


def main():
    print("loading vocal...")
    samples, sr = load_vocal(VOCAL_MP3)
    print(f"samples={len(samples)} sr={sr} duration={len(samples)/sr:.3f}s")

    print("computing vocal envelope...")
    vocal_env = vocal_envelope(samples, sr)
    vocal_dur = len(vocal_env) / ENV_RATE
    print(f"vocal env: {len(vocal_env)} frames, {vocal_dur:.3f}s")

    print("loading melody...")
    with open(MELODY_JSON, encoding="utf-8") as f:
        data = json.load(f)
    notes = data["notes"]
    mel_dur = float(data["meta"]["durationSeconds"])
    print(f"notes={len(notes)} mel_dur={mel_dur:.3f}s")

    print("generating ideal envelope...")
    ideal_env = ideal_envelope(notes, mel_dur + 10, ENV_RATE)

    print("aligning (grid search)...")
    stretch, offset, score = align(vocal_env, ideal_env, ENV_RATE)
    print(f"best: stretch={stretch:.6f} offset={offset:.4f}s score={score:.4f}")

    # Update melody.json
    data["meta"]["backingOffset"] = round(offset, 4)
    data["meta"]["backingStretch"] = round(stretch, 6)
    data["meta"]["alignmentMethod"] = "vocal-track cross-correlation"

    # Preserve file format (compact per-note lines)
    meta_block = json.dumps(data["meta"], ensure_ascii=False, indent=2)
    meta_block = "\n".join(
        ("  " + l if i > 0 else l)
        for i, l in enumerate(meta_block.splitlines())
    )
    lines = ["{"]
    lines.append('  "meta": ' + meta_block + ",")
    lines.append('  "notes": [')
    lines.append(",\n".join("    " + json.dumps(n, ensure_ascii=False, separators=(", ", ": ")) for n in notes))
    lines.append("  ],")
    lines.append('  "accompaniment": [')
    lines.append(",\n".join("    " + json.dumps(n, ensure_ascii=False, separators=(", ", ": ")) for n in (data.get("accompaniment") or [])))
    lines.append("  ]")
    lines.append("}")
    with open(MELODY_JSON, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print(f"updated {MELODY_JSON}: backingOffset={offset:.4f} backingStretch={stretch:.6f}")


if __name__ == "__main__":
    main()
