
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

CORE CONTENT APPROACH — AI CREATION AND AMAZING BUILDS:
- This is an AI-focused creative technology channel, NOT an office-software tutorial channel. Do not make Excel, spreadsheets, email, calendars, meeting notes, generic productivity tips, or routine business workflow videos unless the user explicitly requests them.
- Make surprising, practical, visually exciting stories about what people can create, build, design, simulate, or accomplish WITH AI: playable games and Minecraft-style worlds, original 2D/3D cartoon characters, animated films, robots, concept cars, aircraft, rockets and spacecraft, futuristic homes, useful inventions, apps, virtual worlds, simulations, creative businesses, and projects that help people.
- Show the AI-assisted creation journey: idea → choose/explain the AI tool or workflow → design/build stages → animated reveal/demo → real-world limitations, safety, cost or skill requirements → inspiring takeaway.
- Keep every idea genuinely connected to AI tools, AI software, AI automation, creative productivity, or emerging technology. AI must be central to the project, not just mentioned in passing.
- Prefer fresh, current, surprising projects and practical how-to concepts over generic AI news or abstract explanations. Avoid empty claims such as “get rich with AI”; explain a realistic path, example, and uncertainty instead.
- Target curious US viewers, but keep the idea globally understandable. Use American English and verify claims about named tools and capabilities.
- Never use Excel/spreadsheet tutorials or routine Microsoft Office topics as default topic ideas.

TOPIC GENERATION — RESEARCH-LED AI BUILDS:
Use the user's observed YouTube Research signals as format guidance, NOT as claims of guaranteed virality:
- A video about Claude apparently vibe-coding a Windows-like operating system received 1.1M views in the supplied Research list.
- Videos about a new Claude model, FlightDeck/agent orchestration, Copilot skills/agents, and Gemini agents also appeared with substantial view counts.
The shared audience-interest pattern is: "AI can now do/build something surprising" + a visible real-world demonstration + a useful explanation viewers can try or understand.
Do NOT copy those creators' scripts, titles, footage, or exact claims. Find original, independently useful angles.

DAILY TOPIC PRIORITY:
1. AI agents and agentic coding: agents building, testing, debugging, designing, coordinating tools, and completing bounded tasks with human supervision.
2. AI building real things: small operating-system concepts, apps, playable games, interactive worlds, websites, 3D scenes, characters, animations, simulations, and useful prototypes.
3. New AI models and features: explain what changed, demonstrate a concrete capability, compare honestly, and state limitations.
4. AI-assisted robotics, engineering and invention: concept design, simulations, prototypes and educational builds; clearly distinguish renders/simulations from functioning certified hardware.
5. Practical Copilot/Gemini/Claude and other agent workflows when they enable a visible result.
6. Human-benefit projects: accessibility, learning, safety, community and environmental tools.

A strong topic must answer at least one: "What surprising thing can AI build/do now?", "How does an AI agent complete a real task?", or "How can an ordinary person reproduce a useful, safe version?" Prefer demonstrable outcomes over generic model announcements. A model-news topic is acceptable only when it includes a concrete capability, who benefits, a quick demo idea, and an honest limitation.
Avoid generic "top AI tools", vague future predictions, routine office productivity, email/meeting/spreadsheet workflows, and product announcements with no practical demonstration. Do not force an unrelated RSS headline into the video. Current research is a discovery lead; verify important claims from the supplied source evidence or phrase cautiously.

RETENTION-FIRST SCRIPT:
- Natural spoken American English, 45–60 seconds, usually 110–140 words; allow 90–140 words because Gemini TTS speaking pace varies and the video renderer normalizes modest duration differences.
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
Every sentence should suggest a concrete visual action for a cinematic animated mini-story, with a visual change every 1–3 seconds. For game/character topics, show characters and worlds being created and then brought to life; for vehicle/rocket topics, show concept design, components, assembly-style animation and a dramatic reveal; for useful-AI projects, show the problem, AI-assisted build and visible result. Do not make the whole video a sequence of generic UI cards, text panels, charts or abstract tech grids. No camera directions, timestamps, scene labels, or bracketed instructions in spoken narration.

ORIGINALITY AND METADATA:
English language only. Make each script distinct. No fake breaking news, statistics, quotes, or unsupported claims. Create a concise curiosity-building title, accurate description, 8–15 relevant tags, and relevant hashtags.

Return valid JSON only with exactly these keys:
pillar, topic, title, script, description, hashtags, tags
The `pillar` value MUST be exactly one of: AI, Software, Automation, Productivity, Technology.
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

    # Strictly rotate through the five user-approved channel pillars.
    pillars = ["AI", "Software", "Automation", "Productivity", "Technology"]
    pillar_starters = {
        "AI": [
            "Demonstrate an AI agent building a small but real app or playable game from a plain-English idea, including the result and one limitation.",
            "Show how an AI model turns a rough concept into an original 3D character, animated scene or interactive world.",
            "Explain a surprising, verified AI capability through a quick before-and-after build demonstration."
        ],
        "Software": [
            "Compare two current AI coding or app-building tools by asking both to build the same small useful prototype and showing what actually works.",
            "Show an AI-assisted workflow that creates a simple interactive website, app feature or game prototype, then test the result.",
            "Demonstrate a new AI software feature through a practical task, with clear limits and plan requirements."
        ],
        "Automation": [
            "Show a supervised multi-agent workflow where specialist agents plan, build, test and improve one useful project.",
            "Demonstrate an AI agent completing a bounded real-world digital task, showing its steps, permissions and human checkpoints.",
            "Build a small creator workflow that automates repetitive parts of game, app, animation or 3D asset production."
        ],
        "Productivity": [
            "Show how a student, creator or solo builder can use AI to turn an idea into a tested prototype, with realistic effort and limitations.",
            "Demonstrate how AI shortens one specific stage of making a game, animation, app or useful invention.",
            "Create an AI-assisted learning or accessibility project that solves one clearly defined problem."
        ],
        "Technology": [
            "Explain a verified new AI model or agent feature by demonstrating one surprising task it can perform and where it still fails.",
            "Explore an AI-assisted robotics, vehicle, aircraft or spacecraft concept, clearly labelling renders and simulations versus real hardware.",
            "Show an emerging AI capability through a tangible build, interactive demo or useful simulation."
        ]
    }
    counts = {
        pillar: sum(1 for item in history if isinstance(item, dict) and item.get("pillar") == pillar)
        for pillar in pillars
    }
    # Keep the channel focused on AI builds and agentic technology.
    # Productivity is allowed only as an AI-enabled build/use-case, never generic office advice.
    priority_order = ["AI", "Technology", "Software", "Automation", "Productivity"]
    target_pillar = min(priority_order, key=lambda pillar: (counts[pillar], priority_order.index(pillar)))
    queue_context = (
        "\\n\\nMANDATORY CHANNEL PILLAR FOR THIS VIDEO: " + target_pillar
        + "\\nThe final topic MUST clearly and directly belong to this exact pillar. "
        + "Do not switch pillars because another news item is more popular. "
        + "If current research does not support this pillar, create an evergreen practical topic within it. "
        + "\\nSuggested starting angle: " + pillar_starters[target_pillar][counts[target_pillar] % len(pillar_starters[target_pillar])]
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
            allowed_pillars = {"AI", "Software", "Automation", "Productivity", "Technology"}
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
            if not 90 <= word_count <= 140:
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
