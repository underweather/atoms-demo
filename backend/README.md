# Atoms Demo API

Python 3.8-compatible FastAPI backend for the Atoms Demo. It persists projects, chat messages, generation tasks, activities, app specifications, source files, versions, and published-version pointers in SQLite.

## Configure model access

The generation workflow uses one OpenAI-compatible Chat Completions profile per selectable model. Copy `backend\.env.example` to `backend\.env` and set a profile's `BASE_URL`, `MODEL`, and, for remote services, `API_KEY`. The user interface only shows complete profiles. API keys and provider URLs remain on the backend; the frontend receives only profile IDs and display names.

The five display profiles are GPT-6.2 Sol, Claude Sonnet 5.5, Gemini 4 Neon, Qwen 3.8 Flash, and DeepSeek V4.1 Flash. Their `MODEL` values must be the actual model IDs supported by the configured endpoint; the display names do not guarantee that a vendor exposes those names as API model IDs. Each of Mike, Emma, Bob, and Alex can be assigned a different configured profile. Assignments are saved with each task.

For local Ollama, install Ollama and download a model with `ollama pull qwen2.5:7b`. Set a profile's `BASE_URL` to `http://127.0.0.1:11434/v1`, its `MODEL` to the installed model name, and leave its `API_KEY` blank. Only loopback endpoints can omit the key. Restart the backend after editing `.env`.

If no complete profile is configured, the model selector remains empty and build requests are rejected with an actionable error. Invalid provider responses fail the task; no successful version is created.

## Run locally

From `D:\Atoms-Demo`:

```powershell
py -3.8-32 -m venv backend\.venv
backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
backend\.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --reload
```

The API is available at `http://127.0.0.1:8000`; OpenAPI docs are at `/docs`. The main workflow endpoints are under `/api/v1`; the SPA renders published apps at `/p/{projectId}`.

Run focused API workflow tests from `backend`:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
