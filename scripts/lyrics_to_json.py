# -*- coding: utf-8 -*-
"""
Convert the per-character lyric file (LRC-style enhanced timestamps) into
lyrics.json for runtime karaoke display.

Input line format:  [MM:SS.mmm]字[MM:SS.mmm]字…[MM:SS.mmm]
  - Each timestamp is the START of the token that follows it.
  - A token's END is the next timestamp on the same line.
  - The final timestamp on a line (no text after it) is the line END time.
Metadata lines [ti:] / [ar:] / [al:] go into `meta`.

Output: src/data/lyrics.json
  {
    "meta": { "title": ..., "artist": ..., "album": ... },
    "lines": [ { "start": s, "end": e, "chars": [ {"t": s, "text": "字"} ] } ]
  }

Usage: python scripts/lyrics_to_json.py
"""
import re
import json

SRC = "航向你的海岛-逐字歌词.txt"
OUT = "src/data/lyrics.json"

# [MM:SS] or [MM:SS.mmm]
TS = re.compile(r"\[(\d{1,2}):(\d{2}(?:\.\d{1,3})?)\]")
# metadata tags: [ti:...] [ar:...] [al:...]
META_TAGS = {"ti": "title", "ar": "artist", "al": "album"}
META = re.compile(r"^\[(ti|ar|al):(.*)\]\s*$")


def to_seconds(mm, ss):
    return round(int(mm) * 60 + float(ss), 3)


def parse_line(line):
    """Return {start, end, chars} for a timestamped lyric line, or None."""
    matches = list(TS.finditer(line))
    if not matches:
        return None

    chars = []
    for i, m in enumerate(matches):
        start = to_seconds(m.group(1), m.group(2))
        text_end = matches[i + 1].start() if i + 1 < len(matches) else len(line)
        text = line[m.end():text_end]
        if text:  # skip the trailing line-end timestamp (no text after it)
            chars.append({"t": start, "text": text})

    if not chars:
        return None

    # line end = last timestamp on the line (which marks the last char's end)
    line_end = to_seconds(matches[-1].group(1), matches[-1].group(2))
    return {"start": chars[0]["t"], "end": line_end, "chars": chars}


def main():
    with open(SRC, encoding="utf-8") as f:
        raw_lines = f.read().splitlines()

    meta = {}
    lines = []
    for raw in raw_lines:
        m = META.match(raw)
        if m:
            meta[META_TAGS[m.group(1)]] = m.group(2).strip()
            continue
        parsed = parse_line(raw)
        if parsed:
            lines.append(parsed)

    write_json(OUT, meta, lines)

    total_chars = sum(len(l["chars"]) for l in lines)
    print(f"src={SRC}")
    print(f"meta={meta}")
    print(f"lines={len(lines)} chars={total_chars} "
          f"first={lines[0]['start']} last_end={lines[-1]['end']}")


def compact_line(line):
    chars = ", ".join(
        json.dumps(c, ensure_ascii=False, separators=(", ", ": ")) for c in line["chars"]
    )
    return (f'{{ "start": {line["start"]}, "end": {line["end"]}, '
            f'"chars": [{chars}] }}')


def write_json(path, meta, lines):
    meta_block = json.dumps(meta, ensure_ascii=False, separators=(", ", ": "))
    out = ["{", '  "meta": ' + meta_block + ",", '  "lines": [']
    out.append(",\n".join("    " + compact_line(l) for l in lines))
    out.append("  ]")
    out.append("}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
