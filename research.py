import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlencode

import requests

OUT = Path("output")
REPORT = OUT / "research_brief.json"
FEEDS = [
    ("AI history and origins", '("history of artificial intelligence" OR "Alan Turing" OR "John McCarthy" OR "Dartmouth AI") (history OR research OR anniversary OR documentary)'),
    ("AI future and human impact", '("future of AI" OR "AI safety" OR "AI risks" OR "AI medicine") (research OR study OR report OR development)'),
    ("AI race and leading models", '("OpenAI" OR "Google Gemini" OR "Anthropic Claude" OR "xAI Grok" OR "DeepSeek") (new model OR capability OR benchmark OR release OR update)'),
    ("AI agents and coding", '("AI agent" OR "coding agent" OR "Claude Code" OR "Gemini agent" OR "Copilot agent") (launch OR update OR build OR coding OR workflow)'),
    ("AI app game and creative builds", '("AI app builder" OR "AI game generator" OR "vibe coding" OR "AI 3D" OR "AI animation") (launch OR demo OR build OR tool)'),
    ("AI robotics engineering and inventions", '("AI robotics" OR "AI-designed car" OR "AI aircraft" OR "AI rocket" OR "generative design") (prototype OR simulation OR research OR project)'),
    ("Human benefit AI projects", '("AI accessibility" OR "AI education" OR "AI healthcare" OR "AI climate") (project OR tool OR research OR launch)'),
]

def clean_html(value):
    value = re.sub(r"<[^>]+>", " ", str(value or ""))
    return " ".join(value.split())

def fetch_feed(label, query):
    params = urlencode({"q": query, "hl": "en-US", "gl": "US", "ceid": "US:en"})
    url = "https://news.google.com/rss/search?" + params
    last_error = None
    for attempt in range(3):
        try:
            response = requests.get(url, timeout=18, headers={"User-Agent": "TechPilotAIResearch/1.0"})
            response.raise_for_status()
            root = ET.fromstring(response.content)
            items = []
            for node in root.findall(".//item")[:8]:
                title = clean_html(node.findtext("title"))
                link = (node.findtext("link") or "").strip()
                description = clean_html(node.findtext("description"))
                pub_date = node.findtext("pubDate") or ""
                source_node = node.find("source")
                publisher = clean_html(source_node.text if source_node is not None else "")
                if not title or not link:
                    continue
                try:
                    published = parsedate_to_datetime(pub_date).astimezone(timezone.utc).isoformat()
                except Exception:
                    published = ""
                items.append({
                    "title": title[:240], "publisher": publisher[:100],
                    "published_at_utc": published, "url": link,
                    "summary": description[:500], "pillar": label,
                })
            return items
        except Exception as error:
            last_error = str(error)
            if attempt < 2:
                time.sleep(2 ** attempt)
    print("Research feed unavailable for", label, ":", last_error)
    return []

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    items, feed_status = [], {}
    for label, query in FEEDS:
        found = fetch_feed(label, query)
        feed_status[label] = len(found)
        items.extend(found)
    unique = {}
    for item in items:
        key = re.sub(r"[^a-z0-9]+", " ", item["title"].lower()).strip()
        if key and key not in unique:
            unique[key] = item
    items = list(unique.values())
    items.sort(key=lambda item: item.get("published_at_utc", ""), reverse=True)
    report = {
        "status": "success" if items else "unavailable",
        "audience": "United States",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "method": "Free Google News RSS discovery focused on AI agents, coding, model capabilities, AI-built apps/games, 3D/robotics and practical projects; publisher links and publication dates retained for editorial review.",
        "feed_results": feed_status,
        "items": items[:18],
        "limitations": [
            "RSS headlines and snippets are discovery evidence, not proof that every claim is correct.",
            "Research priorities are AI agents, agentic coding, AI-built apps/games, new model capabilities, creative 3D/robotics and practical human-benefit projects.",
            "Do not copy other creators' scripts or treat view counts as proof that a topic will go viral.",
            "Scripts must avoid unsupported statistics, prices, legal claims, and product capabilities.",
            "When the feed is unavailable, use evergreen, clearly qualified information rather than inventing current facts."
        ],
    }
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Research brief saved:", len(report["items"]), "items; status:", report["status"])

if __name__ == "__main__":
    main()
