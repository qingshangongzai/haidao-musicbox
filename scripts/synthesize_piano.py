# -*- coding: utf-8 -*-
"""
Synthesize clean, bright piano single-note samples via additive harmonic
synthesis + hammer strike noise transient.

Output: 16-bit WAV files suitable for Tone.Sampler pitch interpolation.

Usage: python scripts/synthesize_piano.py
"""

import numpy as np
from scipy.io import wavfile
import os

SR = 44100          # sample rate
BIT_DEPTH = 16
OUT_DIR = "src/assets/samples"

# ── Notes to generate: one sample every 3 semitones across the whole
# used range (C3-C7). Tone.Sampler resamples from the nearest sample, so
# an octave-spaced set (C5/C6/C7/C8) forced 12-17 semitone shifts that
# smeared the hammer transient into an audible "sand" noise; ±1.5
# semitones of pitch-shift is inaudible. Files are named by note.
SEMITONE_STEP = 3
START_PITCH = 48   # C3
END_PITCH = 96     # C7
NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
NOTES = {
    NOTE_NAMES[p % 12] + str(p // 12 - 1): {
        "pitch": p,
        "freq": 440.0 * (2 ** ((p - 69) / 12)),
    }
    for p in range(START_PITCH, END_PITCH + 1, SEMITONE_STEP)
}

# ── Harmonic series (pure integer ratios — piano string physics) ───
# Higher partials decay faster, creating the piano's characteristic
# "bright attack → warm sustain" contour.
HARMONIC_RATIOS = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0]
HARMONIC_AMPS   = [1.0, 0.50, 0.28, 0.12, 0.05, 0.022, 0.010, 0.005]
# Decay half-life per partial (seconds).  Higher partials decay faster.
HARMONIC_DECAY_HL = [1.5, 0.65, 0.32, 0.16, 0.08, 0.04, 0.022, 0.012]

# ── Envelope ───────────────────────────────────────────────────────
ATTACK = 0.001             # 1ms — hammer strike, very crisp
DECAY_BASE = 1.2           # base decay time for C4 (scales with freq)
RELEASE_TAIL = 0.6         # clean cut, not too long
MASTER_VOLUME = 0.42       # peak amplitude before limiting

# ── Hammer strike noise (felt hammer hitting string) ────────────────
# Tuned down from the original 0.07 / 9kHz: the wideband transient was
# audible as a "sand" hiss on every note, and it stacked into a constant
# noise bed when the piano melody layer and the piano-timbre accompaniment
# sounded together. 0.045 at 6kHz keeps the felt-strike "thump" while the
# hiss drops below the mix.
HAMMER_DURATION = 0.0025   # seconds
HAMMER_AMP = 0.045          # relative to body
HAMMER_LOWCUT = 600        # Hz
HAMMER_HIGHCUT = 6000      # Hz — narrower than before to kill the hiss


def midi_to_freq(pitch):
    """MIDI note number → frequency (A4=440)."""
    return 440.0 * (2 ** ((pitch - 69) / 12))


def make_duration(freq, decay_base=DECAY_BASE, release_tail=RELEASE_TAIL):
    """Total sample duration in seconds."""
    scaled_decay = decay_base * (261.63 / freq) ** 0.3
    total = scaled_decay + release_tail + 0.08
    return max(1.0, min(3.5, total))


