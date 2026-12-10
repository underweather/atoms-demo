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

## Deploy a read-only public demo to Render

The deployment uses one Docker Web Service for both the frontend and API, so the admin session cookie stays same-origin. Only health checks, static frontend files, and published-app reads remain public; project lists, prompts, source files, and generation endpoints require the admin session. Set `ADMIN_AUTH_REQUIRED=true`, a unique `ADMIN_PASSWORD` of at least 24 characters, and a random `ADMIN_SESSION_SECRET` of at least 32 characters in Render's private environment settings. The login cookie is HttpOnly and Secure in production.

### 1. Push the source to a private GitHub repository

Create an empty **private** GitHub repository, then run these commands from `D:\Atoms-Demo`:

```powershell
git init -b main
git add .
git status --short
git check-ignore -v backend\.env backend\data\atoms_demo.db backend\.venv frontend\node_modules
```

Confirm that `.env`, the SQLite database, virtual environments, and `node_modules` do not appear in `git status`. The existing root `.gitignore` excludes these local-only files. Then commit and push:

```powershell
git commit -m "Prepare Atoms Demo deployment"
git remote add origin https://github.com/<your-account>/<your-private-repository>.git
git push -u origin main
```

Never put an API key in source code, a `VITE_*` variable, or a commit. If a key has ever been committed, revoke it at the provider and create a replacement; adding it to `.gitignore` does not remove it from Git history.

### 2. Deploy the Render Blueprint

In Render, choose **New → Blueprint**, connect the private repository, and deploy the checked-in `render.yaml`. It builds the frontend and backend into one service using `Dockerfile`; Render assigns the public `onrender.com` URL.

Set the `sync: false` variables in the service's **Environment** page. Mark passwords and API keys as secret:

```text
APP_ENV=production
ADMIN_AUTH_REQUIRED=true
ADMIN_PASSWORD=<unique random password, at least 24 characters>
ADMIN_SESSION_SECRET=<random secret, at least 32 characters>
DATABASE_PATH=/tmp/atoms_demo.db
LLM_PROFILE_DEEPSEEK_V41_FLASH_BASE_URL=https://api.deepseek.com
LLM_PROFILE_DEEPSEEK_V41_FLASH_MODEL=deepseek-flash
LLM_PROFILE_DEEPSEEK_V41_FLASH_API_KEY=<set as a secret>
```

`ADMIN_PASSWORD` and `ADMIN_SESSION_SECRET` are not model credentials. Keep all three secrets in Render's environment settings; none belongs in GitHub or a `VITE_*` setting. The existing local `.env` and SQLite database are intentionally ignored by Git and Docker.

The selected temporary SQLite storage at `/tmp/atoms_demo.db` can be erased when Render restarts or redeploys the service. The deployment therefore starts with an empty project database; local projects and published pages are not uploaded with the source. Use persistent storage and a deliberate data migration if you later want them to survive.

After deployment, visit the service URL and sign in with `ADMIN_PASSWORD` to manage projects and publish them. Share published pages using `/p/<project-id>` links. A visitor can open those links without the admin password; attempts to access project-management APIs without a session return HTTP 401.
