# AI Content Factory — Phases 1–3

A budget-first multi-channel content production control plane. The existing AI Navvula Adda bot remains isolated from this application under `content_factory/`.

## Capabilities
- FastAPI + SQLite channel registry.
- React + Vite dashboard.
- Three production categories: animated, realistic and faceless.
- Script Studio with optional local Ollama generation and clearly labelled starter-template fallback.
- Human review, script editing and approval.
- Reusable character profiles (appearance, wardrobe, visual style and notes).
- Scene planner for approved scripts: scene headings, estimated durations, dialogue/narration, visual direction, camera direction and image prompts.

## Run locally on Windows

Backend — PowerShell terminal 1:
```powershell
cd content_factory\backend
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```
API docs: http://localhost:8000/docs

Frontend — PowerShell terminal 2:
```powershell
cd content_factory\frontend
npm.cmd install
npm.cmd run dev
```
Dashboard: http://localhost:5173

## Phase 3 workflow
1. Open Character Library and create recurring character profiles. Keep face, hair, body shape and wardrobe descriptions stable.
2. Open Scene Planner and select an approved script.
3. Generate a scene plan. Existing character profiles are attached to each scene prompt.
4. Review the scene breakdown and copy/refine image prompts before image generation is enabled.

## Phase 3 API
- `POST /api/characters` — create a character profile.
- `GET /api/characters` — list character profiles.
- `POST /api/scripts/{script_id}/plan-scenes` — create scene plan for an approved script; accepts `{"character_ids":["..."]}`.
- `GET /api/scripts/{script_id}/scenes` — retrieve scene plan.
- `PATCH /api/scenes/{scene_id}` — update scene text/direction or status.

## Cost and safety guardrails
- No paid AI API, cloud GPU or image-generation service is started automatically.
- Phase 3 creates structured visual prompts; it does not yet generate image/video files.
- Human approval remains required before rendering or publishing.
- Use original fictional characters and properly licensed assets. Verify factual claims in informational content.

## Next phases
4. Image-provider adapters and image generation, with local/open-source first and optional low-cost hosted fallback.
5. Voice, FFmpeg video assembly, subtitles and quality checks.
6. YouTube OAuth, manual approval before uploads, scheduling and analytics.
