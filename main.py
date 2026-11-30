
import os
import json
from google import genai

def generate_short():
    api_key = os.environ.get("GEMINI_API_KEY")

    if not api_key:
        raise ValueError("GEMINI_API_KEY is missing!")

    client = genai.Client(api_key=api_key)

    prompt = """
    Create one original, high-quality YouTube Shorts idea
    for a technology channel named TechPilot AI.

    Topic areas: AI tools, useful software, automation,
    productivity, and technology.

    Requirements:
    - English language.
    - 45 to 60 seconds of narration.
    - Start with a powerful hook.
    - Explain one useful idea clearly.
    - End with a natural call to action.
    - Do not invent statistics or fake facts.
    - Avoid repetitive or generic content.

    Return valid JSON only, using these keys:
    title, script, description, hashtags
    """

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt
    )

    result = json.loads(response.text)

    os.makedirs("output", exist_ok=True)

    with open("output/short_content.json", "w", encoding="utf-8") as file:
        json.dump(result, file, indent=2, ensure_ascii=False)

    print("TechPilot AI content generated successfully!")
    print("Title:", result["title"])
    print("Script:", result["script"])

if __name__ == "__main__":
    generate_short()
