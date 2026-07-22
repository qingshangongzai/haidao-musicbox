# -*- coding: utf-8 -*-
"""
Generate a music-box style accompaniment for melody.json.

Strategy
--------
1. Split the song into 4/4 bars using bpm from meta.
2. For each bar, infer a diatonic C-major chord from the melody notes that
   sound in that bar (weighted by their overlap duration). Empty bars (the
   long instrumental gaps) cycle a gentle I-V-vi-IV loop so the arrangement
   keeps moving.
3. Emit two accompaniment layers:
     - "arp"  : broken-chord (arpeggio) in octave 3 (C3-B3), 8th notes,
                sitting clearly below the melody's C4-A4 register.
     - "bass" : chord root in octave 2 (C2-B2), two half-note hits per bar.
4. Keep meta + notes (main melody) untouched; write the result into a new
   top-level "accompaniment" array. Re-running is idempotent (it ignores any
   existing accompaniment and recomputes from notes).
"""
import json

PATH = "src/data/melody.json"

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

# Diatonic triads in C major: name -> (root pitch-class, [pitch classes])
CHORDS = {
    "C":  (0, [0, 4, 7]),
    "Dm": (2, [2, 5, 9]),
    "Em": (4, [4, 7, 11]),
    "F":  (5, [5, 9, 0]),
    "G":  (7, [7, 11, 2]),
    "Am": (9, [9, 0, 4]),
}
# Tie-break priority (tonic / common functions first)
PRIORITY = ["C", "Am", "F", "G", "Em", "Dm"]
# Progression used to fill empty (instrumental) bars
GAP_LOOP = ["C", "G", "Am", "F"]
# Intro chord progression (4/4 bars, 66 BPM ⇒ ~3.64s per bar)
INTRO_PROG = ["C", "F", "C", "G", "G"]

# How many extra seconds of accompaniment to generate beyond melody end (for outro)
OUTRO_SECONDS = 35

ARP_BASE = 48   # C3 window base -> arpeggio tones voiced within [48, 59]
BASS_BASE = 36  # C2 window base -> bass root voiced within [36, 47]

ARP_VELOCITY = 0.42
BASS_VELOCITY = 0.5
# 8th-note arpeggio pattern (indices into the bar's sorted triad tones)
ARP_PATTERN = [0, 1, 2, 1, 0, 1, 2, 1]


