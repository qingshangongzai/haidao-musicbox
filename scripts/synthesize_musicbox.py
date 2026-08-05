# -*- coding: utf-8 -*-
"""
Synthesize realistic music-box single-note samples via layered synthesis:
  FM metallic body + additive inharmonic partials + pluck noise transient.

Output: 16-bit WAV files suitable for Tone.Sampler pitch interpolation.

Usage: python scripts/synthesize_musicbox.py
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

# ── Inharmonic ratios for a metal bar (cantilever-like) ────────────
# These give the characteristic "metallic shimmer" that distinguishes
# a real music box from a simple sine/FM bell.
INHARMONIC_RATIOS = [1.0, 2.76, 5.40, 8.93]
# Relative amplitude for each partial (diminishing for higher modes)
INHARMONIC_AMPS = [1.0, 0.10, 0.03, 0.01]
# Decay half-life per partial (seconds).  Higher modes decay faster.
INHARMONIC_DECAY_HL = [0.65, 0.28, 0.14, 0.08]

# ── FM parameters ──────────────────────────────────────────────────
FM_RATIO = 3.76            # non-integer → inharmonic metallic sidebands
FM_INDEX_PEAK = 2.5        # modulation index at attack peak
FM_INDEX_DECAY = 0.08      # seconds for index to halve
FM_MOD_SHAPE = "sine"      # modulator waveform
FM_CARRIER_MIX = 0.80      # dry carrier level (the rest is FM sidebands)

# ── Pluck noise (pin striking tooth) ───────────────────────────────
PLUCK_DURATION = 0.004     # seconds
PLUCK_AMP = 0.04           # relative to body
PLUCK_LOWCUT = 1500        # Hz – simulates high-freq metal strike
PLUCK_HIGHCUT = 3500       # Hz

# ── Envelope ───────────────────────────────────────────────────────
ATTACK = 0.020             # seconds (gentler onset for warmth)
DECAY_BASE = 0.60          # base decay time for C4 (scales with freq)
RELEASE_TAIL = 1.5         # extra ringing tail (seconds)
MASTER_VOLUME = 0.40       # peak amplitude before limiting


def midi_to_freq(pitch):
    """MIDI note number → frequency (A4=440)."""
    return 440.0 * (2 ** ((pitch - 69) / 12))


def make_duration(freq, decay_base=DECAY_BASE, release_tail=RELEASE_TAIL):
    """
    Total sample duration in seconds.
    Higher notes decay faster → shorter files.
    """
    # decay scales inversely with frequency
    scaled_decay = decay_base * (261.63 / freq) ** 0.35
    total = scaled_decay + release_tail + 0.1  # small padding
    return max(1.5, min(4.5, total))


def make_envelope(n_samples, sr, attack_s=ATTACK, decay_s=None, freq=261.63):
    """ADSR-like envelope for the body tone."""
    if decay_s is None:
        decay_s = DECAY_BASE * (261.63 / freq) ** 0.35

    t = np.arange(n_samples) / sr
    env = np.ones(n_samples, dtype=np.float64)

    # Attack ramp
    attack_samples = max(1, int(attack_s * sr))
    env[:attack_samples] = np.linspace(0, 1, attack_samples)

    # Exponential decay from peak
    decay_start = attack_samples
    env[decay_start:] = np.exp(-(t[decay_start:] - attack_s) / (decay_s / np.log(2)))

    # Smooth tail taper (prevent hard cut)
    tail_start = max(0, n_samples - int(0.05 * sr))
    if tail_start < n_samples:
        env[tail_start:] *= np.linspace(1, 0, n_samples - tail_start) ** 2

    return env


def bandpass_noise(n_samples, sr, lowcut, highcut):
    """
    Generate band-pass filtered white noise via FFT brick-wall.
    Simple and deterministic.
    """
    noise = np.random.RandomState(42).randn(n_samples).astype(np.float64)
    # FFT → brick-wall filter → IFFT
    spec = np.fft.rfft(noise)
    freqs = np.fft.rfftfreq(n_samples, d=1.0 / sr)
    mask = (freqs >= lowcut) & (freqs <= highcut)
    spec[~mask] = 0
    filtered = np.fft.irfft(spec, n=n_samples)
    # normalize
    peak = np.max(np.abs(filtered))
    if peak > 0:
        filtered /= peak
    return filtered


def synth_fm_body(freq, n_samples, sr):
    """
    Two-operator FM synthesis with decaying modulation index.
    Produces the metallic core of the music-box tone.
    """
    t = np.arange(n_samples, dtype=np.float64) / sr

    # Modulation index decays exponentially from peak
    mod_index = FM_INDEX_PEAK * np.exp(-t / (FM_INDEX_DECAY / np.log(2)))

    # Phase integration for FM
    phase_mod = 2 * np.pi * freq * FM_RATIO * t
    modulator = np.sin(phase_mod)
    phase_car = 2 * np.pi * freq * t + mod_index * modulator
    fm_signal = FM_CARRIER_MIX * np.sin(phase_car) + \
                (1 - FM_CARRIER_MIX) * np.sin(phase_car + mod_index * modulator)

    # Normalize
    peak = np.max(np.abs(fm_signal))
    if peak > 0:
        fm_signal /= peak
    return fm_signal


def synth_inharmonic_partials(freq, n_samples, sr):
    """
    Additive synthesis of inharmonic overtones for metallic ringing.
    Each partial has its own frequency ratio, amplitude, and decay rate.
    """
    t = np.arange(n_samples, dtype=np.float64) / sr
    signal = np.zeros(n_samples, dtype=np.float64)

    for ratio, amp, hl in zip(INHARMONIC_RATIOS, INHARMONIC_AMPS, INHARMONIC_DECAY_HL):
        f = freq * ratio
        # phase offset for less correlation between partials
        phase = np.random.RandomState(int(ratio * 100)).uniform(0, 2 * np.pi)
        partial = np.sin(2 * np.pi * f * t + phase)

        # Exponential decay per partial
        decay_env = np.exp(-t / (hl / np.log(2)))
        partial *= decay_env

        signal += amp * partial

    # Normalize
    peak = np.max(np.abs(signal))
    if peak > 0:
        signal /= peak
    return signal


def synth_pluck(n_samples, sr):
    """Noise burst simulating the pin striking the metal tooth."""
    noise = bandpass_noise(n_samples, sr, PLUCK_LOWCUT, PLUCK_HIGHCUT)

    # Very short envelope – only the first few ms
    pluck_samples = max(1, int(PLUCK_DURATION * sr))
    env = np.zeros(n_samples, dtype=np.float64)
    env[:pluck_samples] = np.exp(-np.arange(pluck_samples) / (pluck_samples * 0.35))

    return noise * env


def synth_one_note(freq, name):
    """
    Synthesize a single music-box note by layering:
      pluck transient + FM metallic body + inharmonic ringing partials.
    """
    duration_s = make_duration(freq)
    n_samples = int(duration_s * SR)

    # 1. Pluck noise (attack transient)
    pluck = synth_pluck(n_samples, SR) * PLUCK_AMP

    # 2. FM body
    fm = synth_fm_body(freq, n_samples, SR) * 0.5

    # 3. Inharmonic partials (ringing tail)
    inharm = synth_inharmonic_partials(freq, n_samples, SR) * 0.40

    # Mix layers
    mixed = pluck + fm + inharm

    # Apply master envelope (shapes overall decay)
    env = make_envelope(n_samples, SR, freq=freq)
    mixed *= env

    # Soft clip to prevent harsh digital clipping
    mixed = np.tanh(mixed * 1.1) * MASTER_VOLUME

    # Convert to 16-bit PCM
    max_val = 2 ** (BIT_DEPTH - 1) - 1
    audio_int16 = (mixed * max_val).astype(np.int16)

    return audio_int16, SR


def main():
    os.makedirs(OUT_DIR, exist_ok=True)

    for name, info in NOTES.items():
        freq = info["freq"]
        print(f"Synthesizing {name} ({freq:.1f} Hz) …", end=" ", flush=True)

        audio, sample_rate = synth_one_note(freq, name)

        filename = f"music-box-{name}.wav"
        filepath = os.path.join(OUT_DIR, filename)
        wavfile.write(filepath, sample_rate, audio)

        duration = len(audio) / sample_rate
        print(f"→ {filename}  ({duration:.1f}s, {len(audio)} samples)")

    print(f"\nDone.  Files written to {os.path.abspath(OUT_DIR)}/")
    print("Sample URLs to use in melody.json:")
    for name in NOTES:
        print(f'  "music-box-{name}.wav"')


if __name__ == "__main__":
    main()
