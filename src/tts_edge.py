import asyncio
from pathlib import Path
from typing import Any

import edge_tts

VOICE_MAP: dict[str, dict[str, str]] = {
    "Karthik": {"voice": "te-IN-MohanNeural", "rate": "+8%", "pitch": "+4Hz"},
    "Nanna": {"voice": "te-IN-MohanNeural", "rate": "-6%", "pitch": "-8Hz"},
}


async def _synthesize_line(
    text: str,
    speaker: str,
    output_path: Path,
) -> Path:
    cfg = VOICE_MAP.get(speaker, VOICE_MAP["Karthik"])
    communicate = edge_tts.Communicate(
        text=text,
        voice=cfg["voice"],
        rate=cfg["rate"],
        pitch=cfg["pitch"],
    )
    await communicate.save(str(output_path))
    return output_path


def generate_dialogue_audio(
    scenario: dict[str, Any],
    output_dir: str | Path = "output/audio",
) -> list[dict[str, Any]]:
    audio_dir = Path(output_dir)
    audio_dir.mkdir(parents=True, exist_ok=True)

    segments: list[dict[str, Any]] = []
    lines = scenario.get("lines", [])

    async def _run_all() -> None:
        for idx, line in enumerate(lines, start=1):
            speaker = line.get("speaker", "Karthik")
            text = line.get("telugu_text", "").strip()
            if not text:
                continue

            out_file = audio_dir / f"line_{idx:02d}_{speaker.lower()}.mp3"
            await _synthesize_line(text=text, speaker=speaker, output_path=out_file)
            segments.append(
                {
                    "index": idx,
                    "speaker": speaker,
                    "caption": line.get("caption", text),
                    "clip_hint": line.get("clip_hint", "default"),
                    "audio_path": str(out_file),
                }
            )

    asyncio.run(_run_all())
    return segments
