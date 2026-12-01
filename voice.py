
import os
import sys
import json
import re
import time
import wave
import subprocess
from pathlib import Path
from io import BytesIO

from google import genai
from google.genai import types
import imageio_ffmpeg


# ==========================================
# TECHPILOT AI - NATURAL ZURI VOICE ENGINE
# ==========================================

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "output"

INPUT_FILE = OUTPUT_DIR / "short_content.json"
WAV_FILE = OUTPUT_DIR / "voice.wav"
MP3_FILE = OUTPUT_DIR / "voice.mp3"

MODEL = "gemini-3.8-flash-tts"
VOICE = "Zuri"

STYLE = """
Speak as a professional English technology YouTube presenter.

Voice characteristics:
- Natural, human-like conversational delivery.
- Confident, friendly and energetic.
- Clear American English pronunciation.
- Engaging storytelling.
- Smooth sentence transitions.
- Natural pauses between ideas.
- Emphasize important words naturally.
- Avoid robotic or monotone delivery.
- Avoid excessive dramatic acting.
- Maintain a consistent speaking pace.
- Sound like a premium technology channel narrator.

Read the script exactly as written.
Do not add introductions, explanations or extra words.
"""


def load_script():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Content file not found: {INPUT_FILE}"
        )

    with open(INPUT_FILE, "r", encoding="utf-8") as file:
        content = json.load(file)

    script = content.get("script", "").strip()

    if not script:
        raise ValueError("The script field is empty.")

    return script


def get_audio_bytes(response):
    audio_parts = []

    # Collect audio from all returned candidates and parts.
    for candidate in getattr(response, "candidates", []) or []:
        candidate_content = getattr(candidate, "content", None)

        if candidate_content is None:
            continue

        for part in getattr(candidate_content, "parts", []) or []:
            inline_data = getattr(part, "inline_data", None)

            if inline_data is not None:
                data = getattr(inline_data, "data", None)

                if data:
                    audio_parts.append(data)

    if not audio_parts:
        raise RuntimeError(
            "Gemini returned no audio data. "
            "Check model access, API permissions and billing."
        )

    return b"".join(audio_parts), " ".join(
        str(getattr(
            getattr(part, "inline_data", None),
            "mime_type",
            ""
        ))
        for candidate in getattr(response, "candidates", []) or []
        for part in getattr(
            getattr(candidate, "content", None),
            "parts",
            []
        ) or []
        if getattr(part, "inline_data", None) is not None
    )


def convert_to_wav(raw_audio, mime_type):
    # If Gemini already returned a WAV file, preserve it.
    if raw_audio[:4] == b"RIFF" and raw_audio[8:12] == b"WAVE":
        return raw_audio

    mime = (mime_type or "").lower()

    rate_match = re.search(r"rate\s*=\s*(\d+)", mime)
    sample_rate = int(rate_match.group(1)) if rate_match else 24000

    channel_match = re.search(r"channels?\s*=\s*(\d+)", mime)
    channels = int(channel_match.group(1)) if channel_match else 1

    # Gemini PCM output is normally 16-bit.
    # Handles both audio/L16 and audio/pcm MIME formats.
    bit_match = re.search(r"(?:^|[;/])\s*l(\d+)", mime)
    bits = int(bit_match.group(1)) if bit_match else 16

    if bits != 16:
        raise ValueError(
            f"Unsupported PCM bit depth: {bits}. "
            f"Received MIME type: {mime_type}"
        )

    if channels not in (1, 2):
        channels = 1

    if not raw_audio:
        raise ValueError("Received empty audio data.")

    wav_buffer = BytesIO()

    with wave.open(wav_buffer, "wb") as wav_file:
        wav_file.setnchannels(channels)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(raw_audio)

    return wav_buffer.getvalue()


def convert_to_mp3():
    ffmpeg_path = imageio_ffmpeg.get_ffmpeg_exe()

    command = [
        ffmpeg_path,
        "-y",
        "-i", str(WAV_FILE),
        "-vn",
        "-codec:a", "libmp3lame",
        "-b:a", "192k",
        "-ar", "44100",
        "-ac", "2",
        str(MP3_FILE)
    ]

    result = subprocess.run(
        command,
        capture_output=True,
        text=True
    )

    if result.returncode != 0:
        raise RuntimeError(
            "FFmpeg MP3 conversion failed:\n" + result.stderr[-3000:]
        )

    if not MP3_FILE.exists() or MP3_FILE.stat().st_size == 0:
        raise RuntimeError("MP3 file was not created.")


def generate_voice(script):
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise EnvironmentError(
            "GEMINI_API_KEY is missing. "
            "Check GitHub Actions secrets and workflow environment."
        )

    client = genai.Client(api_key=api_key)

    print("Generating natural Zuri voice...")
    print(f"Model: {MODEL}")
    print(f"Voice: {VOICE}")
    print(f"Script length: {len(script)} characters")

    last_error = None

    for attempt in range(1, 4):
        try:
            response = client.models.generate_content(
                model=MODEL,
                contents=script,
                config=types.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types.SpeechConfig(
                        voice_config=types.VoiceConfig(
                            prebuilt_voice_config=types.PrebuiltVoiceConfig(
                                voice_name=VOICE
                            )
                        )
                    ),
                    system_instruction=STYLE
                )
            )

            raw_audio, mime_type = get_audio_bytes(response)

            print(f"Audio received: {len(raw_audio)} bytes")
            print(f"Audio MIME type: {mime_type}")

            wav_data = convert_to_wav(raw_audio, mime_type)

            with open(WAV_FILE, "wb") as file:
                file.write(wav_data)

            print("WAV audio created successfully.")

            convert_to_mp3()

            print("MP3 audio created successfully.")
            return

        except Exception as error:
            last_error = error
            print(
                f"Voice generation attempt {attempt}/3 failed: {error}"
            )

            if attempt < 3:
                time.sleep(attempt * 5)

    raise RuntimeError(
        f"Voice generation failed after 3 attempts: {last_error}"
    )


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    script = load_script()
    generate_voice(script)

    print("\nVOICE GENERATION COMPLETED")
    print(f"WAV: {WAV_FILE}")
    print(f"MP3: {MP3_FILE}")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("\nFATAL VOICE ERROR:")
        print(error)
        sys.exit(1)
