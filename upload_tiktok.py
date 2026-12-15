import sys
import os
import json
import time
import traceback
import urllib.request
import urllib.error
import urllib.parse

# Credentials come from the environment (see .env.example). If one is missing
# the script fails loudly instead of sending an empty credential to the API.
# This path is optional and disabled in the workflow; it also expects a
# tiktok_tokens.json (access/refresh token) that you must create through your
# own TikTok OAuth flow. No script for that flow is included.
CLIENT_KEY = os.environ.get("TIKTOK_CLIENT_KEY")
CLIENT_SECRET = os.environ.get("TIKTOK_CLIENT_SECRET")
if not CLIENT_KEY or not CLIENT_SECRET:
    raise RuntimeError(
        "TIKTOK_CLIENT_KEY and TIKTOK_CLIENT_SECRET are not set (see .env.example)")
TOKENS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tiktok_tokens.json")

TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"
# Inbox/draft upload, not Direct Post: Direct Post requires the TikTok
# ACCOUNT itself to be set to private while our app is unaudited
# (unaudited_client_can_only_post_to_private_accounts), which isn't
# acceptable for a normal public content account - confirmed by a real
# failed test call. Inbox upload has no such restriction, at the cost of no
# caption/metadata support (TikTok doesn't expose that on this endpoint) -
# see write_tiktok_caption_md.py for the workaround (metadata written to a
# .md file for manual copy/paste instead).
INIT_URL = "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/"


def http_json(url, data=None, headers=None, method="POST"):
    body = json.dumps(data).encode("utf-8") if data is not None else None
    req = urllib.request.Request(url, data=body, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8")
        try:
            return e.code, json.loads(raw)
        except json.JSONDecodeError:
            return e.code, {"raw": raw}


def http_form(url, form_dict):
    body = "&".join(f"{k}={urllib.parse.quote(str(v))}" for k, v in form_dict.items()).encode("utf-8")
    req = urllib.request.Request(
        url, data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded", "Cache-Control": "no-cache"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8")
        try:
            return e.code, json.loads(raw)
        except json.JSONDecodeError:
            return e.code, {"raw": raw}


def refresh_access_token():
    with open(TOKENS_PATH, "r", encoding="utf-8") as f:
        tokens = json.load(f)

    status, resp = http_form(TOKEN_URL, {
        "client_key": CLIENT_KEY,
        "client_secret": CLIENT_SECRET,
        "grant_type": "refresh_token",
        "refresh_token": tokens["refresh_token"],
    })
    if status != 200 or "access_token" not in resp:
        raise RuntimeError(f"Falha ao renovar token TikTok (HTTP {status}): {json.dumps(resp)}")

    with open(TOKENS_PATH, "w", encoding="utf-8") as f:
        json.dump(resp, f)

    return resp["access_token"]


def upload_to_inbox(access_token, video_path):
    video_size = os.path.getsize(video_path)

    status, resp = http_json(INIT_URL, {
        "source_info": {
            "source": "FILE_UPLOAD",
            "video_size": video_size,
            "chunk_size": video_size,
            "total_chunk_count": 1,
        }
    }, headers={
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json; charset=UTF-8",
    })
    if status != 200 or "data" not in resp or "upload_url" not in resp.get("data", {}):
        raise RuntimeError(f"Falha ao iniciar upload TikTok (HTTP {status}): {json.dumps(resp)}")

    publish_id = resp["data"]["publish_id"]
    upload_url = resp["data"]["upload_url"]

    with open(video_path, "rb") as f:
        video_bytes = f.read()

    put_req = urllib.request.Request(
        upload_url,
        data=video_bytes,
        headers={
            "Content-Type": "video/mp4",
            "Content-Range": f"bytes 0-{video_size - 1}/{video_size}",
        },
        method="PUT",
    )
    try:
        with urllib.request.urlopen(put_req, timeout=300) as put_resp:
            put_status = put_resp.status
            put_body = put_resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        put_status = e.code
        put_body = e.read().decode("utf-8", errors="replace")

    return {
        "publish_id": publish_id,
        "video_size": video_size,
        "upload_http_status": put_status,
        "upload_response": put_body,
    }


MAX_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 5   # transient failures usually clear within seconds; a few
                          # short retries absorb them. Kept short because n8n's
                          # Windows Execute Command is flaky about waiting out
                          # long-running child processes.

if __name__ == "__main__":
    video_path = sys.argv[1]
    last_error = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            access_token = refresh_access_token()
            result = upload_to_inbox(access_token, video_path)
            result_line = json.dumps(result)
            print(result_line)
            # n8n's Execute Command node can lose stdout from nested processes on Windows,
            # so this script also writes its result to a result file next to its output.
            with open(video_path + '.upload_result.json', 'w') as sf:
                sf.write(result_line)
            sys.exit(0)
        except Exception as e:
            last_error = traceback.format_exc()
            if attempt < MAX_ATTEMPTS:
                time.sleep(RETRY_DELAY_SECONDS)

    # All attempts failed for real - write the FULL error (not just n8n's
    # generic "exit code 1") to the same result file that is already checked,
    # flagged so it's unmistakable this one needs manual attention. The
    # final video + escreve-md-tiktok's caption .md are already sitting in
    # this folder regardless (built upstream of this script) - that's
    # already the ready-to-post-manually fallback, this just makes sure
    # a real failure doesn't hide behind a vague error and get missed.
    failure = {
        "success": False,
        "needs_manual_upload": True,
        "attempts": MAX_ATTEMPTS,
        "error": last_error,
    }
    with open(video_path + '.upload_result.json', 'w') as sf:
        json.dump(failure, sf, indent=2)
    print(json.dumps(failure))
    sys.exit(1)
