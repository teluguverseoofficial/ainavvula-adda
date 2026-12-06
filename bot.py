import asyncio
import difflib
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import time
from pathlib import Path

import edge_tts
from google import genai
from google.genai import types
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

sys.stdout.reconfigure(line_buffering=True)

GEMINI_KEY = os.environ["GEMINI_API_KEY"]
TEXT_MODEL = os.getenv("GEMINI_TEXT_MODEL", "gemini-3.1-flash-lite")
HISTORY_FILE = Path("used_scenarios.json")
CLIPS_DIR = Path(os.getenv("CLIPS_LIBRARY_DIR", "clips_library"))
OUTPUT_FILE = Path("final_short.mp4")
SCENE_COUNT = 5
HISTORY_LIMIT = 200

client = genai.Client(
    api_key=GEMINI_KEY,
    http_options=types.HttpOptions(timeout=180000),
)


def load_used_history():
    try:
        data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def save_used_history(history):
    HISTORY_FILE.write_text(
        json.dumps(history[-HISTORY_LIMIT:], ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def normalize(value):
    value = (value or "").lower()
    value = re.sub(r"[^\w\s]", " ", value, flags=re.UNICODE)
    return " ".join(value.split())


def similarity(left, right):
    a, b = normalize(left), normalize(right)
    if not a or not b:
        return 0.0
    sequence_score = difflib.SequenceMatcher(None, a, b).ratio()
    words_a, words_b = set(a.split()), set(b.split())
    overlap = len(words_a & words_b) / max(1, len(words_a | words_b))
    return max(sequence_score, overlap)


def validate_kit(kit):
    required = ("scenario_key", "title", "description", "characters", "dialogue", "scenes")
    if not isinstance(kit, dict) or any(not kit.get(key) for key in required):
        raise ValueError("Gemini returned an incomplete comedy kit.")
    if len(kit["scenes"]) != SCENE_COUNT:
        raise ValueError(f"Expected exactly {SCENE_COUNT} scenes.")
    if not isinstance(kit["dialogue"], list) or len(kit["dialogue"]) < 4:
        raise ValueError("The script needs at least four dialogue lines.")
    for scene in kit["scenes"]:
        if not scene.get("caption") or not scene.get("visual_prompt"):
            raise ValueError("Every scene needs a caption and visual prompt.")
    return kit


def generate_fresh_telugu_comedy_kit():
    history = load_used_history()
    recent = history[-HISTORY_LIMIT:]
    avoid = [
        {
            "scenario_key": item.get("scenario_key", ""),
            "script": item.get("script", ""),
        }
        for item in recent
    ]

    prompt = f"""
You are the head comedy writer for the Telugu YouTube Shorts channel "AI Navvula Adda".
Create ONE genuinely original, laugh-out-loud Telugu comedy skit for Indian/Telugu viewers.

ANTI-REPETITION IS ESSENTIAL:
Previously used scenario keys and scripts:
{json.dumps(avoid, ensure_ascii=False)}
Do not reuse the same premise, conflict, punchline, character situation, or merely change names.
Choose a fresh everyday premise that is not in the history. Rotate naturally among family,
friends, workplace, neighbours, school/college, village/town life, shopping, transport,
technology, food, festivals and social situations.

STORY RULES:
- Natural spoken Telugu, lively and contemporary; no formal/news Telugu.
- Start with a strong hook in the first spoken line.
- Build a clear setup, escalation and surprising final punchline.
- Total spoken dialogue: about 65-90 Telugu words. Keep lines punchy with natural punctuation so voiceover sounds expressive and unhurried.
- Use only 2 or 3 recurring characters in this skit.
- Dialogue speakers must match the character names.
- Five scenes, each with a clear real-world visual action/reaction (facial expressions, hand gestures, phone checks, tea/food, everyday objects) that works with real live-action/phone clips.
- Avoid stereotypes, political persuasion, real celebrities, copyrighted characters and cruelty.

Return valid JSON only with exactly these keys:
{{
  "scenario_key": "unique short English label for the specific premise",
  "title": "catchy Telugu title with #Shorts #AINavvulaAdda",
  "description": "short Telugu description and relevant hashtags",
  "characters": [
    {{"name":"name","look":"specific age range, face, hair, build, clothing and visual identity"}}
  ],
  "dialogue": [
    {{"speaker":"character name","text":"one spoken Telugu line"}}
  ],
  "scenes": [
    {{"caption":"short Telugu beat caption","visual_prompt":"concise English action/reaction tags for clip matching (e.g. shock reaction, checking phone, pouring tea)"}}
  ]
}}
There must be exactly five scene objects. Do not include markdown fences.
"""

    models_to_try = [TEXT_MODEL, "gemini-3.1-flash-lite"]
    deduped_models = []
    for m in models_to_try:
        if m and m not in deduped_models:
            deduped_models.append(m)

    last_error = None
    for attempt in range(6):
        model_name = deduped_models[min(attempt // 2, len(deduped_models) - 1)]
        print(f"[1/4] Writing a fresh Telugu comedy script with {model_name} (attempt {attempt + 1})...")
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=1.0,
                ),
            )
            kit = validate_kit(json.loads(response.text))
            full_script = " ".join(line["text"].strip() for line in kit["dialogue"])
            candidate = f"{kit['scenario_key']} {full_script}"
            duplicate = False

            for old in recent:
                old_text = f"{old.get('scenario_key', '')} {old.get('script', '')}"
                if similarity(candidate, old_text) >= 0.72:
                    duplicate = True
                    break

            if duplicate:
                print("A similar premise was found in history; asking for a different story.")
                prompt += "\nIMPORTANT: Your previous attempt was too similar. Choose a completely different premise and punchline."
                continue

            kit["script"] = full_script
            fingerprint = hashlib.sha256(normalize(candidate).encode("utf-8")).hexdigest()
            history.append({
                "hash": fingerprint,
                "scenario_key": kit["scenario_key"],
                "script": full_script,
                "title": kit["title"],
            })
            save_used_history(history)
            return kit
        except Exception as error:
            last_error = error
            print(f"Script attempt {attempt + 1} ({model_name}) failed: {error}")
            time.sleep(6 if "429" in str(error) else 2)

    raise RuntimeError(f"Could not generate a sufficiently different comedy skit after six attempts: {last_error}")


def srt_timestamp(seconds):
    milliseconds = max(0, int(round(seconds * 1000)))
    hours, milliseconds = divmod(milliseconds, 3_600_000)
    minutes, milliseconds = divmod(milliseconds, 60_000)
    seconds_part, milliseconds = divmod(milliseconds, 1000)
    return f"{hours:02}:{minutes:02}:{seconds_part:02},{milliseconds:03}"


def media_duration(filename):
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(filename),
        ],
        capture_output=True, text=True, check=True,
    )
    return float(result.stdout.strip())


