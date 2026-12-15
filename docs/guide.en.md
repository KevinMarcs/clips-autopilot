# Clips Autopilot: complete guide (English)

Languages: **English** · [Português (Brasil)](guide.pt-BR.md) · [Español](guide.es.md) · [Back to README](../README.md)

This guide takes you from nothing installed to your first finished vertical
clip, on Windows. It assumes you have never programmed. Follow the
steps in order.

**Use it only on videos you own or have permission to use.** Downloading and
republishing other people's videos can break their rights and the terms of the
platforms.

## What was tested and what was not

Every command below was either run, or checked against the code in this
repository, or checked against the official documentation of the tool. Things
that need a paid key or an account were **not executed** and are marked
**[not tested]**.

| Part | Status |
|---|---|
| Python scripts, ffmpeg cutting, face-tracking fallback, caption burn-in | Run automatically on Windows and Ubuntu runners (see the CI badge in the README). |
| `wf_helper.py`, workflow JSON checks | Run automatically on the same runners. |
| n8n importing the workflow file | Run automatically on an Ubuntu runner (CI job "n8n imports the workflow"). Check the Actions tab for the current result. |
| OpenAI, YouTube, Instagram, Facebook, Cloudflare R2, TikTok, yt-dlp downloads, local Whisper captions, a real face on screen | **[not tested]**: they need keys, accounts or large downloads. |

Prices change. This guide gives **links to the official price pages**, consulted
on 2026-12-15, and does not copy numbers.

---

## Part 1. Install the tools

You need five tools: **Python**, **Git** (or a ZIP download), **ffmpeg**,
**Node.js** (it brings `npm`, which installs n8n) and **Deno** (yt-dlp uses it
to read YouTube pages).

### Windows 10/11

Open **PowerShell** (Start menu, type `PowerShell`). Paste each command and
press Enter. `winget` ships with Windows 10/11.

```powershell
winget install Python.Python.3.12
winget install Git.Git
winget install Gyan.FFmpeg
winget install OpenJS.NodeJS.LTS
winget install DenoLand.Deno
```

Close PowerShell and open it again, so the new programs are found. Check:

```powershell
python --version
git --version
ffmpeg -version
node --version
deno --version
```

Each one must print a version. The project needs **ffmpeg 7 or newer** for the
Windows fast path; older ffmpeg also works (the script switches to a
compatible option).

If a `winget` package name is not found, install the program from its website
instead: python.org/downloads (tick **Add python.exe to PATH**), git-scm.com,
ffmpeg.org/download.html, nodejs.org, deno.com.


### Linux (checked by CI, not covered by this guide)

The automatic checks also run on Ubuntu, which needs `sudo apt install ffmpeg
libegl1 libgles2 python3-venv nodejs npm` first. The rest of this guide uses
Windows commands.

### n8n

n8n is the program that runs the workflow. Install it once:

```bash
npm install -g n8n
```

It is a big install and needs a few GB of free memory. On Windows, if
`npm` complains about permissions, open PowerShell as Administrator for this
one command. If your Node.js is very new and the install fails while building a
native piece, install the Node.js **LTS** version (nodejs.org) and try again.
**[not tested]** on the author's machines; it is tested on an Ubuntu runner.

---

## Part 2. Download the project

With Git:

```bash
git clone https://github.com/KevinMarcs/clips-autopilot.git
cd clips-autopilot
```

Without Git: on the repository page click **Code → Download ZIP**, unzip it, and
open a terminal inside the unzipped folder (Windows: in File Explorer, click the
address bar, type `powershell`, press Enter.).

Every command from now on is run **inside this folder**.

---

## Part 3. Python environment

A virtual environment keeps this project's Python packages separate.

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

If PowerShell says that running scripts is disabled, run this once and retry:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

The prompt now starts with `(.venv)`. **Every time you open a new terminal,
activate it again** (the same second command).

Install the packages and download the models:

```bash
pip install -r requirements.txt
python download_assets.py
python tests/smoke_test.py
```

- `pip install` pulls PyTorch (through `openai-whisper`), so it is a large
  download and takes a while.
- `download_assets.py` fetches two face-detection models and the caption font
  (Poppins SemiBold). They are not stored in the repository.
- `smoke_test.py` creates a test video with ffmpeg and runs the cutting and
  caption steps. It prints `ALL SMOKE CHECKS PASSED` at the end. It needs no key
  and no internet after the downloads.

If this passes, everything that does not need an online service works.

---

## Part 4. Create the accounts and keys

Do only the parts you will use. **OpenAI (4.1) and Google/YouTube (4.2) are mandatory** (even a manual run looks the video up through the YouTube API); everything else is optional. Never
paste a key into a chat, a screenshot or a file other than `.env` (Part 5).