def pitch_name(pitch):
    return NOTE_NAMES[pitch % 12] + str(pitch // 12 - 1)


def rnd(x):
    return round(x, 4)


def compact(note):
    """One-line note object matching the original melody.json style."""
    return json.dumps(note, ensure_ascii=False, separators=(", ", ": "))


def write_json(path, meta, notes, accompaniment):
    """Write JSON keeping notes/accompaniment as one compact object per line."""
    meta_block = json.dumps(meta, ensure_ascii=False, indent=2)
    meta_block = "\n".join(
        ("  " + line if i > 0 else line)
        for i, line in enumerate(meta_block.splitlines())
    )
    lines = ["{", '  "meta": ' + meta_block + ",", '  "notes": [']
    lines.append(",\n".join("    " + compact(n) for n in notes))
    lines.append("  ],")
    lines.append('  "accompaniment": [')
    lines.append(",\n".join("    " + compact(n) for n in accompaniment))
    lines.append("  ]")
    lines.append("}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def infer_chord(weights, empty_index):
    """Pick the best-fitting diatonic chord for a bar.

    weights: dict pitch-class -> accumulated melody duration in this bar.
    empty_index: index used to cycle GAP_LOOP when the bar has no melody.
    """
    total = sum(weights.values())
    if total <= 0:
        return GAP_LOOP[empty_index % len(GAP_LOOP)]
    best, best_score = None, -1.0
    for name in PRIORITY:
        _, tones = CHORDS[name]
        score = sum(weights.get(pc, 0.0) for pc in tones)
        if score > best_score:
            best_score, best = score, name
    return best


def main():
    with open(PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    meta = data["meta"]
    notes = sorted(data["notes"], key=lambda n: n["time"])
    bpm = float(meta["bpm"])
    melody_dur = float(meta["durationSeconds"])
    offset = float(meta.get("backingOffset", 0))

    beat = 60.0 / bpm
    bar = beat * 4.0
    eighth = beat / 2.0
    half = beat * 2.0

    # The accompaniment timeline starts at t=0 (transport time) and covers the
    # full song: intro → melody → outro. We shift the melody notes by +offset
    # so the generator sees them at their correct transport-time positions.
    total_duration = melody_dur + OUTRO_SECONDS
    # Make sure we always have at least intro_bars of intro
    intro_bars = max(len(INTRO_PROG), int(offset / bar) + 1)
    num_bars = int(total_duration // bar) + 1

    # Internal: melody notes shifted so they start at transport time 'offset'
    shifted_notes = [
        {**n, "time": n["time"] + offset}
        for n in notes
    ]

    accompaniment = []
    empty_index = 0
    chord_log = []

    for b in range(num_bars):
        b_start = b * bar
        b_end = b_start + bar
        if b_start >= total_duration:
            break

        # accumulate melody pitch-class weights within this bar
        weights = {}
        for n in shifted_notes:
            n_start = n["time"]
            n_end = n_start + n["duration"]
            overlap = min(n_end, b_end) - max(n_start, b_start)
            if overlap > 0:
                pc = n["pitch"] % 12
                weights[pc] = weights.get(pc, 0.0) + overlap

        is_empty = sum(weights.values()) <= 0

        # Intro bars (before the first melody note) use a fixed progression.
        if b < intro_bars and is_empty:
            chord_name = INTRO_PROG[b % len(INTRO_PROG)]
        elif not is_empty:
            chord_name = infer_chord(weights, empty_index)
            empty_index = 0  # reset gap counter after melody resumes
        else:
            # Keep gap_index continuous for smoother transitions
            chord_name = infer_chord(weights, empty_index)
            empty_index += 1

        chord_log.append((b, chord_name, is_empty))

        root_pc, tones = CHORDS[chord_name]

        # ---- arpeggio (octave 3, voiced within [48,59]) ----
        arp_tones = sorted((ARP_BASE + (pc % 12)) for pc in tones)
        for k, idx in enumerate(ARP_PATTERN):
            t = b_start + k * eighth
            if t >= total_duration:
                break
            pitch = arp_tones[idx]
            accompaniment.append({
                "pitch": pitch,
                "name": pitch_name(pitch),
                "time": rnd(t),
                "duration": rnd(eighth * 0.95),
                "velocity": ARP_VELOCITY,
                "role": "arp",
            })

        # ---- bass (octave 2 root), two half-note hits ----
        bass_pitch = BASS_BASE + (root_pc % 12)
        for beat_off in (0.0, half):
            t = b_start + beat_off
            if t >= total_duration:
                break
            accompaniment.append({
                "pitch": bass_pitch,
                "name": pitch_name(bass_pitch),
                "time": rnd(t),
                "duration": rnd(half * 0.95),
                "velocity": BASS_VELOCITY,
                "role": "bass",
            })

    accompaniment.sort(key=lambda n: (n["time"], n["pitch"]))

    # annotate meta (non-breaking; keeps existing fields)
    meta["accompaniment"] = {
        "generated": True,
        "method": "auto chord inference (C major, offset-aware) + arpeggio(oct3) + root bass(oct2)",
        "introProgression": INTRO_PROG,
        "arpVelocity": ARP_VELOCITY,
        "bassVelocity": BASS_VELOCITY,
        "count": len(accompaniment),
    }

    write_json(PATH, meta, data["notes"], accompaniment)

    print(f"offset={offset:.1f}s bars={num_bars} (intro={intro_bars}, melody~{num_bars-8})")
    print(f"total_duration={total_duration:.1f}s melody={len(notes)} accompaniment={len(accompaniment)}")
    print("first 20 bar chords:", [c for _, c, _ in chord_log[:20]])
    # report chords over the two big gaps
    print("gap ~89-102 bars:", [(b, c) for b, c, e in chord_log if 24 <= b <= 29])
    print("gap ~163-189 bars:", [(b, c) for b, c, e in chord_log if 44 <= b <= 52])


if __name__ == "__main__":
    main()
