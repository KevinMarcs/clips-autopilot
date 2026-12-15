import sys
import json
import subprocess

# Extracts the clip's audio as a wav for caption transcription. The optional
# hook arguments describe a "hook first" reorder; write_crop.py does not
# reorder, and the workflow always passes an empty hook range, so in practice
# this extracts [start_seconds, end_seconds] linearly. Leave the hook
# arguments empty unless you also change write_crop.py to match.

video_path = sys.argv[1]
start_seconds = float(sys.argv[2])
end_seconds = float(sys.argv[3])
hook_start_seconds = float(sys.argv[4]) if len(sys.argv) > 4 and sys.argv[4] else None
hook_end_seconds = float(sys.argv[5]) if len(sys.argv) > 5 and sys.argv[5] else None
output_wav = sys.argv[6]

duration = round(end_seconds - start_seconds, 4)

REORDER_MIN_LEAD = 1.0
reorder_active = (
    hook_start_seconds is not None and hook_end_seconds is not None
    and hook_start_seconds >= start_seconds + REORDER_MIN_LEAD
    and hook_end_seconds > hook_start_seconds
    and hook_end_seconds <= end_seconds
)

pieces = []  # (abs_start, dur)
if reorder_active:
    hook_rel_start = round(hook_start_seconds - start_seconds, 4)
    hook_rel_end = round(hook_end_seconds - start_seconds, 4)
    hook_dur = round(hook_rel_end - hook_rel_start, 4)

    pieces.append((hook_start_seconds, hook_dur))
    if hook_rel_start > 0.05:
        pieces.append((start_seconds, hook_rel_start))
    if (duration - hook_rel_end) > 0.05:
        pieces.append((hook_end_seconds, round(duration - hook_rel_end, 4)))
else:
    pieces.append((start_seconds, duration))

filter_parts = []
labels = []
for i, (abs_start, dur) in enumerate(pieces):
    filter_parts.append(f"[0:a]atrim=start={abs_start}:duration={dur},asetpts=PTS-STARTPTS[a{i}]")
    labels.append(f"[a{i}]")
filter_complex = ';'.join(filter_parts) + f";{''.join(labels)}concat=n={len(pieces)}:v=0:a=1[aout]"

cmd = [
    'ffmpeg', '-y', '-i', video_path,
    '-filter_complex', filter_complex,
    '-map', '[aout]',
    '-ar', '16000', '-ac', '1',
    output_wav,
]
result = subprocess.run(cmd, capture_output=True, text=True)
summary = f"AUDIO_PIECES_OK - {len(pieces)} piece(s), reorder_active={reorder_active}"
if result.returncode != 0:
    summary = f"AUDIO_PIECES_FAIL: {result.stderr[-1500:]}"

print(summary)
# n8n's Execute Command node can lose stdout from nested processes on Windows,
# so this script also writes its result to a result file next to its output.
with open(output_wav + '.log', 'w') as sf:
    sf.write(summary)

if result.returncode != 0:
    sys.exit(1)
