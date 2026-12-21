import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any


def _require_ffmpeg_tools() -> tuple[str, str]:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise RuntimeError("Both ffmpeg and ffprobe must be installed and on PATH.")
    return ffmpeg, ffprobe


def _probe_duration(ffprobe: str, media_path: Path) -> float:
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(media_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    payload = json.loads(result.stdout)
    return float(payload["format"]["duration"])


def _resolve_clip(clips_dir: Path, clip_hint: str, speaker: str) -> Path | None:
    candidates = [
        clips_dir / f"{clip_hint}.mp4",
        clips_dir / f"{speaker.lower()}.mp4",
        clips_dir / "default.mp4",
    ]
    for path in candidates:
        if path.exists():
            return path
    mp4s = sorted(clips_dir.glob("*.mp4"))
    return mp4s[0] if mp4s else None


def _escape_drawtext(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace("%", "\\%")
        .replace("\n", " ")
    )


def render_short_video(
    segments: list[dict[str, Any]],
    output_path: str | Path = "output/ainavvula_short.mp4",
    clips_dir: str | Path = "assets/clips_library",
    font_path: str | Path = "assets/fonts/NotoSansTelugu-Bold.ttf",
) -> Path:
    if not segments:
        raise ValueError("No audio segments provided to render_short_video.")

    ffmpeg, ffprobe = _require_ffmpeg_tools()
    clips_path = Path(clips_dir)
    font_file = Path(font_path)
    final_output = Path(output_path)
    final_output.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        segment_videos: list[Path] = []

        for seg in segments:
            idx = seg["index"]
            audio_file = Path(seg["audio_path"])
            duration = _probe_duration(ffprobe, audio_file)
            clip_file = _resolve_clip(clips_path, seg.get("clip_hint", ""), seg.get("speaker", ""))

            speaker = seg.get("speaker", "Karthik")
            caption_raw = f"{speaker}: {seg.get('caption', '')}".strip()
            caption = _escape_drawtext(caption_raw)

            seg_out = tmp_dir / f"seg_{idx:02d}.mp4"
            vf_parts = [
                "scale=1080:1920:force_original_aspect_ratio=increase",
                "crop=1080:1920",
                "fps=30",
                "format=yuv420p",
            ]
            if font_file.exists():
                escaped_font = str(font_file).replace("\\", "/").replace(":", "\\:")
                vf_parts.append(
                    f"drawtext=fontfile='{escaped_font}':text='{caption}':"
                    "fontcolor=white:fontsize=54:box=1:boxcolor=black@0.65:boxborderw=20:"
                    "x=(w-text_w)/2:y=h-th-240"
                )

            cmd = [ffmpeg, "-y"]
            if clip_file is not None:
                cmd.extend(["-stream_loop", "-1", "-i", str(clip_file)])
            else:
                cmd.extend(["-f", "lavfi", "-i", "color=c=#141824:s=1080x1920:r=30"])

            cmd.extend(
                [
                    "-i",
                    str(audio_file),
                    "-t",
                    f"{duration:.3f}",
                    "-vf",
                    ",".join(vf_parts),
                    "-af",
                    "aresample=44100:async=1:first_pts=0,asetpts=PTS-STARTPTS",
                    "-ar",
                    "44100",
                    "-ac",
                    "2",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "fast",
                    "-crf",
                    "23",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "128k",
                    "-shortest",
                    str(seg_out),
                ]
            )
            subprocess.run(cmd, check=True)
            segment_videos.append(seg_out)

        concat_list = tmp_dir / "concat.txt"
        concat_list.write_text(
            "\n".join(f"file '{p.as_posix()}'" for p in segment_videos) + "\n",
            encoding="utf-8",
        )

        concat_cmd = [
            ffmpeg,
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list),
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-movflags",
            "+faststart",
            str(final_output),
        ]
        subprocess.run(concat_cmd, check=True)

    return final_output