async def generate_voice_and_subtitles(dialogue):
    print("[2/4] Creating Telugu character dialogue and timed subtitles...")
    voice_map = {"male": "te-IN-MohanNeural", "female": "te-IN-ShrutiNeural"}
    character_voice = {}
    audio_files = []
    subtitle_entries = []
    cursor = 0.0

    for index, line in enumerate(dialogue):
        speaker = line["speaker"].strip()
        voice = character_voice.setdefault(
            speaker,
            voice_map["male"] if len(character_voice) % 2 == 0 else voice_map["female"],
        )
        text = line["text"].strip()
        filename = Path(f"dialogue_{index:02}.mp3")
        # Natural conversational speed so Telugu pronunciation stays clear and unhurried
        communicate = edge_tts.Communicate(text, voice, rate="+0%", pitch="+0Hz")
        await communicate.save(str(filename))
        duration = media_duration(filename)
        audio_files.append(filename)
        subtitle_entries.append(
            f"{index + 1}\n{srt_timestamp(cursor)} --> {srt_timestamp(cursor + duration)}\n{text}\n"
        )
        cursor += duration
        await asyncio.sleep(0.15)

    concat_file = Path("audio_concat.txt")
    concat_file.write_text(
        "".join(f"file '{path.resolve()}'\n" for path in audio_files),
        encoding="utf-8",
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
            "-i", str(concat_file), "-c:a", "libmp3lame", "-q:a", "3", "voice.mp3",
        ],
        check=True,
    )
    Path("subs.srt").write_text("\n".join(subtitle_entries), encoding="utf-8")
    return media_duration("voice.mp3")


def _discover_real_clips() -> list[Path]:
    if not CLIPS_DIR.exists():
        return []
    return [
        p for p in CLIPS_DIR.rglob("*")
        if p.is_file() and p.suffix.lower() in {".mp4", ".mov", ".mkv", ".webm"}
    ]


def _pick_clip(scene: dict, available: list[Path], used: set[Path]) -> Path:
    unused = [p for p in available if p not in used]
    pool = unused if unused else available
    keywords = [
        w.lower()
        for w in f"{scene.get('visual_prompt', '')} {scene.get('caption', '')}".split()
        if len(w) >= 4
    ]
    scored = []
    for path in pool:
        stem = path.stem.lower().replace("_", " ").replace("-", " ")
        score = sum(1 for kw in keywords if kw in stem)
        scored.append((score, random.random(), path))
    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    chosen = scored[0][2]
    used.add(chosen)
    return chosen


