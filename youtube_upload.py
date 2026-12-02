import hashlib
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

OUT = Path("output")
VIDEO = OUT / "video.mp4"
CONTENT = OUT / "short_content.json"
META = OUT / "metadata.json"
THUMBNAIL = OUT / "thumbnail.png"
CURRENT = OUT / "youtube_upload.json"
HISTORY = OUT / "youtube_upload_history.json"

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def credentials():
    required = ["YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"]
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError("Missing GitHub Secrets: " + ", ".join(missing))

    creds = Credentials(
        token=None,
        refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YOUTUBE_CLIENT_ID"],
        client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
        scopes=SCOPES,
    )
    try:
        creds.refresh(Request())
    except Exception as error:
        message = str(error)
        if "invalid_client" in message or "OAuth client was not found" in message:
            raise RuntimeError(
                "Google rejected YOUTUBE_CLIENT_ID: OAuth client was not found. "
                "In GitHub Settings > Secrets and variables > Actions, replace "
                "YOUTUBE_CLIENT_ID and YOUTUBE_CLIENT_SECRET with the matching, active "
                "OAuth 2.0 Client ID and secret from the same Google Cloud project. "
                "If the OAuth client was recreated, generate a NEW YOUTUBE_REFRESH_TOKEN "
                "using that same client and update all three GitHub secrets."
            ) from error
        raise RuntimeError(
            "Google OAuth token refresh failed. Check that YOUTUBE_REFRESH_TOKEN, "
            "YOUTUBE_CLIENT_ID and YOUTUBE_CLIENT_SECRET belong to the same active OAuth client. "
            + message[:500]
        ) from error
    return creds


def next_publish_time():
    now = datetime.now(timezone.utc)
    # The workflow starts at 09:00 Bangladesh time and may take up to 120 minutes.
    # Schedule at 12:00 Bangladesh time (06:00 UTC) to leave a safe processing buffer.
    slot = now.replace(hour=6, minute=0, second=0, microsecond=0)
    if slot <= now + timedelta(minutes=2):
        slot += timedelta(days=1)
    return slot


def build_tags(content, metadata):
    raw = " ".join([
        str(content.get("topic", "")),
        str(content.get("hashtags", "")),
        str(metadata.get("hashtags", "")),
        "TechPilot AI",
        "YouTube Shorts",
    ])
    tags = []
    for tag in re.findall(r"[A-Za-z][A-Za-z0-9_]{1,29}", raw):
        tag = tag.strip()
        if tag.lower() not in {x.lower() for x in tags}:
            if sum(len(item) + 1 for item in tags) + len(tag) > 450:
                break
            tags.append(tag)
        if len(tags) >= 18:
            break
    return tags


def main():
    OUT.mkdir(exist_ok=True)
    if not VIDEO.exists() or VIDEO.stat().st_size < 100_000:
        raise RuntimeError("Validated output/video.mp4 is missing or too small.")

    content = load_json(CONTENT, {})
    metadata = load_json(META, {})
    title = str(metadata.get("title") or content.get("title") or "").strip()
    description = str(metadata.get("description") or content.get("description") or "").strip()
    if not title or not description:
        raise RuntimeError("Video title or description is missing.")

    video_hash = sha256_file(VIDEO)
    history = load_json(HISTORY, [])
    if not isinstance(history, list):
        history = []

    for item in history:
        if item.get("video_sha256") == video_hash and item.get("video_id"):
            print("This exact video was already uploaded; skipping duplicate upload.")
            save_json(CURRENT, item)
            return

    publish_at = next_publish_time()
    youtube = build("youtube", "v3", credentials=credentials(), cache_discovery=False)
    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:5000],
            "tags": build_tags(content, metadata),
            "categoryId": "28",
            "defaultLanguage": "en",
            "defaultAudioLanguage": "en",
        },
        "status": {
            "privacyStatus": "private",
            "publishAt": publish_at.isoformat().replace("+00:00", "Z"),
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(str(VIDEO), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        status, response = request.next_chunk(num_retries=5)
        if status:
            print("YouTube upload progress: {:.0f}%".format(status.progress() * 100))

    thumbnail_status = "not_available"
    thumbnail_error = None
    if THUMBNAIL.exists() and THUMBNAIL.stat().st_size > 0:
        try:
            youtube.thumbnails().set(
                videoId=response["id"],
                media_body=MediaFileUpload(str(THUMBNAIL), mimetype="image/png"),
            ).execute()
            thumbnail_status = "uploaded"
            print("SUCCESS: custom thumbnail uploaded.")
        except Exception as error:
            thumbnail_status = "failed"
            thumbnail_error = str(error)[:1000]
            print("WARNING: video uploaded, but custom thumbnail could not be set:", thumbnail_error)

    record = {
        "video_id": response["id"],
        "thumbnail_status": thumbnail_status,
        "thumbnail_error": thumbnail_error,
        "title": title,
        "video_url": "https://www.youtube.com/watch?v=" + response["id"],
        "privacy_status": "private",
        "scheduled_publish_at_utc": publish_at.isoformat(),
        "video_sha256": video_hash,
        "uploaded_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    history.append(record)
    history = history[-90:]
    save_json(CURRENT, record)
    save_json(HISTORY, history)
    print("SUCCESS: uploaded as PRIVATE and scheduled for " + publish_at.isoformat())
    print(record["video_url"])


if __name__ == "__main__":
    main()
