import sys
import os
import subprocess

# Transcribes one audio chunk with the OpenAI Whisper API and caches the result
# next to the audio file (<audio>.json). The chunk file name already contains
# the video id and chunk index, so two videos never share a cache entry.
# This script only makes sure the cache file exists; the workflow node prints
# it afterwards, because n8n can lose large stdout (200 KB+) from a Python
# Execute Command node on Windows.

file_path = sys.argv[1]
cache_path = file_path + ".json"

if not os.path.exists(cache_path):
    api_key = os.environ["OPENAI_API_KEY"]
    curl_cmd = [
        "curl", "-s", "--fail-with-body", "-X", "POST",
        "https://api.openai.com/v1/audio/transcriptions",
        "-H", f"Authorization: Bearer {api_key}",
        "-F", f"file=@{file_path}",
        "-F", "model=whisper-1",
        "-F", "language=en",
        "-F", "response_format=verbose_json",
        "-F", "timestamp_granularities[]=segment",
        "-o", cache_path,
    ]
    try:
        subprocess.run(curl_cmd, check=True)
    except subprocess.CalledProcessError:
        # Never cache an error body (401, 429...): the next run would replay it.
        if os.path.exists(cache_path):
            os.remove(cache_path)
        raise
