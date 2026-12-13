"""Phase 4: local FFmpeg video rendering from scene plans and uploaded character references."""
from __future__ import annotations

import os
import asyncio
import math
import re
import importlib.util
import json
import sqlite3
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from fastapi.responses import FileResponse
from PIL import Image, ImageDraw, ImageFont, ImageOps

APP_DIR = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.getenv("CONTENT_FACTORY_DB", str(APP_DIR / "data" / "content_factory.db")))
DATA_DIR = APP_DIR / "data"
IMAGE_DIR = DATA_DIR / "character_images"
RENDER_DIR = DATA_DIR / "renders"
router = APIRouter(prefix="/api", tags=["video rendering"])

WIDTH, HEIGHT, FPS = 720, 1280, 24
MAX_SCENES = 20

class RenderRequest(BaseModel):
    voice_enabled: bool = True
    voice_name: str = Field(default="te-IN-MohanNeural", pattern=r"^te-IN-(Mohan|Shruti)Neural$")


def db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def initialize_video_db():
    conn = db()
    try:
        conn.execute("""CREATE TABLE IF NOT EXISTS video_renders (
            id TEXT PRIMARY KEY, script_id TEXT NOT NULL, status TEXT NOT NULL,
            filename TEXT, duration_seconds INTEGER NOT NULL DEFAULT 0,
            error TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL)""")
        conn.commit()
    finally:
        conn.close()


def ffmpeg_path():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="FFmpeg is unavailable. Install the backend requirements again.") from exc


def find_font():
    candidates = [
        os.getenv("CONTENT_FACTORY_FONT", ""),
        r"C:\Windows\Fonts\Nirmala.ttf",
        r"C:\Windows\Fonts\NirmalaS.ttf",
        r"C:\Windows\Fonts\NirmalaB.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansTelugu-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def get_font(size):
    path = find_font()
    if path:
        try:
            return ImageFont.truetype(path, size=size, layout_engine=ImageFont.Layout.RAQM)
        except Exception:
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def wrap_text(draw, text, font, max_width):
    words = str(text or "").split()
    lines, current = [], ""
    for word in words:
        trial = f"{current} {word}".strip()
        if current and draw.textbbox((0, 0), trial, font=font)[2] > max_width:
            lines.append(current)
            current = word
        else:
            current = trial
    if current:
        lines.append(current)
    return lines or [""]


def rounded_cover(image_path, size):
    im = Image.open(image_path).convert("RGB")
    im = ImageOps.fit(im, size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.35))
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=26, fill=255)
    out = Image.new("RGB", size, "#182233")
    out.paste(im, (0, 0), mask)
    return out


def scene_dialogue_items(scene):
    raw = str(scene.get("dialogue") or "").strip()
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [item for item in parsed if isinstance(item, dict) and str(item.get("text", "")).strip()]
    except (ValueError, TypeError):
        pass
    # Legacy plans may contain the whole scene body, including visual prompts.
    # Only recover explicitly speaker-tagged lines; never speak unlabelled scene text.
    items = []
    for line in raw.splitlines():
        match = __import__("re").match(r"^(NANNA|KARTHIK|NARRATOR)\s*:\s*(.+)$", line.strip(), flags=__import__("re").I)
        if match:
            key = match.group(1).upper()
            speaker = {"NANNA": "Nanna", "KARTHIK": "Karthik", "NARRATOR": "Narrator"}[key]
            items.append({"speaker": speaker, "text": match.group(2).strip()})
    return items


