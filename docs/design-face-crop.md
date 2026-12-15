# Design: vertical face-following crop

Two programs. `detect_face.py` produces an x-position timeline for a 9:16 window;
`write_crop.py` turns it into an ffmpeg filter script plus an audio sidecar.
Neither could be executed where they were written (no packages), so the code is
defensive and every risky call is wrapped.

## detect_face.py

1. **Sampling.** The clip is sampled at 4 Hz (2 Hz above ~2.2 Mpx, i.e. above
   1080p, where each decode is costly), capped at 400 samples. Speech framing
   changes over seconds, so 4 Hz resolves it. If the next sample is within 90
   frames it is reached with `grab()`; otherwise `CAP_PROP_POS_FRAMES` seeks
   (a seek costs about half a GOP, so grabbing is cheaper for short gaps).
   Detection runs on a copy at most 960 px wide.
2. **Detection.** YuNet (`cv2.FaceDetectorYN`) first, score threshold 0.75
   (library default 0.9 misses faces in dim studio light; the false positives
   this lets in are removed by the support rule and filters below), NMS 0.3,
   top-k 20. Faces narrower than 2% of the frame are ignored. If YuNet finds
   nothing meaningful anywhere, MediaPipe Tasks `FaceDetector` (BlazeFace,
   confidence 0.6) is imported lazily and run over the same frames; any import or
   runtime failure only logs and falls through. Models are loaded from bytes when
   the path-based call fails (non-ASCII Windows paths).
3. **"Found something" rule.** A detector counts only if faces occur in at least
   3 samples and 5% of samples. A lone false positive therefore cannot turn a
   face-less video into a fixed crop.
4. **Speaker choice.** Only when two or more faces are present, a second frame
   0.1 s later is read. Per face: mean absolute difference of the blurred
   grey image in a mouth box (0.50 x 0.28 of the face box, centred on the mouth
   landmarks) minus 0.5 x the same measure in a brow box. The brow term cancels
   head movement and codec noise. Activity = mean of this over +-1.5 s of
   matching faces (same person = centres within 0.8 face widths). A challenger
   replaces the current speaker only if its activity exceeds 1.4 x current +
   0.2 grey levels and at least 2 s passed since the last switch. A tracked
   speaker that disappears is kept (observation = "missing") for 1.5 s before
   anyone else is considered. With one face, no motion work is done.
5. **Camera cuts.** Candidate: thumbnail (32x18) mean abs difference > 10 between
   consecutive samples. Confirmed by reading every frame in between: exactly one
   step must be >= 9 and >= 4x the typical step (a cut is one abrupt step, a pan
   or gesture is many). The cut time is the first new frame. Cuts closer than
   0.5 s are ignored (flashes). Each shot is processed independently, so
   filters never blend across a cut and the window jumps at the cut.
6. **Smoothing, per shot.**
   - Median filter of +-0.5 s worth of samples: kills 1-2 sample false hits.
   - Gap fill: gaps <= 2 s interpolated, longer gaps held, edges extended.
     (Brief loss -> no snap.)
   - Follower, simulated at 10 Hz: do nothing while the error is under 6% of
     crop width (dead zone, kills detector jitter); beyond it, glide with an
     exponential (tau 0.6 s) limited to 0.45 crop widths/s, until within 1.5%
     (hysteresis so it does not chatter at the threshold). Slow drifts are
     followed in small, smooth moves; a speaker change becomes a ~2 s pan.
   - Keyframes simplified with Ramer-Douglas-Peucker (1.5 px vertical
     tolerance), then coarsened if still > 400. A cut is stored as two
     keyframes 1 ms apart.
7. **No face.** Keyframes `(0, 0)` -> `(duration, frame_w - crop_w)`: a linear
   pan over the whole clip, `used_ken_burns: true`.
8. `crop_w = int(frame_h * 9 / 16)` (clamped to frame width); x clamped to
   `[0, frame_w - crop_w]` at every stage.

Outputs: `positions_NAME.json` (clip_start, clip_end, frame_w, frame_h, fps,
crop_w, used_ken_burns, detector, cuts, keyframes `[[t_rel, x], ...]` with t
relative to the clip start) and `summary_NAME.txt` (the same JSON line printed
last on stdout).

## write_crop.py

One chain: `[0:v]trim=start:end, setpts=PTS-STARTPTS, crop(x=expr(t)), scale=1080:1920,
setsar=1 [vout]`. Trimming first makes `t` clip-relative and timestamps start at
zero; no `fps` filter so the frame rate is untouched. The window size is made
even (4:2:0 chroma).

Moving crop: x is a piecewise-linear function of `t`. Each segment is
`x0+slope*(t-t0)` (or a constant), combined in a balanced binary tree of
`if(lt(t,B),A,C)`. Depth is about log2(N) (about 9 for 400 keyframes), the script
is roughly 20 KB, there is no sendcmd, no external file and no deep nesting.
The whole x is wrapped in `min(max(...,0),max_x)`. The x value is quoted with
single quotes so the commas survive the filtergraph parser. The script is a
single line. Keyframes are validated, sorted, de-duplicated, clamped, and
decimated (RDP with growing tolerance, then uniform subsampling) to at most 400.
Sidecar: `[[START, END-START]]` rounded to 4 decimals, since nothing is reordered.

## Failure modes considered

Missing models (exit 1 with required message); unopenable video; seek failures
(frame skipped, next read re-seeks); unknown FPS / frame count (defaults, no
clamp); `FaceDetectorYN` creation differences between OpenCV builds (two
creators, path or buffer); MediaPipe absent or API drift (caught, logged);
detector returning None or odd rows; faces near the frame edge; single-sample
false positives; brief loss; two people leaning together; camera cuts and flash
frames; clip longer than the video; clip shorter than a few samples; odd frame
sizes; non-finite JSON numbers; positions file with hundreds of keyframes.
Known limits: speaker choice from lip motion is a heuristic (a nodding listener
can add noise, mitigated by the brow reference); portrait source is clamped to
`crop_w = frame_w`; rotation metadata is ignored.

## Public documentation relied on

OpenCV: `cv2.VideoCapture` (`CAP_PROP_*`, `grab`, `read`), `cv2.FaceDetectorYN`
(create/setInputSize/detect; output columns x, y, w, h, five landmarks, score).
MediaPipe Tasks Python: `vision.FaceDetector`, `FaceDetectorOptions`,
`mp.Image`, bounding box and keypoint fields. FFmpeg filters documentation:
`trim`, `setpts`, `crop` (per-frame `x` expression, variable `t`), `scale`,
`setsar`, expression functions `if`, `lt`, `min`, `max`, and filtergraph quoting
rules. NumPy and the Python standard library.
