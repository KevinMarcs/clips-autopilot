<p align="center">
  <img src="assets/banner.svg" alt="clips-autopilot: long video in, vertical clips with captions out" width="760">
</p>

<p align="center">
  <a href="https://github.com/KevinMarcs/clips-autopilot/actions/workflows/ci.yml"><img alt="CI: Windows, Ubuntu" src="https://github.com/KevinMarcs/clips-autopilot/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue"></a>
  <img alt="Python 3, tested with 3.12" src="https://img.shields.io/badge/python-3%20(tested%203.12)-3776ab">
  <img alt="Platforms: Windows, Linux" src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux-0078d4">
  <img alt="Status: published as-is" src="https://img.shields.io/badge/status-published%20as--is-lightgrey">
</p>

# clips-autopilot

**English** · [Português (Brasil)](README.pt-BR.md) · [Español](README.es.md)

Turn a long video or podcast episode into vertical short clips with burned-in
subtitles. An [n8n](https://n8n.io) workflow plus a few Python and ffmpeg
scripts: transcribe the episode, let an LLM pick the strongest moments, cut them
to 9:16 while following the speaker's face, burn in captions, and queue the
result for publishing.

> **Use it only on content you own or have written permission to reuse.**
> The tool does not grant any right over somebody else's video, audio or
> transcript. You are responsible for the rights to everything you feed it and
> for the terms of every platform you download from or publish to.

## Full guides (start here if you have never programmed)

Step by step, from an empty computer to your first clip, including how to create
every account and key and how to set a spending limit:

- **[English guide](docs/guide.en.md)**
- **[Guia em português](docs/guide.pt-BR.md)**
- **[Guía en español](docs/guide.es.md)**

## Read this first: what is and is not tested

This is a personal pipeline published as-is, not a polished product. Automatic
checks (GitHub Actions) run on Windows and Ubuntu runners: see the
[Actions tab](../../actions). The project is tested on Windows and Linux. The
author did not run n8n locally; the runners are the only verification.

| Part | State |
|---|---|
| Face-tracking fallback, 9:16 crop, audio extraction, caption styling and burn-in, filler cutter (`tests/smoke_test.py`), `wf_helper.py`, compile and import of every module, workflow JSON checks | **Tested automatically** on a video generated with ffmpeg. No real face is involved, so the face-detection branch itself is not covered. |
| n8n importing `workflow/clips-autopilot.workflow.json` | **Tested automatically** on Ubuntu (`n8n import:workflow`). Running the workflow is not. |
| The workflow running end to end | **Not tested.** It needs paid and personal credentials. |
| OpenAI, YouTube Data API and upload, yt-dlp downloads, local `whisper`, Instagram / Facebook / Cloudflare R2, TikTok | **Not tested** (no keys, no third-party video downloaded). |

## How it works

![Pipeline overview: source, transcribe, pick moments, cut to 9:16, captions, publish or stage](assets/flow.svg)

1. **Source.** `yt-dlp` downloads the video, `ffmpeg` extracts mono audio in
   20-minute chunks.
2. **Transcribe.** `whisper_transcribe.py` sends each chunk to the OpenAI
   transcription API and caches the answer next to the chunk, so re-running an
   episode costs nothing extra.
3. **Pick moments.** The `AI Agent` node (a chat model with the prompt stored in
   the node) proposes clips; the `separar-clips` code node enforces hard rules
   in code (duration 30-90 s, sponsor read patterns, sensitive topics, hook
   must exist in the transcript, at most 6 clips per episode).
   The scheduled mode (`escolhe-episodio`) only picks episodes between 120 and
   150 minutes (`MIN_MINUTOS` / `MAX_MINUTOS`) and tries YouTube's own captions
   before falling back to Whisper; a manual run takes any URL.
4. **Cut to 9:16.** `detect_face.py` samples the clip, finds the speaker's face
   (OpenCV YuNet, MediaPipe BlazeFace as a fallback, mouth-motion to choose
   between two faces), `write_crop.py` writes an ffmpeg filter script, and
   `corta_video.py` renders 1080x1920 with `ffmpeg`.
5. **Captions.** Local `whisper` (model `medium`) produces word timing for the
   clip's audio, `fix_ass.py` styles it (font, size, a short cover title for the
   first 1.5 s), `ffmpeg` burns it in.
6. **Publish or stage.** Manual runs copy the finished clip and a metadata file
   to `out/ready/<videoId>/`. Scheduled runs can upload to YouTube (private,
   scheduled), queue clips for Instagram/Facebook through a Cloudflare R2
   bucket, and stage clips plus a captions file for manual TikTok posting in
   `out/tiktok/<videoId>/`.

## Quick start

You need Python 3, Git, ffmpeg, Node.js and Deno (the guide shows how to install
each on Windows).

Windows (PowerShell):

```powershell
git clone https://github.com/KevinMarcs/clips-autopilot.git
cd clips-autopilot
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python download_assets.py
python tests/smoke_test.py
```

`ALL SMOKE CHECKS PASSED` means the local part works. Then: create the keys,
fill `.env` (copy `.env.example`), start n8n with `start_n8n.cmd` (Windows) or
`./start_n8n.sh` (Linux) from this folder with the environment active, import
`workflow/clips-autopilot.workflow.json`, paste a video URL you have the rights
to in `link-video-manual`, and click **Execute workflow**. Every one of these
steps is explained in the guide.

The language is English as shipped (transcription, `whisper --language en` and
the AI prompt). The guide explains how to change it.

## Scripts and environment variables

| File | Purpose |
|---|---|
| `whisper_transcribe.py` | cached transcription call (needs `OPENAI_API_KEY`) |
| `detect_face.py`, `write_crop.py`, `corta_video.py` | face tracking and the 9:16 cut |
| `extract_audio_pieces.py`, `fix_ass.py`, `cut_fillers.py` | caption audio, caption style, filler cutter (off by default) |
| `save_clip_manual.py`, `save_clip_tiktok.py`, `write_tiktok_caption_md.py` | staging for manual posting (`CLIPS_READY_DIR`, `CLIPS_TIKTOK_DIR` optional) |
| `upload_instagram.py`, `enfileira_instagram.py`, `scripts/publica_instagram_nuvem.py`, `scripts/renova_token_instagram.py`, `refresh_instagram_token.py` | Instagram/Facebook queue, publisher and token renewal |
| `upload_tiktok.py` | optional TikTok inbox upload |
| `download_assets.py` | fetches the models and the font |
| `tests/` | `smoke_test.py`, `check_workflow.py`, `import_check.py` |

Variables are listed with comments in `.env.example`.

## Security notes

- Credentials live in environment variables or in n8n's credential store, never
  in files of this repository. Run a secret scanner (for example gitleaks)
  before you commit your own changes.
- Captions are passed to shell commands base64-encoded; the cover text
  (`capa`) is sanitized in `separar-clips`. If you add nodes,
  keep untrusted text out of `cmd` command strings.
- `--remote-components ejs:github` makes yt-dlp download and run a solver
  script from GitHub. Remove it if you do not want that.
- The GitHub Actions files are examples in `examples/`, so they do not run in
  this repository or in forks.

## License

MIT, see [LICENSE](LICENSE). Models and fonts fetched by `download_assets.py`
keep their own licenses (see the header of that script).
