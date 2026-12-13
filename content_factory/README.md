# AI Content Factory — Phases 1–4

A budget-first multi-channel content production control plane. The existing AI Navvula Adda bot remains isolated from this application under `content_factory/`.

## Capabilities
- FastAPI + SQLite channel registry.
- React + Vite dashboard.
- Three production categories: animated, realistic and faceless.
- Script Studio with optional local Ollama generation and clearly labelled starter-template fallback.
- Human review, script editing and approval.
- Reusable character profiles (appearance, wardrobe, visual style and notes).
- Scene planner for approved scripts: scene headings, estimated durations, dialogue/narration, visual direction, camera direction and image prompts.
- Local Phase 4 video renderer: uses uploaded character reference images, scene cards, slow camera movement and FFmpeg to create vertical MP4 previews.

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

## Phase 4 video rendering
1. Install backend dependencies again so Pillow and `imageio-ffmpeg` are available.
2. Upload at least one JPG, PNG or WEBP reference image in Character Library.
3. Approve the script and generate its scene plan.
4. Use the Video Generation panel and select that approved script. Rendering runs locally and produces a 720×1280, 24 FPS MP4.
5. Preview the MP4 in the dashboard and download it after review.
6. Optional background music: place a properly licensed MP3 at `content_factory/backend/data/background_music.mp3`, or set `CONTENT_FACTORY_BACKGROUND_MUSIC` to another local file path.

The renderer makes a motion-comic video from the actual uploaded character images with gentle zoom movement and scene dialogue text. It does not generate new poses, character lip-sync or synthetic speech. Rendering is CPU-based and may take a few minutes. Keep the backend terminal running during rendering.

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
5. Optional voice generation, richer scene animation and audio controls.
6. YouTube OAuth, manual approval before uploads, scheduling and analytics.
