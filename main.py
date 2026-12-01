
import os
import json
import time
from google import genai

MODEL = "gemini-3.5-flash-lite"

PROMPT = """
Create one original, high-retention YouTube Shorts package
for the technology channel TechPilot AI.

Channel topics: practical AI tools, business software, automation,
productivity, and useful technology.

AUDIENCE AND VALUE:
- Speak to curious everyday viewers, creators, students, and professionals.
- Choose one specific problem or surprising useful idea per video.
- Give the viewer a concrete takeaway they can use immediately.
- Prefer topics with a clear demonstration, comparison, mistake to avoid,
  hidden workflow, or before-and-after result.
- Avoid broad, generic topics that could describe hundreds of videos.

RETENTION-FIRST SCRIPT:
- Write natural spoken English for a 45–60 second Short (about 105–130 words).
- The first sentence must create immediate curiosity or identify a relatable pain.
  Do not begin with greetings, channel introductions, or "In today's video".
- Make the opening honest and specific; no fake shocking claims or clickbait.
- Set up a clear question, problem, or curiosity gap early, then pay it off.
- Every few sentences add a fresh useful detail, example, contrast, or reveal
  so the viewer has a reason to keep watching.
- Explain the idea in a simple sequence with concrete actions and realistic examples.
- Use short, conversational sentences that sound natural when spoken aloud.
- Remove filler, repeated points, long introductions, and unnecessary definitions.
- Finish with a memorable takeaway, then a brief natural Subscribe call to action.
- Do not ask viewers to comment unless there is a genuinely useful reason.

VISUAL STORYTELLING:
- Write narration that naturally suggests clear, varied visuals every 1–3 seconds.
- Mention concrete objects, screens, actions, and outcomes that can be shown
  as real stock footage or simple screen-style visuals.
- Avoid abstract narration that is difficult to illustrate.
- Do not include camera directions, timestamps, scene labels, or bracketed
  sound/visual instructions in the spoken script.

TRUST AND ORIGINALITY:
- English language only.
- Do not invent statistics, quotes, product features, integrations, or results.
- If a product is named, describe only capabilities that are reasonably established.
- Never guarantee perfect results or exaggerate time/money savings.
- Use realistic practical examples and evergreen ideas whenever possible.
- Do not use an outdated year in the title or mention a year unless relevant.
- Use "Subscribe" rather than "Follow" for YouTube.
- Make each idea and wording distinct; avoid repetitive templates and generic AI hype.

TITLE AND METADATA:
- Create a concise, curiosity-building title that accurately reflects the payoff.
- Description should clearly summarize the useful takeaway.
- Provide relevant hashtags, not unrelated trending tags.

Return valid JSON only with exactly these keys:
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
