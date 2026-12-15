"""End-to-end smoke test of the parts that need no API key.

Generates a synthetic 16:9 video with ffmpeg (a test pattern plus a sine tone),
then runs the real scripts on it: face tracking (the no-face fallback path,
because the synthetic video has no face), crop-script writing, vertical cut,
subtitle styling and burning, filler passthrough, and audio-piece extraction.

    python download_assets.py        # once
    python tests/smoke_test.py

Needs ffmpeg on PATH and the packages in requirements.txt. It does not call any
network service and reads no credentials. Exit code 0 means every step passed.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable


def run(cmd, cwd):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        print("COMMAND FAILED:", " ".join(map(str, cmd)))
        print(r.stdout[-1500:])
        print(r.stderr[-1500:])
        sys.exit(1)
    return r


def check(cond, msg):
    if not cond:
        print("FAIL:", msg)
        sys.exit(1)
    print("ok  :", msg)


def probe(path):
    r = run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,duration",
             "-of", "json", path], ROOT)
    return json.loads(r.stdout)["streams"]


def main():
    for need in ("face_detection_yunet_2023mar.onnx", "blaze_face_short_range.tflite",
                 os.path.join("fonts", "Poppins-SemiBold.ttf")):
        if not os.path.exists(os.path.join(ROOT, need)):
            print(f"missing {need}: run `python download_assets.py` first")
            return 2
    tmp = tempfile.mkdtemp(prefix="clips_smoke_")
    try:
        video = os.path.join(tmp, "video_test.mp4")
        run(["ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=25:duration=24",
             "-f", "lavfi", "-i", "sine=frequency=440:duration=24",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", video], tmp)
        check(os.path.exists(video), "synthetic test video generated")

        # 1. face tracking (no face in the synthetic video -> fallback pan)
        r = run([PY, os.path.join(ROOT, "detect_face.py"), video, "2", "14"], tmp)
        summary = json.loads(r.stdout.strip().splitlines()[-1])
        check(summary["crop_w"] == int(720 * 9 / 16), "detect_face: crop width is 9:16 of frame height")
        check(summary["used_ken_burns"] is True, "detect_face: no-face fallback pan used")
        positions = os.path.join(tmp, "positions_test.json")
        check(os.path.exists(positions), "detect_face: positions file written")

        # 2. crop filter script
        crop_txt = os.path.join(tmp, "crop_test_1.txt")
        run([PY, os.path.join(ROOT, "write_crop.py"), positions, crop_txt], tmp)
        check(os.path.exists(crop_txt) and os.path.exists(crop_txt.replace(".txt", ".pieces.json")),
              "write_crop: filter script and pieces sidecar written")

        # 3. vertical cut
        short = os.path.join(tmp, "short_test_clip1.mp4")
        run([PY, os.path.join(ROOT, "corta_video.py"), video, crop_txt,
             crop_txt.replace(".txt", ".pieces.json"), short], tmp)
        streams = probe(short)
        v = [s for s in streams if s["codec_type"] == "video"][0]
        check((v["width"], v["height"]) == (1080, 1920), "corta_video: output is 1080x1920")
        check(any(s["codec_type"] == "audio" for s in streams), "corta_video: output has audio")
        dur = float(v["duration"])
        check(11.0 <= dur <= 13.0, f"corta_video: clip length matches 2..14 s window ({dur:.1f}s)")
        listing = run([PY, os.path.join(ROOT, "wf_helper.py"), "list", os.path.join(tmp, "short_test_*.mp4")], tmp)
        check(listing.stdout.strip().endswith("short_test_clip1.mp4"), "wf_helper list: prints absolute paths")

        # 4. audio pieces for subtitles
        wav = os.path.join(tmp, "clip_audio_test_1.wav")
        run([PY, os.path.join(ROOT, "extract_audio_pieces.py"), video, "2", "14", "", "", wav], tmp)
        check(os.path.exists(wav), "extract_audio_pieces: wav written")

        # 5. subtitles: hand-written srt -> ass -> styled -> burned in
        srt = os.path.join(tmp, "clip_audio_test_1.srt")
        with open(srt, "w", encoding="utf-8") as f:
            f.write("1\n00:00:00,000 --> 00:00:01,500\nHello\n\n2\n00:00:01,500 --> 00:00:03,000\nworld\n\n")
        ass = os.path.join(tmp, "clip_audio_test_1.ass")
        run(["ffmpeg", "-y", "-i", srt, ass], tmp)
        run([PY, os.path.join(ROOT, "fix_ass.py"), ass, "TEST COVER"], tmp)
        fonts = os.path.join(ROOT, "fonts").replace("\\", "/").replace(":", r"\:")
        final = os.path.join(tmp, "final_short_test_1.mp4")
        run(["ffmpeg", "-y", "-i", short, "-vf",
             f"ass=filename='clip_audio_test_1.ass':fontsdir='{fonts}'", "-c:a", "copy", final], tmp)
        check(os.path.getsize(final) > 1000, "fix_ass + ffmpeg: subtitles burned into the clip")

        # 6. filler cutter in passthrough mode (the filler list ships empty)
        out_v, out_s = os.path.join(tmp, "nofiller.mp4"), os.path.join(tmp, "nofiller.srt")
        run([PY, os.path.join(ROOT, "cut_fillers.py"), short, srt, out_v, out_s], tmp)
        check(os.path.exists(out_v) and os.path.exists(out_s), "cut_fillers: passthrough outputs written")
        print("\nALL SMOKE CHECKS PASSED")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
