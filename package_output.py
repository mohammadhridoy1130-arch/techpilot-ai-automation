import json
import shutil
from pathlib import Path

OUT = Path("output")
PACKAGE = OUT / "youtube_package"

FILES = {
    "video.mp4": "TechPilot_AI_Short.mp4",
    "thumbnail.png": "TechPilot_AI_Shorts_Thumbnail_1080x1920.png",
    "metadata.json": "SEO_Metadata.json",
    "short_content.json": "Script_and_Content.json",
    "captions.ass": "Word_Synced_Captions.ass",
    "voice.mp3": "Narration_Zuri.mp3",
    "pixabay_credits.json": "Scene_Image_Sources_and_Licenses.json",
    "edit_quality_report.json": "Automated_Edit_Quality_Report.json",
    "visual_match_report.json": "Voice_to_Visual_Match_Report.json",
    "research_brief.json": "US_Topic_Research_Sources.json",
    "fact_check_report.json": "Script_Fact_Check_Review.json",
    "analytics_report.json": "Channel_Analytics_Report.json",
    "monetization_review.json": "Monetization_Policy_Review.json",
    "MONETIZATION_REVIEW.txt": "MONETIZATION_REVIEW.txt",
}


def main():
    if PACKAGE.exists():
        shutil.rmtree(PACKAGE)
    PACKAGE.mkdir(parents=True)

    missing = []
    for source_name, destination_name in FILES.items():
        source = OUT / source_name
        if not source.is_file() or source.stat().st_size == 0:
            missing.append(source_name)
            continue
        shutil.copy2(source, PACKAGE / destination_name)

    if missing:
        raise RuntimeError("Cannot assemble full package; missing: " + ", ".join(missing))

    content = json.loads((PACKAGE / "Script_and_Content.json").read_text(encoding="utf-8"))
    metadata = json.loads((PACKAGE / "SEO_Metadata.json").read_text(encoding="utf-8"))
    title = str(metadata.get("title") or content.get("title") or "").strip()
    description = str(metadata.get("description") or content.get("description") or "").strip()
    hashtags = str(metadata.get("hashtags") or content.get("hashtags") or "").strip()
    tags = metadata.get("tags") or content.get("tags") or []
    tags_text = ", ".join(str(tag) for tag in tags) if isinstance(tags, list) else str(tags)

    guide = f"""TECHPILOT AI — MANUAL YOUTUBE PUBLISHING PACKAGE

YOUR VIDEO
- File: TechPilot_AI_Short.mp4
- Format: Vertical MP4 (generated for YouTube Shorts)
- Thumbnail: TechPilot_AI_Shorts_Thumbnail_1080x1920.png

SUGGESTED YOUTUBE DETAILS

TITLE
{title}

DESCRIPTION
{description}

HASHTAGS
{hashtags}

YOUTUBE TAGS
{tags_text}

UPLOAD CHECKLIST
1. Open YouTube Studio and choose Create > Upload videos.
2. Upload TechPilot_AI_Short.mp4.
3. Copy the title and description above into the matching fields.
4. Add the hashtags (if they are not already in the description).
5. Upload TechPilot_AI_Shorts_Thumbnail_1080x1920.png as the Shorts thumbnail where your account supports custom Shorts thumbnails.
6. Read MONETIZATION_REVIEW.txt and resolve every HIGH risk or BLOCKER before publishing.
7. Review audience, visibility, copyright checks, and any required AI disclosure yourself.
8. Preview the video, then publish or schedule it when ready.

PACKAGE CONTENTS
- Finished video
- 1080x1920 vertical Shorts thumbnail
- SEO title, description, hashtags and YouTube tags
- Automated monetization policy risk review (not a guarantee)
- Original narration script and content details
- Voice-synced kinetic captions and subtitle file
- Zuri narration audio with voice mastering in the final mix
- Topic-specific scene images, source pages, creator credits and license notes
- YouTube Studio manual analytics review guide (no OAuth connection)

IMPORTANT
This package is generated automatically, but you should review the video,
title, description, image-source and license notes, and YouTube upload settings before
publishing. No views, virality, or monetization outcome is guaranteed.
"""
    (PACKAGE / "UPLOAD_GUIDE.txt").write_text(guide, encoding="utf-8")
    (PACKAGE / "PACKAGE_CONTENTS.txt").write_text(
        "\n".join(FILES.values()) + "\nUPLOAD_GUIDE.txt\nPACKAGE_CONTENTS.txt\n",
        encoding="utf-8",
    )

    print("SUCCESS: Complete manual YouTube publishing package assembled.")
    for path in sorted(PACKAGE.iterdir()):
        print(f"{path.name}: {path.stat().st_size} bytes")


if __name__ == "__main__":
    main()
