import sys
import os
import json
import time
import uuid
import urllib.request
import urllib.error
import urllib.parse
import boto3

# Instagram Content Publishing API needs a PUBLIC video_url (it
# downloads the file itself asynchronously) - it does not accept a direct
# file upload like upload_tiktok.py's inbox endpoint does.
#
# Public relay: a Cloudflare R2 bucket with a public URL enabled. It is true
# object storage, S3-compatible, with no egress fees (matters here: Instagram
# re-fetches the file every time). Any S3-compatible bucket with a public
# URL works the same way.
#
# Every credential is read from an environment variable, never from a file.

IG_USER_ID = os.environ.get("INSTAGRAM_USER_ID")  # Instagram Business Account ID
# Long-lived (60-day) User Access Token. Does NOT auto-refresh like
# upload_tiktok.py's TikTok flow - Meta requires re-running the
# fb_exchange_token call (see refresh_instagram_token.py) or redoing the
# OAuth dialog before it expires. If this starts failing with an
# expired-token error, that is the first thing to check.
ACCESS_TOKEN = os.environ.get("INSTAGRAM_ACCESS_TOKEN")
if not ACCESS_TOKEN:
    raise RuntimeError("INSTAGRAM_ACCESS_TOKEN is not set (see .env.example)")
if not IG_USER_ID:
    raise RuntimeError("INSTAGRAM_USER_ID is not set (see .env.example)")

GRAPH_BASE = "https://graph.facebook.com/v26.0"
POLL_INTERVAL_SECONDS = 5
POLL_MAX_ATTEMPTS = 36  # ~3 minutes - Reels processing is usually well under this

R2_ACCESS_KEY_ID = os.environ.get("R2_ACCESS_KEY_ID")
R2_SECRET_ACCESS_KEY = os.environ.get("R2_SECRET_ACCESS_KEY")
R2_ENDPOINT_URL = os.environ.get("R2_ENDPOINT_URL")
R2_PUBLIC_URL = os.environ.get("R2_PUBLIC_URL")  # e.g. https://pub-xxxx.r2.dev (no trailing slash)
R2_BUCKET_NAME = os.environ.get("R2_BUCKET_NAME")


def r2_upload(video_path):
    missing = [
        name for name, val in [
            ("R2_ACCESS_KEY_ID", R2_ACCESS_KEY_ID),
            ("R2_SECRET_ACCESS_KEY", R2_SECRET_ACCESS_KEY),
            ("R2_ENDPOINT_URL", R2_ENDPOINT_URL),
            ("R2_PUBLIC_URL", R2_PUBLIC_URL),
        ] if not val
    ]
    if missing:
        raise RuntimeError(f"Missing environment variable(s): {', '.join(missing)} - set them in .env and start n8n with start_n8n")

    s3 = boto3.client(
        "s3",
        endpoint_url=R2_ENDPOINT_URL,
        aws_access_key_id=R2_ACCESS_KEY_ID,
        aws_secret_access_key=R2_SECRET_ACCESS_KEY,
        region_name="auto",
    )
    # Unique key per upload - R2 writes are immediately consistent (no
    # deploy or propagation wait), and a
    # fresh name per clip avoids any theoretical overwrite race if two
    # uploads ever overlap.
    key = f"clip-{uuid.uuid4().hex}.mp4"
    s3.upload_file(video_path, R2_BUCKET_NAME, key, ExtraArgs={"ContentType": "video/mp4"})
    return f"{R2_PUBLIC_URL}/{key}"


def http_json(url, data=None, method="GET"):
    if data is not None:
        body = urllib.parse.urlencode(data).encode("utf-8")
    else:
        body = None
    req = urllib.request.Request(url, data=body, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8")
        try:
            return e.code, json.loads(raw)
        except json.JSONDecodeError:
            return e.code, {"raw": raw}


def create_container(video_url, caption):
    status, resp = http_json(f"{GRAPH_BASE}/{IG_USER_ID}/media", data={
        "media_type": "REELS",
        "video_url": video_url,
        "caption": caption,
        "access_token": ACCESS_TOKEN,
    }, method="POST")
    if status != 200 or "id" not in resp:
        raise RuntimeError(f"Falha ao criar container Instagram (HTTP {status}): {json.dumps(resp)}")
    return resp["id"]


def wait_until_finished(creation_id):
    for _ in range(POLL_MAX_ATTEMPTS):
        status, resp = http_json(
            f"{GRAPH_BASE}/{creation_id}?fields=status_code&access_token={ACCESS_TOKEN}"
        )
        code = resp.get("status_code")
        if code == "FINISHED":
            return
        if code == "ERROR":
            raise RuntimeError(f"Instagram falhou processando o video: {json.dumps(resp)}")
        time.sleep(POLL_INTERVAL_SECONDS)
    raise RuntimeError("Timeout esperando o Instagram terminar de processar o video")


def publish(creation_id):
    status, resp = http_json(f"{GRAPH_BASE}/{IG_USER_ID}/media_publish", data={
        "creation_id": creation_id,
        "access_token": ACCESS_TOKEN,
    }, method="POST")
    if status != 200 or "id" not in resp:
        raise RuntimeError(f"Falha ao publicar no Instagram (HTTP {status}): {json.dumps(resp)}")
    return resp["id"]


if __name__ == "__main__":
    video_path = sys.argv[1]
    caption = sys.argv[2] if len(sys.argv) > 2 else ""

    public_url = r2_upload(video_path)
    creation_id = create_container(public_url, caption)
    wait_until_finished(creation_id)
    media_id = publish(creation_id)

    result = {"public_url": public_url, "creation_id": creation_id, "media_id": media_id}
    result_line = json.dumps(result)
    print(result_line)
    # n8n's Execute Command node can lose stdout from nested processes on Windows,
    # so this script also writes its result to a result file next to its output.
    with open(video_path + ".instagram_result.json", "w") as sf:
        sf.write(result_line)
