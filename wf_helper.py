"""Small cross-platform helpers called by the n8n workflow nodes.

n8n's Execute Command node runs through cmd.exe on Windows and sh on Linux, so shell built-ins (`type`, `del`, `if exist`) are replaced by this
script, which behaves the same everywhere.

    python wf_helper.py show FILE [FALLBACK_TEXT]   print FILE, or FALLBACK_TEXT if missing
    python wf_helper.py require FILE                exit 1 if FILE is missing or empty
    python wf_helper.py list PATTERN                print the files matching PATTERN, sorted, one absolute path per line
    python wf_helper.py clean VIDEO_ID              delete the intermediate files of one video
"""
import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

CLEAN_PATTERNS = [
    "video_{id}.mp4",
    "audio_{id}.mp3",
    "audio_{id}_*.mp3",
    "audio_{id}_*.mp3.json",
    "positions_{id}.json",
    "meta_{id}_meta.json",
    "short_{id}_clip*.mp4",
    "short_nofiller_{id}_*.mp4",
    "final_short_{id}_*.mp4",
    "clip_audio_{id}_*",
    "clip_audio_nofiller_{id}_*",
    "crop_{id}_*",
    "tiktok_captions_{id}.md",
    "summary_*{id}*.txt",
    "stdout_*_{id}_*.txt",
    "legenda_{id}.en.vtt",
]


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    cmd, arg = sys.argv[1], sys.argv[2]
    path = arg if os.path.isabs(arg) else os.path.join(HERE, arg)
    if cmd == "show":
        if os.path.exists(path):
            with open(path, encoding="utf-8", errors="replace") as f:
                sys.stdout.write(f.read())
        elif len(sys.argv) > 3:
            print(sys.argv[3])
        return 0
    if cmd == "list":
        for f in sorted(glob.glob(path)):
            print(os.path.abspath(f))
        return 0
    if cmd == "require":
        if os.path.exists(path) and os.path.getsize(path) > 0:
            print("OK")
            return 0
        print(f"missing or empty: {arg}")
        return 1
    if cmd == "clean":
        removed = 0
        for pattern in CLEAN_PATTERNS:
            for f in glob.glob(os.path.join(HERE, pattern.format(id=arg))):
                try:
                    os.remove(f)
                    removed += 1
                except OSError:
                    pass
        print(f"LIMPEZA_OK ({removed} files)")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
