# yt-clipper: notes for AI assistants

- Channel: Fufu Gamer (@FufuGamerYT), gaming news for all games (was ClipGTAGamer / GTA 6). See PLAYBOOK section 0.

- Read `docs/PLAYBOOK.md` before picking clips, writing scripts, reviewing or changing the pipeline.
- The scheduled run (11:00 daily) follows `docs/tasks/daily-run.md`; `weekly-compilation.md` is manual.
- Always use `.venv\Scripts\python.exe -m clipper ...` from `G:\gta6`. In PowerShell refresh PATH first:
  `$env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User")`
- No Anthropic API key: the assistant itself writes `picks.json` and explainer scripts.
- Uploads are Private with a scheduled publish time (`PUBLISH_SLOTS` in `.env`, owner's decision 27 Dec 2026). Never make a
  video public any other way, never publish older Private videos, never delete videos.
- Keep CPU load low: GPU decode/encode, `CPU_THREADS=3`, long jobs in the background, one run at a time.
- Pinned: `ctranslate2==4.5.0`, `onnxruntime-gpu==1.19.2`; `kokoro-onnx` installed with `--no-deps`.
- After code changes: `ruff check .`, `pytest -q`, update the playbook/task files, commit, push.
- Never commit `.env`, `secrets/`, `workspace/`, `channels.txt`, model files.
