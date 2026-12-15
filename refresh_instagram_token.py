import json
import os
import re
import urllib.request
import urllib.parse

# Renews INSTAGRAM_ACCESS_TOKEN (long-lived, 60 days) by exchanging it for a new
# one (fb_exchange_token). Can be repeated before expiry without a new login.
# Needs INSTAGRAM_APP_ID, INSTAGRAM_APP_SECRET and INSTAGRAM_ACCESS_TOKEN in the
# environment (start_n8n loads them from .env). The new token is written back
# to the .env file next to this script; restart n8n afterwards.
ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")

GRAPH_BASE = "https://graph.facebook.com/v26.0"


def load_env_file():
    """Read KEY=value lines from .env for names not already in the environment."""
    if not os.path.exists(ENV_PATH):
        return
    with open(ENV_PATH, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            if value and key.strip() not in os.environ:
                os.environ[key.strip()] = value


def main():
    load_env_file()
    app_secret = os.environ.get("INSTAGRAM_APP_SECRET")
    current_token = os.environ.get("INSTAGRAM_ACCESS_TOKEN")
    if not app_secret or not current_token:
        raise RuntimeError(
            "INSTAGRAM_APP_SECRET or INSTAGRAM_ACCESS_TOKEN is not set in the environment"
        )

    params = urllib.parse.urlencode({
        "grant_type": "fb_exchange_token",
        "client_id": os.environ.get("INSTAGRAM_APP_ID", ""),
        "client_secret": app_secret,
        "fb_exchange_token": current_token,
    })
    url = f"{GRAPH_BASE}/oauth/access_token?{params}"
    with urllib.request.urlopen(url, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    new_token = data["access_token"]
    expires_days = data.get("expires_in", 0) // 86400

    if os.path.exists(ENV_PATH):
        with open(ENV_PATH, encoding="utf-8") as f:
            lines = f.read().splitlines()
        found = False
        for i, line in enumerate(lines):
            if re.match(r"\s*INSTAGRAM_ACCESS_TOKEN\s*=", line):
                lines[i] = f"INSTAGRAM_ACCESS_TOKEN={new_token}"
                found = True
        if not found:
            lines.append(f"INSTAGRAM_ACCESS_TOKEN={new_token}")
        with open(ENV_PATH, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        print(f"Token renewed (valid ~{expires_days} days). Saved to .env; restart n8n.")
    else:
        print(f"Token renewed (valid ~{expires_days} days) but there is no .env file "
              f"to save it to. Update INSTAGRAM_ACCESS_TOKEN yourself.")


if __name__ == "__main__":
    main()
