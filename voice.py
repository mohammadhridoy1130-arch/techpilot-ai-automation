
import os
import json
import subprocess
import imageio_ffmpeg

from pathlib import Path
from google import genai
from google.genai import types

OUTPUT = Path("output")
CONTENT_FILE = OUTPUT / "short_content.json"
WAV_FILE = OUTPUT / "voice.wav"
MP3_FILE = OUTPUT / "voice.mp3"

MODEL = "gemini-3.8-flash-tts"
VOICE = "Zuri"

STYLE = (
    "Natural, confident, friendly and energetic professional "
    "technology YouTube presenter. Speak like a real human host. "
    "Use expressive conversational intonation, natural pauses, "
    "clear pronunciation and engaging emphasis. Avoid robotic "
    "delivery, exaggerated acting and overly fast speech."
)


def convert_to_wav(audio_data, mime_type):
    bits = 16
    rate = 24000

    for item in mime_type.split(";"):
        item = item.strip()

        if item.lower().startswith("rate="):
            try:
                rate = int(item.split("=", 1)[1])
            except ValueError:
                pass

        if item.upper().startswith("AUDIO/L"):
            try:
                bits = int(item.split("L", 1)[1])
            except ValueError:
                pass

    channels = 1
    block_align = channels * (bits // 8)
    byte_rate = rate * block_align
    size = len(audio_data)

    import struct

    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF", 36 + size, b"WAVE",
        b"fmt ", 16, 1, channels,
        rate, byte_rate, block_align,
        bits, b"data", size
    )

    return header + audio_data


def main():
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing.")

    if not CONTENT_FILE.exists():
        raise RuntimeError("short_content.json not found.")

    OUTPUT.mkdir(exist_ok=True)

    with open(CONTENT_FILE, "r", encoding="utf-8") as f:
        content = json.load(f)

    script = content.get("script", "").strip()

    if not script:
        raise RuntimeError("No script found.")

    print("Generating natural Zuri voice...")

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(api_version="v1beta")
    )

    request = [
        types.Content(
            role="user",
            parts=[
                types.Part(
                    text="## Transcript:\n" + script,
                    speech_metadata=types.SpeechMetadata(
                        style=STYLE
                    )
                )
            ]
        )
    ]

    config = types.GenerateContentConfig(
        temperature=1,
        response_modalities=["AUDIO"],
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(
                    voice_name=VOICE
                )
            )
        )
    )

    audio_data = bytearray()
    mime_type = ""

    for chunk in client.models.generate_content_stream(
        model=MODEL,
        contents=request,
        config=config
    ):
        if not chunk.parts:
            continue

        for part in chunk.parts:
            if part.inline_data and part.inline_data.data:
                audio_data.extend(part.inline_data.data)
                mime_type = part.inline_data.mime_type

    if not audio_data:
        raise RuntimeError("Gemini returned no audio.")

    raw_audio = bytes(audio_data)

    if "wav" in mime_type.lower():
        wav_data = raw_audio
    else:
        wav_data = convert_to_wav(raw_audio, mime_type)

    with open(WAV_FILE, "wb") as f:
        f.write(wav_data)

    print("WAV audio saved.")

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    subprocess.run([
        ffmpeg,
        "-y",
        "-i", str(WAV_FILE),
        "-c:a", "libmp3lame",
        "-b:a", "192k",
        str(MP3_FILE)
    ], check=True)

    print("SUCCESS: Natural Zuri voice generated.")
    print("Saved:", MP3_FILE)


if __name__ == "__main__":
    main()
