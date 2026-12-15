import sys
import os
import base64
import datetime

video_id = sys.argv[1]
clip_index = sys.argv[2]
title_b64 = sys.argv[3]
caption_b64 = sys.argv[4]
publish_at = sys.argv[5] if len(sys.argv) > 5 else ""

title = base64.b64decode(title_b64).decode("utf-8") if title_b64 else ""
caption = base64.b64decode(caption_b64).decode("utf-8") if caption_b64 else ""


def to_local_display(iso_utc):
    # publish_at is the SAME value used for the YouTube schedule, so this is
    # also the time to match when posting on TikTok by hand. Shown in the
    # time zone of the machine that runs this script.
    if not iso_utc:
        return ""
    try:
        dt_utc = datetime.datetime.fromisoformat(iso_utc.replace("Z", "+00:00"))
        return dt_utc.astimezone().strftime("%Y-%m-%d %H:%M %Z")
    except ValueError:
        return iso_utc  # fallback - keep the info even if parsing ever fails

md_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"tiktok_captions_{video_id}.md")

is_new = not os.path.exists(md_path)
with open(md_path, "a", encoding="utf-8") as f:
    if is_new:
        f.write(f"# TikTok captions to paste by hand (video {video_id})\n\n")
        f.write(f"Generated {datetime.datetime.now().isoformat(timespec='seconds')}\n\n")
        f.write(
            "The TikTok inbox/draft API does not accept a caption or hashtags, so "
            "paste the text below when you review and post each clip.\n\n---\n\n"
        )
    f.write(f"## Clip {clip_index} - {title}\n\n")
    if publish_at:
        f.write(f"*(same time as the YouTube schedule: post on TikTok at {to_local_display(publish_at)})*\n\n")
    f.write("```\n")
    f.write(caption + "\n")
    f.write("```\n\n---\n\n")

summary_line = f"MD_OK - {md_path}"
print(summary_line)
# n8n's Execute Command node can lose stdout from nested processes on Windows,
# so this script also writes its result to a result file next to its output.
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), f"stdout_escreve-md-tiktok_{video_id}_{clip_index}.txt"), 'w') as sf:
    sf.write(summary_line)
