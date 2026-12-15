import sys
import os
import json
import subprocess

# Renders the vertical clip: runs write_crop.py's filter script (video only),
# extracts the matching audio in full quality (piece list from the
# .pieces.json sidecar), then muxes both with -c copy. Video and audio are
# separate ffmpeg passes because mixing them in one filter_complex has dropped
# audio on long, slow-to-decode sources.

video_path = sys.argv[1]
crop_filter_path = sys.argv[2]
pieces_path = sys.argv[3]
output_path = sys.argv[4]

temp_video = output_path + '.video_only.mp4'
temp_audio = output_path + '.audio.m4a'


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


# 1. Video-only crop render. `-/filter_complex FILE` (not `-filter_complex`)
# reads the filtergraph from a file instead of parsing FILE as a literal
# filtergraph string - same flag corta-video always used.
def ffmpeg_major():
    try:
        out = run(['ffmpeg', '-version']).stdout.split()
        return int(out[2].lstrip('nN').split('.')[0])
    except (IndexError, ValueError, OSError):
        return 7


# ffmpeg 7+ reads a filtergraph file with `-/filter_complex`; older builds
# (e.g. the ffmpeg 6 shipped by Ubuntu 24.04) use `-filter_complex_script`.
FILTER_FILE_FLAG = '-/filter_complex' if ffmpeg_major() >= 7 else '-filter_complex_script'
# Seek close to the clip start instead of decoding the source from 0:00.
# -copyts keeps the original timestamps, so the filter script's absolute
# trim times stay valid; 2 s of margin before the first piece.
with open(pieces_path) as f:
    first_piece_start = json.load(f)[0][0]
seek_to = max(0.0, first_piece_start - 2.0)
r = run(['ffmpeg', '-y', '-ss', f'{seek_to:.3f}', '-copyts', '-i', video_path,
         FILTER_FILE_FLAG, crop_filter_path,
         '-map', '[vout]', '-c:v', 'libx264', '-preset', 'fast', '-crf', '23',
         temp_video])
if r.returncode != 0:
    print(f"CORTA_VIDEO_FAIL (video): {r.stderr[-1500:]}")
    sys.exit(1)

# 2. Full-quality audio extraction, same reordered piece order as the video.
with open(pieces_path) as f:
    pieces = json.load(f)  # [[abs_start, dur], ...]

filter_parts = []
labels = []
for i, (abs_start, dur) in enumerate(pieces):
    filter_parts.append(f"[0:a]atrim=start={abs_start}:duration={dur},asetpts=PTS-STARTPTS[a{i}]")
    labels.append(f"[a{i}]")
audio_filter = ';'.join(filter_parts) + f";{''.join(labels)}concat=n={len(pieces)}:v=0:a=1[aout]"

r = run(['ffmpeg', '-y', '-i', video_path, '-filter_complex', audio_filter,
         '-map', '[aout]', '-c:a', 'aac', '-b:a', '192k', temp_audio])
if r.returncode != 0:
    print(f"CORTA_VIDEO_FAIL (audio): {r.stderr[-1500:]}")
    sys.exit(1)

# 3. Mux - just container work, no re-encode, near-instant regardless of
# how slow the source video's own decode was.
r = run(['ffmpeg', '-y', '-i', temp_video, '-i', temp_audio,
         '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'copy',
         '-movflags', '+faststart', output_path])
if r.returncode != 0:
    print(f"CORTA_VIDEO_FAIL (mux): {r.stderr[-1500:]}")
    sys.exit(1)

for p in (temp_video, temp_audio):
    try:
        os.remove(p)
    except OSError:
        pass

summary = f"CORTA_VIDEO_OK - {len(pieces)} piece(s)"
print(summary)
# n8n's Execute Command node can lose stdout from nested processes on Windows,
# so this script also writes its result to a result file next to its output.
with open(output_path + '.log', 'w') as sf:
    sf.write(summary)