def make_envelope(n_samples, sr, attack_s=ATTACK, decay_s=None, freq=261.63):
    """Piano envelope: sharp attack → exponential decay → soft tail."""
    if decay_s is None:
        decay_s = DECAY_BASE * (261.63 / freq) ** 0.3

    t = np.arange(n_samples) / sr
    env = np.ones(n_samples, dtype=np.float64)

    # Very short linear attack (hammer strike)
    attack_samples = max(1, int(attack_s * sr))
    env[:attack_samples] = np.linspace(0, 1, attack_samples)

    # Two-stage decay: fast initial drop then slower sustain
    decay_start = attack_samples
    # Fast component (higher frequency partials)
    fast = np.exp(-(t[decay_start:] - attack_s) / (decay_s * 0.3 / np.log(2)))
    # Slow component (fundamental and low partials)
    slow = np.exp(-(t[decay_start:] - attack_s) / (decay_s / np.log(2)))
    env[decay_start:] = fast * 0.35 + slow * 0.65

    # Smooth tail taper
    tail_start = max(0, n_samples - int(0.04 * sr))
    if tail_start < n_samples:
        env[tail_start:] *= np.linspace(1, 0, n_samples - tail_start) ** 2

    return env


def bandpass_noise(n_samples, sr, lowcut, highcut):
    """Band-pass filtered white noise via FFT brick-wall."""
    noise = np.random.RandomState(17).randn(n_samples).astype(np.float64)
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
    """
    Additive synthesis of harmonic overtones.
    Simulates piano string vibration with frequency-dependent decay.
    """
    t = np.arange(n_samples, dtype=np.float64) / sr
    signal = np.zeros(n_samples, dtype=np.float64)

    for ratio, amp, hl in zip(HARMONIC_RATIOS, HARMONIC_AMPS, HARMONIC_DECAY_HL):
        f = freq * ratio
        # Slight phase randomization for natural sound
        phase = np.random.RandomState(int(ratio * 137)).uniform(0, 2 * np.pi)
        partial = np.sin(2 * np.pi * f * t + phase)

        # Exponential decay per partial
        decay_env = np.exp(-t / (hl / np.log(2)))
        partial *= decay_env

        signal += amp * partial

    peak = np.max(np.abs(signal))
    if peak > 0:
        signal /= peak
    return signal


def synth_hammer(n_samples, sr):
    """Noise burst simulating felt hammer striking piano string."""
    noise = bandpass_noise(n_samples, sr, HAMMER_LOWCUT, HAMMER_HIGHCUT)

    hammer_samples = max(1, int(HAMMER_DURATION * sr))
    env = np.zeros(n_samples, dtype=np.float64)
    env[:hammer_samples] = np.exp(-np.arange(hammer_samples) / (hammer_samples * 0.25))

    return noise * env


def synth_one_note(freq, name):
    """
    Synthesize a single piano note by layering:
      hammer strike transient + harmonic partials (additive).
    """
    duration_s = make_duration(freq)
    n_samples = int(duration_s * SR)

    # 1. Hammer noise (attack transient)
    hammer = synth_hammer(n_samples, SR) * HAMMER_AMP

    # 2. Harmonic body — the core piano tone
    body = synth_harmonic_body(freq, n_samples, SR) * 0.55

    # Mix
    mixed = hammer + body

    # Master envelope
    env = make_envelope(n_samples, SR, freq=freq)
    mixed *= env

    # Soft clip
    mixed = np.tanh(mixed * 1.15) * MASTER_VOLUME

    # 16-bit PCM
    max_val = 2 ** (BIT_DEPTH - 1) - 1
    audio_int16 = (mixed * max_val).astype(np.int16)

    return audio_int16, SR


def main():
    os.makedirs(OUT_DIR, exist_ok=True)

    for name, info in NOTES.items():
        freq = info["freq"]
        print(f"Synthesizing piano {name} ({freq:.1f} Hz) …", end=" ", flush=True)

        audio, sample_rate = synth_one_note(freq, name)

        filename = f"piano-{name}.wav"
        filepath = os.path.join(OUT_DIR, filename)
        wavfile.write(filepath, sample_rate, audio)

        duration = len(audio) / sample_rate
        print(f"→ {filename}  ({duration:.1f}s, {len(audio)} samples)")

    print(f"\nDone.  Files written to {os.path.abspath(OUT_DIR)}/")
    print("Piano sample URLs for melody.json:")
    for name in NOTES:
        print(f'  "piano-{name}.wav"')


if __name__ == "__main__":
    main()
