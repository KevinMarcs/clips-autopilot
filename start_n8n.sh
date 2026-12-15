#!/usr/bin/env sh
# Linux equivalent of start_n8n.cmd. Starts n8n with this folder as the
# working directory (the workflow uses relative paths) and loads .env first.
# Activate your Python virtual environment before running it, so that
# `python`, `whisper` and `yt-dlp` are on PATH:   . .venv/bin/activate
cd "$(dirname "$0")" || exit 1
if [ -f .env ]; then
  set -a
  # shellcheck disable=SC1091
  . ./.env
  set +a
fi
export EXECUTIONS_TIMEOUT_MAX=14400
export N8N_RESTRICT_FILE_ACCESS_TO="$PWD"
exec n8n start
