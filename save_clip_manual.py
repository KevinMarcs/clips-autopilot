import sys
import os
import shutil
import base64
import json

# Manual-trigger output. Runs started from "Trigger Video Especifico" never
# auto-publish: mixing the on-demand clipper into the daily upload/schedule
# machinery would be a source of mess.
# This script is the manual branch's terminal step: copy the already-
# rendered final clip + a metadata sidecar into a dedicated folder, no
# upload/schedule nodes touched at all.
#
# metaB64 is base64(JSON) - same trick already used for tiktokCaptionB64/
# tiktokTitleB64 in monta-legenda-tiktok, avoids shell-quoting free text
# (titles/hooks can contain quotes) through n8n's Execute Command node.

video_id = sys.argv[1]
clip_index = sys.argv[2]
meta_b64 = sys.argv[3]

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_ROOT = os.environ.get("CLIPS_READY_DIR") or os.path.join(BASE_DIR, "out", "ready")

meta = json.loads(base64.b64decode(meta_b64).decode('utf-8'))

src_video = os.path.join(BASE_DIR, f"final_short_{video_id}_{clip_index}.mp4")
out_dir = os.path.join(OUT_ROOT, video_id)
os.makedirs(out_dir, exist_ok=True)

dst_video = os.path.join(out_dir, f"clip_{clip_index}.mp4")
dst_meta = os.path.join(out_dir, f"clip_{clip_index}.json")

shutil.copy2(src_video, dst_video)
with open(dst_meta, 'w', encoding='utf-8') as f:
    json.dump(meta, f, indent=2, ensure_ascii=False)

summary = f"SAVE_CLIP_MANUAL_OK - {dst_video}"
print(summary)
# n8n's Execute Command node can lose stdout from nested processes on Windows,
# so this script also writes its result to a result file next to its output.
with open(os.path.join(BASE_DIR, f"stdout_salva-clipe-manual_{video_id}_{clip_index}.txt"), 'w') as sf:
    sf.write(summary)
