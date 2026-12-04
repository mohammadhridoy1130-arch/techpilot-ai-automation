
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
- Speak to curious everyday viewers, students, founders, football fans, and people interested in science and the future.
- Choose one specific problem or surprising useful idea per video.
- Give the viewer a clear insight, practical preparedness takeaway, realistic business step, or evidence-based conclusion.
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
- Write natural spoken English for a 45–60 second Short (about 105–130 words). Target 105–125 words; never pad to hit length.
- The first spoken words must work as a cold open in the first 0–1.5 seconds:
  start with a relatable frustration, a surprising visible result, or a specific promise.
  Never start with greetings, channel introductions, definitions, or "In today's video".
- The opening must immediately show or describe the exact problem/result the viewer cares about.
  No fake shock, exaggerated claims, vague curiosity bait, or promises the video cannot prove.
- Build one tight mini-story: everyday problem → why the usual approach fails →
  a practical tool/workflow demonstration → a concrete result or limitation →
  one action the viewer can try today.
- Open one curiosity loop in the first two seconds and pay it off clearly before the ending.
  Add a meaningful new detail, visual reveal, contrast, or question roughly every 4–7 seconds.
- Use a pattern interrupt only when it adds information: a quick comparison, a changed screen,
  a short question, a result reveal, or a specific warning. Do not add random effects.
- By the first 3 seconds, the viewer must understand the problem and why staying is worthwhile.
  By the middle, demonstrate the actual steps rather than only describing features.
  Near the end, show the result, explain one limitation or common mistake, and give a takeaway.
- Make the content useful to a real person at work, school, or while creating:
  include a realistic situation, exact example, prompt, setting, or decision rule.
- Do not make unsupported claims that a tool is free, saves a precise amount of time,
  replaces a job, or works with a particular integration. Clearly qualify paid, beta,
  region-limited, or changing features when relevant.
- Prefer one big question or scenario explained deeply over a shallow list of unrelated facts or tools.
  If a list is genuinely the best format, each item must solve a distinct problem.
- Write for spoken delivery: varied sentence lengths, contractions, natural transitions,
  and one thought per breath. Avoid repetitive sentence openings and robotic phrasing.
- Remove filler, repeated points, long introductions, empty suspense, and unnecessary definitions.
- End with the payoff first, then a very short natural CTA only if it does not weaken the ending.
  Prefer a satisfying final line that connects back to the opening; avoid begging for likes/subscribes.
- Do not ask viewers to comment unless there is a genuinely useful, specific reason.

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

AUDIENCE-VOICE RESEARCH SIGNALS (SAMPLED VIDiQ COMMENT INSIGHTS):
- Viewers repeatedly ask for practical AI video-editing/production walkthroughs,
  beginner-friendly automation tutorials, and ready-to-use prompt bundles or cheat sheets.
- A recurring frustration is subscription fatigue and unclear pricing. Clearly state
  whether a feature is free, paid, limited, or requires credits; favor affordable workflows.
- Viewers are skeptical when AI makes mistakes. Show a verification step, a realistic
  limitation, or a human review point whenever accuracy matters.
- Some viewers dislike synthetic avatars and overly artificial presentation. Keep the
  storytelling focused on useful screen actions, real-world footage, and clear narration.
- These are sampled niche-level comments, not a poll of this channel's own audience.
  Use them as ideas to test, not as proof that every TechPilot AI viewer wants them.
- Turn requests into original, specific tutorials; never copy the source creator's wording,
  structure, prompt bundle, visuals, or branding.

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
- Provide 8–15 highly relevant YouTube search tags in a JSON array called tags; include tool names only when the script genuinely covers them. Do not stuff unrelated keywords.
- Provide relevant hashtags, not unrelated trending tags.

Return valid JSON only with exactly these keys:
topic, title, script, description, hashtags, tags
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


