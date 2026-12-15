"""Publica no Instagram e no Facebook, na nuvem, os clipes enfileirados no R2.

Roda no GitHub Actions (exemplo em examples/github-actions/) em intervalos curtos. Le `fila/**.json` do bucket R2, e pra cada item cujo publishAt ja
passou (ate JANELA_HORAS atras): cria o container de Reel com a URL publica do
video, espera o Instagram processar, publica, posta o mesmo Reel na Pagina do
Facebook, move o json pra `publicados/` e apaga o video do bucket. Item vencido
ha mais que a janela vai pra `expirados/` sem publicar (melhor nao postar do
que postar num horario aleatorio).

A conta sai do caminho: `fila/<id>.json` e da conta padrao (enfileira_instagram.py);
`fila/<conta>/<id>.json` e da conta com esse nome em CONTAS. Pasta que nao esta
em CONTAS fica parada na fila e a rodada termina com erro. A Pagina de cada
conta vem de `me/accounts` (a que tem aquele instagram_business_account), o
que tambem testa o token em toda rodada, com fila vazia ou nao.

Qualquer falha termina com exit 1: o job fica vermelho e o GitHub manda e-mail.

Ambiente (segredos do repositorio): INSTAGRAM_ACCESS_TOKEN, R2_ACCESS_KEY_ID,
R2_SECRET_ACCESS_KEY, R2_ENDPOINT_URL, R2_BUCKET_NAME, INSTAGRAM_USER_ID.
    python scripts/publica_instagram_nuvem.py [--lista]
"""
import datetime as dt
import json
import os
import sys
import time
import urllib.parse
import urllib.request
import urllib.error

CONTAS = {                                # pasta em fila/ -> id do Instagram
    "default": os.environ.get("INSTAGRAM_USER_ID", ""),   # fila/*.json da raiz
}
GRAPH = "https://graph.facebook.com/v26.0"
JANELA_HORAS = 8


def conta_da_chave(chave):
    partes = chave.split("/")
    return "default" if len(partes) == 2 else partes[1]


def graph(path, data=None, method="POST", token=None):
    token = token or os.environ["INSTAGRAM_ACCESS_TOKEN"]
    body = None
    url = f"{GRAPH}/{path}"
    if method == "GET":
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode({"access_token": token})
    else:
        body = urllib.parse.urlencode({**(data or {}), "access_token": token}).encode()
    req = urllib.request.Request(url, data=body, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raw = e.read().decode(errors="replace")
        try:
            return e.code, json.loads(raw)
        except json.JSONDecodeError:
            return e.code, {"raw": raw}


def paginas():
    """{id do Instagram: (id da Pagina, token da Pagina, nome)} das Paginas do token."""
    st, r = graph("me/accounts?fields=id,name,access_token,instagram_business_account&limit=100",
                  method="GET")
    if st != 200 or "data" not in r:
        raise RuntimeError(f"me/accounts HTTP {st}: {str(r.get('error', {}).get('message', ''))[:200]}")
    return {p["instagram_business_account"]["id"]: (p["id"], p["access_token"], p.get("name"))
            for p in r["data"] if p.get("instagram_business_account")}


def publica(item, ig_user_id):
    st, resp = graph(f"{ig_user_id}/media", {
        "media_type": "REELS", "video_url": item["video_url"], "caption": item["caption"],
        "share_to_feed": "true",
    })
    if st != 200 or "id" not in resp:
        raise RuntimeError(f"container HTTP {st}: {json.dumps(resp)[:400]}")
    cid = resp["id"]
    limite = time.time() + 20 * 60
    while time.time() < limite:
        st, r = graph(f"{cid}?fields=status_code,status", method="GET")
        code = r.get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"container {code}: {json.dumps(r)[:300]}")
        time.sleep(15)
    else:
        raise RuntimeError("container nao ficou FINISHED em 20 min")
    st, r = graph(f"{ig_user_id}/media_publish", {"creation_id": cid})
    if st != 200 or "id" not in r:
        raise RuntimeError(f"publish HTTP {st}: {json.dumps(r)[:400]}")
    return r["id"]


