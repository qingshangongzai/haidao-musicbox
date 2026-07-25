# -*- coding: utf-8 -*-
"""Minimal MP3 duration parser (handles ID3v2, Xing/Info VBR, and CBR)."""
import json
import struct

F = "泠鸢yousa - 航向你的海岛 (伴奏).mp3"
MELODY = "src/data/melody.json"

BITRATES = {
    # MPEG1 Layer3
    1: [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0],
    # MPEG2/2.5 Layer3
    2: [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0],
}
SAMPLE_RATES = {
    3: [44100, 48000, 32000, 0],   # MPEG1
    2: [22050, 24000, 16000, 0],   # MPEG2
    0: [11025, 12000, 8000, 0],    # MPEG2.5
}


def main():
    with open(F, "rb") as fh:
        data = fh.read()

    pos = 0
    # skip ID3v2 tag if present
    if data[:3] == b"ID3":
        size = data[6] << 21 | data[7] << 14 | data[8] << 7 | data[9]
        pos = 10 + size
        print("ID3v2 tag bytes:", 10 + size)

    # find first frame sync
    while pos < len(data) - 4:
        if data[pos] == 0xFF and (data[pos + 1] & 0xE0) == 0xE0:
            break
        pos += 1

    hdr = data[pos:pos + 4]
    b1, b2, b3 = hdr[1], hdr[2], hdr[3]
    version_bits = (b1 >> 3) & 0x3     # 3=MPEG1, 2=MPEG2, 0=MPEG2.5
    layer_bits = (b1 >> 1) & 0x3       # 1=Layer3
    br_index = (b2 >> 4) & 0xF
    sr_index = (b2 >> 2) & 0x3

    is_mpeg1 = version_bits == 3
    bitrate = BITRATES[1 if is_mpeg1 else 2][br_index] * 1000
    sample_rate = SAMPLE_RATES[version_bits][sr_index]
    samples_per_frame = 1152 if is_mpeg1 else 576
    print(f"mpeg_version_bits={version_bits} layer_bits={layer_bits} bitrate={bitrate} sample_rate={sample_rate}")

    # look for Xing/Info (VBR) header inside first frame
    side_info = 32 if is_mpeg1 else 17
    xing_pos = pos + 4 + side_info
    tag = data[xing_pos:xing_pos + 4]
    duration = None
    if tag in (b"Xing", b"Info"):
        flags = struct.unpack(">I", data[xing_pos + 4:xing_pos + 8])[0]
        p = xing_pos + 8
        if flags & 0x1:
            frames = struct.unpack(">I", data[p:p + 4])[0]
            duration = frames * samples_per_frame / sample_rate
            print(f"VBR({tag.decode()}) frames={frames} duration={round(duration,3)}")
    if duration is None:
        audio_bytes = len(data) - pos
        duration = audio_bytes * 8 / bitrate
        print(f"CBR estimate audio_bytes={audio_bytes} duration={round(duration,3)}")

    # compare against the authoritative melody duration (read live, not hardcoded)
    with open(MELODY, encoding="utf-8") as fh:
        melody_dur = json.load(fh)["meta"]["durationSeconds"]
    print("melody_durationSeconds:", melody_dur)
    print("diff(mp3 - melody):", round(duration - melody_dur, 3))


if __name__ == "__main__":
    main()
