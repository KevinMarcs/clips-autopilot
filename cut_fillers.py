import sys
import re
import subprocess
import json

# Cuts filler words ("um", "uh", "ahn"...) out of the finished clip, both the
# video and its subtitle track together so they stay in sync. Runs after the
# face-tracking and caption branches merge; the SRT timestamps already match
# short_*.mp4.

video_path = sys.argv[1]
srt_path = sys.argv[2]
output_video_path = sys.argv[3]
output_srt_path = sys.argv[4]

# Switched off by default. Cutting filler words one by one produced dozens of
# sub-second seams inside a 60 s clip, and every seam is a place where the
# audio jumps and the framing pops. With the set below empty and CUT_REPEATS
# False the script still runs and takes the passthrough path ("0 fillers
# found"), so the workflow does not need to change.
# To switch it on: put words in FILLER_WORDS, for example
#   'um', 'umm', 'uh', 'uhh', 'uhm', 'erm', 'err', 'hmm', 'mm', 'mhm'
# and/or set CUT_REPEATS = True to also cut immediate word repeats ("the the").
FILLER_WORDS = set()
CUT_REPEATS = False
# Minimum gap between two cut ranges to bother merging them into one (avoids
# a flurry of millisecond-apart micro-cuts reading as choppier than a single
# slightly-longer one). Small pad kept on each side of a cut so the trim
# doesn't clip the tail/head of the adjacent real word.
MERGE_GAP_SECONDS = 0.15
EDGE_PAD_SECONDS = 0.04


def parse_srt(path):
    with open(path, encoding='utf-8') as f:
        content = f.read()
    blocks = re.split(r'\n\s*\n', content.strip())
    words = []
    time_re = re.compile(
        r'(\d\d):(\d\d):(\d\d),(\d\d\d) --> (\d\d):(\d\d):(\d\d),(\d\d\d)'
    )
    for block in blocks:
        lines = block.strip().split('\n')
        if len(lines) < 3:
            continue
        m = time_re.match(lines[1])
        if not m:
            continue
        h1, m1, s1, ms1, h2, m2, s2, ms2 = (int(g) for g in m.groups())
        start = h1 * 3600 + m1 * 60 + s1 + ms1 / 1000
        end = h2 * 3600 + m2 * 60 + s2 + ms2 / 1000
        text = ' '.join(lines[2:]).strip()
        words.append({'start': start, 'end': end, 'text': text})
    return words


def clean_word(w):
    return re.sub(r"[^\w']", '', w).lower()


def fmt_ts(t):
    t = max(0.0, t)
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = int(t % 60)
    ms = int(round((t - int(t)) * 1000))
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def get_duration(path):
    out = subprocess.run(
        ['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
         '-of', 'default=noprint_wrappers=1:nokey=1', path],
        capture_output=True, text=True,
    )
    return float(out.stdout.strip())


words = parse_srt(srt_path)

filler_idx = set()
for i, w in enumerate(words):
    cw = clean_word(w['text'])
    if not cw:
        continue
    if cw in FILLER_WORDS:
        filler_idx.add(i)
    if i > 0:
        prev_cw = clean_word(words[i - 1]['text'])
        # Immediate repeat ("I I", "the the") - cut all but the LAST
        # occurrence, so the kept word still has its natural timing.
        if CUT_REPEATS and cw == prev_cw and (i - 1) not in filler_idx:
            filler_idx.add(i - 1)

video_duration = get_duration(video_path)

cut_ranges = sorted(
    (max(0.0, words[i]['start'] - EDGE_PAD_SECONDS),
     min(video_duration, words[i]['end'] + EDGE_PAD_SECONDS))
    for i in filler_idx
)

merged = []
for lo, hi in cut_ranges:
    if merged and lo - merged[-1][1] <= MERGE_GAP_SECONDS:
        merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
    else:
        merged.append((lo, hi))