### 4.1 OpenAI (mandatory): transcription and the AI that picks the clips

1. Create an account at https://platform.openai.com/ and add a payment method
   in the **Billing** section. The API is billed separately from ChatGPT.
2. Create a key at https://platform.openai.com/api-keys (**Create new secret
   key**). Copy it now: it is shown only once. This will be your
   `OPENAI_API_KEY`.
3. **Set a spending limit** before anything else: in the platform's **Billing**
   / **Limits** settings set a monthly budget and an alert email. Menu names
   change, so if you cannot find it, search the help center
   (https://help.openai.com) for "usage limits".
4. Official prices: https://openai.com/api/pricing/ (consulted 2026-12-15). The
   workflow uses the `whisper-1` transcription model and the chat model chosen
   in the `OpenAI Chat Model` node (`gpt-4o` as shipped). A long episode costs
   money: transcription is billed per audio minute and the chat model per
   token.

**[not tested]** (needs a paid key).

### 4.2 Google / YouTube (needed by the workflow's YouTube lookups, even in manual mode)

The workflow looks up video details through the YouTube Data API, and the
optional upload node publishes through it.

1. Go to https://console.cloud.google.com/ and sign in with a Google account.
2. Create a project (top bar → project list → **New project**).
3. **APIs & Services → Library**: search **YouTube Data API v3** → **Enable**.
4. **APIs & Services → OAuth consent screen**: choose **External**, fill the app
   name and your email, add your own Google account under **Test users**.
5. **APIs & Services → Credentials → Create credentials → OAuth client ID**:
   type **Web application**. In **Authorized redirect URIs** paste the URL that
   n8n shows in its YouTube credential dialog (Part 7, step 4). Save. Copy the
   **Client ID** and **Client secret**.
6. Cost and limits: the API has a free daily quota, no card needed. Official
   quota page: https://developers.google.com/youtube/v3/getting-started#quota
   (consulted 2026-12-15). A new video upload costs far more quota units than a
   lookup.

**[not tested]**.

### 4.3 Cloudflare R2 (optional): temporary storage for Instagram/Facebook

Instagram downloads the video from a public web address, so the clip is first
uploaded to a bucket.

1. Create a Cloudflare account at https://dash.cloudflare.com/ and open **R2
   Object Storage** (it asks for a payment method even for the free tier).
2. **Create bucket**; the name you choose is `R2_BUCKET_NAME`.
3. Open the bucket → **Settings** → enable the public development URL
   (`r2.dev`) or connect your own domain. The public address is
   `R2_PUBLIC_URL`.
4. **R2 → Manage R2 API tokens → Create API token**, permission **Object Read
   & Write**, limited to your bucket. You get an **Access Key ID**
   (`R2_ACCESS_KEY_ID`), a **Secret Access Key** (`R2_SECRET_ACCESS_KEY`) and
   the S3 endpoint `https://<account-id>.r2.cloudflarestorage.com`
   (`R2_ENDPOINT_URL`).
5. Prices: https://developers.cloudflare.com/r2/pricing/ (consulted
   2026-12-15). Set a billing notification in the Cloudflare dashboard
   (**Notifications**), since R2 has a free allowance and then bills by use.

**[not tested]**.

### 4.4 Instagram + Facebook Page (optional)

The publisher posts the Reel to Instagram **and** to a linked Facebook Page.

1. The Instagram account must be **Professional** (Business or Creator) and
   linked to a **Facebook Page** you manage.
2. Create a Meta developer account at https://developers.facebook.com/, then
   **My Apps → Create App**, and add the Instagram API and Facebook Login
   products.
3. In the **Graph API Explorer** (menu *Tools*) pick your app, generate a user
   token with the permissions `instagram_basic`,
   `instagram_content_publish`, `pages_show_list`,
   `pages_read_engagement` and `pages_manage_posts`. Exchange it for a
   long-lived token as described in
   https://developers.facebook.com/docs/facebook-login/guides/access-tokens/get-long-lived
   . This is `INSTAGRAM_ACCESS_TOKEN`.
4. In the Explorer call `me/accounts?fields=id,name,instagram_business_account`.
   The number inside `instagram_business_account` is `INSTAGRAM_USER_ID`.
5. **App settings → Basic** shows the `INSTAGRAM_APP_ID` and
   `INSTAGRAM_APP_SECRET` (the secret is used only to renew the token with
   `refresh_instagram_token.py`; long-lived tokens last about 60 days).
6. The API itself is free; apps in development mode can post only to accounts
   that have a role in the app. App review may be required to post for other
   people. Docs:
   https://developers.facebook.com/docs/instagram-platform/content-publishing

**[not tested]**. Permission names and menus change; the Meta documentation is
the source of truth.

