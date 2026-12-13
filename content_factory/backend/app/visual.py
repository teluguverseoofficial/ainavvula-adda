"""Phase 3: reusable character profiles and approved-script scene planning."""
from __future__ import annotations
import os, re, sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from fastapi import APIRouter, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

APP_DIR = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.getenv("CONTENT_FACTORY_DB", str(APP_DIR / "data" / "content_factory.db")))
router = APIRouter(prefix="/api", tags=["visual production"])

def db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c

def initialize_visual_db():
    c = db()
    try:
        c.execute("""CREATE TABLE IF NOT EXISTS characters (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL,
            appearance TEXT NOT NULL, wardrobe TEXT NOT NULL, style TEXT NOT NULL,
            reference_notes TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL)""")
        columns = {row["name"] for row in c.execute("PRAGMA table_info(characters)").fetchall()}
        if "image_filename" not in columns:
            c.execute("ALTER TABLE characters ADD COLUMN image_filename TEXT")
        c.execute("""CREATE TABLE IF NOT EXISTS script_characters (
            script_id TEXT NOT NULL, character_id TEXT NOT NULL,
            PRIMARY KEY (script_id, character_id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS scene_plans (
            id TEXT PRIMARY KEY, script_id TEXT NOT NULL, scene_number INTEGER NOT NULL,
            heading TEXT NOT NULL, duration_seconds INTEGER NOT NULL, dialogue TEXT NOT NULL,
            visual_direction TEXT NOT NULL, camera_direction TEXT NOT NULL,
            image_prompt TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'planned',
            created_at TEXT NOT NULL)""")
        c.commit()
    finally:
        c.close()