def token_similarity(a,b):
    import re
    aa=set(re.findall(r"[a-z0-9]{3,}",str(a).lower()))
    bb=set(re.findall(r"[a-z0-9]{3,}",str(b).lower()))
    return len(aa & bb)/max(1,len(aa | bb))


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

    # Keep the full channel history so old topics are not silently forgotten.
    recent_titles = [item.get("title", "") for item in history if isinstance(item, dict)]
    recent_topics = [item.get("topic", "") for item in history if isinstance(item, dict)]
    history_prompt = (
        "\n\nALL-TIME USED TITLES — DO NOT REPEAT OR CLOSELY PARAPHRASE:\n"
        + json.dumps(recent_titles[-120:], ensure_ascii=False)
        + "\nALL-TIME USED TOPIC ANGLES — CHOOSE A CLEARLY DIFFERENT SUBJECT OR APPROACH:\n"
        + json.dumps(recent_topics[-120:], ensure_ascii=False)
        + "\nCreate a genuinely fresh idea, not just a new title for an old idea."
    )

    starter_topics = [
        "If AI systems ever turned against humanity: realistic warning signs, safeguards, and what ordinary people and Bangladesh should do.",
        "Could one person build a major AI company? A realistic step-by-step business model using AI agents, a narrow customer problem, and human oversight.",
        "How elite football uses AI: verified public examples in scouting, tactics, training, and injury prevention.",
        "Could AI help humanity search for or communicate with extraterrestrial intelligence? Separate real science from speculation.",
        "If AI ever detected or communicated with alien intelligence, what realistic risks and benefits might humanity face?",
        "If an imagined extraterrestrial threat affected Bangladesh, how could AI support early warning, emergency response, and civilian safety?",
        "Could advanced AI systems act against human interests, and which safeguards could reduce that risk?",
        "How could a small AI startup compete with giant technology companies, and what limits would it face?"
    ]
    queue_context = ""
    for starter in starter_topics:
        if not any(token_similarity(starter, old) >= 0.34 for old in recent_topics):
            queue_context = (
                "\\n\\nNEXT EDITORIAL PRIORITY — FOLLOW THIS TOPIC FOR THE NEXT VIDEO:\\n"
                + starter
                + "\\nBuild the entire Short around this exact subject. Do not switch back to generic "
                  "productivity tutorials. Give it a strong, balanced, evidence-aware story angle."
            )
            break
    if not queue_context:
        queue_context = (
            "\\n\\nEDITORIAL DIRECTION: Choose a fresh, high-curiosity topic about AI's future, "
            "AI-powered entrepreneurship, elite sports, space/alien science, or Bangladesh-relevant "
            "AI scenarios. Do not default to ordinary software tutorials."
        )

    for attempt in range(3):
        try:
            response = client.interactions.create(
                model=MODEL,
                input=PROMPT + history_prompt + queue_context + build_analytics_feedback() + (
                    "\n\nIMPORTANT: Your previous attempt repeated an existing title. "
                    "Choose a completely different topic, example, and title."
                    if attempt > 0 else ""
                ),
                store=False
            )

            raw = response.output_text.strip()
            raw = raw.removeprefix("```json").removesuffix("```").strip()
            result = json.loads(raw)

            required = ["topic", "title", "script", "description", "hashtags", "tags"]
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
            if not isinstance(result["tags"], list):
                raise ValueError("tags must be a JSON array")
            result["tags"] = list(dict.fromkeys(
                " ".join(str(tag).strip().split()) for tag in result["tags"]
                if str(tag).strip()
            ))[:15]
            if len(result["tags"]) < 5:
                raise ValueError("Provide at least 5 relevant YouTube tags")
            if sum(len(tag) + 1 for tag in result["tags"]) > 500:
                raise ValueError("Combined YouTube tags exceed 500 characters")
            if any(normalize(old) == new_title for old in recent_titles):
                raise ValueError("Repeated title detected; generate a different topic and title")
            if any(normalize(old) == new_topic for old in recent_topics):
                raise ValueError("Repeated topic detected; generate a genuinely new subject")

            # Similarity guard catches lightly reworded repeats, not just exact duplicates.
            for old_item in history[-120:]:
                if not isinstance(old_item, dict):
                    continue
                old_title = old_item.get("title", "")
                old_topic = old_item.get("topic", "")
                old_script = old_item.get("script", "")
                if token_similarity(result["title"], old_title) >= 0.72:
                    raise ValueError("Title is too similar to a recent upload; choose a distinct angle")
                if token_similarity(result["topic"], old_topic) >= 0.68:
                    raise ValueError("Topic angle is too similar to a recent upload; choose a different problem")
                if token_similarity(result["script"], old_script) >= 0.48:
                    raise ValueError("Script overlaps too much with a recent upload; rewrite with a genuinely new example")

            history.append({
                "date": datetime.now(timezone.utc).isoformat(),
                "title": result["title"],
                "topic": result.get("topic", result["title"]),
                "script": result["script"]
            })
            # Do not truncate: this persistent history is the channel's lifetime no-repeat reference.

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
