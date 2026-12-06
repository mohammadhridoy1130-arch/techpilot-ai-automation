import json
import os
from datetime import date, timedelta
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

OUT = Path("output")
REPORT = OUT / "analytics_report.json"
HISTORY = OUT / "youtube_upload_history.json"

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
    "https://www.googleapis.com/auth/youtube.readonly",
]


def save_report(data):
    OUT.mkdir(exist_ok=True)
    REPORT.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def main():
    required = ["YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"]
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        save_report({
            "status": "needs_configuration",
            "message": "Missing GitHub Secrets: " + ", ".join(missing),
        })
        print("Analytics skipped: required secrets are missing.")
        return

    try:
        creds = Credentials(
            token=None,
            refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
            token_uri="https://oauth2.googleapis.com/token",
            client_id=os.environ["YOUTUBE_CLIENT_ID"],
            client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
            scopes=SCOPES,
        )
        creds.refresh(Request())
        analytics = build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False)

        end = date.today() - timedelta(days=1)
        start = end - timedelta(days=27)
        response = analytics.reports().query(
            ids="channel==MINE",
            startDate=start.isoformat(),
            endDate=end.isoformat(),
            metrics="views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes,comments,shares,subscribersGained",
            dimensions="video",
            sort="-views",
            maxResults=25,
        ).execute()

        columns = [item.get("name") for item in response.get("columnHeaders", [])]
        rows = [dict(zip(columns, row)) for row in response.get("rows", [])]
        rows.sort(key=lambda item: item.get("views", 0) or 0, reverse=True)

        # Manual uploads are discovered from Analytics video IDs; no upload automation is enabled.
        video_ids = list(dict.fromkeys(str(row.get("video", "")) for row in rows if row.get("video")))
        youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)
        upload_history = []
        for offset in range(0, len(video_ids), 50):
            batch = video_ids[offset:offset + 50]
            details = youtube.videos().list(part="snippet", id=",".join(batch), maxResults=50).execute()
            for item in details.get("items", []):
                snippet = item.get("snippet", {})
                upload_history.append({
                    "video_id": item.get("id", ""),
                    "title": snippet.get("title", ""),
                    "video_url": "https://www.youtube.com/watch?v=" + str(item.get("id", "")),
                    "source": "manually_uploaded_channel_video",
                })
        HISTORY.write_text(json.dumps(upload_history, indent=2, ensure_ascii=False), encoding="utf-8")

        report = {
            "status": "success",
            "period": {"start": start.isoformat(), "end": end.isoformat()},
            "metrics": columns,
            "videos": rows,
            "fetched_at": date.today().isoformat(),
            "note": "Only data returned by YouTube Analytics is reported; missing metrics are not treated as zero.",
        }
        save_report(report)
        print("SUCCESS: YouTube Analytics report saved with {} video rows.".format(len(rows)))

    except Exception as error:
        message = str(error)
        lower = message.lower()
        needs_scope = any(term in lower for term in [
            "insufficient", "scope", "forbidden", "403", "permission"
        ])
        save_report({
            "status": "authorization_required" if needs_scope else "temporarily_unavailable",
            "message": message[:1800],
            "required_scope": "https://www.googleapis.com/auth/yt-analytics.readonly",
            "action": (
                "The Google OAuth refresh token must be re-authorized with YouTube Analytics read-only permission. "
                "Then replace the YOUTUBE_REFRESH_TOKEN GitHub Secret."
                if needs_scope else
                "The analytics request failed. The report will be retried on the next scheduled run."
            ),
        })
        print("Analytics could not be fetched; saved a diagnostic report. Video generation/upload can continue.")


if __name__ == "__main__":
    main()