class CharacterCreate(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    role: str = Field(min_length=2, max_length=120)
    appearance: str = Field(min_length=10, max_length=1200)
    wardrobe: str = Field(min_length=3, max_length=500)
    style: str = Field(default="3d_cartoon", max_length=80)
    reference_notes: str = Field(default="", max_length=1000)

class ScenePlanRequest(BaseModel):
    character_ids: list[str] = Field(default_factory=list)

@router.post("/characters", status_code=201)
def create_character(p: CharacterCreate):
    item = {
        "id": str(uuid4()), "name": p.name.strip(), "role": p.role.strip(),
        "appearance": p.appearance.strip(), "wardrobe": p.wardrobe.strip(),
        "style": p.style, "reference_notes": p.reference_notes.strip(),
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    c = db()
    try:
        c.execute("""INSERT INTO characters
            (id,name,role,appearance,wardrobe,style,reference_notes,created_at)
            VALUES (:id,:name,:role,:appearance,:wardrobe,:style,:reference_notes,:created_at)""", item)
        c.commit()
    finally:
        c.close()
    return item

IMAGE_DIR = APP_DIR / "data" / "character_images"
ALLOWED_IMAGE_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
MAX_IMAGE_BYTES = 8 * 1024 * 1024

@router.post("/characters/{character_id}/image")
async def upload_character_image(character_id: str, file: UploadFile = File(...)):
    if file.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=415, detail="Upload a JPG, PNG or WEBP image.")
    c = db()
    try:
        row = c.execute("SELECT image_filename FROM characters WHERE id=?", (character_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Character not found")
        data = await file.read(MAX_IMAGE_BYTES + 1)
        if not data or len(data) > MAX_IMAGE_BYTES:
            raise HTTPException(status_code=413, detail="Image must be between 1 byte and 8 MB.")
        IMAGE_DIR.mkdir(parents=True, exist_ok=True)
        filename = character_id + ALLOWED_IMAGE_TYPES[file.content_type]
        (IMAGE_DIR / filename).write_bytes(data)
        old = row["image_filename"]
        c.execute("UPDATE characters SET image_filename=? WHERE id=?", (filename, character_id))
        c.commit()
        if old and old != filename:
            try:
                (IMAGE_DIR / old).unlink(missing_ok=True)
            except OSError:
                pass
        return {"character_id": character_id, "image_url": "/api/characters/" + character_id + "/image", "filename": filename}
    finally:
        c.close()

@router.get("/characters/{character_id}/image")
def get_character_image(character_id: str):
    c = db()
    try:
        row = c.execute("SELECT image_filename FROM characters WHERE id=?", (character_id,)).fetchone()
        if not row or not row["image_filename"]:
            raise HTTPException(status_code=404, detail="No reference image uploaded")
        path = IMAGE_DIR / row["image_filename"]
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Reference image file is missing")
        return FileResponse(path)
    finally:
        c.close()

@router.get("/characters")
def list_characters():
    c = db()
    try:
        items = [dict(x) for x in c.execute("SELECT * FROM characters ORDER BY created_at DESC").fetchall()]
        for item in items:
            item["image_url"] = "/api/characters/" + item["id"] + "/image" if item.get("image_filename") else None
        return items
    finally:
        c.close()

def split_scenes(script):
    groups, current = [], None
    for line in script.splitlines():
        s = re.sub(r"^[#*\s]+|[*\s]+$", "", line.strip())
        if not s:
            continue
        if re.match(r"^(HOOK|SCENE\s*\\d+|ENDING|INTRO|OUTRO)(\s*[-—:]|$)", s, re.I):
            if current:
                groups.append(current)
            current = {"heading": s, "lines": []}
        elif current:
            current["lines"].append(s)
    if current:
        groups.append(current)
    if not groups:
        groups = [{"heading": "SCENE 1 — SCRIPT", "lines": [x.strip() for x in script.splitlines() if x.strip()]}]
    return groups

@router.post("/scripts/{script_id}/plan-scenes", status_code=201)
def plan_scenes(script_id: str, p: ScenePlanRequest):
    c = db()
    try:
        script = c.execute("SELECT * FROM content_items WHERE id=?", (script_id,)).fetchone()
        if not script:
            raise HTTPException(status_code=404, detail="Script not found")
        if script["status"] != "approved":
            raise HTTPException(status_code=409, detail="Only approved scripts can be planned")
        chars = []
        if p.character_ids:
            marks = ",".join("?" for _ in p.character_ids)
            chars = [dict(x) for x in c.execute(f"SELECT * FROM characters WHERE id IN ({marks})", p.character_ids).fetchall()]
            if len(chars) != len(set(p.character_ids)):
                raise HTTPException(status_code=422, detail="One or more characters were not found")
        if c.execute("SELECT id FROM scene_plans WHERE script_id=?", (script_id,)).fetchone():
            raise HTTPException(status_code=409, detail="A scene plan already exists for this script")
        c.execute("DELETE FROM script_characters WHERE script_id=?", (script_id,))
        for character_id in p.character_ids:
            c.execute("INSERT OR IGNORE INTO script_characters (script_id,character_id) VALUES (?,?)", (script_id, character_id))
        groups = split_scenes(script["script_text"])
        total = max(1, int(script["duration_seconds"]))
        per = max(3, total // len(groups))
        created, now = [], datetime.now(timezone.utc).isoformat()
        character_text = "; ".join(
            f'{x["name"]}: {x["appearance"]}; wardrobe: {x["wardrobe"]}' for x in chars
        ) or "No character profile selected"
        for i, g in enumerate(groups, 1):
            visual_lines = [x.split(":", 1)[1].strip() for x in g["lines"] if x.upper().startswith(("VISUAL:", "ACTION:"))]
            visual = " ".join(visual_lines) or "Show the characters reacting naturally to the scene situation."
            dialogue_lines = []
            for raw_line in g["lines"]:
                clean_line = re.sub(r"^[#*\s]+|[*\s]+$", "", raw_line.strip())
                line = re.sub(r"^(DIALOGUE|NARRATION|VOICEOVER)\s*:\s*", "", clean_line, flags=re.I)
                match = re.match(r"^(NANNA|KARTHIK|NARRATOR|NARRATION)\s*:\s*(.+)$", line, flags=re.I)
                if match:
                    key = match.group(1).upper()
                    speaker = {"NANNA": "Nanna", "KARTHIK": "Karthik", "NARRATOR": "Narrator", "NARRATION": "Narrator"}[key]
                    dialogue_lines.append({"speaker": speaker, "text": match.group(2).strip()})
            dialogue = __import__("json").dumps(dialogue_lines, ensure_ascii=False)
            camera = "Vertical 9:16 composition, clear subject framing, expressive readable action, consistent lighting."
            prompt = (
                f'Original {script["production_style"]} video frame, vertical 9:16. '
                f'Title: {script["title"]}. {g["heading"]}. Visual: {visual}. '
                f'Characters: {character_text}. Keep the same facial features, hairstyle, body proportions and wardrobe '
                f'for recurring characters. Style: {script["production_style"]}. '
                'No captions, logos or watermarks.'
            )
            item = {
                "id": str(uuid4()), "script_id": script_id, "scene_number": i,
                "heading": g["heading"], "duration_seconds": per if i < len(groups) else max(3, total - per * (len(groups)-1)),
                "dialogue": dialogue, "visual_direction": visual, "camera_direction": camera,
                "image_prompt": prompt, "status": "planned", "created_at": now
            }
            c.execute("""INSERT INTO scene_plans
                (id,script_id,scene_number,heading,duration_seconds,dialogue,visual_direction,
                 camera_direction,image_prompt,status,created_at)
                VALUES (:id,:script_id,:scene_number,:heading,:duration_seconds,:dialogue,
                 :visual_direction,:camera_direction,:image_prompt,:status,:created_at)""", item)
            created.append(item)
        c.commit()
        return {"script_id": script_id, "scene_count": len(created), "scenes": created}
    finally:
        c.close()

@router.get("/scripts/{script_id}/scenes")
def get_scenes(script_id: str):
    c = db()
    try:
        return [dict(x) for x in c.execute("SELECT * FROM scene_plans WHERE script_id=? ORDER BY scene_number", (script_id,)).fetchall()]
    finally:
        c.close()

@router.patch("/scenes/{scene_id}")
def update_scene(scene_id: str, p: dict):
    allowed = {"heading", "duration_seconds", "dialogue", "visual_direction", "camera_direction", "image_prompt", "status"}
    changes = {k: v for k, v in p.items() if k in allowed}
    if not changes:
        raise HTTPException(status_code=400, detail="No editable fields supplied")
    if "status" in changes and changes["status"] not in {"planned", "approved", "rejected"}:
        raise HTTPException(status_code=422, detail="Invalid scene status")
    c = db()
    try:
        if not c.execute("SELECT id FROM scene_plans WHERE id=?", (scene_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Scene not found")
        for key, value in changes.items():
            c.execute("UPDATE scene_plans SET " + key + "=? WHERE id=?", (value, scene_id))
        c.commit()
        return dict(c.execute("SELECT * FROM scene_plans WHERE id=?", (scene_id,)).fetchone())
    finally:
        c.close()


@router.delete("/characters/{character_id}")
def delete_character(character_id: str):
    c = db()
    try:
        row = c.execute("SELECT image_filename FROM characters WHERE id=?", (character_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Character not found")
        c.execute("DELETE FROM script_characters WHERE character_id=?", (character_id,))
        c.execute("DELETE FROM characters WHERE id=?", (character_id,))
        c.commit()
        if row["image_filename"]:
            try:
                (IMAGE_DIR / row["image_filename"]).unlink(missing_ok=True)
            except OSError:
                pass
        return {"deleted": True, "character_id": character_id}
    finally:
        c.close()
