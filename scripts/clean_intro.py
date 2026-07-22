# -*- coding: utf-8 -*-
"""
Manually optimise the intro (0 - first vocal note) of accompaniment.json.

The intro is carried by the raw backing transcription, which stacks bass +
inner voices + melody. Two artefacts make it sound cluttered:
  - a few abnormally long notes (a held C-major chord at ~12.7s rings ~2.3s
    and overlaps everything after it - the "overlap" heard around 13-14s);
  - dense 4-5 note onset clusters.

This trims each onset cluster to at most --max-poly voices (keeping the bass
plus the top voices), caps note length to --max-dur so nothing rings across
the next phrase, and snaps to C major (the song's key, per melody.json).
In-place; no re-transcription (fast, no TensorFlow).

Run AFTER transcribe_backing.py + transcribe_interludes.py.
Usage:
    python scripts/clean_intro.py
    python scripts/clean_intro.py --max-poly 2 --max-dur 0.8
"""
import json
import argparse
from transcribe_interludes import pitch_name, snap_to_scale, write_json, ACCOMP

MELODY = "src/data/melody.json"
MAX_POLY = 3       # max simultaneous voices per onset cluster
MAX_DUR = 1.0      # cap ring-out (s) so held notes don't overlap later phrases
GROUP = 0.08       # onset-cluster window (s)


def intro_end():
    m = json.load(open(MELODY, encoding="utf-8"))
    return min(n["time"] for n in m["notes"])   # first vocal note


def optimise(intro, max_poly, max_dur):
    intro = sorted(intro, key=lambda n: (n["time"], n["pitch"]))
    # group notes into near-simultaneous onset clusters
    clusters = []
    for n in intro:
        if clusters and n["time"] - clusters[-1][0]["time"] <= GROUP:
            clusters[-1].append(n)
        else:
            clusters.append([n])
    out = []
    for cl in clusters:
        cl.sort(key=lambda n: n["pitch"])
        if len(cl) > max_poly:
            # keep the lowest (bass) + the (max_poly-1) highest (melody/upper)
            keep = [cl[0]] + cl[-(max_poly - 1):]
        else:
            keep = cl
        out.extend(keep)
    # cap ring-out + snap to key
    for n in out:
        p = snap_to_scale(n["pitch"])
        n["pitch"] = p
        n["name"] = pitch_name(p)
        n["duration"] = round(min(n["duration"], max_dur), 4)
    out.sort(key=lambda n: (n["time"], n["pitch"]))
    return out


def main(args):
    end = intro_end()
    a = json.load(open(ACCOMP, encoding="utf-8"))
    intro = [n for n in a if n["time"] < end]
    rest = [n for n in a if n["time"] >= end]
    opt = optimise(intro, args.max_poly, args.max_dur)
    merged = opt + rest
    merged.sort(key=lambda n: (n["time"], n["pitch"]))
    write_json(ACCOMP, merged)
    print(f"intro [0-{round(end, 3)}]s: {len(intro)} -> {len(opt)} notes "
          f"(max_poly={args.max_poly}, max_dur={args.max_dur}s)")
    print(f"total notes now = {len(merged)}")
    print(f"Written -> {ACCOMP}")


def parse_args():
    p = argparse.ArgumentParser(description="Optimise the accompaniment intro")
    p.add_argument("--max-poly", type=int, default=MAX_POLY, dest="max_poly")
    p.add_argument("--max-dur", type=float, default=MAX_DUR, dest="max_dur")
    return p.parse_args()


if __name__ == "__main__":
    main(parse_args())
