import json
import re
from pathlib import Path
from datetime import datetime, timezone

OUT = Path("output")
CONTENT = OUT / "short_content.json"
META = OUT / "metadata.json"
HISTORY = OUT / "content_history.json"
CREDITS = OUT / "pixabay_credits.json"
QUALITY = OUT / "edit_quality_report.json"

def tokens(text):
    return set(re.findall(r"[a-z0-9]{3,}", str(text).lower()))

def similarity(a, b):
    aa, bb = tokens(a), tokens(b)
    return len(aa & bb) / max(1, len(aa | bb))

def main():
    issues = []
    checks = []
    def add(name, status, detail):
        checks.append({"check": name, "status": status, "detail": detail})
        if status in ("HIGH", "BLOCKER"):
            issues.append({"level": status, "check": name, "detail": detail})

    for path in (CONTENT, META, OUT/"video.mp4", OUT/"thumbnail.png", OUT/"captions.ass", OUT/"voice.mp3", CREDITS, QUALITY):
        if not path.exists() or path.stat().st_size == 0:
            add("Required asset: " + path.name, "BLOCKER", "Missing or empty required output.")
    if any(x["level"] == "BLOCKER" for x in issues):
        result = {"generated_at": datetime.now(timezone.utc).isoformat(), "status": "BLOCKED", "risk_level": "HIGH", "monetization_probability": None, "note": "A local preflight cannot predict YouTube monetization approval or calculate a genuine probability.", "checks": checks, "issues": issues}
        (OUT/"monetization_review.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        (OUT/"MONETIZATION_REVIEW.txt").write_text("MONETIZATION POLICY PREFLIGHT — BLOCKED\n\n" + "\n".join(f"[{x['level']}] {x['check']}: {x['detail']}" for x in issues) + "\n\nThis is an automated risk screen, not a YouTube decision or monetization probability. Human review is required.", encoding="utf-8")
        raise SystemExit("Monetization preflight blocked: required assets are missing.")

    content = json.loads(CONTENT.read_text(encoding="utf-8"))
    meta = json.loads(META.read_text(encoding="utf-8"))
    script = str(content.get("script", "")).strip()
    title = str(meta.get("title") or content.get("title") or "").strip()
    description = str(meta.get("description") or content.get("description") or "").strip()
    tags = meta.get("tags", content.get("tags", []))
    words = len(script.split())

    add("Original narration and useful substance", "PASS" if words >= 90 and len(tokens(script)) >= 55 else "HIGH",
        f"Script contains {words} words and {len(tokens(script))} distinct meaningful terms. This is only a text-level proxy; a human must confirm original explanation, practical value and accurate payoff.")
    add("Metadata completeness", "PASS" if title and description and len(title) <= 70 else "HIGH",
        f"Title length: {len(title)} characters; description length: {len(description)} characters.")
    valid_tags = isinstance(tags, list) and 5 <= len(tags) <= 15 and sum(len(str(t))+1 for t in tags) <= 500
    add("Relevant YouTube tags", "PASS" if valid_tags else "MEDIUM",
        f"{len(tags) if isinstance(tags, list) else 0} tags found. Tags should be directly relevant; tags have a limited discovery role and cannot rescue weak content.")
    quality = json.loads(QUALITY.read_text(encoding="utf-8")) if QUALITY.exists() else {}
    image_engine_ok = (quality.get("visual_engine") == "cinematic_image_motion" and quality.get("all_scenes_have_topic_visuals") and quality.get("all_scenes_passed_relevance_gate") and quality.get("all_scenes_have_source"))
    add("Topic-specific image scenes and cinematic motion", "PASS" if image_engine_ok else "HIGH",
        "Each narration scene should use topic-relevant Pixabay motion footage or a licensed Commons image with source attribution, cinematic framing, and only limited original graphic fallbacks. Human review is still required to confirm visual relevance and originality.")
    voice_match = float(quality.get("voice_script_match", 0))
    scene_count = int(quality.get("scene_count", 0))
    unique_footage = int(quality.get("unique_footage_count", 0))
    add("Voice-to-script synchronization", "PASS" if voice_match >= 0.75 else "HIGH",
        f"Speech transcription similarity: {voice_match:.0%}. Human listening review is still required.")
    add("Visual pacing and distinct scene images", "PASS" if scene_count >= 12 and unique_footage == scene_count and image_engine_ok else "HIGH",
        f"{scene_count} topic-image scenes and {unique_footage} distinct scene IDs. Review whether each image genuinely explains its narration beat.")
    add("Automated edit quality report", "PASS" if quality.get("status") == "PASS" else "HIGH",
        "Video render and scene-level checks completed; this does not replace human review.")

    credits = json.loads(CREDITS.read_text(encoding="utf-8")) if CREDITS.exists() else []
    missing_source = [c for c in credits if not c.get("source") or not c.get("video_id")]
    add("Generated scene provenance", "PASS" if credits and not missing_source else "MEDIUM",
        f"{len(credits)} generated scene records; {len(missing_source)} lack a scene ID or provenance record. These are original generated graphics, not stock-footage license records.")
    add("Repeated / mass-produced format risk", "MEDIUM",
        "A single generated video cannot establish channel-level originality. Review recent uploads for materially different topics, examples, narration and viewer value; a recurring template with superficial changes can be inauthentic content.")
    add("Copyright and third-party material", "MEDIUM",
        "Automated checks cannot identify every copyrighted logo, music recording, screen capture, trademark, person or third-party asset. Inspect the rendered video and all source notes manually.")
    add("AI altered-content disclosure", "MEDIUM",
        "Review the final visuals. If realistic AI-generated/altered people, events or places appear, or AI-generated music is the main focus, answer YouTube's AI disclosure question truthfully. Ordinary script assistance, color correction and non-realistic edits do not by themselves require disclosure.")
    add("Advertiser suitability and factual accuracy", "MEDIUM",
        "A human must verify product claims, pricing, feature availability, screenshots, privacy/security claims and advertiser-friendly presentation. The script generator cannot certify these.")
    add("Channel-wide YPP review", "MEDIUM",
        "YouTube reviews the channel as a whole, including its theme, newest and most-viewed videos, watch-time contributors, metadata and About section. This per-video preflight cannot approve a channel.")

    previous = []
    try:
        history = json.loads(HISTORY.read_text(encoding="utf-8"))
        for item in history[:-1] if isinstance(history, list) else []:
            if isinstance(item, dict):
                previous.append(item)
    except Exception:
        pass
    max_overlap = 0.0
    similar_to = ""
    for item in previous[-30:]:
        old = str(item.get("script", ""))
        score = similarity(script, old)
        if score > max_overlap:
            max_overlap, similar_to = score, str(item.get("title", ""))
    if max_overlap >= 0.55:
        add("Script similarity against recent uploads", "HIGH", f"High word-overlap signal ({max_overlap:.0%}) with a recent script: {similar_to}. Rewrite with a genuinely different example and explanation.")
    elif max_overlap >= 0.35:
        add("Script similarity against recent uploads", "MEDIUM", f"Moderate word-overlap signal ({max_overlap:.0%}) with: {similar_to}. Human review recommended.")
    else:
        add("Script similarity against recent uploads", "PASS", f"No high lexical-overlap signal in the last {min(30, len(previous))} stored scripts. Semantic repetition still needs human review.")

    high = sum(x["status"] == "HIGH" for x in checks)
    medium = sum(x["status"] == "MEDIUM" for x in checks)
    risk = "HIGH" if high else ("MEDIUM" if medium else "LOW")
    status = "REVIEW_REQUIRED" if risk != "LOW" else "READY_FOR_HUMAN_REVIEW"
    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": status,
        "risk_level": risk,
        "monetization_probability": None,
        "high_risk_count": high,
        "medium_review_count": medium,
        "checks": checks,
        "issues": issues,
        "disclaimer": "This is a conservative automated preflight, not legal advice, not YouTube's internal review, not a monetization probability, and not a guarantee of YPP approval. YouTube reviews the entire channel and can change its decisions."
    }
    (OUT/"monetization_review.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = [
        "TECHPILOT AI — MONETIZATION POLICY PREFLIGHT",
        f"Status: {status}",
        f"Risk level: {risk}",
        f"High-risk flags: {high}",
        f"Human-review items: {medium}",
        "",
        "CHECKS"
    ]
    lines += [f"[{x['status']}] {x['check']}: {x['detail']}" for x in checks]
    lines += ["", "IMPORTANT", result["disclaimer"]]
    (OUT/"MONETIZATION_REVIEW.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    if high:
        raise SystemExit("Monetization preflight found HIGH risk; review and fix before packaging.")
    print("Preflight complete. Human review is still required before upload.")

if __name__ == "__main__":
    main()
