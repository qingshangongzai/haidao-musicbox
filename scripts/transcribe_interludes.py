# -*- coding: utf-8 -*-
"""
Sample the two instrumental interludes from the solo-piano cover
(一只大浪浪 - 航向你的海岛（钢琴改编）.mp3) and splice them into
accompaniment.json, replacing the sparse backing-derived notes there.

Why: the original backing is thin during the interludes (almost no melody),
so those sections sound monotonous. The piano cover carries a rich melodic
line through them. The cover matches the original's length (284.86s vs
284.78s), so cover timestamps align with our timeline directly; use --offset
for fine tuning if the ear test reveals a small shift.

Being solo piano, the cover also transcribes cleaner than the full mix (no
drum transients in the late interlude).

Interludes (vocal-silent gaps, from scripts/analyze_gaps.py):
    interlude 1: 105.97s - 118.24s  (~12s)
    interlude 2: 180.06s - 205.06s  (~25s)

Run AFTER scripts/transcribe_backing.py has produced the base accompaniment.

Dependencies (Python 3.11):
    pip install basic-pitch

Usage:
    py -3.11 scripts/transcribe_interludes.py
    py -3.11 scripts/transcribe_interludes.py --offset -0.1 --frame-threshold 0.45
"""
import json
import argparse

COVER = "一只大浪浪 - 航向你的海岛（钢琴改编）.mp3"
ACCOMP = "src/data/accompaniment.json"

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

# Interlude windows on our timeline (seconds); slight padding beyond the
# measured vocal gaps so the cover fully covers each section.
INTERLUDES = [(105.9, 118.3), (180.0, 205.1)]

# Per-interlude time shift (seconds; negative = earlier). Interlude 1 enters
# slightly before its vocal gap so it doesn't feel late.
INTERLUDE_OFFSETS = [-1.2, 0.0]

# Cover is clean solo piano -> lower thresholds / wider band to capture the
# melodic detail that makes the interludes interesting.
ONSET_THRESHOLD = 0.5
FRAME_THRESHOLD = 0.4        # lower than backing (0.5): keep more melody
MIN_NOTE_LENGTH_MS = 120.0
MIN_FREQUENCY = 130.0        # ~C3
MAX_FREQUENCY = 3000.0       # ~F#7; piano melody reaches higher than the mix

# Post-cleanup
MIN_DURATION = 0.10
MIN_AMPLITUDE = 0.10

# Clean-melody extraction: reduce the polyphonic transcription to a single
# in-key line, folded into a register close to the vocal melody (G3-C5).
MELODY_LOW = 55          # G3 (matches main-melody bottom)
MELODY_HIGH = 76         # E5 (a touch above main-melody top C5)
MAX_SUSTAIN = 1.2        # cap connected-note length (s) to fill small gaps
SCALE = [0, 2, 4, 5, 7, 9, 11]   # C major pitch classes


