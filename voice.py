
import os
import json
import re
import asyncio
import edge_tts

VOICE = "en-US-AriaNeural"

async def generate_voice():
    input_file = "output/short_content.json"
    output_file = "output/voice.mp3"

    if not os.path.exists(input_file):
        raise FileNotFoundError("Content JSON not found!")

    with open(input_file, "r", encoding="utf-8") as file:
        data = json.load(file)

    script = data["script"]

    # Remove timestamps and section labels
    script = re.sub(
        r"\[\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}\]\s*",
        "",
        script
    )
    script = re.sub(
        r"\b(HOOK|PROBLEM|SOLUTION|VALUE|CTA):\s*",
        "",
        script,
        flags=re.IGNORECASE
    )

    os.makedirs("output", exist_ok=True)

    communicate = edge_tts.Communicate(
        script,
        VOICE
    )

    await communicate.save(output_file)

    print("SUCCESS: AI voice generated!")
    print("Audio saved:", output_file)

if __name__ == "__main__":
    asyncio.run(generate_voice())
