
import os
import json
import time
from datetime import datetime, timezone
from google import genai

MODEL = "gemini-3.5-flash-lite"

PROMPT = """
Create one original, high-retention YouTube Shorts package for TechPilot AI.

CHANNEL IDENTITY:
TechPilot AI is an English-language channel for a United States audience. Its niche is strictly:
1. Practical AI tools
2. Useful software and apps
3. AI and workflow automation
4. Productivity systems and time-saving techniques
5. Technology updates, explainers, and practical digital skills

Do not make videos about unrelated speculative themes such as AI replacing humanity, AI marriage or children, alien threats, fictional billion-dollar movies, generic wealth fantasies, or unrelated sports unless the angle directly teaches a practical AI/software/automation/technology use case.

UNITED STATES AUDIENCE AND FACTUAL CONTEXT:
- Write for viewers living in the United States, using natural American English, US workplace and small-business examples, US schools, creators, consumers, and realistic US situations.
- When local context matters, use United States products, services, companies, institutions, terminology, and publicly known rules. Prefer examples useful to ordinary US users, freelancers, students, creators, and small businesses.
- Use USD for prices and US customary units when relevant. Avoid prices unless current and verified.
- Do not assume every product or feature is available on every plan or in every state. Mention plan limits, eligibility, and regional/state variation when material.
- For legal, tax, privacy, employment, healthcare, or regulatory topics, use US context, distinguish federal rules from state-specific rules, and avoid presenting general information as professional advice.
- Never use Bangladesh-specific examples, prices, laws, or assumptions unless the video explicitly compares countries.
- Never fabricate current US statistics, product pricing, feature availability, release dates, laws, or company announcements. If a fact may have changed and cannot be verified, avoid the exact claim or clearly qualify it.

CORE CONTENT APPROACH:
- Explain what an AI tool or software actually does, a practical use case, who benefits, workflow logic, realistic limits, privacy considerations, and where human review is needed.
- Cover AI assistants, research and writing tools, spreadsheets, note-taking, scheduling, email, design, video creation, coding, no-code tools, business operations, personal productivity, cybersecurity basics, and useful emerging technology—only when the idea fits the channel niche.
- Prefer a clear problem → useful tool or workflow → practical explanation → limitation → actionable takeaway.
- Use specific US-relevant scenarios without pretending to show a real interface or feature that has not been verified.

TOPIC GENERATION:
Treat the niche as a large expandable idea universe, not a short fixed list. Generate a fresh, specific angle every day by combining different US user types, tasks, industries, constraints, tools, and outcomes. Rotate across AI tools, useful software, automation, productivity, and technology. Keep practical usefulness central. Do not drift into unrelated science-fiction, celebrity, sports, or general futurism topics.
Use the supplied starter queue first unless already covered, then invent new ideas that remain strictly inside the five channel pillars. Create one original script per scheduled run and use lifetime history to avoid repeats.

RETENTION-FIRST SCRIPT:
- Natural spoken American English, 45–60 seconds, usually 105–130 words.
- Start with a compelling cold open; no greeting or channel introduction.
- Build one mini-story: vivid US-relevant problem → mechanism or evidence → surprising practical benefit → limitation/counterpoint → memorable takeaway.
- Add a meaningful reveal every 4–7 seconds. Use concrete visuals that can be shown in real footage.
- Be emotionally engaging but not deceptive, sensationalist, or fearmongering.
- Include a short CTA only if it does not weaken the ending.

FACTUALITY AND SAFETY:
- Clearly distinguish verified current capabilities from estimates, opinions, and hypothetical examples.
- Do not provide instructions for harming people, cyberattacks, or bypassing security.
- Do not invent statistics, quotes, scientific discoveries, product features, integrations, personal habits, or financial results.
- Specific claims about named companies and products require reliable evidence; otherwise qualify or keep general.
- Explain uncertainty, costs, barriers, privacy, rights, and human oversight where relevant.
- No guaranteed savings, income, virality, or business outcomes.
- Never claim an AI tool can perform an action unless that capability is established.

VISUAL STORYTELLING:
Every sentence should suggest concrete, varied visuals that can change every 1–3 seconds. No camera directions, timestamps, scene labels, or bracketed instructions in spoken narration.

ORIGINALITY AND METADATA:
English language only. Make each script distinct. No fake breaking news, statistics, quotes, or unsupported claims. Create a concise curiosity-building title, accurate description, 8–15 relevant tags, and relevant hashtags.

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
        "Preserve the topic, American English, practical usefulness, and 105-130 spoken words. "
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
        if 105 <= word_count <= 130:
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

    # Practical starter queue for the channel's five fixed pillars and US audience.
    starter_topics = [
        "A practical US small-business workflow: use an AI assistant to organize customer emails and draft replies, with human approval.",
        "Compare useful AI meeting-note tools for US students and office workers: capabilities, privacy trade-offs, and realistic limits.",
        "Show how to automate repetitive spreadsheet cleanup using AI and common software, with a US small-business example.",
        "A useful AI research workflow for US college students: gather sources, verify claims, and avoid fabricated citations.",
        "How a US freelancer can automate appointment scheduling, reminders, and follow-up emails without losing personal control.",
        "A practical guide to summarizing long documents with AI while protecting confidential business information.",
        "How to build a simple no-code automation between everyday apps, explaining triggers, actions, permissions, and failure points.",
        "Useful AI features in everyday office software: which tasks they help with and where human review is essential.",
        "How US content creators can use AI to plan short videos, captions, and editing tasks without making generic content.",
        "A practical comparison of free and paid AI tool limits for a common US productivity task; verify current limits before stating prices.",
        "How to use AI to organize a busy inbox and draft replies while avoiding accidental sending or privacy leaks.",
        "A beginner-friendly automation workflow for US independent retailers to track orders, inventory, and customer questions.",
        "How AI coding assistants help beginners understand and debug code, including mistakes they can make.",
        "A practical cybersecurity checkup for people using AI tools: account permissions, sensitive data, and safer settings.",
        "How to turn notes and research into a useful presentation with AI while checking facts and preserving the user's own voice."
    ]
    queue_context = ""
    for starter in starter_topics:
        if not any(token_similarity(starter, old) >= 0.34 for old in recent_topics):
            queue_context = (
                "\n\nNEXT EDITORIAL PRIORITY — FOLLOW THIS TOPIC FOR THE NEXT VIDEO:\n"
                + starter
                + "\nBuild the entire Short around this exact practical subject for a United States audience. Use US-relevant examples and accurate, non-invented information. Do not switch to unrelated themes."
            )
            break
    if not queue_context:
        queue_context = (
            "\n\nEDITORIAL DIRECTION: Invent a new practical topic strictly within AI tools, useful software, automation, productivity, or technology. "
            "Frame it for a United States audience and solve a specific real-world problem. Avoid repeating old premises or drifting off-niche."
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

            required = ["topic", "title", "script", "description", "hashtags", "tags"]
            for key in required:
                if not result.get(key):
                    raise ValueError(f"Missing or empty field: {key}")
            result = review_script_with_sources(client, result)

            normalize = lambda value: " ".join(str(value).lower().split())
            new_title = normalize(result["title"])
            new_topic = normalize(result["topic"])
            word_count = len(str(result["script"]).split())
            if not 105 <= word_count <= 130:
                raise ValueError(f"Script must be 105-130 words for the 45-60 second target; got {word_count}")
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
