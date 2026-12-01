
import os
import re
import json
import subprocess
import textwrap

from PIL import Image, ImageDraw, ImageFont
from mutagen.mp3 import MP3
import imageio_ffmpeg

WIDTH, HEIGHT = 1080, 1920

def get_font(size, bold=False):
    paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        if bold else
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    ]
    for path in paths:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()

def make_scene(title, text, index, folder):
    image = Image.new("RGB", (WIDTH, HEIGHT))
    pixels = image.load()

    for y in range(HEIGHT):
        for x in range(WIDTH):
            blend = y / HEIGHT
            pixels[x, y] = (
                int(12 + 20 * blend),
                int(20 + 12 * blend),
                int(48 + 75 * blend)
            )

    draw = ImageDraw.Draw(image)

    draw.rounded_rectangle(
        (65, 170, 1015, 1750),
        radius=45,
        fill=(22, 35, 72),
        outline=(65, 130, 210),
        width=4
    )

    draw.text(
        (105, 235),
        "TECHPILOT AI",
        font=get_font(42, True),
        fill=(90, 190, 255)
    )

    draw.text(
        (105, 390),
        f"PART {index + 1}",
        font=get_font(34, True),
        fill=(255, 190, 75)
    )

    font = get_font(66, True)
    lines = textwrap.wrap(text, width=23)

    y = 540
    for line in lines[:9]:
        draw.text(
            (105, y),
            line,
            font=font,
            fill=(255, 255, 255)
        )
        y += 105

    draw.text(
        (105, 1635),
        "Learn. Automate. Grow.",
        font=get_font(35),
        fill=(160, 195, 230)
    )

    path = os.path.join(folder, f"scene_{index:02d}.png")
    image.save(path)
    return path

def create_video():
    with open("output/short_content.json", encoding="utf-8") as f:
        data = json.load(f)

    audio_path = "output/voice.mp3"
    if not os.path.exists(audio_path):
        raise FileNotFoundError("Voice audio not found!")

    script = re.sub(
        r"\[\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}\]\s*",
        "",
        data["script"]
    )
    script = re.sub(
        r"\b(HOOK|PROBLEM|SOLUTION|VALUE|CTA):\s*",
        "",
        script,
        flags=re.IGNORECASE
    )

    sentences = re.split(r"(?<=[.!?])\s+", script)
    sentences = [s.strip() for s in sentences if s.strip()]
    scenes = sentences[:6]

    if not scenes:
        raise ValueError("No script text found!")

    os.makedirs("output/scenes", exist_ok=True)

    duration = MP3(audio_path).info.length
    scene_duration = duration / len(scenes)

    concat_path = "output/scenes.txt"

    with open(concat_path, "w", encoding="utf-8") as f:
        for i, sentence in enumerate(scenes):
            path = make_scene(
                data["title"], sentence, i, "output/scenes"
            )
            f.write(f"file '{os.path.abspath(path)}'\n")
            f.write(f"duration {scene_duration:.3f}\n")

        last = os.path.abspath(
            f"output/scenes/scene_{len(scenes)-1:02d}.png"
        )
        f.write(f"file '{last}'\n")

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    command = [
        ffmpeg, "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", concat_path,
        "-i", audio_path,
        "-vf",
        "scale=1080:1920,format=yuv420p",
        "-r", "30",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        "output/video.mp4"
    ]

    subprocess.run(command, check=True)

    print("SUCCESS: YouTube Shorts video created!")
    print("Video: output/video.mp4")

if __name__ == "__main__":
    create_video()
