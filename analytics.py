import json
from datetime import date
from pathlib import Path

OUT = Path("output")
REPORT = OUT / "analytics_report.json"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    report = {
        "status": "manual_review",
        "mode": "manual_youtube_upload",
        "oauth_required": False,
        "automated_channel_analytics": False,
        "message": (
            "TechPilot AI does not upload videos or access private YouTube Analytics data. "
            "Review performance in YouTube Studio manually. No OAuth client ID, client secret, "
            "refresh token, or YouTube Analytics API permission is required for daily video generation."
        ),
        "suggested_metrics_to_review": [
            "Viewed versus swiped away",
            "Audience retention and average view duration",
            "Average percentage viewed",
            "Likes, comments, shares, and subscribers gained",
        ],
        "generated_on": date.today().isoformat(),
    }
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Analytics mode: manual YouTube Studio review. No OAuth connection attempted.")


if __name__ == "__main__":
    main()