def make_scene_card(scene, characters, script_title, index, total, output_path):
    canvas = Image.new("RGB", (WIDTH, HEIGHT), "#101725")
    draw = ImageDraw.Draw(canvas)
    # Subtle vertical gradient background.
    for y in range(HEIGHT):
        t = y / HEIGHT
        color = (17 + int(8 * t), 25 + int(8 * t), 39 + int(12 * t))
        draw.line((0, y, WIDTH, y), fill=color)

    title_font = get_font(34)
    label_font = get_font(20)
    dialogue_font = get_font(28)
    small_font = get_font(17)

    draw.rounded_rectangle((34, 30, WIDTH - 34, 118), radius=22, fill="#202c3d", outline="#3b4a60", width=2)
    draw.text((58, 48), script_title[:42], font=title_font, fill="#eff5e6")
    draw.text((WIDTH - 145, 82), f"{index:02d}/{total:02d}", font=small_font, fill="#b9e77b")

    heading = str(scene.get("heading") or f"Scene {index}")
    draw.text((42, 145), heading[:58], font=label_font, fill="#c9ed91")

    dialogue_items = scene_dialogue_items(scene)
    # Show one full-frame character per shot, selected from the first speaking role.
    speaker = str(dialogue_items[0].get("speaker", "")).strip().lower() if dialogue_items else ""
    selected = next((c for c in characters if speaker and speaker in str(c["name"]).strip().lower()), None)
    if selected is None and characters:
        selected = characters[(index - 1) % len(characters)]
    if selected:
        portrait = rounded_cover(selected["image_path"], (WIDTH, 690))
        canvas.paste(portrait, (0, 185))
        draw.rectangle((0, 185, WIDTH, 875), outline="#52627a", width=3)
        draw.rounded_rectangle((22, 790, WIDTH - 22, 850), radius=16, fill="#111925")
        name_font = get_font(25)
        name = str(selected["name"])[:28]
        bbox = draw.textbbox((0, 0), name, font=name_font)
        draw.text(((WIDTH - (bbox[2] - bbox[0])) // 2, 803), name, font=name_font, fill="#ffffff")
    else:
        draw.rounded_rectangle((35, 220, WIDTH - 35, 850), radius=24, fill="#263449")
        draw.text((110, 480), "AI NAVVULA ADDA", font=title_font, fill="#c9ed91")

    dialogue = "\n".join(str(item.get("speaker", "Narrator")) + ": " + str(item.get("text", "")) for item in dialogue_items)
    visual = str(scene.get("visual_direction") or "")
    draw.rounded_rectangle((34, 820, WIDTH - 34, 1218), radius=26, fill="#202c3d", outline="#3b4a60", width=2)
    draw.text((58, 846), "DIALOGUE / NARRATION", font=small_font, fill="#c9ed91")
    y = 890
    for line in wrap_text(draw, dialogue, dialogue_font, WIDTH - 116)[:5]:
        draw.text((58, y), line, font=dialogue_font, fill="#ffffff")
        y += 43
    if visual and visual.strip() != dialogue.strip():
        draw.text((58, 1138), "VISUAL: " + visual[:65], font=small_font, fill="#aebbd0")
    canvas.save(output_path, quality=94)


def run_checked(command):
    proc = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode:
        message = (proc.stderr or proc.stdout or "FFmpeg render failed")[-1800:]
        raise RuntimeError(message)


def synthesize_telugu_line(text, voice, rate, pitch, output_path):
    import edge_tts
    async def save_audio():
        communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
        await communicate.save(str(output_path))
    try:
        asyncio.run(save_audio())
    except Exception as exc:
        raise RuntimeError(f"Telugu TTS failed for dialogue line: {text[:80]}. {exc}") from exc
    if not output_path.is_file() or output_path.stat().st_size < 800:
        raise RuntimeError("Telugu TTS returned an empty or invalid audio file.")
    from mutagen.mp3 import MP3
    return float(MP3(str(output_path)).info.length)


def render_script(script_id, request: RenderRequest):
    conn = db()
    try:
        script = conn.execute("SELECT * FROM content_items WHERE id=?", (script_id,)).fetchone()
        if not script:
            raise HTTPException(status_code=404, detail="Script not found")
        if script["status"] != "approved":
            raise HTTPException(status_code=409, detail="Approve the script before rendering.")
        scenes = [dict(row) for row in conn.execute(
            "SELECT * FROM scene_plans WHERE script_id=? ORDER BY scene_number", (script_id,)
        ).fetchall()]
        if not scenes:
            raise HTTPException(status_code=409, detail="Generate a scene plan before rendering.")
        if len(scenes) > MAX_SCENES:
            raise HTTPException(status_code=422, detail=f"A video can contain at most {MAX_SCENES} scenes.")
        if len(scenes) > max(1, int(script["duration_seconds"]) // 2):
            raise HTTPException(status_code=422, detail="There are too many scenes for this video duration. Reduce the scene count and try again.")
        selected_ids = [r["character_id"] for r in conn.execute("SELECT character_id FROM script_characters WHERE script_id=?", (script_id,)).fetchall()]
        if selected_ids:
            marks = ",".join("?" for _ in selected_ids)
            char_rows = conn.execute(
                f"SELECT id,name,image_filename FROM characters WHERE image_filename IS NOT NULL AND id IN ({marks}) ORDER BY created_at",
                selected_ids
            ).fetchall()
        else:
            # Compatibility for scene plans created before character associations were stored.
            char_rows = conn.execute(
                "SELECT id,name,image_filename FROM characters WHERE image_filename IS NOT NULL ORDER BY created_at"
            ).fetchall()
        characters = []
        for row in char_rows:
            image_path = IMAGE_DIR / row["image_filename"]
            if image_path.is_file():
                characters.append({"id": row["id"], "name": row["name"], "image_path": str(image_path)})
        if not characters:
            raise HTTPException(status_code=422, detail="Upload at least one character reference image in Character Library.")
        render_id = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            "INSERT INTO video_renders (id,script_id,status,created_at) VALUES (?,?,?,?)",
            (render_id, script_id, "rendering", now)
        )
        conn.commit()
        title = script["title"]
        target_duration = max(5, int(script["duration_seconds"]))
    finally:
        conn.close()

    RENDER_DIR.mkdir(parents=True, exist_ok=True)
    output_name = f"{render_id}.mp4"
    output_path = RENDER_DIR / output_name
    ffmpeg = ffmpeg_path()
    try:
        with tempfile.TemporaryDirectory(prefix="content-factory-") as tmp:
            temp = Path(tmp)
            segment_paths = []
            weights = [max(1, int(s.get("duration_seconds") or 1)) for s in scenes]
            total_weight = sum(weights)
            durations = [max(1, int(target_duration * w / total_weight)) for w in weights]
            while sum(durations) > target_duration:
                idx = max((i for i, value in enumerate(durations) if value > 1), key=lambda i: durations[i], default=None)
                if idx is None:
                    break
                durations[idx] -= 1
            durations[-1] += target_duration - sum(durations)
            voice_segments = []
            voice_concat = None
            if request.voice_enabled:
                # Generate and measure every spoken line before rendering video so speech is never cut off.
                for i, scene in enumerate(scenes, 1):
                    dialogue_items = scene_dialogue_items(scene)
                    if not dialogue_items:
                        continue
                    for item in dialogue_items:
                        spoken = str(item.get("text") or "").strip()
                        if not spoken:
                            continue
                        if not any("\\u0c00" <= ch <= "\\u0c7f" for ch in spoken):
                            raise HTTPException(status_code=422, detail=f"Scene {i} contains dialogue that is not written in Telugu script. Add natural Telugu dialogue under NANNA: or KARTHIK: and regenerate the scene plan.")
                    line_files = []
                    spoken_duration = 0.0
                    for line_no, item in enumerate(dialogue_items, 1):
                        speaker = str(item.get("speaker") or "Narrator").strip().lower()
                        if speaker == "nanna":
                            rate, pitch = "-10%", "-6Hz"
                        elif speaker == "karthik":
                            rate, pitch = "+10%", "+8Hz"
                        else:
                            rate, pitch = "+0%", "+0Hz"
                        line_file = temp / f"voice_{i:02d}_{line_no:02d}.mp3"
                        line_duration = synthesize_telugu_line(str(item.get("text", "")).strip(), request.voice_name, rate, pitch, line_file)
                        spoken_duration += line_duration
                        line_files.append(line_file)
                    line_list = temp / f"voice_lines_{i:02d}.txt"
                    line_list.write_text("".join("file '" + p.as_posix() + "'\\n" for p in line_files), encoding="utf-8")
                    voice_raw = temp / f"voice_raw_{i:02d}.mp3"
                    run_checked([ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(line_list), "-c:a", "libmp3lame", "-q:a", "4", str(voice_raw)])
                    durations[i - 1] = max(durations[i - 1], int(math.ceil(spoken_duration + 0.8)))
                    voice_segment = temp / f"voice_{i:02d}.mp3"
                    run_checked([ffmpeg, "-y", "-i", str(voice_raw), "-af", "apad", "-t", str(durations[i - 1]), "-ar", "44100", "-ac", "2", str(voice_segment)])
                    voice_segments.append(voice_segment)
                    # Preserve silence for scenes with no spoken line so audio stays aligned.
                if not any(scene_dialogue_items(s) for s in scenes):
                    raise HTTPException(status_code=422, detail="No Telugu dialogue was found in this scene plan. Add NANNA: and KARTHIK: spoken lines, then create a new scene plan.")
                if len(voice_segments) != len(scenes):
                    aligned_segments = []
                    voice_index = 0
                    for i, scene in enumerate(scenes, 1):
                        if scene_dialogue_items(scene):
                            aligned_segments.append(voice_segments[voice_index])
                            voice_index += 1
                        else:
                            silent = temp / f"voice_silence_{i:02d}.mp3"
                            run_checked([ffmpeg, "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", str(durations[i - 1]), str(silent)])
                            aligned_segments.append(silent)
                    voice_segments = aligned_segments

            # Build one full-frame shot per scene; no side-by-side portrait tiles.
            segment_paths = []
            for i, (scene, seconds) in enumerate(zip(scenes, durations), 1):
                card_path = temp / f"scene_{i:02d}.jpg"
                segment_path = temp / f"segment_{i:02d}.mp4"
                make_scene_card(scene, characters, title, i, len(scenes), card_path)
                frames = seconds * FPS
                vf = ("scale=720:1280," f"zoompan=z='min(zoom+0.00045,1.06)':d=1:s=720x1280:fps={FPS}," "format=yuv420p")
                run_checked([ffmpeg, "-y", "-loop", "1", "-framerate", str(FPS), "-i", str(card_path), "-vf", vf,
                             "-frames:v", str(frames), "-an", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "25", "-pix_fmt", "yuv420p", str(segment_path)])
                segment_paths.append(segment_path)

            target_duration = sum(durations)
            concat_file = temp / "concat.txt"
            concat_file.write_text("".join(f"file '{p.as_posix()}'\\n" for p in segment_paths), encoding="utf-8")
            music_path = Path(os.getenv("CONTENT_FACTORY_BACKGROUND_MUSIC", str(DATA_DIR / "background_music.mp3")))
            if request.voice_enabled:
                voice_list = temp / "voice_concat.txt"
                voice_list.write_text("".join(f"file '{p.as_posix()}'\\n" for p in voice_segments), encoding="utf-8")
                voice_concat = temp / "voice_all.mp3"
                run_checked([ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(voice_list), "-c:a", "libmp3lame", "-q:a", "4", str(voice_concat)])

            cmd = [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file)]
            if voice_concat and music_path.is_file():
                cmd += ["-i", str(voice_concat), "-stream_loop", "-1", "-i", str(music_path),
                        "-filter_complex", "[1:a]volume=1.0[voice];[2:a]volume=0.10[music];[voice][music]amix=inputs=2:duration=first:dropout_transition=2[a]",
                        "-map", "0:v:0", "-map", "[a]", "-c:a", "aac", "-b:a", "128k", "-shortest"]
            elif voice_concat:
                cmd += ["-i", str(voice_concat), "-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", "128k", "-shortest"]
            elif music_path.is_file():
                cmd += ["-stream_loop", "-1", "-i", str(music_path), "-map", "0:v:0", "-map", "1:a:0",
                        "-af", "volume=0.12", "-c:a", "aac", "-b:a", "128k", "-shortest"]
            else:
                cmd += ["-an"]
            cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "25",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output_path)]
            run_checked(cmd)

        conn = db()
        try:
            conn.execute(
                "UPDATE video_renders SET status=?,filename=?,duration_seconds=? WHERE id=?",
                ("completed", output_name, target_duration, render_id)
            )
            conn.commit()
        finally:
            conn.close()
        return {"id": render_id, "script_id": script_id, "status": "completed",
                "duration_seconds": target_duration, "video_url": f"/api/renders/{render_id}/video",
                "download_url": f"/api/renders/{render_id}/download"}
    except Exception as exc:
        conn = db()
        try:
            conn.execute("UPDATE video_renders SET status=?,error=? WHERE id=?",
                         ("failed", str(exc)[:1800], render_id))
            conn.commit()
        finally:
            conn.close()
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(status_code=500, detail=f"Video render failed: {str(exc)[:900]}") from exc


