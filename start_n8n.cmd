@echo off
rem Starts n8n with this folder as the working directory. The workflow uses
rem relative paths (video_<id>.mp4, whisper_transcribe.py, ...), so n8n MUST
rem be started from here. Variables in a local .env file (see .env.example) are
rem loaded first; lines starting with # are ignored. Activate your Python
rem virtual environment before running this so `whisper` and `yt-dlp` are on PATH.
cd /d "%~dp0"
if exist ".env" (
  for /f "usebackq eol=# tokens=1,* delims==" %%A in (".env") do (
    if not "%%B"=="" set "%%A=%%B"
  )
)
set EXECUTIONS_TIMEOUT_MAX=14400
set N8N_RESTRICT_FILE_ACCESS_TO=%CD%
n8n start
