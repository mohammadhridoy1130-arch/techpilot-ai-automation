
import os
import json
import time
from datetime import datetime, timezone
from google import genai

MODEL = "gemini-3.5-flash-lite"

PROMPT = """
Create one original, high-retention YouTube Shorts package for TechPilot AI.

CHANNEL IDENTITY:
English-language technology channel for a United States audience. The channel's central promise is: explain astonishing AI breakthroughs, show what AI can build, reveal how AI is changing the world, and explore the real choices humanity faces as AI advances. Every video must be visually demonstrable, story-driven, useful or genuinely fascinating.

CORE TOPIC LANES — ROTATE NATURALLY, DO NOT FORCE A FIXED PILLAR CYCLE:
1. AI origins and history: the early ideas behind machine intelligence, Alan Turing, the 1956 Dartmouth workshop, key researchers, major breakthroughs, and how AI evolved from early programs to modern models.
2. The AI race: compare leading AI systems and companies such as OpenAI/ChatGPT, Google/Gemini, Anthropic/Claude, xAI/Grok, DeepSeek and other verified contenders. Compare by task (reasoning, coding, research, multimodal work, agents), never claim one permanent overall winner without strong current evidence.
3. AI's future and humanity: what advanced AI may become, how it could help medicine, science, education, accessibility and safety, and real risks such as misuse, bias, job disruption, autonomous weapons and loss of control. Distinguish expert concern from proven outcomes; never claim AI will definitely kill or save humanity.
4. AI that builds surprising things: games and playable worlds, Minecraft-like environments, apps, websites, operating-system concepts, 2D/3D characters, cartoons, animation, films, robots, cars, aircraft, rockets, spacecraft, homes, simulations and useful inventions.
5. AI agents and new models: verified model releases, agentic coding, multi-agent systems, tools that plan/build/test, and concrete demonstrations of what changed.
6. Real AI products and spotlights: explain a named AI product (including emerging products such as AlphaX) only when its identity, company, actual capabilities and current status can be verified from reliable source evidence. Never invent a company, logo, feature or benchmark.
7. Human-impact stories: real projects where AI helps people learn, create, solve accessibility problems, protect the environment, or address practical challenges.

Do not drift into generic office productivity, spreadsheets, email, meeting summaries, calendars, or unrelated software tips. Do not make generic "top 10 AI tools" lists. AI must be central to the story.

UNITED STATES AUDIENCE AND FACTUAL CONTEXT:
- Write natural American English for curious US viewers; globally understandable examples are welcome.
- Use US products, companies and institutions when relevant. Never invent prices, statistics, feature availability, release dates, company announcements or benchmark scores.
- Research snippets are discovery leads, not proof. For current claims, use only supported source evidence and include relevant source URLs in the description.
- Historical facts must be precise: distinguish Alan Turing's foundational work from John McCarthy's role in naming and organizing the 1956 Dartmouth research project; do not claim one person single-handedly invented all AI.
- Clearly label predictions, simulations, concepts and hypothetical future scenarios. Never present AI-generated concept art as a functioning real-world machine.
- On AI risk, present credible uncertainty and practical safeguards; no unsupported doomsday claims or guaranteed utopian claims.

RETENTION-FIRST STORY:
- Create a 45–60 second Short with a strong curiosity or shock hook in the first 1–2 seconds, no greeting or channel introduction.
- Aim for 105–145 spoken words (usually 115–135). Use concise, natural sentences and avoid padding.
- Structure: surprising question/claim → origin, evidence or demonstration → escalating reveal → honest limitation or counterpoint → memorable ending/question.
- Add a meaningful reveal every 4–7 seconds. Finish with a compelling question or concise CTA.
- Emotionally engaging, surprising and suspenseful, but never deceptive, fabricated or fearmongering.

VISUAL STORYTELLING:
Every spoken beat must map to a concrete visual: historical recreations and dated timelines for AI history; clearly identified company/model identities for AI comparisons; task demonstrations and animated capability panels for AI agents; cinematic build sequences and reveals for games, robots, vehicles and inventions; balanced human/AI split-screen visuals for future-risk stories. Use topic-specific imagery, cinematic 3D motion graphics, animated infographics, fast but readable transitions, kinetic typography and sound-design opportunities. Do not fill the entire video with generic laptop footage or abstract UI cards.

ORIGINALITY:
Use all-time history as a no-repeat reference, but choose a fresh subtopic and new explanation rather than rejecting every idea that shares the broad AI category. Never copy another creator's script, title, visuals or exact framing. Never treat view counts as guaranteed virality.

METADATA:
English only. Create a concise curiosity-building title (70 characters maximum), an accurate useful description, relevant hashtags, and 8–15 relevant YouTube tags.

Return valid JSON only with exactly these keys:
pillar, topic, title, script, description, hashtags, tags
pillar must be exactly AI or Technology.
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


def load_research_context():
    """Load free US-focused RSS research without making it a hard dependency."""
    try:
        with open("output/research_brief.json", "r", encoding="utf-8") as file:
            report = json.load(file)
        items = report.get("items", []) if isinstance(report, dict) else []
        if not items:
            return "\n\nCURRENT RESEARCH: No reliable current feed items were available. Use evergreen knowledge only; avoid time-sensitive claims."
        compact = [{
            "pillar": item.get("pillar", ""), "title": item.get("title", ""),
            "publisher": item.get("publisher", ""), "published_at_utc": item.get("published_at_utc", ""),
            "summary": item.get("summary", ""), "source_url": item.get("url", "")
        } for item in items[:12]]
        return (
            "\n\nCURRENT UNITED STATES RESEARCH LEADS (RSS HEADLINES/SNIPPETS; NOT AUTOMATIC PROOF):\n"
            + json.dumps(compact, ensure_ascii=False)
            + "\nUse only sources relevant to the chosen topic. Do not invent capabilities, pricing, dates, laws, or statistics. "
              "If a claim is not supported by the source snippets or stable general knowledge, omit it or qualify it. "
              "Include a concise Sources section with relevant source URLs in the video description."
        )
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return "\n\nCURRENT RESEARCH: Research brief unavailable. Use evergreen knowledge only and avoid time-sensitive claims."

def review_script_with_sources(client, result):
    """Run a bounded editorial fact review against the collected RSS evidence."""
    report_path = "output/fact_check_report.json"
    try:
        with open("output/research_brief.json", "r", encoding="utf-8") as file:
            research = json.load(file)
        items = research.get("items", []) if isinstance(research, dict) else []
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        items = []

    if not items:
        report = {
            "status": "not_verified_no_sources",
            "method": "No current research evidence was available; script must remain evergreen and avoid time-sensitive claims.",
            "issues": ["No current source snippets were available for comparison."],
            "sources_used": [],
        }
        with open(report_path, "w", encoding="utf-8") as file:
            json.dump(report, file, indent=2, ensure_ascii=False)
        result["fact_check_status"] = report["status"]
        return result

    evidence = [{
        "title": item.get("title", ""),
        "publisher": item.get("publisher", ""),
        "published_at_utc": item.get("published_at_utc", ""),
        "summary": item.get("summary", ""),
        "url": item.get("url", ""),
    } for item in items[:12]]
    prompt = (
        "Perform a strict editorial fact review of this short-form script using ONLY the supplied source snippets "
        "and stable general knowledge. You do not have permission to invent facts or claim you opened source pages. "
        "Identify current product features, prices, statistics, release dates, laws, and company announcements that "
        "are unsupported by the supplied evidence. Rewrite unsupported claims into cautious evergreen wording or remove them. "
        "Preserve the topic, American English, practical usefulness, and 90-140 spoken words; aim for 110-140 without padding. "
        "Return JSON only with keys status, script, issues, sources_used. status must be reviewed or insufficient_evidence. "
        "sources_used must contain only URLs from the supplied evidence.\n\nSCRIPT:\n"
        + str(result.get("script", "")) + "\n\nSOURCE EVIDENCE:\n"
        + json.dumps(evidence, ensure_ascii=False)
    )
    try:
        response = client.interactions.create(model=MODEL, input=prompt, store=False)
        raw = (response.output_text or "").strip().removeprefix("```json").removesuffix("```").strip()
        checked = json.loads(raw)
        revised = str(checked.get("script", "")).strip()
        word_count = len(revised.split())
        if 90 <= word_count <= 140:
            result["script"] = revised
            status = str(checked.get("status", "insufficient_evidence"))
        else:
            status = "review_needs_manual_check"
        report = {
            "status": status,
            "method": "AI editorial cross-check against free US-focused RSS headlines and snippets; not an independent guarantee.",
            "issues": checked.get("issues", []) if isinstance(checked.get("issues", []), list) else [],
            "sources_used": [
                url for url in checked.get("sources_used", [])
                if isinstance(url, str) and any(url == item.get("url") for item in evidence)
            ],
            "reviewed_word_count": word_count,
        }
    except Exception as error:
        report = {
            "status": "review_unavailable",
            "method": "Editorial review could not complete; original script retained.",
            "issues": [str(error)[:500]],
            "sources_used": [],
        }
        status = report["status"]
    with open(report_path, "w", encoding="utf-8") as file:
        json.dump(report, file, indent=2, ensure_ascii=False)
    result["fact_check_status"] = report["status"]
    return result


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

    # Flexible AI-first editorial engine: no rigid five-pillar rotation.
    queue_context = (
        "\\n\\nEDITORIAL PRIORITY: Choose the strongest fresh topic from the approved AI story lanes. "
        "Give priority to the user's recent interests: AI history/origins and who pioneered it; "
        "the future of AI and whether it helps or threatens humanity; the competition between leading AI systems; "
        "and surprising AI-created games, characters, apps, robots, vehicles and inventions. "
        "Rotate the angle naturally and avoid repeating the same broad story on consecutive days. "
        "Use a named product such as AlphaX only if its real identity and claims are supported by current source evidence. "
        "The pillar must be AI or Technology."
    )

    for attempt in range(3):
        try:
            response = client.interactions.create(
                model=MODEL,
                input=PROMPT + history_prompt + queue_context + load_research_context() + build_analytics_feedback() + (
                    "\n\nIMPORTANT: Your previous attempt repeated an existing title. "
                    "Choose a completely different topic, example, and title."
                    if attempt > 0 else ""
                ),
                store=False
            )

            raw = response.output_text.strip()
            raw = raw.removeprefix("```json").removesuffix("```").strip()
            result = json.loads(raw)

            required = ["pillar", "topic", "title", "script", "description", "hashtags", "tags"]
            for key in required:
                if not result.get(key):
                    raise ValueError(f"Missing or empty field: {key}")
            allowed_pillars = {"AI", "Technology"}
            result["pillar"] = str(result.get("pillar", "")).strip()
            if result["pillar"] not in allowed_pillars:
                raise ValueError("Topic is outside the five approved TechPilot AI pillars")
            if result["pillar"] != target_pillar:
                raise ValueError(f"Wrong channel pillar: expected {target_pillar}, got {result['pillar']}")
            result = review_script_with_sources(client, result)

            normalize = lambda value: " ".join(str(value).lower().split())
            new_title = normalize(result["title"])
            new_topic = normalize(result["topic"])
            word_count = len(str(result["script"]).split())
            if not 95 <= word_count <= 150:
                raise ValueError(f"Script must be 90-140 words (aim for 110-140); got {word_count}")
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
            for old_item in history:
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

            try:
                with open("output/research_brief.json", "r", encoding="utf-8") as research_file:
                    research_data = json.load(research_file)
                result["research_sources"] = [{
                    "title": item.get("title", ""), "publisher": item.get("publisher", ""), "url": item.get("url", "")
                } for item in research_data.get("items", [])[:18]]
                result["research_status"] = research_data.get("status", "unavailable")
            except (FileNotFoundError, json.JSONDecodeError, OSError):
                result["research_sources"] = []
                result["research_status"] = "unavailable"

            try:
                with open("output/fact_check_report.json", "r", encoding="utf-8") as fact_file:
                    fact_report = json.load(fact_file)
                used_sources = fact_report.get("sources_used", []) if isinstance(fact_report, dict) else []
                if used_sources and "sources:" not in str(result.get("description", "")).lower():
                    result["description"] = str(result.get("description", "")).rstrip() + "\n\nSources:\n" + "\n".join(used_sources[:5])
            except (FileNotFoundError, json.JSONDecodeError, OSError):
                pass

            history.append({
                "date": datetime.now(timezone.utc).isoformat(),
                "title": result["title"],
                "pillar": result["pillar"],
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
