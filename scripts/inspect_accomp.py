# -*- coding: utf-8 -*-
"""
Inspect src/data/accompaniment.json and flag note artefacts that tend to sound
like noise / dissonance, so the *specific* bad note can be located precisely
(and the right one removed instead of guessing). Companion doc: 伴奏排查指南.md

Flags per note:
  OFFSCALE  pitch not in C major (the song's key)
  LONG      duration > --max-dur -> rings across the next phrase (mud)
  OVERLAP   same pitch still ringing from an earlier note (true overlap)
  REPEAT    same pitch re-struck within --repeat-gap (redundant re-articulation,
            e.g. a C5 hit again 0.4s after the last one over a held chord)
  CLASH     a minor 2nd (semitone) against another note sounding at this onset
  poly=N    N notes sounding together at this onset (>=4 = dense stack)

Usage:
  py -3.14 scripts/inspect_accomp.py                 # whole file, flagged notes only
  py -3.14 scripts/inspect_accomp.py 11 14           # window 11-14s, flagged only
  py -3.14 scripts/inspect_accomp.py 11 14 --all     # window 11-14s, every note
  py -3.14 scripts/inspect_accomp.py 11 14 --max-dur 1.0 --repeat-gap 0.8
"""
import json
import argparse

ACCOMP = "src/data/accompaniment.json"
NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
SCALE = {0, 2, 4, 5, 7, 9, 11}   # C major pitch classes
EPS = 0.03


def name(p):
    return NAMES[p % 12] + str(p // 12 - 1)


def flags_for(notes, i, max_dur, repeat_gap):
    n = notes[i]
    t, p, d = n["time"], n["pitch"], n["duration"]
    fl = []
    if p % 12 not in SCALE:
        fl.append("OFFSCALE")
    if d > max_dur:
        fl.append(f"LONG({d:.2f}s)")
    # notes sounding at this onset (started earlier, still ringing)
    sounding = [m for j, m in enumerate(notes)
                if j != i and m["time"] <= t + EPS and m["time"] + m["duration"] > t + EPS]
    for m in sounding:
        if m["pitch"] == p and m["time"] < t - EPS:
            fl.append(f"OVERLAP(prev {name(p)}@{m['time']:.3f} ends {m['time'] + m['duration']:.3f})")
        elif abs(m["pitch"] - p) == 1:
            fl.append(f"CLASH({name(m['pitch'])}@{m['time']:.3f})")
    # same-pitch re-strike within repeat_gap (even if not overlapping)
    for j in range(i - 1, -1, -1):
        if t - notes[j]["time"] > repeat_gap:
            break
        if notes[j]["pitch"] == p and notes[j]["time"] < t - EPS:
            fl.append(f"REPEAT(same {name(p)} {t - notes[j]['time']:.2f}s earlier)")
            break
    poly = len(sounding) + 1
    if poly >= 4:
        fl.append(f"poly={poly}")
    return fl


def main(args):
    notes = sorted(json.load(open(ACCOMP, encoding="utf-8")),
                   key=lambda n: (n["time"], n["pitch"]))
    lo, hi = args.start, args.end
    printed = flagged = 0
    for i, n in enumerate(notes):
        if not (lo <= n["time"] < hi):
            continue
        fl = flags_for(notes, i, args.max_dur, args.repeat_gap)
        if fl:
            flagged += 1
        if args.all or fl:
            printed += 1
            mark = ("  <<< " + ", ".join(fl)) if fl else ""
            print(f"{n['time']:8.3f}  {name(n['pitch']):>4}  p{n['pitch']:<3} "
                  f"dur {n['duration']:5.3f}  vel {n['velocity']:.2f}{mark}")
    print(f"\nwindow [{lo}, {hi})  scale=C major  max-dur={args.max_dur}s  "
          f"repeat-gap={args.repeat_gap}s  |  flagged {flagged} note(s)")
    if not args.all and flagged == 0:
        print("No artefacts flagged. Add --all to list every note in the window.")


def parse_args():
    ap = argparse.ArgumentParser(description="Flag suspicious notes in accompaniment.json")
    ap.add_argument("start", nargs="?", type=float, default=0.0)
    ap.add_argument("end", nargs="?", type=float, default=1e9)
    ap.add_argument("--max-dur", type=float, default=1.2)
    ap.add_argument("--repeat-gap", type=float, default=0.6)
    ap.add_argument("--all", action="store_true", help="print every note, not just flagged")
    return ap.parse_args()


if __name__ == "__main__":
    main(parse_args())