if not merged:
    # Nothing to cut - pass both files through unchanged.
    r = subprocess.run(['ffmpeg', '-y', '-i', video_path, '-c', 'copy', output_video_path],
                        capture_output=True, text=True)
    if r.returncode != 0:
        summary = f"CUT_FILLERS_FAIL (passthrough): {r.stderr[-1500:]}"
        print(summary)
        with open(output_video_path + '.log', 'w') as sf:
            sf.write(summary)
        sys.exit(1)
    with open(srt_path, encoding='utf-8') as f, open(output_srt_path, 'w', encoding='utf-8') as out:
        out.write(f.read())
    summary = "CUT_FILLERS_OK - 0 fillers found, passthrough"
    print(summary)
    with open(output_video_path + '.log', 'w') as sf:
        sf.write(summary)
    sys.exit(0)

# Keep ranges = the complement of the merged cut ranges within [0, duration].
keep_ranges = []
cursor = 0.0
for lo, hi in merged:
    if lo > cursor:
        keep_ranges.append((cursor, lo))
    cursor = max(cursor, hi)
if cursor < video_duration:
    keep_ranges.append((cursor, video_duration))
keep_ranges = [(lo, hi) for lo, hi in keep_ranges if hi - lo > 0.02]

filter_parts = []
v_labels = []
a_labels = []
for i, (lo, hi) in enumerate(keep_ranges):
    dur = round(hi - lo, 4)
    filter_parts.append(
        f"[0:v]trim=start={lo}:duration={dur},setpts=PTS-STARTPTS[v{i}]"
    )
    filter_parts.append(
        f"[0:a]atrim=start={lo}:duration={dur},asetpts=PTS-STARTPTS[a{i}]"
    )
    v_labels.append(f"[v{i}]")
    a_labels.append(f"[a{i}]")
concat_inputs = ''.join(f"{v}{a}" for v, a in zip(v_labels, a_labels))
filter_complex = ';'.join(filter_parts) + f";{concat_inputs}concat=n={len(keep_ranges)}:v=1:a=1[vout][aout]"

cmd = [
    'ffmpeg', '-y', '-i', video_path,
    '-filter_complex', filter_complex,
    '-map', '[vout]', '-map', '[aout]',
    '-c:v', 'libx264', '-preset', 'fast', '-crf', '23',
    '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart',
    output_video_path,
]
result = subprocess.run(cmd, capture_output=True, text=True)
if result.returncode != 0:
    summary = f"CUT_FILLERS_FAIL: {result.stderr[-1500:]}"
    print(summary)
    with open(output_video_path + '.log', 'w') as sf:
        sf.write(summary)
    sys.exit(1)

# Rebuild the SRT: drop filler/stutter words, shift every kept word's
# timestamps back by however much cut time preceded it.
new_lines = []
idx = 1
prev_new_end = 0.0
for i, w in enumerate(words):
    if i in filler_idx:
        continue
    cut_before = sum(min(hi, w['start']) - lo for lo, hi in merged if lo < w['start'])
    cut_before = max(0.0, cut_before)
    new_start = w['start'] - cut_before
    new_end = w['end'] - cut_before
    # EDGE_PAD can eat a sliver off the START of a kept word sitting right
    # next to a cut - the shift math above doesn't shrink that word's own
    # span for it, which can push it to overlap the previous kept word by a
    # few ms. Clamp instead of trying to model the sub-word overlap exactly.
    new_start = max(new_start, prev_new_end)
    if new_end <= new_start:
        continue
    new_lines.append(f"{idx}\n{fmt_ts(new_start)} --> {fmt_ts(new_end)}\n{w['text']}\n")
    idx += 1
    prev_new_end = new_end

with open(output_srt_path, 'w', encoding='utf-8') as f:
    f.write('\n'.join(new_lines))

summary = f"CUT_FILLERS_OK - {len(filler_idx)} word(s) cut, {len(merged)} range(s), {round(sum(h-l for l,h in merged),2)}s removed"
print(summary)
# n8n's Execute Command node can lose stdout from nested processes on Windows,
# so this script also writes its result to a result file next to its output.
with open(output_video_path + '.log', 'w') as sf:
    sf.write(summary)
