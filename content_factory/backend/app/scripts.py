"""Phase 2 script generation and human-review endpoints."""
from __future__ import annotations
import json
import os
import sqlite3
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

APP_DIR = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.getenv("CONTENT_FACTORY_DB", str(APP_DIR / "data" / "content_factory.db")))
router = APIRouter(prefix="/api", tags=["content scripts"])

def db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def initialize_scripts_db():
    conn = db()
    try:
        conn.execute("""CREATE TABLE IF NOT EXISTS content_items (
            id TEXT PRIMARY KEY, channel_id TEXT, title TEXT NOT NULL, topic TEXT NOT NULL,
            audience TEXT NOT NULL, language TEXT NOT NULL, category_id TEXT NOT NULL,
            production_style TEXT NOT NULL, duration_seconds INTEGER NOT NULL,
            script_text TEXT NOT NULL, generator TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'draft',
            created_at TEXT NOT NULL)""")
        conn.commit()
    finally:
        conn.close()

class ScriptGenerate(BaseModel):
    channel_id: str | None = None
    title: str = Field(min_length=3, max_length=160)
    topic: str = Field(min_length=5, max_length=1000)
    audience: str = Field(default="General audience", min_length=2, max_length=160)
    language: str = Field(default="Telugu", min_length=2, max_length=40)
    category_id: str = Field(default="animated")
    production_style: str = Field(default="3d_cartoon")
    duration_seconds: int = Field(default=45, ge=15, le=600)

class ScriptUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=160)
    script_text: str | None = Field(default=None, min_length=20)
    status: str | None = None

STYLES = {
    "animated": ["3d_cartoon", "2d_animation"],
    "realistic": ["cinematic", "fictional_characters"],
    "faceless": ["explainer", "documentary", "facts"],
}

def make_prompt(p):
    return ("Write an original short video script. Language: " + p.language +
        ". Category: " + p.category_id + ". Style: " + p.production_style +
        ". Audience: " + p.audience + ". Duration: " + str(p.duration_seconds) +
        " seconds. Title: " + p.title + ". Topic: " + p.topic +
        ". Include a hook, timed scenes, visual directions, dialogue, captions, and ending. "
        "For animated family comedy, put visual instructions only on lines beginning VISUAL:. "
        "Put every spoken line on its own line using exactly NANNA: spoken Telugu dialogue or KARTHIK: spoken Telugu dialogue. "
        "Use natural colloquial Telugu script. Never put camera directions, image prompts, emotions, or stage instructions in spoken dialogue. "
        "Do not use generic DIALOGUE: labels. Keep it original; do not use copyrighted characters or invent factual claims. Plain text only.")

def local_model(prompt):
    model = os.getenv("OLLAMA_MODEL", "").strip()
    if not model:
        return None
    url = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434/api/generate")
    body = json.dumps({"model": model, "prompt": prompt, "stream": False}).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=75) as response:
            result = json.loads(response.read().decode("utf-8"))
        answer = result.get("response", "").strip()
        return answer if len(answer) >= 40 else None
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError):
        return None

def starter_script(p):
    if p.category_id == "faceless":
        return ("HOOK (0-5s)\n" + p.topic + " — here's what viewers will learn.\n\n"
            "SCENE 1 — INTRO\nVISUAL: A clear title card and relevant illustrative footage.\n"
            "NARRATION: Introduce the key question.\n\nSCENE 2 — EXPLANATION\n"
            "VISUAL: Show two or three points with readable captions.\n"
            "NARRATION: Explain each point; verify factual claims against reliable sources.\n\n"
            "ENDING\nVISUAL: Recap card.\nNARRATION: Summarise the takeaway and invite viewers to follow.")
    if p.category_id == "realistic":
        return ("HOOK (0-5s)\nA fictional character encounters an unexpected situation about " + p.topic + ".\n\n"
            "SCENE 1 — ESTABLISHING\nVISUAL: Cinematic wide shot introducing fictional characters and setting.\n"
            "DIALOGUE: Establish the situation.\n\nSCENE 2 — CONFLICT\n"
            "VISUAL: Medium close-ups and reaction shots.\nDIALOGUE: Reveal a misunderstanding or emotional conflict.\n\n"
            "SCENE 3 — PAYOFF\nVISUAL: Resolve the moment with a memorable final shot.\n"
            "DIALOGUE: Deliver an original conclusion and brief call to action.")
    return ("HOOK (0-5s)\nA funny or surprising moment about " + p.topic + ".\n\n"
        "SCENE 1 — SETUP\nVISUAL: Introduce the recurring characters and location.\n"
        "DIALOGUE: Establish an everyday situation.\n\nSCENE 2 — COMEDY\n"
        "VISUAL: Show reactions and a visual gag.\nDIALOGUE: Build the joke through character-specific dialogue.\n\n"
        "SCENE 3 — PUNCHLINE\nVISUAL: Hold on the reaction for comic timing.\n"
        "DIALOGUE: Finish with an original punchline and a question for viewers.")

@router.post("/scripts/generate", status_code=201)
def generate_script(p: ScriptGenerate):
    if p.category_id not in STYLES or p.production_style not in STYLES[p.category_id]:
        raise HTTPException(status_code=422, detail="Unsupported category or production style")
    conn = db()
    try:
        if p.channel_id and not conn.execute("SELECT id FROM channels WHERE id=?", (p.channel_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Channel not found")
    finally:
        conn.close()
    script = local_model(make_prompt(p))
    generator = "ollama_local" if script else "starter_template"
    if not script:
        script = starter_script(p)
    item = {"id": str(uuid4()), "channel_id": p.channel_id, "title": p.title.strip(),
        "topic": p.topic.strip(), "audience": p.audience.strip(), "language": p.language.strip(),
        "category_id": p.category_id, "production_style": p.production_style,
        "duration_seconds": p.duration_seconds, "script_text": script, "generator": generator,
        "status": "draft", "created_at": datetime.now(timezone.utc).isoformat()}
    conn = db()
    try:
        conn.execute("""INSERT INTO content_items
            (id,channel_id,title,topic,audience,language,category_id,production_style,duration_seconds,script_text,generator,status,created_at)
            VALUES (:id,:channel_id,:title,:topic,:audience,:language,:category_id,:production_style,:duration_seconds,:script_text,:generator,:status,:created_at)""", item)
        conn.commit()
    finally:
        conn.close()
    return item

@router.get("/scripts")
def list_scripts():
    conn = db()
    try:
        return [dict(row) for row in conn.execute("SELECT * FROM content_items ORDER BY created_at DESC").fetchall()]
    finally:
        conn.close()

@router.patch("/scripts/{script_id}")
def update_script(script_id: str, p: ScriptUpdate):
    changes = p.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=400, detail="No changes supplied")
    if "status" in changes and changes["status"] not in {"draft", "approved", "archived"}:
        raise HTTPException(status_code=422, detail="Status must be draft, approved or archived")
    conn = db()
    try:
        if not conn.execute("SELECT id FROM content_items WHERE id=?", (script_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Script not found")
        for key, value in changes.items():
            if key not in {"title", "script_text", "status"}:
                raise HTTPException(status_code=422, detail="Unsupported field")
            conn.execute("UPDATE content_items SET " + key + "=? WHERE id=?", (value, script_id))
        conn.commit()
        return dict(conn.execute("SELECT * FROM content_items WHERE id=?", (script_id,)).fetchone())
    finally:
        conn.close()
