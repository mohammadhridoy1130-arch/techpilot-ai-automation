import os
from google import genai

api_key = os.environ.get("GEMINI_API_KEY")

if not api_key:
    raise SystemExit("GEMINI_API_KEY is missing")

client = genai.Client(api_key=api_key)

response = client.interactions.create(
    model="gemini-4-hydrogen",
    input="Reply with exactly: TECHPILOT API TEST SUCCESS",
    store=False
)

print(response.output_text)
