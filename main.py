
import os
import json
import time
from datetime import datetime, timezone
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
- Rotate across these topic pillars: practical AI tool demos, AI agent/workflow
  automation, business software, creator productivity, useful tech features, and
  everyday digital problem-solving. Do not let one trending product dominate the channel.
- Compare the recent topic history before choosing a pillar; avoid repeating the same
  product, problem, or demonstration angle in consecutive uploads.
- Prefer topics with a clear viewer benefit and a visible result that can be shown
  accurately with available footage.

RETENTION-FIRST SCRIPT:
- Write natural spoken English for a 45–60 second Short (about 105–130 words).
- The first sentence must create immediate curiosity or identify a relatable pain.
  Do not begin with greetings, channel introductions, or "In today's video".
- Make the opening honest and specific; no fake shocking claims or clickbait.
- Set up a clear question, problem, or curiosity gap early, then pay it off.
- Every few sentences add a fresh useful detail, example, contrast, or reveal
  so the viewer has a reason to keep watching.
- Build a mini-story: relatable problem, surprising but truthful insight, practical
  demonstration, visible payoff, and a concise final takeaway.
- Open a curiosity loop in the first 2 seconds and clearly resolve it before the ending.
- Avoid empty suspense, fake urgency, generic listicles, and repetitive "AI can do anything" claims.
- Make the first 5 seconds understandable even if the viewer has never heard of the tool.
- Give one specific action, prompt, workflow, or decision rule viewers can try today.
- Explain the idea in a simple sequence with concrete actions and realistic examples.
- Use short, conversational sentences that sound natural when spoken aloud.
- Remove filler, repeated points, long introductions, and unnecessary definitions.
- Finish with a memorable takeaway, then a brief natural Subscribe call to action.
- Do not ask viewers to comment unless there is a genuinely useful reason.

RESEARCH-INSPIRED FORMAT SIGNALS (VIDIQ COMPETITOR / OUTLIER STUDY):
- Treat these as format hypotheses, not guaranteed viral formulas.
- Prioritize practical demonstrations: show one AI tool or workflow completing
  a recognizable task, then reveal the actual result.
- Strong angles to test include: an AI tool performing a multi-step task,
  a useful automation replacing repetitive manual work, a before/after workflow,
  a focused feature demonstration, or a simple setup viewers can reproduce.
- Explain what the viewer sees happening; do not merely list tool names or features.
- Prefer one specific use case over broad claims such as "AI will change everything".
- When discussing a new or fast-changing tool, verify that the named feature exists
  and avoid implying that a beta, paid, or region-limited feature is universally available.
- Never copy competitor scripts, titles, thumbnails, branding, or distinctive phrasing.
  Use competitor performance only to identify audience problems and useful formats.