def render_comedy_short(scenes, total_duration):
    print("[3/4] Assembling real video clips into 1080x1920 Telugu comedy Short...")
    clips = _discover_real_clips()
    if not clips:
        raise RuntimeError(
            f"No video clips found in '{CLIPS_DIR}/'. Add 3-5 second vertical (.mp4/.mov) "
            "reaction or everyday clips so the video uses real footage instead of colored shapes."
        )

    clip_duration = total_duration / len(scenes)
    used_clips: set[Path] = set()
    clip_paths = []

    vf = (
        "scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,"
        "eq=contrast=1.04:saturation=1.06,"
        "fps=30,format=yuv420p"
    )

    for index, scene in enumerate(scenes):
        chosen = _pick_clip(scene, clips, used_clips)
        src_dur = max(0.5, media_duration(chosen))
        clip_name = Path(f"clip_{index:02}.mp4")
        print(f"  Scene {index + 1}: {chosen.name} ({clip_duration:.2f}s)")

        cmd = ["ffmpeg", "-y", "-loglevel", "error"]
        if src_dur < clip_duration:
            cmd += ["-stream_loop", "-1"]
        cmd += [
            "-i", str(chosen),
            "-t", f"{clip_duration:.3f}",
            "-vf", vf,
            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            str(clip_name),
        ]
        subprocess.run(cmd, check=True)
        clip_paths.append(clip_name)

    Path("video_concat.txt").write_text(
        "".join(f"file '{path.resolve()}'\n" for path in clip_paths),
        encoding="utf-8",
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
            "-i", "video_concat.txt", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "20", "-pix_fmt", "yuv420p", "stitched_video.mp4",
        ],
        check=True,
    )

    font_dir = os.path.expanduser("~/.fonts")
    subtitle_style = (
        "FontName=Lohit Telugu,FontSize=20,PrimaryColour=&H00FFFFFF,"
        "OutlineColour=&H00101010,BackColour=&H88000000,BorderStyle=3,"
        "Outline=2,Shadow=1,Alignment=2,MarginV=175"
    )
    subtitle_filter = f"subtitles=subs.srt:fontsdir={font_dir}:force_style='{subtitle_style}'"
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error", "-i", "stitched_video.mp4",
            "-i", "voice.mp3", "-vf", subtitle_filter,
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "libx264", "-preset", "medium", "-crf", "19",
            "-c:a", "aac", "-b:a", "160k", "-shortest", str(OUTPUT_FILE),
        ],
        check=True,
    )
    if not OUTPUT_FILE.exists() or OUTPUT_FILE.stat().st_size < 100_000:
        raise RuntimeError("Rendered video is missing or unexpectedly small.")
    print(f"Rendered {OUTPUT_FILE} ({OUTPUT_FILE.stat().st_size:,} bytes).")


def upload_to_youtube(metadata):
    print("[4/4] Uploading Telugu comedy Short to YouTube...")
    token_path = Path("token.json")
    if not token_path.exists():
        raise FileNotFoundError("token.json was not created; check YOUTUBE_TOKEN_JSON secret.")

    privacy_status = os.getenv("YOUTUBE_PRIVACY_STATUS", "public").strip().lower()
    if privacy_status not in {"public", "unlisted", "private"}:
        privacy_status = "public"

    credentials = Credentials.from_authorized_user_file(
        str(token_path), ["https://www.googleapis.com/auth/youtube.upload"]
    )
    youtube = build("youtube", "v3", credentials=credentials, cache_discovery=False)
    body = {
        "snippet": {
            "title": metadata["title"][:100],
            "description": (
                f"{metadata['description']}\n\n"
                "#AINavvulaAdda #TeluguComedy #TeluguShorts #FunnyVideos"
            ),
            "tags": [
                "AINavvulaAdda", "TeluguComedy", "TeluguShorts",
                "FunnyTelugu", "TeluguFunnyVideos", "Shorts",
            ],
            "categoryId": "23",
            "defaultLanguage": "te",
            "defaultAudioLanguage": "te",
        },
        "status": {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(str(OUTPUT_FILE), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = request.execute()
    print(f"YOUTUBE_UPLOAD_SUCCESS video_id={response['id']}")
    print(f"https://www.youtube.com/watch?v={response['id']}")


def main():
    kit = generate_fresh_telugu_comedy_kit()
    print(f"Today's premise: {kit['scenario_key']}")
    print(f"Title: {kit['title']}")
    total_duration = asyncio.run(generate_voice_and_subtitles(kit["dialogue"]))
    render_comedy_short(kit["scenes"], total_duration)
    upload_to_youtube(kit)


if __name__ == "__main__":
    main()
