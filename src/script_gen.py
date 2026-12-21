import json
import os
from typing import Any

from google import genai
from google.genai import types

SCENARIO_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "title": {"type": "STRING"},
        "hook": {"type": "STRING"},
        "lines": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "speaker": {"type": "STRING", "enum": ["Karthik", "Nanna"]},
                    "telugu_text": {"type": "STRING"},
                    "caption": {"type": "STRING"},
                    "clip_hint": {"type": "STRING"},
                },
                "required": ["speaker", "telugu_text", "caption", "clip_hint"],
            },
        },
        "punchline": {"type": "STRING"},
        "tags": {"type": "ARRAY", "items": {"type": "STRING"}},
    },
    "required": ["title", "hook", "lines", "punchline", "tags"],
}


def generate_scenario(topic: str, model: str = "gemini-2.5-flash") -> dict[str, Any]:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY environment variable is not set.")

    client = genai.Client(api_key=api_key)
    prompt = (
        "Write a crisp, 25-40 second Telugu comedy YouTube Short for 'AI Navvula Adda' "
        "featuring Karthik (tech-savvy son) and Nanna (old-school Telugu father). "
        f"Topic: {topic}. Keep lines natural, punchy, and safe for monetization."
    )

    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=SCENARIO_SCHEMA,
            temperature=0.8,
        ),
    )

    if not response.text:
        raise RuntimeError("Gemini returned an empty scenario response.")

    return json.loads(response.text)


def save_scenario(scenario: dict[str, Any], output_path: str) -> None:
    with open(output_path, "w", encoding="utf-8") as handle:
        json.dump(scenario, handle, ensure_ascii=False, indent=2)