@router.get("/video/capabilities")
def video_capabilities():
    try:
        ffmpeg = ffmpeg_path()
        available = Path(ffmpeg).is_file()
    except HTTPException:
        available = False
    conn = db()
    try:
        images = conn.execute("SELECT COUNT(*) FROM characters WHERE image_filename IS NOT NULL").fetchone()[0]
    finally:
        conn.close()
    return {"ffmpeg_available": available, "reference_images": images,
            "render_mode": "local_ffmpeg_motion_comic", "resolution": "720x1280", "fps": FPS,
            "voice_available": importlib.util.find_spec("edge_tts") is not None,
            "telugu_voices": ["te-IN-MohanNeural", "te-IN-ShrutiNeural"]}


@router.post("/scripts/{script_id}/render", status_code=201)
def create_video(script_id: str, request: RenderRequest = RenderRequest()):
    return render_script(script_id, request)


def get_render(render_id):
    conn = db()
    try:
        row = conn.execute("SELECT * FROM video_renders WHERE id=?", (render_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Render not found")
        return dict(row)
    finally:
        conn.close()


@router.get("/renders/{render_id}")
def render_status(render_id: str):
    item = get_render(render_id)
    return {**item, "video_url": f"/api/renders/{render_id}/video" if item["filename"] else None}


@router.get("/renders/{render_id}/video")
def stream_video(render_id: str):
    item = get_render(render_id)
    if item["status"] != "completed" or not item["filename"]:
        raise HTTPException(status_code=409, detail="Video is not ready.")
    path = RENDER_DIR / item["filename"]
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Rendered video file is missing.")
    return FileResponse(path, media_type="video/mp4")


@router.get("/renders/{render_id}/download")
def download_video(render_id: str):
    item = get_render(render_id)
    if item["status"] != "completed" or not item["filename"]:
        raise HTTPException(status_code=409, detail="Video is not ready.")
    path = RENDER_DIR / item["filename"]
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Rendered video file is missing.")
    return FileResponse(path, media_type="video/mp4", filename=f"ai-navvula-adda-{render_id[:8]}.mp4")
