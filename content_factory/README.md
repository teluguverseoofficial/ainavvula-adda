# AI Content Factory — Phase 1

A budget-first, multi-channel content operations platform. Phase 1 delivers the local dashboard foundation and channel/category management API. It does **not** generate or publish videos yet.

## Design principles
- Keep the existing AI Navvula Adda bot untouched; this platform lives in its own `content_factory/` directory.
- Start with one channel and expand through reusable channel profiles.
- Support three production styles: animated, realistic and faceless.
- Prefer local/open-source tools; use optional cloud GPU only for workloads the local machine cannot handle.
- Require human approval before publishing until quality checks are proven.

## Phase 1 scope
- FastAPI backend with SQLite (no managed database bill).
- React + Vite dashboard.
- Channel registry and supported content categories.
- Health endpoint and placeholder production-job endpoint.
- No API keys or paid services required to run the dashboard.

## Run locally

### Backend
```bash
cd content_factory/backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

API: http://localhost:8000  
Swagger docs: http://localhost:8000/docs

### Frontend
Open a second terminal:
```bash
cd content_factory/frontend
npm install
npm run dev
```

Dashboard: http://localhost:5173

Set `VITE_API_BASE_URL` if the API is not running at http://localhost:8000.

## Phase 1 API
- `GET /api/health`
- `GET /api/categories`
- `GET /api/channels`
- `POST /api/channels`
- `GET /api/jobs` (empty list until the production worker is added)

## Next phases
1. Add content briefs, scripts and human review.
2. Add interchangeable image, voice and video providers.
3. Add FFmpeg assembly and render validation.
4. Add OAuth-based YouTube channel connections and upload scheduling.
5. Add YouTube analytics and performance reporting.

## Cost guardrails
SQLite and the dashboard run locally. Do not start a rented GPU by default. Estimate GPU cost per render and require an explicit operator action before launching a paid workload. YouTube API usage is subject to Google's project quota and policies.
