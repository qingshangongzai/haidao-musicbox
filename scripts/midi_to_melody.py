# -*- coding: utf-8 -*-
"""
Convert a melody MIDI into melody.json (main-melody note list), preserving the
non-timing meta fields (backing track, synth, title, timeSignature) from the
existing melody.json. Timing-dependent fields (bpm, ppq, durationSeconds,
trackSource) are refreshed from the MIDI. Alignment (backingOffset/Stretch)
and the accompaniment are recomputed by their own scripts afterwards.

Usage: python scripts/midi_to_melody.py "航向你的海岛（调教用）.mid"
"""
import sys
import json
import mido

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
MELODY = "src/data/melody.json"
DEFAULT_MIDI = "【调音者：光予暗】【泠鸢yousa】《航向你的海岛》midi文件【付消音伴奏】.mid"


def pitch_name(p):
    return NOTE_NAMES[p % 12] + str(p // 12 - 1)


def rnd(x):
    return round(x, 4)


def main(midi_path):
    mid = mido.MidiFile(midi_path)

    # first tempo + track name
    bpm = 120.0
    track_name = ""
    for tr in mid.tracks:
        for msg in tr:
            if msg.type == "set_tempo":
                bpm = round(mido.tempo2bpm(msg.tempo), 3)
                break
        else:
            continue
        break
    for tr in mid.tracks:
        for msg in tr:
            if msg.type == "track_name" and msg.name.strip():
                track_name = msg.name.strip()
                break
        if track_name:
            break

    # collect notes with absolute time in seconds (mido handles tempo map)
    notes = []
    active = {}  # pitch -> list of (start_time, velocity)
    t = 0.0
    for msg in mid:                      # merged; time is delta seconds
        t += msg.time
        if msg.type == "note_on" and msg.velocity > 0:
            active.setdefault(msg.note, []).append((t, msg.velocity))
        elif msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
            stack = active.get(msg.note)
            if stack:
                start, vel = stack.pop(0)
                notes.append({
                    "pitch": msg.note,
                    "name": pitch_name(msg.note),
                    "time": rnd(start),
                    "duration": rnd(max(t - start, 0.0)),
                    "velocity": round(vel / 127.0, 3),
                })
    notes.sort(key=lambda n: (n["time"], n["pitch"]))

    # preserve non-timing meta from the existing file
    with open(MELODY, encoding="utf-8") as f:
        old = json.load(f)
    meta = old.get("meta", {})
    meta["bpm"] = bpm
    meta["ppq"] = mid.ticks_per_beat
    meta["durationSeconds"] = round(mid.length, 3)
    meta["trackSource"] = track_name or "Melody"

    # 清除对齐参数——新 MIDI 无需与人声轨对齐
    meta.pop("backingOffset", None)
    meta.pop("backingStretch", None)
    meta.pop("alignmentMethod", None)
    meta.pop("accompaniment", None)

    write_json(MELODY, meta, notes)
    print(f"midi={midi_path}")
    print(f"bpm={bpm} ppq={mid.ticks_per_beat} duration={round(mid.length,3)} track='{track_name}'")
    print(f"notes={len(notes)} first={notes[0]['time']} last={notes[-1]['time']} "
          f"pitch {min(n['pitch'] for n in notes)}-{max(n['pitch'] for n in notes)}")


def compact(note):
    return json.dumps(note, ensure_ascii=False, separators=(", ", ": "))


def write_json(path, meta, notes):
    meta_block = json.dumps(meta, ensure_ascii=False, indent=2)
    meta_block = "\n".join(("  " + l if i > 0 else l) for i, l in enumerate(meta_block.splitlines()))
    lines = ["{", '  "meta": ' + meta_block + ",", '  "notes": [']
    lines.append(",\n".join("    " + compact(n) for n in notes))
    lines.append("  ]")
    lines.append("}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_MIDI)
