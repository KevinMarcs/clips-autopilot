"""Imports every module that is safe to import (the others are command-line
scripts that read sys.argv at start-up and are covered by compileall and the
smoke test). Uses placeholder environment values; calls no network service.

    python tests/import_check.py
"""
import importlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for name in ("INSTAGRAM_ACCESS_TOKEN", "INSTAGRAM_USER_ID", "R2_BUCKET_NAME",
             "TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET"):
    os.environ.setdefault(name, "placeholder")
sys.path[:0] = [ROOT, os.path.join(ROOT, "scripts")]
for mod in ("upload_instagram", "enfileira_instagram", "upload_tiktok",
            "refresh_instagram_token", "publica_instagram_nuvem", "renova_token_instagram"):
    importlib.import_module(mod)
    print("import ok:", mod)
