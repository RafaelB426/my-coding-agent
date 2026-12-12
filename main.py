import os

from dotenv import load_dotenv
from google import genai

# Which Gemini model to use ("flash" = fast and free-tier friendly)
MODEL = "gemini-3.5-flash-lite"

# 1. Load the secret key from the .env file
load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")

# 2. Create a "client": our phone line to Google's AI
client = genai.Client(api_key=api_key)

# 3. Send one message and print the reply
response = client.models.generate_content(
    model=MODEL,
    contents="Say hi and tell me one fun fact about Python in one sentence.",
)
print(response.text)
