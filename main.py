import os

from dotenv import load_dotenv
from google import genai

# Which Gemini model to use ("flash-lite" = fast and free-tier friendly)
MODEL = "gemini-3.5-flash-lite"

# 1. Load the secret key from the .env file
load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")

# Stop early with a clear message if the key is missing
if not api_key:
    print("Error: GEMINI_API_KEY not found. Add it to your .env file.")
    exit()

# 2. Create a "client": our phone line to Google's AI
client = genai.Client(api_key=api_key)

# 3. Start a chat session (it remembers everything said so far)
chat = client.chats.create(model=MODEL)

print("Coding Agent ready! Type 'exit' to quit.")

# 4. The chat loop: repeat forever until the user types 'exit'
while True:
    user_input = input("\nYou: ")

    if user_input.strip().lower() in ("exit","quit"):
        print("Goodbye!")
        break

    response = chat.send_message(user_input)
    print(f"\nAgent: {response.text}")
