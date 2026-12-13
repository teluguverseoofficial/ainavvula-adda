# AI Content Factory — Phases 1 and 2

A budget-first, multi-channel content operations platform. The existing AI Navvula Adda bot remains untouched; the factory is isolated under `content_factory/`.

## Current capabilities
- FastAPI backend with SQLite channel registry.
- React + Vite dashboard for channel registration.
- Three production styles: animated, realistic and faceless.
- Script Studio: create a draft from a title, topic, audience, language, style and target duration.
- Script library: edit, save and approve drafts.
- Optional local Ollama integration. If no local model is configured or reachable, the API creates a clearly labelled starter template instead of calling a paid API.

## Run locally on Windows

### Backend — PowerShell terminal 1
```powershell
cd content_factory/backend
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

API docs: http://localhost:8000/docs

### Frontend — PowerShell terminal 2
```powershell
cd content_factory/frontend
npm.cmd install
npm.cmd run dev
```

Dashboard: http://localhost:5173

## Phase 2 API
- `POST /api/scripts/generate` — create a script draft.
- `GET /api/scripts` — list saved drafts.
- `PATCH /api/scripts/{script_id}` — edit title/script text or change status to `approved` / `archived`.
- `GET /api/channels` and `POST /api/channels` — manage channel profiles.

## Optional local AI with Ollama

Phase 2 works without Ollama by using starter templates. To use a local language model, install Ollama separately, download a model appropriate for the computer's RAM/GPU, then set these environment variables in the backend terminal before starting FastAPI:

```powershell
$env:OLLAMA_MODEL="your-downloaded-model-name"
$env:OLLAMA_URL="http://127.0.0.1:11434/api/generate"
python -m uvicorn app.main:app --reload
```

Do not select or download a large model until checking the computer's specifications. Local inference uses the computer's own memory and processing power.

## Cost guardrails
- No paid AI API is called by default.
- No GPU cloud is started automatically.
- Keep human approval before any future video rendering or publishing.
- Verify factual claims and rights for assets before publishing.
- YouTube API usage is subject to Google project quota and platform policies.

## Roadmap
1. Phase 3: interchangeable image, voice and video providers plus character profiles.
2. Phase 4: FFmpeg assembly, subtitles and render quality checks.
3. Phase 5: YouTube OAuth, channel linking and scheduled uploads.
4. Phase 6: analytics and performance reporting.