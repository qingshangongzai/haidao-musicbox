# -*- coding: utf-8 -*-
"""
Transcribe the original backing track (src/assets/audio/backing.mp3) into
accompaniment.json using Spotify's basic-pitch multi-pitch model.

The backing is piano-dominant, so basic-pitch handles it well. Onset/frame
thresholds are raised and the frequency band is limited to suppress spurious
notes (drum transients in the late interlude, sub-bass rumble, high cymbal
noise). Output notes share melody.json's schema — {pitch, name, time,
duration, velocity} — and feed the runtime accompaniment layer.

Dependencies (Python 3.11):
    pip install basic-pitch

Usage:
    python scripts/transcribe_backing.py
    python scripts/transcribe_backing.py --frame-threshold 0.55 --min-note-length 180
"""
import json
import argparse

BACKING = "src/assets/audio/backing.mp3"
OUTPUT = "src/data/accompaniment.json"

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

# ── Transcription tuning (raise to reduce noise) ───────────────────
ONSET_THRESHOLD = 0.6        # default 0.5; higher = fewer false onsets
FRAME_THRESHOLD = 0.5        # default 0.3; main noise knob
MIN_NOTE_LENGTH_MS = 160.0   # drop blips (e.g. drum transients)
MIN_FREQUENCY = 130.0        # ~C3; cut sub-bass rumble
MAX_FREQUENCY = 2100.0       # ~C7; cut high cymbal noise

# ── Post-cleanup ───────────────────────────────────────────────────
MIN_DURATION = 0.12          # seconds; extra safety over min_note_length
MIN_AMPLITUDE = 0.10         # drop very weak notes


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


def main(args):
    from basic_pitch.inference import predict
    from basic_pitch import ICASSP_2022_MODEL_PATH

    _, _, note_events = predict(
        BACKING,
        ICASSP_2022_MODEL_PATH,
        onset_threshold=args.onset_threshold,
        frame_threshold=args.frame_threshold,
        minimum_note_length=args.min_note_length,
        minimum_frequency=args.min_frequency,
        maximum_frequency=args.max_frequency,
        melodia_trick=True,
    )

    # note_events: list of (start_s, end_s, pitch_midi, amplitude, pitch_bends)
    notes = []
    for ev in note_events:
        start, end, pitch, amplitude = ev[0], ev[1], ev[2], ev[3]
        dur = end - start
        if dur < MIN_DURATION or amplitude < MIN_AMPLITUDE:
            continue
        vel = max(0.1, min(1.0, float(amplitude)))
        notes.append({
            "pitch": int(pitch),
            "name": pitch_name(int(pitch)),
            "time": rnd(start),
            "duration": rnd(dur),
            "velocity": round(vel, 3),
        })
    notes.sort(key=lambda n: (n["time"], n["pitch"]))

    write_json(OUTPUT, notes)

    print(f"backing={BACKING}")
    print(f"thresholds: onset={args.onset_threshold} frame={args.frame_threshold} "
          f"minLen={args.min_note_length}ms freq={args.min_frequency}-{args.max_frequency}Hz")
    if notes:
        print(f"notes={len(notes)} first={notes[0]['time']} last={notes[-1]['time']} "
              f"pitch {min(n['pitch'] for n in notes)}-{max(n['pitch'] for n in notes)}")
    else:
        print("notes=0  (thresholds may be too high)")
    print(f"Written -> {OUTPUT}")


def parse_args():
    p = argparse.ArgumentParser(
        description="Transcribe backing.mp3 -> accompaniment.json via basic-pitch")
    p.add_argument("--onset-threshold", type=float, default=ONSET_THRESHOLD, dest="onset_threshold")
    p.add_argument("--frame-threshold", type=float, default=FRAME_THRESHOLD, dest="frame_threshold")
    p.add_argument("--min-note-length", type=float, default=MIN_NOTE_LENGTH_MS, dest="min_note_length")
    p.add_argument("--min-frequency", type=float, default=MIN_FREQUENCY, dest="min_frequency")
    p.add_argument("--max-frequency", type=float, default=MAX_FREQUENCY, dest="max_frequency")
    return p.parse_args()


if __name__ == "__main__":
    main(parse_args())