def pitch_name(p):
    return NOTE_NAMES[p % 12] + str(p // 12 - 1)


def rnd(x):
    return round(x, 4)


def compact(note):
    return json.dumps(note, ensure_ascii=False, separators=(", ", ": "))


def write_json(path, notes):
    lines = ["["]
    lines.append(",\n".join(compact(n) for n in notes))
    lines.append("]")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def in_interludes(t):
    return any(a <= t < b for a, b in INTERLUDES)


def snap_to_scale(pitch):
    """Snap a MIDI pitch to the nearest C-major scale tone."""
    pc = pitch % 12
    if pc in SCALE:
        return pitch
    best = min(SCALE, key=lambda s: min((s - pc) % 12, (pc - s) % 12))
    return pitch - pc + best


def clean_melody(notes, low, high, max_sustain):
    """Reduce a polyphonic interlude transcription to one clean melodic line:
    keep the top voice at each onset, snap to C major, fold into [low, high],
    and connect note durations (capped at max_sustain) so the line is
    continuous and fills small gaps."""
    if not notes:
        return []
    notes = sorted(notes, key=lambda n: (n["time"], -n["pitch"]))
    mono = []
    for n in notes:
        # skip notes sharing an onset with an already-kept (higher) note
        if mono and n["time"] - mono[-1]["time"] < 0.07:
            continue
        mono.append(dict(n))
    for n in mono:
        p = snap_to_scale(n["pitch"])
        while p < low:
            p += 12
        while p > high:
            p -= 12
        n["pitch"] = p
        n["name"] = pitch_name(p)
    for i in range(len(mono) - 1):
        gap = mono[i + 1]["time"] - mono[i]["time"]
        mono[i]["duration"] = round(min(gap, max_sustain), 4)
    mono[-1]["duration"] = round(min(mono[-1]["duration"], max_sustain), 4)
    return mono


def main(args):
    from basic_pitch.inference import predict
    from basic_pitch import ICASSP_2022_MODEL_PATH

    _, _, note_events = predict(
        COVER,
        ICASSP_2022_MODEL_PATH,
        onset_threshold=args.onset_threshold,
        frame_threshold=args.frame_threshold,
        minimum_note_length=args.min_note_length,
        minimum_frequency=args.min_frequency,
        maximum_frequency=args.max_frequency,
        melodia_trick=True,
    )

    # Collect cover notes per interlude window (each window optionally shifted
    # in time by INTERLUDE_OFFSETS / --shift*).
    offsets = [args.shift1, args.shift2]
    # A negative offset moves the interlude's START earlier (an anticipatory
    # lead-in) while keeping the end at the vocal-gap boundary, so the whole
    # gap stays filled and re-runs stay idempotent (removal is by onset time).
    eff = [(a + offsets[wi], b) for wi, (a, b) in enumerate(INTERLUDES)]
    per_window = [[] for _ in INTERLUDES]
    for ev in note_events:
        start, end, pitch, amplitude = ev[0], ev[1], ev[2], ev[3]
        t = start + args.offset
        dur = end - start
        if dur < MIN_DURATION or amplitude < MIN_AMPLITUDE:
            continue
        for wi, (a, b) in enumerate(eff):
            if a <= t < b:
                per_window[wi].append({
                    "pitch": int(pitch),
                    "name": pitch_name(int(pitch)),
                    "time": rnd(t),
                    "duration": rnd(dur),
                    "velocity": round(max(0.1, min(1.0, float(amplitude))), 3),
                })
                break

    # Per window: reduce the polyphonic transcription to a clean monophonic
    # melody (unless --raw) so the interlude sits well with the vocal line.
    cover_notes = []
    win_counts = []
    for wi, notes in enumerate(per_window):
        if not args.raw:
            notes = clean_melody(notes, args.low, args.high, args.max_sustain)
        # clip tails so notes don't ring past the gap into the returning vocal
        hi = eff[wi][1]
        for n in notes:
            n["duration"] = round(min(n["duration"], max(hi - n["time"], 0.05)), 4)
        win_counts.append(len(notes))
        cover_notes.extend(notes)

    # Merge: drop base notes inside the (shifted) interlude windows, add cover.
    with open(ACCOMP, encoding="utf-8") as f:
        base = json.load(f)
    kept = [n for n in base if not any(a <= n["time"] < b for a, b in eff)]
    removed = len(base) - len(kept)
    merged = kept + cover_notes
    merged.sort(key=lambda n: (n["time"], n["pitch"]))
    write_json(ACCOMP, merged)

    print(f"cover={COVER}")
    print(f"offset={args.offset}s  shifts={offsets}  mode={'raw' if args.raw else 'clean-melody'}  "
          f"register={args.low}-{args.high}")
    for wi, (a, b) in enumerate(eff):
        print(f"  interlude {wi + 1} [{round(a, 1)}-{round(b, 1)}]s: notes = {win_counts[wi]}")
    print(f"removed {removed} base notes in windows, added {len(cover_notes)} cover notes")
    print(f"total notes now = {len(merged)}")
    print(f"Written -> {ACCOMP}")


def parse_args():
    p = argparse.ArgumentParser(
        description="Splice piano-cover interludes into accompaniment.json")
    p.add_argument("--offset", type=float, default=0.0,
                   help="seconds to shift cover time to match our timeline")
    p.add_argument("--onset-threshold", type=float, default=ONSET_THRESHOLD, dest="onset_threshold")
    p.add_argument("--frame-threshold", type=float, default=FRAME_THRESHOLD, dest="frame_threshold")
    p.add_argument("--min-note-length", type=float, default=MIN_NOTE_LENGTH_MS, dest="min_note_length")
    p.add_argument("--min-frequency", type=float, default=MIN_FREQUENCY, dest="min_frequency")
    p.add_argument("--max-frequency", type=float, default=MAX_FREQUENCY, dest="max_frequency")
    p.add_argument("--raw", action="store_true",
                   help="keep the full polyphonic transcription (skip clean-melody)")
    p.add_argument("--low", type=int, default=MELODY_LOW, dest="low")
    p.add_argument("--high", type=int, default=MELODY_HIGH, dest="high")
    p.add_argument("--max-sustain", type=float, default=MAX_SUSTAIN, dest="max_sustain")
    p.add_argument("--shift1", type=float, default=INTERLUDE_OFFSETS[0], dest="shift1",
                   help="seconds to shift interlude 1 (negative = earlier)")
    p.add_argument("--shift2", type=float, default=INTERLUDE_OFFSETS[1], dest="shift2",
                   help="seconds to shift interlude 2 (negative = earlier)")
    return p.parse_args()


if __name__ == "__main__":
    main(parse_args())
