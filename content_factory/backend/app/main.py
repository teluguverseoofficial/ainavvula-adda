"""Phase 1 API: local dashboard, categories and channel registry."""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from .scripts import router as scripts_router, initialize_scripts_db
from .visual import router as visual_router, initialize_visual_db
from .video import router as video_router, initialize_video_db

APP_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DB = APP_DIR / "data" / "content_factory.db"
DATABASE_PATH = Path(os.getenv("CONTENT_FACTORY_DB", str(DEFAULT_DB)))

CATEGORIES = [
    {"id": "animated", "name": "Animated entertainment", "styles": ["3d_cartoon", "2d_animation"]},
    {"id": "realistic", "name": "Realistic AI video", "styles": ["cinematic", "fictional_characters"]},
    {"id": "faceless", "name": "Faceless information", "styles": ["explainer", "documentary", "facts"]},
]

class ChannelCreate(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    language: str = Field(default="Telugu", min_length=2, max_length=40)
    category_id: str = Field(default="animated")
    production_style: str = Field(default="3d_cartoon")
    youtube_channel_url: str | None = None

@contextmanager
def connection() -> Iterator[sqlite3.Connection]:
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def initialize_database() -> None:
    with connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS channels (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                language TEXT NOT NULL,
                category_id TEXT NOT NULL,
                production_style TEXT NOT NULL,
                youtube_channel_url TEXT,
                status TEXT NOT NULL DEFAULT 'setup',
                created_at TEXT NOT NULL
            )
            """
        )

app = FastAPI(
    title="AI Content Factory API",
    version="0.1.0",
    description="Phase 1 local control plane for multi-channel AI video production.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(scripts_router)
app.include_router(visual_router)
app.include_router(video_router)

@app.on_event("startup")
def on_startup() -> None:
    initialize_database()
    initialize_scripts_db()
    initialize_visual_db()
    initialize_video_db()

@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "service": "ai-content-factory-api", "phase": 4}

@app.get("/api/categories")
def list_categories() -> list[dict]:
    return CATEGORIES

@app.get("/api/channels")
def list_channels() -> list[dict]:
    with connection() as conn:
        rows = conn.execute(
            "SELECT * FROM channels ORDER BY created_at DESC"
        ).fetchall()
    return [dict(row) for row in rows]

@app.post("/api/channels", status_code=201)
def create_channel(payload: ChannelCreate) -> dict:
    category = next((item for item in CATEGORIES if item["id"] == payload.category_id), None)
    if category is None:
        raise HTTPException(status_code=422, detail="Unsupported category_id")
    if payload.production_style not in category["styles"]:
        raise HTTPException(status_code=422, detail="production_style is not supported for this category")

    channel = {
        "id": str(uuid4()),
        "name": payload.name.strip(),
        "language": payload.language.strip(),
        "category_id": payload.category_id,
        "production_style": payload.production_style,
        "youtube_channel_url": payload.youtube_channel_url,
        "status": "setup",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    with connection() as conn:
        conn.execute(
            """INSERT INTO channels
            (id, name, language, category_id, production_style, youtube_channel_url, status, created_at)
            VALUES (:id, :name, :language, :category_id, :production_style,
                    :youtube_channel_url, :status, :created_at)""",
            channel,
        )
    return channel

@app.get("/api/jobs")
def list_jobs() -> list[dict]:
    # Production jobs arrive in Phase 2; keep this endpoint stable for the dashboard.
    return []
