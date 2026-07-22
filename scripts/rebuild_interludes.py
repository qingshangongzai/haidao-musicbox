"""Recompose the two interludes in accompaniment.json from the INTRO theme.

Key insight (confirmed by listening to the original): the interludes are
arrangements of the INTRO. The intro melody lives entirely in the intro section
of accompaniment.json (melody.json has no intro notes); its buried top voice is
a gentle rocking figure that both interludes reuse:

    theme cell (2 bars):  D5 E5 D5 E5 D5 E5 G5 E5   (G5 = syncopated peak)
    cadence (2 bars):     D5 E5 D5 E5 D5 G5 E5 D5 C5 (resolves to C5)
    harmony:              C - Am alternating (i-vi rocking)

Earlier attempts (cleaning the messy piano-cover transcription, or quoting the
chorus) were wrong because the interludes belong to the INTRO, not the chorus.
This script discards the transcribed interlude notes and writes fresh lines
from the intro theme, harmonised with C/Am (+ a G dominant lead-back at the end
of interlude 2), over a soft low broken-chord accompaniment.

  INTERLUDE 1 (105.5-118.2s, 7 bars): theme x1 (cell, cell, cadence) then a
      bar of breath before the verse voice enters on C4.
  INTERLUDE 2 (180.0-205.1s, 14 bars): theme x2, then a descending scale over G
      that lands on the leading tone, resolving into the outro voice (B3->C4).

Everything outside the two interlude windows is untouched. Re-run after
scripts/transcribe_interludes.py to reproduce.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
JSON_PATH = os.path.join(HERE, "..", "src", "data", "accompaniment.json")

BPM = 132.0
BEAT = 60.0 / BPM          # 0.4545 s
BAR = BEAT * 4.0           # 1.8182 s

NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

QUAL = {"maj": (4, 7), "min": (3, 7)}
CHORD = {"C": (0, "maj"), "Am": (9, "min"), "F": (5, "maj"),
         "G": (7, "maj"), "Dm": (2, "min"), "Em": (4, "min")}

# ── Intro theme (pitches: D5=74 E5=76 G5=79 C5=72), offset & dur in beats ──
CELL = [(0.0, 74, 1.0), (1.0, 76, 1.0), (2.0, 74, 1.0), (3.0, 76, 1.0),
        (4.0, 74, 1.0), (5.0, 76, 0.5), (5.5, 79, 1.0), (6.5, 76, 1.5)]
CADENCE = [(0.0, 74, 1.0), (1.0, 76, 1.0), (2.0, 74, 1.0), (3.0, 76, 1.0),
           (4.0, 74, 0.5), (4.5, 79, 1.0), (5.5, 76, 0.5), (6.0, 74, 0.5),
           (6.5, 72, 1.5)]
# 3rd (last) iteration for interlude 1: same rocking cell, but the closing two
# notes are drawn out and land on a sustained (rolled) C-major chord.
CADENCE_EXT = [(0.0, 74, 1.0), (1.0, 76, 1.0), (2.0, 74, 1.0), (3.0, 76, 1.0),
               (4.0, 74, 1.0), (5.0, 76, 0.5), (5.5, 79, 1.0), (6.5, 76, 0.5),
               (7.0, 74, 1.5),                          # D5 - first note stretched
               (8.3, 64, 3.0), (8.4, 67, 3.0), (8.5, 72, 3.0),   # rolled C major, held (extended)
               (11.5, 71, 1.4), (13.0, 69, 1.4), (14.5, 67, 1.6)]  # B4-A4-G4 descent -> verse C4

# Interlude-2 content TRANSCRIBED from the user's 3 jianpu screenshots.
# Each inner list = one chord group, numbers stacked (order irrelevant here).
# C major: 1=C4(60) .. 7=B4(71); a dot above the number = +1 octave.
# Rendered as block chords across the window, highest note = melody, plus an
# octave-lower bass root. NOTE: octaves of dotted high notes and the exact
# rhythm are best-guesses from static images and may need correction.
JIANPU_INT2 = [
    [81, 69, 65], [79, 69, 65], [79, 67, 60], [67, 60],       # 193
    [67, 62], [67, 62], [72, 69, 64], [69, 64],               # 197
    [72, 71, 67, 60], [64, 67, 60], [69, 65, 60], [65, 60],   # 201
    [67, 64], [64], [81, 65, 62], [65, 62],                   # 205
    [83, 67, 62], [67, 62], [76, 67, 60], [67, 60],           # 209
    [74, 67, 62], [67, 62], [72, 69, 64], [69, 64],           # 213
    [67, 60], [72, 67, 60], [81, 69, 65], [69, 65],           # 217
    [65, 60], [65, 60], [79, 65, 60], [65, 60],               # 221
    [67, 62], [67, 62],                                       # 225 (last two groups dropped)
]

# Interlude specs: (first_downbeat, window, score, chords_per_bar)
#   score = list of (motif, start_beat)
INT1 = {
    # Start ~2s earlier (one bar) so the theme fills the idle gap after the
    # previous phrase; 3 iterations of the rocking cell, the last extended.
    "down": 103.686, "win": (103.4, 118.235),
    "score": [(CELL, 0.0), (CELL, 8.0), (CADENCE_EXT, 16.0)],
    "chords": ["C", "G", "C", "G", "C", "G", "C", "C"],   # C-G (D always consonant)
    "wind": [],
}
INT2 = {
    # Interlude 2 = the user's jianpu screenshots (see JIANPU_INT2). Block
    # chords at a fixed step; starts 2 bars early (176.413) to fill the long
    # held-note gap before it, the last two groups were dropped, and a soft
    # descending tail (F4-E4-D4) leads down into the outro vocal (B3->C4).
    "down": 180.0492, "win": (176.2, 205.05),
    "jianpu": JIANPU_INT2, "span": (176.413, 205.0), "dt": 0.798, "chords": [],
    "tail": [(203.65, 65, 0.45, 0.44), (204.1, 64, 0.45, 0.42), (204.55, 62, 0.6, 0.42)],
}


def pname(p):
    return "%s%d" % (NAMES[p % 12], p // 12 - 1)


def note(pitch, t, dur, vel):
    return {"pitch": pitch, "name": pname(pitch), "time": round(t, 4),
            "duration": round(dur, 4), "velocity": round(vel, 3)}


def mel_vel(pitch):
    if pitch == 79:   # G5 peak
        return 0.66
    if pitch < 72:    # harmony fill under the final resolution chord (E4, G4)
        return 0.42
    if pitch == 72:   # C5 resolution
        return 0.5
    return 0.6


def build_melody(spec):
    # Interlude 2: block chords transcribed from jianpu; top note = melody.
    if "jianpu" in spec:
        a = spec["span"][0]
        groups = spec["jianpu"]
        dt = spec["dt"]
        out = []
        for i, g in enumerate(groups):
            t = a + i * dt
            dur = round(dt * 0.95, 4)
            top = max(g)
            for p in g:
                pp = p - 12 if p > 76 else p   # keep melody in the song's register (<= E5)
                out.append(note(pp, t, dur, 0.6 if p == top else 0.4))
            out.append(note(min(g) - 12, t, dur, 0.4))   # octave-lower bass root
        for t, p, d, v in spec.get("tail", []):
            out.append(note(p, t, d, v))
        return out
    # Interlude 2 (old): explicit recovered-variation melody at absolute times.
    if "melody_abs" in spec:
        out = []
        for t, pitch, dur in spec["melody_abs"]:
            vel = 0.64 if pitch >= 74 else (0.6 if pitch >= 71 else 0.58)
            out.append(note(pitch, t, dur, vel))
        return out
    down = spec["down"]
    out = []
    for motif, start_beat in spec["score"]:
        for off, pitch, dur in motif:
            t = down + (start_beat + off) * BEAT
            out.append(note(pitch, t, dur * BEAT * 0.96, mel_vel(pitch)))
    for off, pitch, dur in spec["wind"]:
        t = down + off * BEAT
        vel = 0.56 - (off - 48.0) * 0.02        # gentle taper
        out.append(note(pitch, t, dur * BEAT * 0.96, max(vel, 0.42)))
    return out


def build_lh(spec):
    """Soft broken chord (root-fifth-third-fifth) per bar, octave 3 (C3..B3)."""
    down, (a, b) = spec["down"], spec["win"]
    vels = [0.42, 0.34, 0.4, 0.34]
    out = []
    for i, name in enumerate(spec["chords"]):
        root, qual = CHORD[name]
        third_off, fifth_off = QUAL[qual]
        pcs = [root, (root + fifth_off) % 12, (root + third_off) % 12, (root + fifth_off) % 12]
        d = down + i * BAR
        for bi, pc in enumerate(pcs):
            t = d + bi * BEAT
            if t < a - 0.05 or t >= b - 0.02:
                continue
            out.append(note(48 + pc, t, BEAT * 0.92, vels[bi]))
    return out


def main():
    notes = json.load(open(JSON_PATH, encoding="utf-8"))

    def inside(n):
        for spec in (INT1, INT2):
            a, b = spec["win"]
            if a <= n["time"] < b:
                return True
        return False

    kept = [n for n in notes if not inside(n)]

    new = []
    for spec in (INT1, INT2):
        mel = build_melody(spec)
        lh = build_lh(spec)
        new += mel + lh
        a, b = spec["win"]
        print("interlude %.0f-%.0fs : melody=%d  accomp=%d" % (a, b, len(mel), len(lh)))

    alln = sorted(kept + new, key=lambda x: (x["time"], x["pitch"]))
    print("total notes: %d -> %d" % (len(notes), len(alln)))

    lines = ["["]
    for i, n in enumerate(alln):
        comma = "," if i < len(alln) - 1 else ""
        lines.append('{"pitch": %d, "name": "%s", "time": %s, "duration": %s, "velocity": %s}%s'
                     % (n["pitch"], n["name"], n["time"], n["duration"], n["velocity"], comma))
    lines.append("]")
    with open(JSON_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("written:", os.path.normpath(JSON_PATH))


if __name__ == "__main__":
    main()
