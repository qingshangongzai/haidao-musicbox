# -*- coding: utf-8 -*-
"""
Music-theory–driven accompaniment generator.
Analyses melody.json → detects key & bar-level chords → generates
arpeggio + bass accompaniment notes suitable for music-box timbre.

Usage: python scripts/gen_accompaniment_theory.py
Output: src/data/accompaniment.json
"""

import json
import math

MELODY = "src/data/melody.json"
OUTPUT = "src/data/accompaniment.json"

# ── C-major chord definitions (triad notes as MIDI pitches) ────────
#   chord → [root, third, fifth] in octave 3/4 range for arpeggio
CHORDS = {
    "C":   [48, 52, 55],   # C3 E3 G3
    "Dm":  [50, 53, 57],   # D3 F3 A3
    "Em":  [52, 55, 59],   # E3 G3 B3
    "F":   [53, 57, 60],   # F3 A3 C4
    "G":   [55, 59, 62],   # G3 B3 D4
    "Am":  [57, 60, 64],   # A3 C4 E4
    "Bdim":[59, 62, 65],   # B3 D4 F4
}

# Common C-major chord progressions (weighted for realism)
# Each sublist is a progression; higher weight = more likely.
PROGRESSION_PATTERNS = [
    (["C", "G", "Am", "F"],     5),   # I-V-vi-IV (pop)
    (["C", "F", "G", "C"],      4),   # I-IV-V-I
    (["C", "Am", "F", "G"],     4),   # I-vi-IV-V (50s)
    (["C", "Em", "F", "G"],     3),   # I-iii-IV-V
    (["Dm", "G", "C", "C"],     3),   # ii-V-I-I
    (["C", "Am", "Dm", "G"],    3),   # I-vi-ii-V
    (["C", "F", "C", "G"],      3),   # I-IV-I-V
    (["F", "G", "Em", "Am"],    2),   # IV-V-iii-vi
    (["Am", "F", "C", "G"],     2),   # vi-IV-I-V
]

# Arpeggio pattern style
ARP_PATTERNS = [
    [0, 1, 2, 1],   # root→3rd→5th→3rd  (most natural)
    [0, 2, 1, 2],   # root→5th→3rd→5th
    [0, 1, 2],      # root→3rd→5th (triplet feel)
]
ARP_DIVISIONS = 4   # per bar (quarter-note arp)
BASS_OCTAVE_OFFSET = -12  # bass one octave below chord root

VELOCITY_ARP = 0.55
VELOCITY_BASS = 0.65


def load_melody():
    with open(MELODY, encoding="utf-8") as f:
        return json.load(f)


def bar_length(bpm):
    """Seconds per bar in 4/4."""
    return 60.0 / bpm * 4


def notes_in_bar(notes, bar_start, bar_end):
    """Return all notes whose centre falls inside the bar."""
    return [n for n in notes if bar_start <= n["time"] + n["duration"] * 0.5 < bar_end]


def bar_chord_weight(bar_notes, chord_notes):
    """
    Score a candidate chord against the bar's melody notes.
    Factors: chord-tone matches weighted by duration & beat position.
    """
    score = 0.0
    for n in bar_notes:
        if n["pitch"] % 12 in {c % 12 for c in chord_notes}:
            # chord tone: reward
            dur_weight = min(n["duration"], 0.6) / 0.6
            # beat-position weight: strong beats (1,3) matter more
            beat_pos = (n["time"] % bar_length(132)) / bar_length(132) * 4
            beat_weight = 1.5 if beat_pos < 0.25 or (3.0 <= beat_pos < 3.25) else 1.0
            score += n["duration"] * beat_weight
        else:
            # non-chord tone: penalise lightly (passing tones are normal)
            score -= n["duration"] * 0.15
    return score


def pick_best_chord(bar_notes, context_prev=None):
    """Pick the chord with highest melody compatibility."""
    best, best_score = "C", -1e9
    for name, pitches in CHORDS.items():
        s = bar_chord_weight(bar_notes, pitches)
        # slight smoothness bonus for staying close to previous chord
        if context_prev:
            dist = abs(CHORD_DISTANCE[name] - CHORD_DISTANCE.get(context_prev, 0))
            s -= dist * 0.12
        if s > best_score:
            best_score = s
            best = name
    return best


