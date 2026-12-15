"""Downloads the third-party files the pipeline needs but this repository does
not redistribute: two face-detection models and the subtitle font.

    python download_assets.py

Files land next to the scripts (models) and in ./fonts (font). Re-running skips
files that already exist. Licenses of the downloaded files stay with their
authors:
  - YuNet (face_detection_yunet_2023mar.onnx): OpenCV Zoo, MIT license.
  - BlazeFace short range (blaze_face_short_range.tflite): Google MediaPipe,
    see the MediaPipe model card for its terms.
  - Poppins SemiBold: SIL Open Font License 1.1.
"""
import os
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = [
    ("https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
     os.path.join(HERE, "face_detection_yunet_2023mar.onnx")),
    ("https://storage.googleapis.com/mediapipe-models/face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite",
     os.path.join(HERE, "blaze_face_short_range.tflite")),
    ("https://github.com/google/fonts/raw/main/ofl/poppins/Poppins-SemiBold.ttf",
     os.path.join(HERE, "fonts", "Poppins-SemiBold.ttf")),
]


def main():
    for url, dest in ASSETS:
        if os.path.exists(dest) and os.path.getsize(dest) > 0:
            print(f"ok (already there): {os.path.relpath(dest, HERE)}")
            continue
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        print(f"downloading {os.path.basename(dest)} ...")
        tmp = dest + ".part"
        try:
            urllib.request.urlretrieve(url, tmp)
        except Exception as exc:  # noqa: BLE001
            print(f"FAILED {url}: {exc}", file=sys.stderr)
            return 1
        os.replace(tmp, dest)
    print("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
