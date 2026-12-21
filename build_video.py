import argparse
import json
from pathlib import Path

from src.script_gen import generate_scenario, save_scenario
from src.tts_edge import generate_dialogue_audio
from src.video_render import render_short_video
from src.yt_upload import upload_unlisted_short


def main() -> None:
    parser = argparse.ArgumentParser(description="Build an AI Navvula Adda Telugu Short")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--scenario", help="Path to an existing scenario JSON file")
    group.add_argument("--topic", help="Generate a new scenario via Gemini from a topic")
    parser.add_argument("--output-dir", default="output", help="Directory for rendered output")
    parser.add_argument(
        "--clips-dir",
        default="assets/clips_library",
        help="Directory containing reusable vertical .mp4 clips",
    )
    parser.add_argument(
        "--font-path",
        default="assets/fonts/NotoSansTelugu-Bold.ttf",
        help="Path to a Telugu TTF font for burned-in captions",
    )
    parser.add_argument(
        "--upload-unlisted",
        action="store_true",
        help="Upload the rendered Short to YouTube as an unlisted draft",
    )
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if args.topic:
        scenario = generate_scenario(args.topic)
        scenario_path = output_dir / "generated_scenario.json"
        save_scenario(scenario, str(scenario_path))
        print(f"Generated scenario: {scenario_path}")
    else:
        scenario_path = Path(args.scenario)
        if not scenario_path.exists():
            raise FileNotFoundError(f"Scenario not found: {scenario_path}")
        with scenario_path.open("r", encoding="utf-8-sig") as handle:
            scenario = json.load(handle)

    title = scenario.get("title", scenario_path.stem)
    print(f"Loaded: {title}")
    segments = generate_dialogue_audio(scenario, output_dir=output_dir / "audio")
    print(f"Synthesized {len(segments)} Telugu audio segments.")

    video_path = output_dir / f"{scenario_path.stem}.mp4"
    final_video = render_short_video(
        segments=segments,
        output_path=video_path,
        clips_dir=args.clips_dir,
        font_path=args.font_path,
    )
    print(f"Rendered Short: {final_video}")

    if args.upload_unlisted:
        description_parts = [
            scenario.get("hook", ""),
            scenario.get("punchline", ""),
            "AI Navvula Adda | Telugu AI Comedy",
        ]
        description = "\n\n".join(part for part in description_parts if part)
        tags = scenario.get("tags", ["telugucomedy", "ainavvulaadda", "youtubeshorts"])
        video_id = upload_unlisted_short(
            video_path=final_video,
            title=title,
            description=description,
            tags=tags,
        )
        print(f"Uploaded unlisted draft: https://youtube.com/shorts/{video_id}")


if __name__ == "__main__":
    main()