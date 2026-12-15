import sys
import os
import shutil

# Staging for manual TikTok posting: copies the
# already-rendered final clip + the shared caption .md into a dedicated
# folder BEFORE limpar-arquivos gets to run - that's the whole point, so
# limpar-arquivos can delete final_short_*.mp4 (and everything else) at end
# of episode without losing what still needs to be posted to TikTok by
# hand. Runs unconditionally on the scheduled path (parallel to
# escreve-md-tiktok, independent of whether upload-tiktok itself is
# disabled) - always stage, regardless of automated-upload state.

video_id = sys.argv[1]
clip_index = sys.argv[2]

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_ROOT = os.environ.get("CLIPS_TIKTOK_DIR") or os.path.join(BASE_DIR, "out", "tiktok")

src_video = os.path.join(BASE_DIR, f"final_short_{video_id}_{clip_index}.mp4")
src_captions = os.path.join(BASE_DIR, f"tiktok_captions_{video_id}.md")

out_dir = os.path.join(OUT_ROOT, video_id)
os.makedirs(out_dir, exist_ok=True)

dst_video = os.path.join(out_dir, f"clip_{clip_index}.mp4")
shutil.copy2(src_video, dst_video)

# Captions file accumulates all clips of this video as escreve-md-tiktok
# runs per clip - copy whatever's there now each time (idempotent,
# complete by the time the last clip runs).
dst_captions = os.path.join(out_dir, "legendas.md")
if os.path.exists(src_captions):
    shutil.copy2(src_captions, dst_captions)

summary = f"SAVE_CLIP_TIKTOK_OK - {dst_video}"
print(summary)
with open(os.path.join(BASE_DIR, f"stdout_salva-tiktok-agendar_{video_id}_{clip_index}.txt"), 'w') as sf:
    sf.write(summary)
