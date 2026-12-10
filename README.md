# Atoms Demo

Vue 3 + TypeScript + Naive UI frontend with a Python FastAPI and SQLite backend. The local demo supports model-backed generation, safe interactive previews, chat iteration, version history, publishing, and source export.

## Requirements

- Node.js 20.19+ (or 22.12+)
- Python 3.8+ (this workspace currently uses Python 3.8 32-bit)

## Configure model profiles

The workspace provides separate model selectors for Mike, Emma, Bob, and Alex. It only lists profiles configured on the backend, and saves each task's assignment. Copy `backend\.env.example` to `backend\.env`, then fill in one or more profile's endpoint, API model ID, and (for remote endpoints) API key. Restart the backend after changing the file.

The five display choices are GPT-6.2 Sol, Claude Sonnet 5.5, Gemini 4 Neon, Qwen 3.8 Flash, and DeepSeek V4.1 Flash. Each has its own `LLM_PROFILE_<NAME>_BASE_URL`, `LLM_PROFILE_<NAME>_API_KEY`, and `LLM_PROFILE_<NAME>_MODEL` variables in the example file. The `MODEL` value must be the actual API model ID supported by that endpoint; the display label alone does not mean the vendor exposes that exact model ID.

If you previously used the single `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` settings, move those values into the profile that matches the actual model and endpoint; the old variables are no longer used.

### No cloud API key: local Ollama

Install Ollama for Windows from [ollama.com/download/windows](https://ollama.com/download/windows), then download a model, for example:

```powershell
ollama pull qwen2.5:7b
```

Keep Ollama running. For any one profile in `backend\.env`, use `http://127.0.0.1:11434/v1` for `BASE_URL`, leave `API_KEY` empty, and set `MODEL` to the exact name shown by `ollama list`. Ollama runs the model on your computer, so generation speed and quality depend on available memory and hardware. API keys are optional only for loopback endpoints; remote endpoints require a key.

For a hosted model, create an API key in that provider's developer console and ensure the account has API access/credits. The ChatGPT subscription and API billing are separate. Use the provider's OpenAI-compatible endpoint URL, API key, and supported model ID in a single profile. Keep the key on the server; do not put it in frontend files or commit it.

```powershell
Copy-Item backend\.env.example backend\.env
```

Without any complete model profile, projects can still be saved, but building is disabled until a profile is configured.

## Start the backend

```powershell
py -3.8-32 -m venv backend\.venv
backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
backend\.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --reload
```

## Start the frontend

In another terminal, from the project root:

```powershell
Set-Location frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api` requests to `http://127.0.0.1:8000`.

## Demo flow

1. Describe an app and open its workspace.
2. Assign a configured model to each Agent, then start the build.
3. Follow persisted agent activities and task status in the workspace.
4. Review the schema-rendered interactive preview and generated Vue source.
5. Send a follow-up request to create another version.
6. Publish a completed version and open its `/p/{projectId}` link.
7. Export generated source and the app specification as a ZIP.

Generated Vue source is stored as text for review/export only; the server does not execute it. Preview forms and tables use local demo data and do not call external services. SQLite data is stored in `backend\data\atoms_demo.db`.

Run backend tests with:

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Publishing creates a public route on the current app host. The generated app and its project data live in SQLite; deployments using temporary storage lose that data when the service restarts or redeploys.

## Deploy a read-only public demo to Railway Free

The repository root contains a Dockerfile that builds and serves both the Vue frontend and FastAPI backend on one origin. Railway detects this Dockerfile when deploying the GitHub repository; it does not use `render.yaml`.

### 1. Create the Railway service

1. Sign in to Railway with GitHub and authorize access to the private repository.
2. Create a project using **Deploy from GitHub Repo**, then select this repository and its `main` branch.
3. Keep the service root at the repository root so Railway finds `Dockerfile`.
4. In the service settings, generate a public domain and set the health check path to `/api/v1/health`.
5. Add a volume to the service with mount path `/data`.

### 2. Set service variables

Add these in the service's **Variables** page. The API key and admin credentials must remain server-side:

```text
APP_ENV=production
ADMIN_AUTH_REQUIRED=true
ADMIN_PASSWORD=<unique random password, at least 24 characters>
ADMIN_SESSION_SECRET=<independent random secret, at least 32 characters>
DATABASE_PATH=/data/atoms_demo.db
LLM_PROFILE_DEEPSEEK_V41_FLASH_BASE_URL=https://api.deepseek.com
LLM_PROFILE_DEEPSEEK_V41_FLASH_MODEL=deepseek-flash
LLM_PROFILE_DEEPSEEK_V41_FLASH_API_KEY=<set as a secret>
```

Do not put the DeepSeek key in source code, a `VITE_*` variable, GitHub, or this file. The local `.env` and SQLite database are excluded by `.gitignore` and `.dockerignore`.

### Free-plan behavior

Railway's current Free plan requires no credit card and includes $5 of resource usage per month plus one volume up to 0.5 GB. Free services sleep after 5 to 10 minutes of inactivity and may have a cold start; if the allowance runs out, the service stops. Check the Railway usage page during the demo. DeepSeek API usage is billed separately. New accounts with restricted outbound networking may need to complete Railway's GitHub verification before the backend can reach DeepSeek.

The Railway-provided domain avoids setting up a custom domain or mainland ICP filing, but access from mainland China may be slower or unreliable. The local SQLite database is not uploaded; this deployment starts with an empty project database. The `/data` volume keeps new project data across redeployments.

After deployment, sign in at the generated domain with `ADMIN_PASSWORD`, create and publish a project, then share its `/p/<project-id>` link. Public visitors can read published apps; management APIs require the admin session. The Render-specific `render.yaml` is retained as an unused fallback.
