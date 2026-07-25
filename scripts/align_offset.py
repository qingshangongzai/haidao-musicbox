# -*- coding: utf-8 -*-
"""
Use the word-by-word lyrics (ground truth for the real recording) to compute
how melody.json's timeline maps onto the backing-track timeline.

Idea: melody.json note times (t_m) relate to recording times (t_r) by a linear
map  t_r = a * t_m + b  (a ~ tempo ratio, b ~ intro offset). We derive anchors
from (1) the first sung syllable and (2) the vocal re-entry after each long
instrumental gap, then least-squares fit a and b and report residuals.
"""
import json
import re

LRC = "航向你的海岛-逐字歌词.txt"
MELODY = "src/data/melody.json"

TS = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")


def parse_line_onsets(line):
    out = []
    for m in TS.finditer(line):
        out.append(int(m.group(1)) * 60 + float(m.group(2)))
    return out


def main():
    # ---- lyric syllable onsets (skip the credits read over 0..16s) ----
    onsets = []
    with open(LRC, encoding="utf-8") as f:
        for line in f:
            ts = parse_line_onsets(line)
            if not ts:
                continue
            if ts[0] < 16.0:   # metadata / credits region
                continue
            onsets.extend(ts)
    onsets.sort()

    # big gaps (instrumental sections) in the vocal
    vocal_gaps = []
    for i in range(1, len(onsets)):
        if onsets[i] - onsets[i - 1] > 8.0:
            vocal_gaps.append((onsets[i - 1], onsets[i]))
    print("first vocal onset:", round(onsets[0], 3))
    print("last vocal onset:", round(onsets[-1], 3))
    print("vocal instrumental gaps:", [(round(a, 3), round(b, 3)) for a, b in vocal_gaps])

    # ---- melody.json gaps ----
    with open(MELODY, encoding="utf-8") as f:
        notes = sorted(json.load(f)["notes"], key=lambda n: n["time"])
    mel_first = notes[0]["time"]
    mel_last = notes[-1]["time"]
    mel_gaps = []
    prev_end = notes[0]["time"]   # start at first note so the intro silence isn't a gap
    for n in notes:
        if n["time"] - prev_end > 8.0:
            mel_gaps.append((prev_end, n["time"]))
        prev_end = max(prev_end, n["time"] + n["duration"])
    print("melody first/last note time:", round(mel_first, 3), round(mel_last, 3))
    print("melody gaps (note-after):", [(round(a, 3), round(b, 3)) for a, b in mel_gaps])

    # ---- anchors: (melody_time, recording_time) ----
    anchors = [(mel_first, onsets[0])]
    for (ma, mb), (va, vb) in zip(mel_gaps, vocal_gaps):
        anchors.append((mb, vb))          # vocal re-entry after the gap
    anchors.append((mel_last, onsets[-1]))
    print("anchors (t_melody -> t_recording):", [(round(x, 3), round(y, 3)) for x, y in anchors])

    # ---- least-squares linear fit t_r = a*t_m + b ----
    n = len(anchors)
    sx = sum(x for x, _ in anchors)
    sy = sum(y for _, y in anchors)
    sxy = sum(x * y for x, y in anchors)
    sxx = sum(x * x for x, _ in anchors)
    a = (n * sxy - sx * sy) / (n * sxx - sx * sx)
    b = (sy - a * sx) / n
    print(f"\nFIT:  a(stretch)={a:.6f}   b(offset)={b:.4f} s")
    print("residuals (actual - predicted):")
    for x, y in anchors:
        pred = a * x + b
        print(f"  t_m={x:8.3f} -> pred {pred:8.3f} , actual {y:8.3f} , resid {y - pred:+.3f}")


if __name__ == "__main__":
    main()
