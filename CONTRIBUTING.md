# Contributing

Thanks for looking. This is a small personal pipeline published as-is; issues
and focused pull requests are welcome, with no promise of a fast reply.

- **Keep secrets out.** Never commit keys, tokens, cookies, `.env`, n8n
  databases, or personal video/audio/transcripts. Read keys from environment
  variables and list new ones in `.env.example` (names only, no values).
- **Third-party content stays out.** No video, audio, transcript excerpts, models
  or fonts that you do not have the right to redistribute. Examples in prompts
  and comments must be invented.
- **Run the checks before you open a pull request:**

  ```powershell
  python -m compileall -q .
  python tests/check_workflow.py
  python tests/import_check.py
  python download_assets.py
  python tests/smoke_test.py
  ```

- **Workflow changes:** export the workflow from n8n *without* credentials, then
  open the JSON and confirm there are no `credentials` blocks, webhook paths,
  absolute paths or personal IDs. `tests/check_workflow.py` catches some of
  these, not all.
- **Say what you tested.** If a change touches OpenAI, YouTube, Instagram or
  TikTok behaviour that CI cannot reach, describe how you verified it.
- Comments and docs in English are preferred; the guides also exist in
  Portuguese and Spanish, so keep those in sync when you change instructions.
