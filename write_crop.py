#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Turn a positions file into an ffmpeg filtergraph script.

Usage:  python write_crop.py POSITIONS_JSON OUTPUT_TXT

Writes OUTPUT_TXT (single filter chain, input [0:v], output [vout]) and a
sidecar next to it (extension replaced by .pieces.json) listing the audio
pieces [[abs_start, duration], ...] that match the produced video.

The moving crop is one crop filter whose x is an expression of t. The
timeline is a piecewise-linear function; it is encoded as a balanced binary
tree of if(lt(t,B),left,right), so expression depth stays ~log2(N) and no
external file or sendcmd is needed.
"""
import json
import math
import os
import sys

OUT_W, OUT_H = 1080, 1920
MAX_KEYFRAMES = 400          # tree depth ~9, script ~20 KB at most
FLAT_EPS = 0.05              # slopes smaller than this many px total are flat


def fail(reason):
    print("CROP_FILE_FAIL " + str(reason))
    sys.stdout.flush()
    sys.exit(1)


def finite(v):
    try:
        return math.isfinite(float(v))
    except Exception:
        return False


def fmt(v, places=4):
    s = ("%." + str(places) + "f") % v
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    if s in ("-0", ""):
        s = "0"
    return s


def rdp(points, tol):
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


def clean_keyframes(raw, max_x):
    """Validate, sort, make times strictly increasing, clamp x, decimate."""
    pts = []
    if isinstance(raw, list):
        for item in raw:
            try:
                t, x = float(item[0]), float(item[1])
            except Exception:
                continue
            if finite(t) and finite(x):
                pts.append((max(0.0, t), min(max(x, 0.0), float(max_x))))
    pts.sort(key=lambda p: p[0])
    out = []
    for t, x in pts:
        if out and t - out[-1][0] < 0.0005:
            out[-1] = (out[-1][0], x)       # same instant: the later value wins
        else:
            out.append((t, x))
    if not out:
        return [(0.0, max_x / 2.0)]
    if out[0][0] > 0.0:
        out.insert(0, (0.0, out[0][1]))     # hold the first value from t=0
    tol = 1.0
    guard = 0
    while len(out) > MAX_KEYFRAMES and guard < 40:
        tol *= 1.6
        out = rdp(out, tol)
        guard += 1
    if len(out) > MAX_KEYFRAMES:            # pathological: uniform subsample
        step = int(math.ceil(len(out) / float(MAX_KEYFRAMES)))
        out = out[::step] + ([out[-1]] if (len(out) - 1) % step else [])
    return out


def leaf(kfs, i):
    t0, x0 = kfs[i]
    if i == len(kfs) - 1:
        return fmt(x0, 2)
    t1, x1 = kfs[i + 1]
    if abs(x1 - x0) < FLAT_EPS or t1 <= t0:
        return fmt(x0, 2)
    slope = (x1 - x0) / (t1 - t0)
    s = fmt(slope, 5)
    if s.startswith("-"):
        s = "(" + s + ")"
    return "%s+%s*(t-%s)" % (fmt(x0, 2), s, fmt(t0, 4))


def build_tree(leaves, bounds, lo, hi):
    """leaves[j] is active for t >= bounds[j]; balanced if() tree."""
    if lo == hi:
        return leaves[lo]
    mid = (lo + hi + 1) // 2
    return "if(lt(t,%s),%s,%s)" % (fmt(bounds[mid], 4),
                                   build_tree(leaves, bounds, lo, mid - 1),
                                   build_tree(leaves, bounds, mid, hi))


def main():
    if len(sys.argv) < 3:
        fail("usage: write_crop.py POSITIONS_JSON OUTPUT_TXT")
    pos_path, out_path = sys.argv[1], sys.argv[2]
    try:
        with open(pos_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception as exc:
        fail("cannot read positions file: %s" % exc)
    if not isinstance(data, dict):
        fail("positions file is not a JSON object")

    try:
        start = float(data["clip_start"])
        end = float(data["clip_end"])
        frame_w = int(data["frame_w"])
        frame_h = int(data["frame_h"])
    except Exception as exc:
        fail("positions file lacks a required field: %s" % exc)
    if not (finite(start) and finite(end)) or start < 0 or end <= start:
        fail("invalid clip range %r..%r" % (start, end))
    if frame_w < 2 or frame_h < 2:
        fail("invalid frame size %dx%d" % (frame_w, frame_h))

    crop_w = data.get("crop_w")
    if not finite(crop_w) or int(crop_w) < 2:
        crop_w = int(frame_h * 9 / 16)
    crop_w = min(int(crop_w), frame_w)
    cw = crop_w - (crop_w % 2)            # even sizes: safe for 4:2:0 chroma
    cw = max(2, cw)
    ch = frame_h - (frame_h % 2)
    max_x = max(0, frame_w - cw)

    kfs = clean_keyframes(data.get("keyframes"), max_x)
    leaves = [leaf(kfs, i) for i in range(len(kfs))]
    bounds = [t for t, _ in kfs]
    tree = build_tree(leaves, bounds, 0, len(kfs) - 1)
    # Belt and braces clamp: crop would reject a window outside the frame.
    xexpr = "min(max(%s,0),%d)" % (tree, max_x)

    chain = ("[0:v]trim=start=%s:end=%s,setpts=PTS-STARTPTS,"
             "crop=w=%d:h=%d:x='%s':y=0,"
             "scale=%d:%d:flags=lanczos,setsar=1[vout]"
             % (fmt(start, 4), fmt(end, 4), cw, ch, xexpr, OUT_W, OUT_H))

    out_dir = os.path.dirname(os.path.abspath(out_path))
    try:
        os.makedirs(out_dir, exist_ok=True)
        with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(chain + "\n")
        base, _ext = os.path.splitext(out_path)
        pieces_path = base + ".pieces.json"
        pieces = [[round(start, 4), round(end - start, 4)]]
        with open(pieces_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(pieces) + "\n")
    except Exception as exc:
        fail("cannot write output: %s" % exc)

    print("CROP_FILE_OK keyframes=%d script=%s pieces=%s"
          % (len(kfs), out_path, pieces_path))


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:
        fail("unexpected error: %r" % (exc,))
