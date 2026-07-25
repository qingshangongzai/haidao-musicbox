# -*- coding: utf-8 -*-
"""One-off MIDI inspection: list tracks, note counts, pitch range, programs."""
import sys
import mido


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "航向你的海岛.mid"

    mid = mido.MidiFile(path)
    print("type:", mid.type, "| ticks_per_beat:", mid.ticks_per_beat, "| tracks:", len(mid.tracks))
    print("length(sec):", round(mid.length, 3))
    print("=" * 60)

    # global tempo(s)
    tempos = []
    for tr in mid.tracks:
        for msg in tr:
            if msg.type == "set_tempo":
                tempos.append(msg.tempo)
    if tempos:
        bpms = [round(mido.tempo2bpm(t), 2) for t in tempos]
        print("tempos(bpm):", bpms)
    print("=" * 60)

    for i, tr in enumerate(mid.tracks):
        name = ""
        programs = set()
        channels = set()
        note_count = 0
        pitches = []
        for msg in tr:
            if msg.type == "track_name":
                name = msg.name
            elif msg.type == "program_change":
                programs.add(msg.program)
                channels.add(msg.channel)
            elif msg.type == "note_on" and msg.velocity > 0:
                note_count += 1
                pitches.append(msg.note)
                channels.add(getattr(msg, "channel", -1))
            elif msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
                channels.add(getattr(msg, "channel", -1))
        pr = ""
        if pitches:
            lo, hi = min(pitches), max(pitches)
            pr = f"pitch {lo}-{hi} (avg {sum(pitches)//len(pitches)})"
        print(f"[Track {i}] name='{name}' notes={note_count} channels={sorted(channels)} programs={sorted(programs)} {pr}")


if __name__ == "__main__":
    main()
