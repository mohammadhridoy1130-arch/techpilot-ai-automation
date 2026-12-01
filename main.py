
import os
import json
import time
from google import genai

MODEL = "gemini-3.5-flash-lite"

PROMPT = """
Create one original, high-quality YouTube Shorts package
for a technology channel named TechPilot AI.

Topics: AI tools, business software, automation,
productivity, and technology.

Requirements:
- English language.
- 45–60 seconds of narration.
- Start with a powerful hook.
- Explain one useful idea clearly.
- End with a natural call to action.
- Do not invent statistics or fake facts.
- Avoid repetitive or generic content.
- Never use an outdated year in the title.
- Do not mention a year unless it is genuinely relevant.
- Never make exaggerated claims or guarantee perfect results.
- Do not invent features or integrations of AI products.
- Use realistic, practical examples.
- Make the content evergreen whenever possible.
- Use "Subscribe" instead of "Follow" for YouTube.
Return valid JSON only with these keys:
title, script, description, hashtags
"""

def generate_short():
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY is missing")

    client = genai.Client(api_key=api_key)

    for attempt in range(3):
        try:
            response = client.interactions.create(
                model=MODEL,
                input=PROMPT,
                store=False
            )

            raw = response.output_text.strip()
            raw = raw.removeprefix("```json").removesuffix("```").strip()
            result = json.loads(raw)

            required = ["title", "script", "description", "hashtags"]
            for key in required:
                if not result.get(key):
                    raise ValueError(f"Missing or empty field: {key}")

            os.makedirs("output", exist_ok=True)

            with open(
                "output/short_content.json",
                "w",
                encoding="utf-8"
            ) as file:
                json.dump(result, file, indent=2, ensure_ascii=False)

            print("SUCCESS: TechPilot AI content generated!")
            print("TITLE:", result["title"])
            print("SCRIPT:", result["script"])
            return

        except Exception as error:
            print(f"Attempt {attempt + 1} failed: {error}")
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))

if __name__ == "__main__":
    generate_short()
