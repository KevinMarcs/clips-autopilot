"""Enfileira um clipe pro Instagram na nuvem, com o mesmo horario do YouTube.

Chamado pelo node `upload-instagram` do workflow, um clipe por vez, so pros
horarios que o `gate-instagram` deixa passar. Sobe o video pro R2 (mesmo
bucket que o upload_instagram.py ja usava) e grava `fila/<videoId>_<n>.json`
no bucket com URL publica, legenda e publishAt. Quem publica na hora e a
rotina do GitHub Actions (examples/github-actions/publish-instagram.yml ->
scripts/publica_instagram_nuvem.py), com o PC desligado ou nao.

    python enfileira_instagram.py <video.mp4> <publishAt ISO> <videoId> <clipIndex> <caption-base64>
"""
import base64
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from upload_instagram import r2_upload, R2_BUCKET_NAME, R2_ENDPOINT_URL, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY  # noqa: E402

import boto3  # noqa: E402


def main():
    if len(sys.argv) < 6:
        raise SystemExit("usage: enfileira_instagram.py <video> <publishAt> <videoId> <clipIndex> <caption-base64>")
    video, publish_at, video_id, clip_index, caption_b64 = sys.argv[1:6]
    caption = base64.b64decode(caption_b64).decode("utf-8")  # base64 avoids shell quoting
    if not os.path.isfile(video):
        raise SystemExit(f"video nao existe: {video}")
    dt.datetime.fromisoformat(publish_at.replace("Z", "+00:00"))  # valida o formato

    url = r2_upload(video)
    item = {
        "videoId": video_id, "clipIndex": int(clip_index), "publishAt": publish_at,
        "caption": caption, "video_url": url,
        "enfileiradoEm": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    s3 = boto3.client("s3", endpoint_url=R2_ENDPOINT_URL, aws_access_key_id=R2_ACCESS_KEY_ID,
                      aws_secret_access_key=R2_SECRET_ACCESS_KEY, region_name="auto")
    chave = f"fila/{video_id}_{clip_index}.json"
    s3.put_object(Bucket=R2_BUCKET_NAME, Key=chave, Body=json.dumps(item, ensure_ascii=False).encode("utf-8"),
                  ContentType="application/json")
    print(json.dumps({"enfileirado": chave, "publishAt": publish_at, "video_url": url}))


if __name__ == "__main__":
    main()
