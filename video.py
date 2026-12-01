
import os
import re
import json
import time
import subprocess
import requests
import imageio_ffmpeg

from pathlib import Path
from mutagen.mp3 import MP3

# ---------------- SETTINGS ----------------

BASE = Path(".")
OUTPUT = BASE / "output"
TEMP = OUTPUT / "video_temp"
CACHE_FILE = OUTPUT / "pixabay_cache.json"

CONTENT_FILE = OUTPUT / "short_content.json"
VOICE_FILE = OUTPUT / "voice.mp3"
VIDEO_FILE = OUTPUT / "video.mp4"

API_KEY = os.getenv("PIXABAY_API_KEY")
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

WIDTH = 1080
HEIGHT = 1920
FPS = 30
TARGET_SCENE_SECONDS = 3.0

STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "to", "of", "in",
    "on", "for", "with", "is", "are", "was", "were", "be",
    "this", "that", "it", "you", "your", "we", "they", "them",
    "how", "why", "what", "when", "where", "can", "will",
    "do", "does", "did", "just", "not", "so", "if", "as",
    "by", "from", "at", "into", "than", "then", "their",
    "our", "I", "me", "my", "he", "she", "his", "her"
}

# ---------------- HELPERS ----------------

def run(command):
    result = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr[-2500:])
    return result


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def make_scenes(script, count):
    words = re.findall(r"[A-Za-z0-9'-]+", script)
    if not words:
        raise RuntimeError("The script contains no usable words.")

    chunk_size = max(1, len(words) // count)
    scenes = []

    for i in range(count):
        start = i * chunk_size
        end = len(words) if i == count - 1 else (i + 1) * chunk_size
        chunk = words[start:end]

        if not chunk:
            continue

        keywords = [
            word.lower() for word in chunk
            if word.lower() not in STOPWORDS and len(word) > 2
        ]

        query = " ".join(keywords[:5])
        if not query:
            query = "technology business computer"

        scenes.append({
            "text": " ".join(chunk),
            "query": query[:100]
        })

    return scenes


def load_cache():
    if CACHE_FILE.exists():
        try:
            return load_json(CACHE_FILE)
        except Exception:
            pass
    return {}


def search_pixabay(query, cache):
    now = time.time()
    cache_key = query.lower().strip()

    cached = cache.get(cache_key)
    if cached and now - cached["time"] < 86400:
        print("Using cached Pixabay results:", query)
        return cached["hits"]

    print("Searching Pixabay videos:", query)

    response = requests.get(
        "https://pixabay.com/api/videos/",
        params={
            "key": API_KEY,
            "q": query,
            "per_page": 20,
            "safesearch": "true",
            "video_type": "film"
        },
        timeout=30
    )

    if response.status_code != 200:
        raise RuntimeError(
            "Pixabay API error: HTTP " + str(response.status_code)
        )

    data = response.json()
    hits = data.get("hits", [])

    cache[cache_key] = {
        "time": now,
        "hits": hits
    }

    save_json(CACHE_FILE, cache)
    return hits


def choose_video(hits, used_ids, min_duration):
    candidates = []

    for hit in hits:
        video_id = str(hit.get("id", ""))

        if not video_id or video_id in used_ids:
            continue

        if hit.get("duration", 0) < min_duration:
            continue

        video_data = hit.get("videos", {})
        medium = video_data.get("medium", {})
        small = video_data.get("small", {})

        url = medium.get("url") or small.get("url")

        if not url:
            continue

        if not url.startswith("https://cdn.pixabay.com/video/"):
            continue

        candidates.append(hit)

    if not candidates:
        return None

    # Prefer clips with good available resolution.
    candidates.sort(
        key=lambda h: (
            h.get("videos", {}).get("medium", {}).get("width", 0)
        ),
        reverse=True
    )

    return candidates[0]


def download_video(hit, destination):
    video_data = hit.get("videos", {})
    medium = video_data.get("medium", {})
    small = video_data.get("small", {})
    url = medium.get("url") or small.get("url")

    response = requests.get(url, stream=True, timeout=60)
    response.raise_for_status()

    with open(destination, "wb") as f:
        for chunk in response.iter_content(chunk_size=1024 * 1024):
            if chunk:
                f.write(chunk)


# ---------------- MAIN ----------------

def main():
    OUTPUT.mkdir(exist_ok=True)
    TEMP.mkdir(exist_ok=True)

    if not API_KEY:
        raise RuntimeError("PIXABAY_API_KEY GitHub Secret is missing.")

    if not CONTENT_FILE.exists():
        raise RuntimeError("output/short_content.json was not found.")

    if not VOICE_FILE.exists():
        raise RuntimeError("output/voice.mp3 was not found.")

    content = load_json(CONTENT_FILE)
    script = content.get("script", "").strip()

    if not script:
        raise RuntimeError("No script found in short_content.json.")

    audio_duration = MP3(str(VOICE_FILE)).info.length

    scene_count = max(
        1,
        int(audio_duration / TARGET_SCENE_SECONDS) + 1
    )

    scene_duration = audio_duration / scene_count
    scenes = make_scenes(script, scene_count)

    print("Voice duration:", round(audio_duration, 2), "seconds")
    print("Unique scenes required:", len(scenes))

    cache = load_cache()
    used_ids = set()
    segment_files = []
    credits = []

    for index, scene in enumerate(scenes):
        print(
            f"Creating scene {index + 1}/{len(scenes)}:",
            scene["query"]
        )

        hits = search_pixabay(scene["query"], cache)
        selected = choose_video(
            hits,
            used_ids,
            scene_duration
        )

        if not selected:
            raise RuntimeError(
                "No unique suitable moving video found for scene "
                + str(index + 1)
                + ". Stopping rather than repeating footage."
            )

        video_id = str(selected["id"])
        used_ids.add(video_id)

        source_file = TEMP / f"source_{index:03d}.mp4"
        segment_file = TEMP / f"scene_{index:03d}.mp4"

        download_video(selected, source_file)

        # Vertical 9:16 crop, cinematic color adjustment,
        # smooth 30 FPS output.
        video_filter = (
            f"scale={WIDTH}:{HEIGHT}:"
            "force_original_aspect_ratio=increase,"
            f"crop={WIDTH}:{HEIGHT},"
            "eq=contrast=1.08:saturation=1.15:brightness=0.01,"
            f"fps={FPS},"
            "format=yuv420p"
        )

        run([
            FFMPEG,
            "-y",
            "-i", str(source_file),
            "-t", str(scene_duration),
            "-vf", video_filter,
            "-an",
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "21",
            "-movflags", "+faststart",
            str(segment_file)
        ])

        segment_files.append(segment_file)

        credits.append({
            "scene": index + 1,
            "video_id": video_id,
            "creator": selected.get("user", "Unknown"),
            "source": selected.get("pageURL", "")
        })

    # Join all unique moving scenes.
    concat_file = TEMP / "concat.txt"

    with open(concat_file, "w", encoding="utf-8") as f:
        for segment in segment_files:
            safe_path = str(segment.resolve()).replace("'", "'\\''")
            f.write("file '" + safe_path + "'\n")

    silent_video = TEMP / "silent_video.mp4"

    run([
        FFMPEG,
        "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(concat_file),
        "-c", "copy",
        str(silent_video)
    ])

    # Add the English voice narration.
    run([
        FFMPEG,
        "-y",
        "-i", str(silent_video),
        "-i", str(VOICE_FILE),
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-c:v", "copy",
        "-c:a", "aac",
        "-b:a", "192k",
        "-t", str(audio_duration),
        "-movflags", "+faststart",
        str(VIDEO_FILE)
    ])

    save_json(OUTPUT / "pixabay_credits.json", credits)

    print("--------------------------------")
    print("SUCCESS: Moving-footage video created!")
    print("Video:", VIDEO_FILE)
    print("Scenes:", len(segment_files))
    print("Unique Pixabay clips:", len(used_ids))
    print("--------------------------------")


if __name__ == "__main__":
    main()

