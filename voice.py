
import os
import sys
import json
import wave
import subprocess
from pathlib import Path
from io import BytesIO

from google import genai
from google.genai import types
import imageio_ffmpeg


BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "output"

INPUT_FILE = OUTPUT_DIR / "short_content.json"
WAV_FILE = OUTPUT_DIR / "voice.wav"
MP3_FILE = OUTPUT_DIR / "voice.mp3"

MODEL = "gemini-3.8-flash-tts"
VOICE = "Zuri"

STYLE = """
Sound like a real, experienced technology presenter speaking directly to one curious viewer.
Use natural conversational American English with a warm, confident, clear and lively tone.
Deliver the opening line immediately with intent and energy; do not sound like an announcer.
Use expressive pitch variation, natural contractions, subtle emphasis on important words,
and short purposeful pauses before reveals or after questions.
Vary pace naturally: slightly quicker through familiar setup, slower and clearer for steps,
names, prompts and the final practical takeaway.
Keep the voice friendly, credible and human—not overexcited, salesy, theatrical or robotic.
Avoid flat sentence endings, identical rhythm, exaggerated drama and long artificial pauses.
Read the supplied script exactly as written. Do not add, omit, paraphrase or repeat words.
"""


def load_script():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(f"Missing file: {INPUT_FILE}")

    with open(INPUT_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    script = data.get("script", "").strip()

    if not script:
        raise ValueError("The script is empty.")

    return script


def create_client():
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing.")

    # Use the alpha API version for TTS request compatibility.
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(api_version="v1alpha")
    )


def generate_audio(script):
    client = create_client()

    print("Generating Zuri narration...")
    print("Model:", MODEL)
    print("Voice:", VOICE)

    contents = [
        types.Content(
            role="user",
            parts=[
                types.Part(
                    text=script,
                    speech_metadata=types.SpeechMetadata(
                        style=STYLE
                    )
                )
            ]
        )
    ]

    response = client.models.generate_content(
        model=MODEL,
        contents=contents,
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name=VOICE
                    )
                )
            )
        )
    )

    audio_parts = []

    for part in response.parts:
        if part.inline_data and part.inline_data.data:
            audio_parts.append(part.inline_data.data)

    if not audio_parts:
        raise RuntimeError(
            "Gemini returned no audio. Check model access and API permissions."
        )

    audio_data = b"".join(audio_parts)

    # Gemini 3.8 normally returns complete WAV audio.
    if audio_data[:4] == b"RIFF" and audio_data[8:12] == b"WAVE":
        wav_data = audio_data
    else:
        # Fallback for raw 24 kHz, 16-bit mono PCM.
        buffer = BytesIO()

        with wave.open(buffer, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(24000)
            wav.writeframes(audio_data)

        wav_data = buffer.getvalue()

    with open(WAV_FILE, "wb") as f:
        f.write(wav_data)

    print("WAV audio saved:", WAV_FILE)


def convert_mp3():
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    command = [
        ffmpeg,
        "-y",
        "-i", str(WAV_FILE),
        "-vn",
        "-codec:a", "libmp3lame",
        "-b:a", "192k",
        str(MP3_FILE)
    ]

    result = subprocess.run(
        command,
        capture_output=True,
        text=True
    )

    if result.returncode != 0:
        raise RuntimeError(
            "MP3 conversion failed:\n" + result.stderr[-2500:]
        )

    if not MP3_FILE.exists() or MP3_FILE.stat().st_size == 0:
        raise RuntimeError("MP3 output was not created.")

    print("MP3 audio saved:", MP3_FILE)


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    script = load_script()
    generate_audio(script)
    convert_mp3()

    print("\nSUCCESS: Zuri voice generated.")
    print("WAV:", WAV_FILE)
    print("MP3:", MP3_FILE)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("\nVOICE GENERATION FAILED:")
        print(str(error))
        sys.exit(1)
