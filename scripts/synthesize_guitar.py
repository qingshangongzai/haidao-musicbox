# -*- coding: utf-8 -*-
"""
Synthesize warm nylon-string guitar single-note samples via additive
harmonic synthesis + pluck noise transient.

Output: 16-bit WAV files suitable for Tone.Sampler pitch interpolation.

Usage: python scripts/synthesize_guitar.py
"""

import numpy as np
from scipy.io import wavfile
import os

SR = 44100          # sample rate
BIT_DEPTH = 16
OUT_DIR = "src/assets/samples"

# ── Notes to generate: one sample every 3 semitones across the whole
# used range (C3-C6). Tone.Sampler resamples from the nearest sample, so
# an octave-spaced set forced up to 12-semitone shifts that smeared the
# pluck transient into an audible "sand" noise; ±1.5 semitones of
# pitch-shift is inaudible. Files are named by note.
SEMITONE_STEP = 3
START_PITCH = 48   # C3
END_PITCH = 84     # C6
NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
NOTES = {
    NOTE_NAMES[p % 12] + str(p // 12 - 1): {
        "pitch": p,
        "freq": 440.0 * (2 ** ((p - 69) / 12)),
    }
    for p in range(START_PITCH, END_PITCH + 1, SEMITONE_STEP)
}

# ── Harmonic series (nylon string — fewer partials, warm) ─────────
HARMONIC_RATIOS = [1.0, 2.0, 3.0, 4.0, 5.0]
HARMONIC_AMPS   = [1.0, 0.40, 0.18, 0.06, 0.015]
# Decay half-life per partial (seconds).
HARMONIC_DECAY_HL = [1.2, 0.50, 0.22, 0.10, 0.05]

# ── Envelope ───────────────────────────────────────────────────────
ATTACK = 0.005             # 5ms — gentle pluck, not hammer
DECAY_BASE = 1.0           # base decay time for C4
RELEASE_TAIL = 0.8         # natural ring-out
MASTER_VOLUME = 0.38       # peak amplitude

# ── Pluck noise (nail/flesh hitting string) ────────────────────────
PLUCK_DURATION = 0.003     # seconds
PLUCK_AMP = 0.05           # relative to body
PLUCK_LOWCUT = 400         # Hz — softer than piano hammer
PLUCK_HIGHCUT = 5000       # Hz


def make_duration(freq, decay_base=DECAY_BASE, release_tail=RELEASE_TAIL):
    scaled_decay = decay_base * (261.63 / freq) ** 0.3
    total = scaled_decay + release_tail + 0.08
    return max(1.2, min(3.5, total))


def make_envelope(n_samples, sr, attack_s=ATTACK, decay_s=None, freq=261.63):
    if decay_s is None:
        decay_s = DECAY_BASE * (261.63 / freq) ** 0.3

    t = np.arange(n_samples) / sr
    env = np.ones(n_samples, dtype=np.float64)

    attack_samples = max(1, int(attack_s * sr))
    env[:attack_samples] = np.linspace(0, 1, attack_samples)

    decay_start = attack_samples
    fast = np.exp(-(t[decay_start:] - attack_s) / (decay_s * 0.35 / np.log(2)))
    slow = np.exp(-(t[decay_start:] - attack_s) / (decay_s / np.log(2)))
    env[decay_start:] = fast * 0.40 + slow * 0.60  # more sustain than piano

    tail_start = max(0, n_samples - int(0.05 * sr))
    if tail_start < n_samples:
        env[tail_start:] *= np.linspace(1, 0, n_samples - tail_start) ** 2

    return env


def bandpass_noise(n_samples, sr, lowcut, highcut):
    noise = np.random.RandomState(73).randn(n_samples).astype(np.float64)
    spec = np.fft.rfft(noise)
    freqs = np.fft.rfftfreq(n_samples, d=1.0 / sr)
    mask = (freqs >= lowcut) & (freqs <= highcut)
    spec[~mask] = 0
    filtered = np.fft.irfft(spec, n=n_samples)
    peak = np.max(np.abs(filtered))
    if peak > 0:
        filtered /= peak
    return filtered


def synth_harmonic_body(freq, n_samples, sr):
    t = np.arange(n_samples, dtype=np.float64) / sr
    signal = np.zeros(n_samples, dtype=np.float64)

    for ratio, amp, hl in zip(HARMONIC_RATIOS, HARMONIC_AMPS, HARMONIC_DECAY_HL):
        f = freq * ratio
        phase = np.random.RandomState(int(ratio * 271)).uniform(0, 2 * np.pi)
        partial = np.sin(2 * np.pi * f * t + phase)
        decay_env = np.exp(-t / (hl / np.log(2)))
        partial *= decay_env
        signal += amp * partial

    peak = np.max(np.abs(signal))
    if peak > 0:
        signal /= peak
    return signal


def synth_pluck(n_samples, sr):
    noise = bandpass_noise(n_samples, sr, PLUCK_LOWCUT, PLUCK_HIGHCUT)
    pluck_samples = max(1, int(PLUCK_DURATION * sr))
    env = np.zeros(n_samples, dtype=np.float64)
    env[:pluck_samples] = np.exp(-np.arange(pluck_samples) / (pluck_samples * 0.30))
    return noise * env


def synth_one_note(freq, name):
    duration_s = make_duration(freq)
    n_samples = int(duration_s * SR)

    pluck = synth_pluck(n_samples, SR) * PLUCK_AMP
    body = synth_harmonic_body(freq, n_samples, SR) * 0.52
    mixed = pluck + body

    env = make_envelope(n_samples, SR, freq=freq)
    mixed *= env

    mixed = np.tanh(mixed * 1.1) * MASTER_VOLUME

    max_val = 2 ** (BIT_DEPTH - 1) - 1
    audio_int16 = (mixed * max_val).astype(np.int16)

    return audio_int16, SR


def main():
    os.makedirs(OUT_DIR, exist_ok=True)

    for name, info in NOTES.items():
        freq = info["freq"]
        print(f"Synthesizing guitar {name} ({freq:.1f} Hz) …", end=" ", flush=True)

        audio, sample_rate = synth_one_note(freq, name)

        filename = f"guitar-{name}.wav"
        filepath = os.path.join(OUT_DIR, filename)
        wavfile.write(filepath, sample_rate, audio)

        duration = len(audio) / sample_rate
        print(f"→ {filename}  ({duration:.1f}s, {len(audio)} samples)")

    print(f"\nDone.  Files written to {os.path.abspath(OUT_DIR)}/")
    print("Guitar sample URLs for melody.json:")
    for name in NOTES:
        print(f'  "guitar-{name}.wav"')


if __name__ == "__main__":
    main()