# Chord distance for smooth voice leading (circle-of-fifths order)
CHORD_DISTANCE = {
    "C": 0, "G": 1, "Dm": 2, "Am": 3, "Em": 4,
    "Bdim": 5, "F": 6,  # F wraps around end of circle
}


def analyse_bars(data):
    """Split melody into bars and assign chords — fills ALL bars."""
    bpm = data["meta"]["bpm"]
    bar_s = bar_length(bpm)
    notes = data["notes"]
    first_note = notes[0]["time"]
    last_note = max(n["time"] + n["duration"] for n in notes)

    # cover full timeline from bar 0 to bar of last note
    bar0 = 0
    barN = math.ceil(last_note / bar_s) + 1

    chords = {}
    prev_chord = "C"  # default tonic for empty bars
    # Intro: use a nice I-IV-I-V vamp
    intro_vamp = ["C", "F", "C", "G"]
    intro_idx = 0

    for bi in range(bar0, barN + 1):
        start = bi * bar_s
        end = start + bar_s
        bn = notes_in_bar(notes, start, end)
        if not bn:
            # Empty bar: use previous chord, or intro vamp if near start
            if bi < 9:
                chords[f"bar{bi}"] = intro_vamp[bi % 4]
            else:
                chords[f"bar{bi}"] = prev_chord
        else:
            ctx_prev = chords.get(f"bar{bi-1}")
            best = pick_best_chord(bn, ctx_prev)
            if not best and ctx_prev:
                best = ctx_prev
            elif not best:
                best = "C"
            chords[f"bar{bi}"] = best
            prev_chord = best

    return chords, bar_s, bar0, barN


def generate_notes(chords, bar_s, bar0, barN):
    """Generate arpeggio + bass notes from chord assignments."""
    acc = []
    for bi in range(bar0, barN + 1):
        ch_name = chords.get(f"bar{bi}")
        if ch_name is None:
            continue
        pitches = CHORDS[ch_name]
        arp_pat = ARP_PATTERNS[bi % len(ARP_PATTERNS)]
        step_s = bar_s / ARP_DIVISIONS

        for di in range(ARP_DIVISIONS):
            t = bi * bar_s + di * step_s
            idx = arp_pat[di % len(arp_pat)]
            acc.append(make_note(
                pitches[idx], t, step_s * 0.92, VELOCITY_ARP, "arp"
            ))
        # bass root on beat 1
        acc.append(make_note(
            pitches[0] + BASS_OCTAVE_OFFSET,
            bi * bar_s, bar_s * 0.88, VELOCITY_BASS, "bass"
        ))
    acc.sort(key=lambda n: (n["time"], n["pitch"]))
    return acc


def make_note(pitch, t, dur, vel, role):
    NOTE_NAMES = ["C","C#","D","D#","E","F","F#","G","G#","A","A#","B"]
    return {
        "pitch": pitch,
        "name": NOTE_NAMES[pitch % 12] + str(pitch // 12 - 1),
        "time": round(t, 4),
        "duration": round(dur, 4),
        "velocity": round(vel, 3),
        "role": role,
    }


def main():
    data = load_melody()
    chords, bar_s, bar0, barN = analyse_bars(data)

    print(f"Key: C major  |  BPM: {data['meta']['bpm']}  |  Bar: {bar_s:.3f}s")
    print(f"Bars: {bar0} – {barN}  |  Chords assigned: {len(chords)}")
    print()

    # Print chord chart
    printed = 0
    for bi in range(bar0, barN + 1):
        ch = chords.get(f"bar{bi}")
        if ch:
            t = bi * bar_s
            m = int(t // 60)
            s = int(t % 60)
            print(f"  [{m}:{s:02d}] bar{bi:3d}  →  {ch:5s}", end="")
            printed += 1
            if printed % 4 == 0:
                print()
        elif printed > 0:
            print(f"  [{m}:{s:02d}] bar{bi:3d}  →  (rest)")
            printed += 1
    if printed % 4 != 0:
        print()

    acc = generate_notes(chords, bar_s, bar0, barN)
    print(f"\nGenerated {len(acc)} accompaniment notes "
          f"({sum(1 for n in acc if n['role']=='arp')} arp + "
          f"{sum(1 for n in acc if n['role']=='bass')} bass)")

    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump(acc, f, ensure_ascii=False, indent=2)
    print(f"Written → {OUTPUT}")


if __name__ == "__main__":
    main()