### 4.5 TikTok (optional, advanced)

Without any account the workflow already **stages** each clip plus a captions
file in `out/tiktok/<videoId>/` for you to post by hand. The automatic upload
(`upload_tiktok.py`, node `upload-tiktok`, disabled by default) needs:

1. A TikTok developer account and an app at https://developers.tiktok.com/
   with the Content Posting API (the inbox/draft upload).
2. `TIKTOK_CLIENT_KEY` and `TIKTOK_CLIENT_SECRET` from the app page.
3. A file `tiktok_tokens.json` next to the scripts, containing
   `{"refresh_token": "..."}`, which you obtain by running TikTok's OAuth login
   flow yourself (docs: https://developers.tiktok.com/doc/oauth-user-access-token-management).
   The project does not ship that login flow.

**[not tested]**.

---

## Part 5. The `.env` file, field by field

Copy the template and open it in any text editor (Notepad, TextEdit):

Windows: `copy .env.example .env`

Rules: one `KEY=value` per line, **no spaces around `=`, no quotes, no comments
after the value**. Never share or commit this file (it is already in
`.gitignore`).

| Field | What it is | Where it comes from |
|---|---|---|
| `OPENAI_API_KEY` | Key for audio transcription. **Required.** | 4.1 |
| `INSTAGRAM_ACCESS_TOKEN` | Long-lived Meta token | 4.4 step 3 |
| `INSTAGRAM_USER_ID` | Instagram professional account number | 4.4 step 4 |
| `INSTAGRAM_APP_ID` / `INSTAGRAM_APP_SECRET` | Used only to renew the token | 4.4 step 5 |
| `R2_ACCESS_KEY_ID` / `R2_SECRET_ACCESS_KEY` | Bucket credentials | 4.3 step 4 |
| `R2_ENDPOINT_URL` | `https://<account-id>.r2.cloudflarestorage.com` | 4.3 step 4 |
| `R2_PUBLIC_URL` | Public address of the bucket | 4.3 step 3 |
| `R2_BUCKET_NAME` | Bucket name | 4.3 step 2 |
| `TIKTOK_CLIENT_KEY` / `TIKTOK_CLIENT_SECRET` | TikTok app | 4.5 |
| `CLIPS_READY_DIR` / `CLIPS_TIKTOK_DIR` | Optional output folders (default `out/ready`, `out/tiktok`) | your choice |

Leave empty what you do not use. For a first run only `OPENAI_API_KEY` is
needed.

---

## Part 6. Start n8n

Always start it **from the project folder** with the virtual environment active
(Part 3), otherwise the workflow cannot find `python`, `whisper`, `yt-dlp` or
its scripts.

Windows (PowerShell):

```powershell
.\start_n8n.cmd
```

Both load `.env`, then run `n8n start`. When it says the editor is ready, open
http://localhost:5678 in your browser and create the owner account n8n asks
for (stored only on your computer).

If n8n complains that the **Execute Command** node is unknown or disabled,
your n8n version excludes it by default. See the n8n docs on the
`NODES_EXCLUDE` environment variable and remove `n8n-nodes-base.executeCommand`
from it. **[not tested]**.

---

## Part 7. Import the workflow and create the credentials

1. In n8n: **Workflows → ⋯ menu → Import from file** and choose
   `workflow/clips-autopilot.workflow.json`. (Command-line alternative:
   `n8n import:workflow --input=workflow/clips-autopilot.workflow.json`.)
2. The file contains **no** credentials. Nodes that need one show a warning.
3. **OpenAI credential:** open the `OpenAI Chat Model` node → **Credential** →
   **Create new** → paste the same OpenAI key → Save. Pick a chat model your
   account can use if `gpt-4o` is not available to you.
4. **YouTube credential:** open `busca-video-manual` → **Credential → Create
   new → YouTube OAuth2 API**. n8n shows the **OAuth Redirect URL**: copy it
   into the Google console (4.2 step 5). Paste the Client ID and Secret, click
   **Sign in with Google** and accept. Then select this credential in the other
   YouTube nodes (`busca-acervo`, `detalhes-episodios`, `Upload a video`).
5. Save the workflow (Ctrl+S / Cmd+S).

**[not tested]**: the file import is checked by CI; creating credentials needs
your accounts.

---

## Part 8. Choose the video

The first run is **manual**. Open the `link-video-manual` node and paste, in
`youtube_url`, the address of a video that is **yours or that you have
permission to use**, ideally one with a single speaker facing the camera and
5 to 20 minutes long (a short video is cheaper for the first test).

The scheduled mode (`Trigger Acervo`, disabled) chooses episodes from channels
listed in the `canais-acervo` node (placeholders `UC_REPLACE_WITH_CHANNEL_ID_n`;
use channels you own or are authorized to reuse). It only accepts episodes
between 120 and 150 minutes.

Language: the workflow assumes **English** audio. To use another language edit
`language=en` in `whisper_transcribe.py`, `--language en` in the
`gerar-legenda` node, `--sub-lang en` in `baixa-legenda`, the `.en.vtt` names,
and the prompt in the `AI Agent` node.

---

## Part 9. Run it and check the result

1. Open the workflow and click **Execute workflow** on the
   `Trigger Video Especifico` trigger.
2. Watch the nodes turn green one by one. A long video takes a long time
   (download, transcription, face tracking, captions).
3. When it ends, your clips are in `out/ready/<videoId>/`:
   - `clip_1.mp4`, `clip_2.mp4`... (vertical 1080×1920, captions burned in,
     30–90 seconds each, up to 6 per video)
   - a metadata file per clip with the suggested title, description and hashtags.
4. Open one clip in any video player. Expected: the speaker framed in the
   vertical crop, word-by-word captions burned in, a short cover title in the
   first 1.5 seconds.

**[not tested]** end to end (needs keys and a real video). The cutting and
caption stages are tested on a generated video by `tests/smoke_test.py`.

If nothing is produced, see Part 11.

---

## Part 10. Publish (optional)

Everything below is **off by default**.

- **YouTube:** enable the `Upload a video` node. It uploads as **private** with
  a scheduled publish time, so nothing goes public by accident.
- **Instagram + Facebook:** fill the `INSTAGRAM_*` and `R2_*` fields, then in the
  `gate-instagram` node set `HORAS_INSTAGRAM` (for example `[13, 20]`, hours of
  the day when queueing is allowed). The clip is uploaded to R2 and queued;
  something must publish the queue. Use the GitHub Actions example in
  `examples/github-actions/`: copy the two files to `.github/workflows/` of your
  **own** repository, replace `OWNER/REPO`, and add the repository secrets named
  in the files (**Settings → Secrets and variables → Actions**). The publisher
  is `scripts/publica_instagram_nuvem.py`. Renew the token before it expires
  (about every 60 days) with `python refresh_instagram_token.py`; it saves the
  new token in `.env`; restart n8n afterwards.
- **TikTok:** post by hand from `out/tiktok/<videoId>/` (the captions are in the
  `.md` file), or set up 4.5 and enable `upload-tiktok`.

---

## Part 11. Common problems

| What you see | Cause and fix |
|---|---|
| `'python' is not recognized` (Windows) | Python not installed, or the virtual environment is not active. Run the activation command from Part 3. |
| `ModuleNotFoundError: No module named 'cv2'` (or `boto3`, `PIL`) | You are not inside the virtual environment, or `pip install -r requirements.txt` did not finish. Activate it and run it again. |
| `whisper` not found | Same: n8n was not started from an activated environment. Close n8n, activate `.venv`, start it again (Part 6). |
| `RuntimeError: Missing environment variable(s): ...` | A name listed is empty in `.env`, or n8n was not started with `start_n8n`. Fill `.env`, restart. |
| `CORTA_VIDEO_FAIL (video): ...` | ffmpeg failed. Run `ffmpeg -version`; update ffmpeg. The text after the colon is ffmpeg's own error. |
| OpenAI error `401` / "Incorrect API key provided" | Wrong or revoked key. Create a new one (4.1). |
| OpenAI error `429` / "You exceeded your current quota" | No credit on the account. Add credit in Billing (4.1). |
| yt-dlp: "Sign in to confirm you're not a bot" or other download errors | YouTube blocked the download. Update yt-dlp (`pip install -U yt-dlp`), try again later or use a video file you already have: put it in the folder named `video_<id>.mp4`. |
| n8n: "The workflow has issues" before running | A node still has no credential (Part 7). |
| Windows: `Activate.ps1 cannot be loaded because running scripts is disabled` | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once. |
| Clips cropped to the center, face not followed | The speaker's face was not detected (small, turned away, or no face). The script falls back to a slow pan. Use a video with a clear face. |

Messages from OpenAI, Google, Meta, Cloudflare and TikTok are written by those
services and can change; use their error text in their documentation.

---

## Part 12. Security reminders

- Keys live only in `.env` and in n8n credentials. Never in a screenshot, a
  chat, or a file you upload.
- Set spending limits (4.1, 4.3) before the first real run.
- `yt-dlp --remote-components ejs:github` makes yt-dlp fetch a helper script
  from GitHub on each run: read about it at https://github.com/yt-dlp/yt-dlp
  before keeping it.
- n8n should not be exposed to the internet. Keep it on `localhost`.

Found a problem in this guide? Open an issue (see [CONTRIBUTING](../CONTRIBUTING.md)).
