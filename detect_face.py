#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Find where the speaking person's face is, over time, for a 9:16 crop.

Usage:  python detect_face.py VIDEO START_SECONDS END_SECONDS [IGNORED...]

Writes, next to VIDEO:
    positions_ID.json     timeline read by write_crop.py
    summary_ID.txt        one JSON line, identical to the last stdout line

Pipeline (details and reasoning for every constant are in docs/design-face-crop.md):
  1. sample the clip sparsely (a few frames per second, never every frame);
  2. detect faces (YuNet via OpenCV, MediaPipe BlazeFace as fallback);
  3. if several faces: pick the speaker from mouth-region motion, with
     hysteresis so the choice does not flip-flop;
  4. detect camera cuts of the source video (the window may jump there);
  5. per shot: median filter -> gap fill -> "camera operator" follower with
     dead zone and speed limit -> keyframe simplification;
  6. no face anywhere -> slow pan across the available range.
"""
import json
import math
import os
import sys


def fail(reason):
    print("DETECT_FACE_FAIL " + str(reason))
    sys.stdout.flush()
    sys.exit(1)


try:
    import numpy as np
    import cv2
except Exception as _exc:  # pragma: no cover - environment problem
    fail("cannot import numpy/opencv: %s" % _exc)


# --------------------------------------------------------------------------
# Constants. Rationale for each one is repeated in docs/design-face-crop.md.
# --------------------------------------------------------------------------
YUNET_NAME = "face_detection_yunet_2023mar.onnx"
BLAZE_NAME = "blaze_face_short_range.tflite"

# Detection runs on a copy at most this wide. YuNet finds faces down to ~10 px;
# at 960 px wide even a face that is 1/16 of a 4K frame is still ~60 px.
DET_MAX_W = 960

# Sampling. Speech-driven framing changes on a scale of seconds, so 4 Hz is
# ample. Above ~1080p every extra decoded frame is expensive, so use 2 Hz.
SAMPLE_HZ = 4.0
SAMPLE_HZ_BIG = 2.0
BIG_FRAME_PIXELS = 2.2e6
MAX_SAMPLES = 400            # bounds the cost for very long ranges

# YuNet: default score threshold is 0.9 (very strict). 0.75 keeps faces in dim
# studio light; stray detections are removed later by temporal support rules.
YUNET_SCORE = 0.75
YUNET_NMS = 0.3
YUNET_TOPK = 20
MP_SCORE = 0.6               # BlazeFace fallback, a bit stricter: it is noisier
MIN_FACE_W_FRAC = 0.02       # ignore "faces" narrower than 2% of frame width

# A detector "found something" only if faces appear in at least this many
# samples (and this fraction). Protects against a lone false positive turning
# a face-less video into a fixed crop.
MIN_FACE_SAMPLES = 3
MIN_FACE_SAMPLE_FRAC = 0.05

# Frame access: if the next sample is closer than this many frames, decode
# forward with grab(); otherwise seek (a seek costs about half a GOP).
SEEK_GAP_FRAMES = 90

# Speaker cue: mouth-region change between two frames MOTION_DT apart.
MOTION_DT = 0.10
MOUTH_W, MOUTH_H = 0.50, 0.28     # mouth box as fraction of face box
REF_W, REF_H = 0.50, 0.18         # brow/forehead reference box
REF_WEIGHT = 0.5                  # subtract this much of head/noise motion

# Speaker tracking.
MATCH_WIDTHS = 0.8     # same person if centres are within 0.8 face widths
ACT_WINDOW_S = 1.5     # activity = mean mouth motion over +-1.5 s
SWITCH_RATIO = 1.4     # challenger must be 40% more active ...
SWITCH_MARGIN = 0.2    # ... plus this many grey levels
MIN_DWELL_S = 2.0      # minimum time between speaker switches
LOSS_S = 1.5           # tracked speaker unseen this long -> allow re-pick

# Temporal filtering of the position signal.
MED_HALF_S = 0.5       # median window half width (seconds)
INTERP_MAX_S = 2.0     # gaps up to this are interpolated, longer are held

# Follower ("camera operator").
SIM_DT = 0.1
DEAD_FRAC = 0.06       # start moving only when off by >6% of crop width
STOP_FRAC = 0.015      # stop moving when within 1.5% of crop width
TAU_S = 0.6            # exponential smoothing time constant
VMAX_FRAC = 0.45       # speed limit, crop widths per second

# Camera-cut detection (source video cutting between camera angles).
CUT_THUMB = (32, 18)
CUT_CAND_MAD = 10.0    # thumbnail mean abs diff between samples: candidate
CUT_STEP_MIN = 9.0     # one-frame step must be at least this ...
CUT_DOM = 4.0          # ... and this many times the typical step
CUT_REFINE_MAX_FRAMES = 200
MIN_SHOT_S = 0.5       # ignore cuts closer together than this

RDP_TOL = 1.5          # keyframe simplification tolerance in pixels
MAX_KEYFRAMES = 400


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------
def log(msg):
    print(msg)
    sys.stdout.flush()


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def finite(v):
    try:
        return math.isfinite(float(v))
    except Exception:
        return False


def to_gray(img):
    if img is None:
        return None
    if img.ndim == 2:
        return img
    if img.shape[2] == 1:
        return img[:, :, 0]
    if img.shape[2] == 4:
        return cv2.cvtColor(img, cv2.COLOR_BGRA2GRAY)
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def to_bgr(img):
    if img.ndim == 2:
        return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    if img.shape[2] == 1:
        return cv2.cvtColor(img[:, :, 0], cv2.COLOR_GRAY2BGR)
    if img.shape[2] == 4:
        return cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
    return img


def shrink(frame):
    """Return a BGR copy no wider than DET_MAX_W."""
    frame = to_bgr(frame)
    h, w = frame.shape[:2]
    if w <= DET_MAX_W:
        return frame
    s = DET_MAX_W / float(w)
    return cv2.resize(frame, (max(1, int(round(w * s))), max(1, int(round(h * s)))),
                      interpolation=cv2.INTER_AREA)


# --------------------------------------------------------------------------
# Detectors. Both return a list of face dicts in coordinates of the image
# they were given:  x, y, w, h (box), mouth (x,y) or None, eye_y or None,
# score, plus normalised fx (centre x / width) and fw (width / width).
# --------------------------------------------------------------------------
def make_face(x, y, w, h, score, mouth, eye_y, img_w):
    return {
        "x": x, "y": y, "w": w, "h": h, "score": score,
        "mouth": mouth, "eye_y": eye_y,
        "fx": (x + w / 2.0) / float(img_w), "fw": w / float(img_w),
        "motion": None,
    }


class YuNet(object):
    def __init__(self, path):
        self.det = None
        creators = []
        if hasattr(cv2, "FaceDetectorYN") and hasattr(cv2.FaceDetectorYN, "create"):
            creators.append(cv2.FaceDetectorYN.create)
        if hasattr(cv2, "FaceDetectorYN_create"):
            creators.append(cv2.FaceDetectorYN_create)
        for create in creators:
            try:
                self.det = create(path, "", (320, 320), YUNET_SCORE, YUNET_NMS, YUNET_TOPK)
                return
            except Exception:
                pass
            try:  # some Windows builds cannot open non-ASCII paths: use a buffer
                with open(path, "rb") as fh:
                    buf = np.frombuffer(fh.read(), dtype=np.uint8)
                self.det = create("onnx", buf, np.zeros(0, dtype=np.uint8), (320, 320),
                                  YUNET_SCORE, YUNET_NMS, YUNET_TOPK)
                return
            except Exception:
                pass

    def ok(self):
        return self.det is not None

    def detect(self, img):
        h, w = img.shape[:2]
        self.det.setInputSize((w, h))
        _, rows = self.det.detect(img)
        faces = []
        if rows is None:
            return faces
        for r in rows:
            r = [float(v) for v in r]
            if len(r) < 15:
                continue
            x, y, fw, fh, score = r[0], r[1], r[2], r[3], r[14]
            if not all(math.isfinite(v) for v in (x, y, fw, fh, score)):
                continue
            if fw <= 1 or fh <= 1 or fw < MIN_FACE_W_FRAC * w or score < YUNET_SCORE:
                continue
            mouth = ((r[10] + r[12]) / 2.0, (r[11] + r[13]) / 2.0)
            eye_y = (r[5] + r[7]) / 2.0
            # landmarks far outside the box would be garbage: drop them
            if not (x - 0.5 * fw <= mouth[0] <= x + 1.5 * fw and y <= mouth[1] <= y + 1.5 * fh):
                mouth = None
            if not (y - 0.5 * fh <= eye_y <= y + 1.5 * fh):
                eye_y = None
            faces.append(make_face(x, y, fw, fh, score, mouth, eye_y, w))
        return faces


class MPDetector(object):
    """MediaPipe Tasks FaceDetector, imported lazily; never raises."""

    def __init__(self, path):
        self.det = None
        self.mp = None
        try:
            import mediapipe as mp
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision
            with open(path, "rb") as fh:
                buf = fh.read()
            options = vision.FaceDetectorOptions(
                base_options=mp_python.BaseOptions(model_asset_buffer=buf),
                running_mode=vision.RunningMode.IMAGE,
                min_detection_confidence=MP_SCORE)
            self.det = vision.FaceDetector.create_from_options(options)
            self.mp = mp
        except Exception as exc:
            log("mediapipe fallback unavailable: %s" % exc)
            self.det = None

    def ok(self):
        return self.det is not None

    def detect(self, img):
        h, w = img.shape[:2]
        rgb = np.ascontiguousarray(cv2.cvtColor(to_bgr(img), cv2.COLOR_BGR2RGB))
        mp_img = self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb)
        res = self.det.detect(mp_img)
        faces = []
        for d in (res.detections or []):
            bb = d.bounding_box
            x, y, fw, fh = float(bb.origin_x), float(bb.origin_y), float(bb.width), float(bb.height)
            score = float(d.categories[0].score) if d.categories else MP_SCORE
            if not all(math.isfinite(v) for v in (x, y, fw, fh)):
                continue
            if fw <= 1 or fh <= 1 or fw < MIN_FACE_W_FRAC * w:
                continue
            mouth = eye_y = None
            try:
                kps = d.keypoints
                if kps and len(kps) >= 4:
                    mouth = (float(kps[3].x) * w, float(kps[3].y) * h)
                    eye_y = (float(kps[0].y) + float(kps[1].y)) / 2.0 * h
            except Exception:
                mouth = eye_y = None
            faces.append(make_face(x, y, fw, fh, score, mouth, eye_y, w))
        return faces

    def close(self):
        try:
            if self.det is not None:
                self.det.close()
        except Exception:
            pass


# --------------------------------------------------------------------------
# Speaker cue: mouth motion
# --------------------------------------------------------------------------
def region_diff(ga, gb, cx, cy, rw, rh):
    h, w = ga.shape[:2]
    x0 = int(max(0, round(cx - rw / 2.0)))
    x1 = int(min(w, round(cx + rw / 2.0)))
    y0 = int(max(0, round(cy - rh / 2.0)))
    y1 = int(min(h, round(cy + rh / 2.0)))
    if x1 - x0 < 2 or y1 - y0 < 2:
        return None
    return float(np.mean(np.abs(ga[y0:y1, x0:x1] - gb[y0:y1, x0:x1])))


def add_motion(faces, gray_a, gray_b):
    """Fill face['motion'] using two frames MOTION_DT apart (same size)."""
    if gray_a.shape != gray_b.shape:
        return
    ga = cv2.GaussianBlur(gray_a, (5, 5), 0).astype(np.float32)
    gb = cv2.GaussianBlur(gray_b, (5, 5), 0).astype(np.float32)
    for f in faces:
        if f["mouth"] is not None:
            mx, my = f["mouth"]
        else:
            mx, my = f["x"] + f["w"] / 2.0, f["y"] + 0.78 * f["h"]
        m = region_diff(ga, gb, mx, my, MOUTH_W * f["w"], MOUTH_H * f["h"])
        if m is None:
            continue
        ref = region_diff(ga, gb, f["x"] + f["w"] / 2.0, f["y"] + 0.25 * f["h"],
                          REF_W * f["w"], REF_H * f["h"])
        if ref is not None:
            m = m - REF_WEIGHT * ref
        f["motion"] = max(0.0, m)


# --------------------------------------------------------------------------
# Frame access
# --------------------------------------------------------------------------
def read_frame_at(cap, idx, cur):
    """Read frame number idx. cur = index of the next frame the capture would
    return (or None if unknown). Returns (frame or None, new cur or None)."""
    try:
        if cur is None or idx < cur or idx - cur > SEEK_GAP_FRAMES:
            cap.set(cv2.CAP_PROP_POS_FRAMES, float(idx))
        else:
            for _ in range(idx - cur):
                if not cap.grab():
                    return None, None
        ok, frame = cap.read()
    except Exception:
        return None, None
    if not ok or frame is None or frame.size == 0:
        return None, None
    return frame, idx + 1


def collect(cap, idx_list, fps, detect):
    """Run detection on the frames in idx_list. detect may be None."""
    samples = []
    cur = None
    gap = max(1, int(round(MOTION_DT * fps)))
    for idx in idx_list:
        frame, cur = read_frame_at(cap, idx, cur)
        if frame is None:
            continue
        H, W = frame.shape[:2]
        small = shrink(frame)
        sw = small.shape[1]
        faces = []
        if detect is not None:
            try:
                faces = detect(small)
            except Exception as exc:
                log("detector error on frame %d: %s" % (idx, exc))
                faces = []
        gray = to_gray(small)
        thumb = cv2.resize(gray, CUT_THUMB, interpolation=cv2.INTER_AREA).astype(np.float32)
        if len(faces) >= 2:
            fb, cur2 = read_frame_at(cap, idx + gap, cur)
            if fb is not None:
                cur = cur2
                try:
                    sb = shrink(fb)
                    if sb.shape[1] == sw:
                        add_motion(faces, gray, to_gray(sb))
                except Exception as exc:
                    log("motion error on frame %d: %s" % (idx, exc))
            else:
                cur = None
        samples.append({"idx": idx, "t": idx / fps, "W": W, "H": H,
                        "thumb": thumb, "faces": faces})
    return samples


def has_faces(samples):
    if not samples:
        return False
    n = sum(1 for s in samples if s["faces"])
    return n >= max(MIN_FACE_SAMPLES, int(math.ceil(MIN_FACE_SAMPLE_FRAC * len(samples))))


# --------------------------------------------------------------------------
# Camera cuts of the source video
# --------------------------------------------------------------------------
def refine_cut(cap, a, b, fps):
    """Look at every frame between samples a and b; return the index of the
    first frame after an abrupt single-step change, or None if there is none
    (fast motion or a pan changes many steps, a cut changes exactly one)."""
    n = b["idx"] - a["idx"]
    if n < 1:
        return None
    if n > CUT_REFINE_MAX_FRAMES:
        return b["idx"]
    thumbs = []
    cur = None
    for k in range(n + 1):
        fr, cur = read_frame_at(cap, a["idx"] + k, cur)
        if fr is None:
            return None
        g = to_gray(to_bgr(fr))
        thumbs.append(cv2.resize(g, CUT_THUMB, interpolation=cv2.INTER_AREA).astype(np.float32))
    steps = [float(np.mean(np.abs(thumbs[k] - thumbs[k - 1]))) for k in range(1, len(thumbs))]
    kmax = int(np.argmax(steps))
    dmax = steps[kmax]
    others = steps[:kmax] + steps[kmax + 1:]
    typical = float(np.median(others)) if others else 0.0
    if dmax >= CUT_STEP_MIN and dmax >= CUT_DOM * max(typical, 1.0):
        return a["idx"] + kmax + 1
    return None


def find_cuts(cap, samples, fps, start):
    """Return list of (sample_index_of_first_sample_in_new_shot, abs_time)."""
    cuts = []
    last_t = start
    for i in range(1, len(samples)):
        a, b = samples[i - 1], samples[i]
        mad = float(np.mean(np.abs(a["thumb"] - b["thumb"])))
        if mad < CUT_CAND_MAD:
            continue
        try:
            idx = refine_cut(cap, a, b, fps)
        except Exception:
            idx = None
        if idx is None:
            continue
        t_cut = idx / fps
        if t_cut - last_t < MIN_SHOT_S:
            continue
        cuts.append((i, t_cut))
        last_t = t_cut
    return cuts


# --------------------------------------------------------------------------
# Speaker selection inside one shot
# --------------------------------------------------------------------------
def same_person(fa, fb):
    return abs(fa["fx"] - fb["fx"]) <= MATCH_WIDTHS * max(fa["fw"], fb["fw"])


def choose_speakers(shot, interval):
    """Return one normalised x (face centre / frame width) or None per sample."""
    n = len(shot)
    win = max(1, int(round(ACT_WINDOW_S / interval)))
    loss_samples = max(1, int(round(LOSS_S / interval)))

    def activity(i, face):
        total, cnt = 0.0, 0
        for j in range(max(0, i - win), min(n, i + win + 1)):
            for g in shot[j]["faces"]:
                if g["motion"] is not None and same_person(face, g):
                    total += g["motion"]
                    cnt += 1
        return total / cnt if cnt else 0.0

    obs = []
    cur_fx = None
    absent = 0
    last_switch = -1e9
    for i, s in enumerate(shot):
        faces = s["faces"]
        if not faces:
            if cur_fx is not None:
                absent += 1
            obs.append(None)
            continue
        acts = [activity(i, f) for f in faces]
        order_key = lambda k: (acts[k], faces[k]["fw"], -abs(faces[k]["fx"] - 0.5))

        cur_k = None
        if cur_fx is not None:
            best_d = None
            for k, f in enumerate(faces):
                d = abs(f["fx"] - cur_fx)
                if d <= MATCH_WIDTHS * f["fw"] and (best_d is None or d < best_d):
                    best_d, cur_k = d, k
        if cur_k is None:
            if cur_fx is None or absent >= loss_samples:
                cur_k = max(range(len(faces)), key=order_key)
                last_switch = s["t"]
                absent = 0
            else:
                absent += 1
                obs.append(None)
                continue
        else:
            absent = 0
            best_k = max(range(len(faces)), key=order_key)
            if (best_k != cur_k and acts[best_k] > acts[cur_k] * SWITCH_RATIO + SWITCH_MARGIN
                    and s["t"] - last_switch >= MIN_DWELL_S):
                cur_k = best_k
                last_switch = s["t"]
        cur_fx = faces[cur_k]["fx"]
        obs.append(cur_fx)
    return obs


# --------------------------------------------------------------------------
# Signal processing
# --------------------------------------------------------------------------
def median_filter(vals, half):
    out = []
    n = len(vals)
    for i in range(n):
        w = [v for v in vals[max(0, i - half):i + half + 1] if v is not None]
        out.append(float(np.median(w)) if w else None)
    return out


def fill_gaps(times, vals):
    """None -> value. Short gaps are interpolated, long ones held, edges
    extended. Returns None if there is no valid value at all."""
    valid = [i for i, v in enumerate(vals) if v is not None]
    if not valid:
        return None
    out = list(vals)
    for i in range(valid[0]):
        out[i] = vals[valid[0]]
    for i in range(valid[-1] + 1, len(vals)):
        out[i] = vals[valid[-1]]
    for a, b in zip(valid, valid[1:]):
        if b - a <= 1:
            continue
        short = (times[b] - times[a]) <= INTERP_MAX_S
        for i in range(a + 1, b):
            if short and times[b] > times[a]:
                f = (times[i] - times[a]) / (times[b] - times[a])
                out[i] = vals[a] + f * (vals[b] - vals[a])
            else:
                out[i] = vals[a]
    return out


def follow(times, xs, t0, t1, crop_w, max_x):
    """Camera-operator model: ignore small errors, otherwise glide towards the
    target with exponential smoothing and a speed limit."""
    dead = DEAD_FRAC * crop_w
    stop = STOP_FRAC * crop_w
    vmax = VMAX_FRAC * crop_w
    steps = max(1, int(math.ceil((t1 - t0) / SIM_DT)))
    dt = (t1 - t0) / steps if steps else 0.0
    x = float(np.interp(t0, times, xs))
    engaged = False
    out = [(t0, x)]
    for k in range(1, steps + 1):
        t = t0 + k * dt
        tgt = float(np.interp(t, times, xs))
        err = tgt - x
        if not engaged and abs(err) > dead:
            engaged = True
        if engaged:
            alpha = 1.0 - math.exp(-dt / TAU_S)
            mv = clamp(err * alpha, -vmax * dt, vmax * dt)
            x += mv
            if abs(tgt - x) < stop:
                engaged = False
        x = clamp(x, 0.0, float(max_x))
        out.append((t, x))
    return out


def rdp(points, tol):
    """Ramer-Douglas-Peucker using vertical error (right for x(t) curves)."""
    n = len(points)
    if n < 3:
        return list(points)
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        a, b = stack.pop()
        ta, xa = points[a]
        tb, xb = points[b]
        best, bd = -1, -1.0
        for i in range(a + 1, b):
            t, x = points[i]
            xi = xa + (xb - xa) * (t - ta) / (tb - ta) if tb > ta else xa
            d = abs(x - xi)
            if d > bd:
                bd, best = d, i
        if best >= 0 and bd > tol:
            keep[best] = True
            stack.append((a, best))
            stack.append((best, b))
    return [p for p, k in zip(points, keep) if k]


def build_keyframes(samples, cuts, start, dur, interval, frame_w, crop_w, max_x):
    """Return keyframes [(t_rel, x)] for the whole clip."""
    cut_idx = [i for i, _ in cuts]
    bounds = [0] + cut_idx + [len(samples)]
    starts = [0.0] + [max(0.0, ct - start) for _, ct in cuts]
    ends = starts[1:] + [dur]
    half = max(1, int(round(MED_HALF_S / interval)))

    shot_data = []
    for k in range(len(bounds) - 1):
        shot = samples[bounds[k]:bounds[k + 1]]
        ts = [max(0.0, s["t"] - start) for s in shot]
        fx = choose_speakers(shot, interval) if shot else []
        xs = [None if v is None else clamp(v * frame_w - crop_w / 2.0, 0.0, max_x) for v in fx]
        xs = median_filter(xs, half)
        xs = fill_gaps(ts, xs) if xs else None
        shot_data.append((ts, xs))

    first_valid = None
    for ts, xs in shot_data:
        if xs:
            first_valid = xs[0]
            break
    if first_valid is None:
        first_valid = max_x / 2.0

    kfs = []
    last_x = None
    for k, (ts, xs) in enumerate(shot_data):
        t0 = starts[k]
        t1 = ends[k]
        if k < len(shot_data) - 1:
            t1 -= 0.001          # leave room for the one-millisecond jump
        if t1 <= t0:
            t1 = t0 + 0.001
        if not xs:
            const = last_x if last_x is not None else first_valid
            ts, xs = [t0, t1], [const, const]
        pts = follow(ts, xs, t0, t1, crop_w, max_x)
        last_x = pts[-1][1]
        kfs.extend(rdp(pts, RDP_TOL))

    tol = RDP_TOL
    guard = 0
    while len(kfs) > MAX_KEYFRAMES and guard < 40:
        tol *= 1.6
        kfs = rdp(kfs, tol)
        guard += 1
    return [(round(t, 4), round(clamp(x, 0.0, float(max_x)), 1)) for t, x in kfs]


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------
def parse_args(argv):
    if len(argv) < 4:
        fail("usage: detect_face.py VIDEO START_SECONDS END_SECONDS [IGNORED...]")
    video = argv[1]
    try:
        start = float(argv[2])
        end = float(argv[3])
    except ValueError:
        fail("START_SECONDS and END_SECONDS must be numbers")
    if not (finite(start) and finite(end)) or start < 0 or end <= start:
        fail("invalid time range %s..%s" % (argv[2], argv[3]))
    return video, start, end


def write_atomic(path, text):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    os.replace(tmp, path)


def main():
    video, start, end = parse_args(sys.argv)
    here = os.path.dirname(os.path.abspath(__file__))
    yunet_path = os.path.join(here, YUNET_NAME)
    blaze_path = os.path.join(here, BLAZE_NAME)
    for name, path in ((YUNET_NAME, yunet_path), (BLAZE_NAME, blaze_path)):
        if not os.path.isfile(path):
            fail("missing model file: " + name)

    if not os.path.isfile(video):
        fail("cannot open video: " + video)
    cap = cv2.VideoCapture(video)
    if cap is None or not cap.isOpened():
        fail("cannot open video: " + video)

    fps = cap.get(cv2.CAP_PROP_FPS)
    if not finite(fps) or fps <= 0 or fps > 240:
        fps = 30.0
    nframes = cap.get(cv2.CAP_PROP_FRAME_COUNT)
    nframes = int(nframes) if finite(nframes) and nframes > 0 else 0
    pw = cap.get(cv2.CAP_PROP_FRAME_WIDTH)
    ph = cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
    big = finite(pw) and finite(ph) and pw * ph > BIG_FRAME_PIXELS

    end_s = end
    if nframes:
        end_s = min(end, nframes / fps)
    interval = 1.0 / (SAMPLE_HZ_BIG if big else SAMPLE_HZ)
    interval = max(interval, (end_s - start) / MAX_SAMPLES)
    idx_list = []
    t = start
    while t < end_s - 1e-9:
        idx = int(round(t * fps))
        if nframes:
            idx = min(idx, nframes - 1)
        if not idx_list or idx > idx_list[-1]:
            idx_list.append(idx)
        t += interval
    last_idx = int(round(end_s * fps)) - 1
    if nframes:
        last_idx = min(last_idx, nframes - 1)
    if idx_list and last_idx > idx_list[-1] + 1:
        idx_list.append(last_idx)
    if not idx_list:
        fail("no readable frames in range %.3f..%.3f" % (start, end))

    log("sampling %d frames from %.2fs to %.2fs (fps %.3f)" % (len(idx_list), start, end_s, fps))

    detector_used = "none"
    samples = []
    try:
        yn = YuNet(yunet_path)
        if yn.ok():
            samples = collect(cap, idx_list, fps, yn.detect)
            if has_faces(samples):
                detector_used = "yunet"
        else:
            log("YuNet could not be created; trying fallback")
            samples = collect(cap, idx_list, fps, None)
        if not samples:
            fail("no readable frames in range %.3f..%.3f" % (start, end))
        if detector_used == "none":
            mpd = MPDetector(blaze_path)
            if mpd.ok():
                try:
                    samples2 = collect(cap, idx_list, fps, mpd.detect)
                    if has_faces(samples2):
                        samples = samples2
                        detector_used = "mediapipe"
                finally:
                    mpd.close()
    except SystemExit:
        raise
    except Exception as exc:
        log("detection error: %s" % exc)
        if not samples:
            fail("no readable frames: %s" % exc)

    frame_w, frame_h = samples[0]["W"], samples[0]["H"]
    crop_w = int(frame_h * 9 / 16)
    crop_w = max(2, min(crop_w, frame_w))
    max_x = max(0, frame_w - crop_w)
    dur = end - start

    cuts = []
    used_kb = detector_used == "none"
    if used_kb:
        log("no face found: using slow pan")
        keyframes = [(0.0, 0.0), (round(dur, 4), float(max_x))]
    else:
        try:
            cuts = find_cuts(cap, samples, fps, start)
        except Exception as exc:
            log("cut detection error: %s" % exc)
            cuts = []
        log("detector %s, %d cut(s)" % (detector_used, len(cuts)))
        keyframes = build_keyframes(samples, cuts, start, dur, interval, frame_w, crop_w, max_x)
    cap.release()

    out_dir = os.path.dirname(os.path.abspath(video))
    name = os.path.splitext(os.path.basename(video))[0]
    # The workflow names its input video_<id>.mp4 and looks for positions_<id>.json
    # and summary_<id>.txt, so the "video_" prefix is not part of the output name.
    if name.startswith("video_"):
        name = name[len("video_"):]
    positions_file = os.path.join(out_dir, "positions_%s.json" % name)
    summary_file = os.path.join(out_dir, "summary_%s.txt" % name)

    positions = {
        "version": 1,
        "clip_start": start,
        "clip_end": end,
        "frame_w": int(frame_w),
        "frame_h": int(frame_h),
        "fps": float(fps),
        "crop_w": int(crop_w),
        "used_ken_burns": bool(used_kb),
        "detector": detector_used,
        "cuts": [round(ct - start, 4) for _, ct in cuts],
        "keyframes": [[t, x] for t, x in keyframes],
    }
    write_atomic(positions_file, json.dumps(positions, indent=1) + "\n")

    summary = {
        "positions_file": positions_file,
        "crop_w": int(crop_w),
        "frame_w": int(frame_w),
        "frame_h": int(frame_h),
        "fps": float(fps),
        "used_ken_burns": bool(used_kb),
        "detector": detector_used,
        "samples": len(samples),
        "face_samples": sum(1 for s in samples if s["faces"]),
        "cuts": len(cuts),
        "keyframes": len(keyframes),
    }
    line = json.dumps(summary)
    write_atomic(summary_file, line + "\n")
    print(line)
    sys.stdout.flush()


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:  # last-resort guard: never a bare traceback
        fail("unexpected error: %r" % (exc,))
