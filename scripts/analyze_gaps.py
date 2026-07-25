# -*- coding: utf-8 -*-
"""Analyze melody.json: find silent gaps (candidate no-vocal sections)."""
import json


def main():
    with open("src/data/melody.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    notes = sorted(data["notes"], key=lambda n: n["time"])
    dur = data["meta"]["durationSeconds"]
    bpm = data["meta"]["bpm"]
    beat = 60.0 / bpm
    bar = beat * 4
    print(f"bpm={bpm} beat={beat:.4f}s bar(4/4)={bar:.4f}s duration={dur}s notes={len(notes)}")
    print(f"lowest pitch={min(n['pitch'] for n in notes)} highest={max(n['pitch'] for n in notes)}")
    print("=" * 60)

    # gap = time between end of a note and start of next
    GAP_MIN = 2.0
    prev_end = 0.0
    print("Silent gaps > %.1fs:" % GAP_MIN)
    for n in notes:
        start = n["time"]
        if start - prev_end >= GAP_MIN:
            print(f"  gap {prev_end:8.3f} -> {start:8.3f}  ({start - prev_end:6.2f}s)  ~{(start-prev_end)/bar:.1f} bars")
        prev_end = max(prev_end, start + n["duration"])
    if dur - prev_end >= GAP_MIN:
        print(f"  gap {prev_end:8.3f} -> {dur:8.3f}  ({dur - prev_end:6.2f}s)  ~{(dur-prev_end)/bar:.1f} bars (tail)")


if __name__ == "__main__":
    main()
