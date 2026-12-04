
import os
import json
import time
from datetime import datetime, timezone
from google import genai

MODEL = "gemini-3.5-flash-lite"

PROMPT = """
Create one original, high-retention YouTube Shorts package for TechPilot AI.

CHANNEL IDENTITY:
TechPilot AI explores astonishing but responsible possibilities at the intersection of artificial intelligence, wealth creation, cinema, work, human civilization, science, space, and the future. The channel should feel like a smart, cinematic thought experiment grounded in reality—not a generic software tutorial channel.

CORE EDITORIAL UNIVERSE:
- Practical AI tools and software: retain the channel's original hands-on focus on useful AI tools, software demonstrations, automation workflows, creator tools, productivity, business software, and real digital problem-solving. Explain what a tool actually does, a concrete step-by-step use case, who benefits, free-tier or cost limits when verified, privacy concerns, and where human review is needed. Never invent a product feature or pretend to show a real interface that has not been verified.\n- AI and extraordinary social mobility: how a poor rickshaw driver, street vendor, farmer, student, or person with little capital could use AI to build a valuable business and compete with established billionaires. Explain plausible leverage, first customers, distribution, skills, costs, and barriers. Never promise they will surpass a named billionaire.
- AI-built companies: one-person companies, AI agents as a small virtual team, startups competing with major firms, realistic business models, and limits of automation.
- AI cinema: making films with AI, production workflows, budgets, rights, audience demand, and distribution. A movie earning $10 billion or more is an extraordinary hypothetical, never a guaranteed or typical outcome.
- AI and human survival: hypothetical loss-of-control scenarios, warning signs at a high level, safety research, resilience, prevention, emergency preparedness, and protection. Never give operational instructions for mass harm, weapons, cyberattacks, or destroying humanity.
- AI workers and employment: AI agents in offices, factories, shops, hospitals, education, and customer service; automatable tasks, human judgment, job displacement, new roles, labor rights, and responsible adoption.
- AI-only future thought experiments: what society, governance, infrastructure, culture, and daily life might look like if humans disappeared and AI systems continued operating. Clearly label as speculative fiction.
- Human-AI relationships: AI companions, emotional attachment, ethical/legal questions around AI marriage, consent, rights, and imagined family life. Explain that current AI is not a human spouse and does not biologically reproduce or have human feelings. AI children/families are fictional concepts.
- AI in football and sports: documented uses in scouting, tactics, training, injury prevention, and performance analysis. Never invent private tool usage by named athletes.
- AI, space, and extraterrestrial intelligence: SETI, signal analysis, possible first contact, communication challenges, and hypothetical risks/benefits. Separate science from speculation.
- Bangladesh and the world: AI for flood/cyclone warnings, public safety, education, healthcare access, agriculture, infrastructure resilience, and civilian protection.
- AI-powered future scenarios: cities, money, education, entertainment, transport, governance, creativity, family structures, and everyday life.
- Combine pillars to invent surprising new scenarios; do not recycle the same premise.

TOPIC GENERATION:
Treat this as a large expandable idea universe, not a short fixed list. Generate a fresh, specific angle every day by combining different protagonists, constraints, industries, settings, technologies, time horizons, and consequences. There are effectively hundreds of thousands of possible combinations, but do not claim that 100,000 finished scripts are prewritten: create one original script per scheduled run and use lifetime history to avoid repeats. Use the supplied starter queue first unless already covered, then invent new ideas across all pillars. Keep the original practical AI-tool/software tutorials and demonstrations in the long-term rotation alongside cinematic future scenarios; do not abandon either side or default to repetitive generic productivity tips. Vary the protagonist, mechanism, setting, stakes, and conclusion—not just the title.

RETENTION-FIRST SCRIPT:
- Natural spoken English, 45–60 seconds, usually 105–130 words.
- Start with a compelling cold open; no greeting or channel introduction.
- Build one mini-story: vivid premise/problem → mechanism or evidence → surprising consequence → limitation/counterpoint → memorable takeaway.
- Add a meaningful reveal every 4–7 seconds. Use concrete visuals that can be shown in real footage.
- Be emotionally engaging but not deceptive, sensationalist, or fearmongering.
- Include a short CTA only if it does not weaken the ending.

FACTUALITY AND SAFETY:
- Clearly label hypothetical futures, fiction, and thought experiments. Never present speculation as current fact.
- Do not provide instructions, procedures, target selection, or tactical details for harming people, causing mass casualties, destroying infrastructure, or making weapons. Catastrophic AI scenarios must focus on prevention, high-level warning signs, resilience, and protection.
- Never rank real people as targets for killing or harm. Discuss public roles, institutions, safety, and governance instead.
- Do not invent statistics, quotes, scientific discoveries, product features, integrations, personal habits, or financial results.
- Specific claims about named athletes, companies, products, and public figures require reliable evidence; otherwise qualify or keep general.
- Explain uncertainty, costs, barriers, rights, and human oversight where relevant.
- No guaranteed wealth, virality, movie revenue, job replacement, or investment returns.
- AI is not biological human life. Discuss AI marriage/children only as fiction, metaphor, or current legal/ethical debate.
- Keep Bangladesh-related content respectful and focused on civilian safety.

VISUAL STORYTELLING:
Every sentence should suggest concrete, varied visuals that can change every 1–3 seconds. Use specific people, places, objects, interfaces, environments, and actions. No camera directions, timestamps, scene labels, or bracketed instructions in spoken narration.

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

    # First complete the 15 newly requested starter topics in this exact order.
    # Then continue with the earlier editorial queue and finally rotate across all combined pillars.
    starter_topics = [
        "Could a poor rickshaw driver use AI to build a company that challenges billionaires? A realistic path, first customer, and hard limits.",
        "Could one person build a billion-dollar-scale company with AI agents? What would the first tiny team and business model look like?",
        "Could an AI-made movie ever earn 10 billion dollars? Explore the fictional blockbuster scenario and the real economics of filmmaking.",
        "If AI systems became dangerously misaligned, what warning signs and safeguards could help protect humanity?",
        "How could a small business use AI agents as a virtual office team without losing human accountability?",
        "Which jobs and tasks could AI automate first, and what should workers learn to stay valuable?",
        "If humans disappeared and only AI systems remained, how might cities, laws, culture, and daily life change? A clearly fictional thought experiment.",
        "Could humans legally or socially marry AI companions in the future? What would relationships, rights, and family mean?",
        "Could AI ever have children? Separate today's technology from fictional digital descendants and future speculation.",
        "How does AI help elite football teams with scouting, tactics, training, and injury prevention? Use documented examples only.",
        "Could AI help scientists find or communicate with extraterrestrial intelligence? What is real science and what remains unknown?",
        "If an alien signal were detected, what benefits and risks might follow for humanity?",
        "If a fictional extraterrestrial threat affected Bangladesh, how could AI support early warning and civilian protection?",
        "Could AI run a city? Explore transport, hospitals, energy, public services, accountability, and failure risks.",
        "What happens to money, education, creativity, and family life if AI becomes cheaper and more capable than many human services?",
        "If AI systems ever turned against humanity, what realistic warning signs, safeguards, and steps could protect ordinary people and Bangladesh?",
        "Could one person build a major AI company using AI agents, a focused customer problem, and human oversight?",
        "How do elite football teams use AI in scouting, tactics, training, and injury prevention? Use verified public examples.",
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
                "\n\nNEXT EDITORIAL PRIORITY — FOLLOW THIS TOPIC FOR THE NEXT VIDEO:\n"
                + starter
                + "\nBuild the entire Short around this exact subject. Keep it factual, vivid, balanced, and visually concrete. Do not switch back to generic productivity tutorials."
            )
            break
    if not queue_context:
        queue_context = (
            "\n\nEDITORIAL DIRECTION: Invent a new high-curiosity topic from the expanded TechPilot AI universe. "
            "Combine different pillars, protagonists, settings, constraints, and consequences. Avoid repeating old premises."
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