- Do not imitate unsupported income claims, fake "free" claims, or guaranteed outcomes.
- Balance timely AI developments with evergreen workflows so the channel is not
  dependent on daily hype or one particular product.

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
topic, title, script, description, hashtags
"""

def build_analytics_feedback():
    """Use processed YouTube performance as cautious, evidence-based topic guidance."""
    report_path = "output/analytics_report.json"
    upload_history_path = "output/youtube_upload_history.json"
    content_history_path = "output/content_history.json"

    try:
        with open(report_path, "r", encoding="utf-8") as file:
            report = json.load(file)
        with open(upload_history_path, "r", encoding="utf-8") as file:
            uploads = json.load(file)
        try:
            with open(content_history_path, "r", encoding="utf-8") as file:
                content_history = json.load(file)
        except (FileNotFoundError, json.JSONDecodeError):
            content_history = []
    except (FileNotFoundError, json.JSONDecodeError):
        return (
            "\n\nCHANNEL PERFORMANCE FEEDBACK: No usable analytics history yet. "
            "Do not assume any topic or format has performed well."
        )

    if not isinstance(report, dict) or report.get("status") != "success":
        return (
            "\n\nCHANNEL PERFORMANCE FEEDBACK: Analytics are not available yet. "
            "Use the channel's general audience promise and research-informed format signals."
        )
    if not isinstance(uploads, list) or not isinstance(report.get("videos"), list):
        return "\n\nCHANNEL PERFORMANCE FEEDBACK: Not enough structured data to compare videos."

    by_id = {
        str(item.get("video_id")): item
        for item in uploads
        if isinstance(item, dict) and item.get("video_id")
    }
    topic_by_title = {
        str(item.get("title", "")).strip().casefold(): item.get("topic", "")
        for item in content_history
        if isinstance(item, dict) and item.get("title")
    }
    measured = []
    for row in report["videos"]:
        if not isinstance(row, dict):
            continue
        upload = by_id.get(str(row.get("video", "")))
        if not upload:
            continue
        try:
            views = int(row.get("views") or 0)
        except (TypeError, ValueError):
            views = 0
        if views < 50:
            continue
        measured.append({
            "title": upload.get("title", ""),
            "topic": topic_by_title.get(str(upload.get("title", "")).strip().casefold(), ""),
            "views": views,
            "average_view_percentage": row.get("averageViewPercentage"),
            "average_view_duration_seconds": row.get("averageViewDuration"),
            "likes": row.get("likes"),
            "comments": row.get("comments"),
            "shares": row.get("shares"),
            "subscribers_gained": row.get("subscribersGained"),
        })

    if len(measured) < 3:
        return (
            "\n\nCHANNEL PERFORMANCE FEEDBACK: Fewer than three published videos "
            "have at least 50 measured views. This is too little evidence to declare a winning "
            "topic or format. Prioritize variety, viewer usefulness, and clear demonstrations; "
            "do not overfit to one video's numbers."
        )

    measured.sort(key=lambda item: item["views"], reverse=True)
    evidence = measured[:8]
    return (
        "\n\nRECENT CHANNEL PERFORMANCE EVIDENCE (YouTube Analytics):\n"
        + json.dumps(evidence, ensure_ascii=False)
        + "\nUse these metrics as directional evidence, not guarantees. Look for patterns "
        "only when supported by at least three videos. Prefer topic angles associated with "
        "stronger average view percentage, shares, and subscriber gains—not views alone. "
        "Keep testing different practical use cases and never repeat an old topic just because it performed well."
    )


def generate_short():
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY is missing")

    client = genai.Client(api_key=api_key)
    os.makedirs("output", exist_ok=True)
    history_path = "output/content_history.json"
    try:
        with open(history_path, "r", encoding="utf-8") as file:
            history = json.load(file)
        if not isinstance(history, list):
            history = []
    except (FileNotFoundError, json.JSONDecodeError):
        history = []

    recent = history[-60:]
    recent_titles = [item.get("title", "") for item in recent if isinstance(item, dict)]
    recent_topics = [item.get("topic", "") for item in recent if isinstance(item, dict)]
    history_prompt = (
        "\n\nRECENTLY USED TITLES — DO NOT REPEAT OR CLOSELY PARAPHRASE:\n"
        + json.dumps(recent_titles[-40:], ensure_ascii=False)
        + "\nRECENTLY USED TOPIC ANGLES — CHOOSE A CLEARLY DIFFERENT SUBJECT OR APPROACH:\n"
        + json.dumps(recent_topics[-40:], ensure_ascii=False)
        + "\nCreate a genuinely fresh idea, not just a new title for an old idea."
    )

    for attempt in range(3):
        try:
            response = client.interactions.create(
                model=MODEL,
                input=PROMPT + history_prompt + build_analytics_feedback() + (
                    "\n\nIMPORTANT: Your previous attempt repeated an existing title. "
                    "Choose a completely different topic, example, and title."
                    if attempt > 0 else ""
                ),
                store=False
            )

            raw = response.output_text.strip()
            raw = raw.removeprefix("```json").removesuffix("```").strip()
            result = json.loads(raw)

            required = ["topic", "title", "script", "description", "hashtags"]
            for key in required:
                if not result.get(key):
                    raise ValueError(f"Missing or empty field: {key}")

            normalize = lambda value: " ".join(str(value).lower().split())
            new_title = normalize(result["title"])
            new_topic = normalize(result["topic"])
            word_count = len(str(result["script"]).split())
            if not 90 <= word_count <= 150:
                raise ValueError(f"Script must be 90-150 words; got {word_count}")
            if len(str(result["title"])) > 70:
                raise ValueError("Title is too long; keep it under 70 characters")
            if any(normalize(old) == new_title for old in recent_titles):
                raise ValueError("Repeated title detected; generate a different topic and title")
            if any(normalize(old) == new_topic for old in recent_topics):
                raise ValueError("Repeated topic detected; generate a genuinely new subject")

            history.append({
                "date": datetime.now(timezone.utc).isoformat(),
                "title": result["title"],
                "topic": result.get("topic", result["title"]),
                "script": result["script"]
            })
            history = history[-60:]

            with open(history_path, "w", encoding="utf-8") as file:
                json.dump(history, file, indent=2, ensure_ascii=False)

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
