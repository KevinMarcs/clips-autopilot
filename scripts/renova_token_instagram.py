"""Renova o token de longa duracao do Instagram (Facebook Login) NA NUVEM.

Roda no GitHub Actions (examples/github-actions/renew-instagram-token.yml), dia 1 e
15 de cada mes. Troca o token atual (secret INSTAGRAM_ACCESS_TOKEN) por um
novo de 60 dias via fb_exchange_token, confere com debug_token que o novo e
valido e do app certo, e grava o novo em $GITHUB_OUTPUT pro passo seguinte
fazer `gh secret set`. Nao depende de nada no PC do usuario.

Ambiente: INSTAGRAM_ACCESS_TOKEN, INSTAGRAM_APP_ID, INSTAGRAM_APP_SECRET.
Nunca imprime o token (e pede ao GitHub pra mascarar o valor nos logs).
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

APP_ID = os.environ.get("INSTAGRAM_APP_ID", "")
GRAPH = "https://graph.facebook.com/v26.0"


def get(url):
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise SystemExit(f"HTTP {e.code}: {e.read().decode(errors='replace')[:300]}")


def main():
    atual, secret = os.environ["INSTAGRAM_ACCESS_TOKEN"], os.environ["INSTAGRAM_APP_SECRET"]
    novo = get(f"{GRAPH}/oauth/access_token?" + urllib.parse.urlencode({
        "grant_type": "fb_exchange_token", "client_id": APP_ID,
        "client_secret": secret, "fb_exchange_token": atual}))
    token = novo["access_token"]
    dias = int(novo.get("expires_in", 0)) // 86400
    info = get(f"{GRAPH}/debug_token?" + urllib.parse.urlencode({"input_token": token, "access_token": token}))["data"]
    if not info.get("is_valid") or str(info.get("app_id")) != APP_ID:
        raise SystemExit(f"token novo invalido ou de outro app: {info}")
    print(f"new token ok | valid for ~{dias} days")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        print(f"::add-mask::{token}")  # GitHub passa a esconder o valor nos logs
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"token={token}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