def publica_facebook(item, page_id, page_token):
    """Reel na Pagina do Facebook, mesmo video e legenda, no mesmo instante.
    Reels API: start -> upload por file_url (o R2 publico) -> finish PUBLISHED."""
    st, r = graph(f"{page_id}/video_reels", {"upload_phase": "start"}, token=page_token)
    if st != 200 or "video_id" not in r:
        raise RuntimeError(f"fb start HTTP {st}: {json.dumps(r)[:300]}")
    video_id = r["video_id"]
    req = urllib.request.Request(f"https://rupload.facebook.com/video-upload/v26.0/{video_id}",
                                 data=b"", method="POST",
                                 headers={"Authorization": f"OAuth {page_token}",
                                          "file_url": item["video_url"]})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            up = json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"fb upload HTTP {e.code}: {e.read().decode(errors='replace')[:300]}")
    if not up.get("success"):
        raise RuntimeError(f"fb upload sem success: {json.dumps(up)[:300]}")
    limite = time.time() + 20 * 60
    while time.time() < limite:
        st, s = graph(f"{video_id}?fields=status", method="GET", token=page_token)
        fase = (s.get("status") or {}).get("uploading_phase", {}).get("status")
        if fase == "complete":
            break
        if fase == "error":
            raise RuntimeError(f"fb processamento erro: {json.dumps(s)[:300]}")
        time.sleep(15)
    st, r = graph(f"{page_id}/video_reels", {
        "upload_phase": "finish", "video_id": video_id, "video_state": "PUBLISHED",
        "description": item["caption"],
    }, token=page_token)
    if st != 200 or not r.get("success"):
        raise RuntimeError(f"fb finish HTTP {st}: {json.dumps(r)[:300]}")
    return video_id


def main(argv):
    import boto3
    bucket = os.environ["R2_BUCKET_NAME"]
    s3 = boto3.client("s3", endpoint_url=os.environ["R2_ENDPOINT_URL"],
                      aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
                      aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"], region_name="auto")

    def mover(chave, destino, extra):
        obj = s3.get_object(Bucket=bucket, Key=chave)
        item = json.loads(obj["Body"].read())
        item.update(extra)
        s3.put_object(Bucket=bucket, Key=chave.replace("fila/", destino, 1),
                      Body=json.dumps(item, ensure_ascii=False).encode(), ContentType="application/json")
        s3.delete_object(Bucket=bucket, Key=chave)

    agora = dt.datetime.now(dt.timezone.utc)
    itens = []
    for pagina in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix="fila/"):
        for o in pagina.get("Contents", []):
            if not o["Key"].endswith(".json"):
                continue
            item = json.loads(s3.get_object(Bucket=bucket, Key=o["Key"])["Body"].read())
            item["_chave"] = o["Key"]
            itens.append(item)
    itens.sort(key=lambda i: i["publishAt"])
    if "--lista" in argv or not itens:
        for i in itens:
            print(f"{i['publishAt']}  {i['_chave']}")
        if not itens:
            print("queue is empty")
        if "--lista" in argv:
            return 0

    try:
        pags = paginas()
    except Exception as e:  # noqa: BLE001
        print(f"ERROR token: {e}")
        return 1
    falhou = False
    for conta, ig in CONTAS.items():
        if ig in pags:
            print(f"account {conta}: Instagram linked to a Facebook Page")
        else:
            print(f"ERROR account {conta}: no Facebook Page linked in me/accounts")
            falhou = True

    for item in itens:
        chave = item["_chave"]
        conta = conta_da_chave(chave)
        p = dt.datetime.fromisoformat(item["publishAt"].replace("Z", "+00:00"))
        atraso_h = (agora - p).total_seconds() / 3600
        if atraso_h < 0:
            print(f"waiting {chave} ({item['publishAt']})")
            continue
        if conta not in CONTAS or CONTAS[conta] not in pags:
            print(f"ERROR {chave}: account '{conta}' unknown or without a Page; kept in the queue")
            falhou = True
            continue
        if atraso_h > JANELA_HORAS:
            mover(chave, "expirados/", {"expiradoEm": agora.isoformat()})
            print(f"EXPIRED {chave} (overdue by {atraso_h:.1f} h)")
            falhou = True
            continue
        ig = CONTAS[conta]
        page_id, page_token, _ = pags[ig]
        resultado = {}
        try:
            resultado["instagramMediaId"] = publica(item, ig)
            print(f"INSTAGRAM ok {chave} -> {resultado['instagramMediaId']}")
        except Exception as e:  # noqa: BLE001
            print(f"ERROR instagram {chave}: {e}")
            falhou = True
        try:
            resultado["facebookVideoId"] = publica_facebook(item, page_id, page_token)
            print(f"FACEBOOK ok {chave} -> {resultado['facebookVideoId']}")
        except Exception as e:  # noqa: BLE001
            print(f"ERROR facebook {chave}: {e}")
            falhou = True
        if resultado:
            mover(chave, "publicados/", {**resultado, "publicadoEm": agora.isoformat()})
            chave_video = urllib.parse.urlparse(item["video_url"]).path.lstrip("/")
            s3.delete_object(Bucket=bucket, Key=chave_video)
        else:
            print(f"KEPT in queue {chave} (both networks failed; retried next run while inside the window)")
    return 1 if falhou else 0


if __name__ == "__main__":
    assert conta_da_chave("fila/abc123_1.json") == "default"
    assert conta_da_chave("fila/other/abc.json") == "other"
    sys.exit(main(sys.argv[1:]))
