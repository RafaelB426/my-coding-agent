import os
import random
import sys
import time
from collections.abc import Callable
from typing import Protocol

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

from tools import list_files, read_file, run_tests, visible, write_file

# Which Gemini model to use ("flash-lite" = fast and free-tier friendly)
MODEL = "gemini-3.5-flash-lite"

# The playbook: tool name -> the Python function that runs it
TOOLS: dict[str, Callable[..., str]] = {
    "list_files": list_files,
    "read_file": read_file,
    "write_file": write_file,
    "run_tests": run_tests,
}

# Safety cap: the most tool rounds allowed for one message (prevents endless loops)
MAX_TOOL_ROUNDS = 15

# How many times to try sending a message before giving up
MAX_ATTEMPTS = 3

# Standing instructions the AI follows for the whole conversation
SYSTEM_PROMPT = (
    "You are a helpful coding agent working inside the user's project folder. "
    "Use your tools to look at and change files. "
    "Always read a file before editing it. Keep your answers short and clear. "
    "When asked to fix failing tests: run the tests, read the errors, fix the code "
    "with write_file, then run the tests again. Repeat until all tests pass. "
    "Fix the code, not the tests."
)


# What we send to the AI: the user's text, or a list of tool results
Message = str | list[types.PartUnionDict]


class Chat(Protocol):
    """Anything with a send_message method: the real Gemini chat, or a fake one in tests."""

    def send_message(self, message: Message) -> types.GenerateContentResponse: ...


def send(chat: Chat, message: Message) -> types.GenerateContentResponse:
    """Send a message to the AI. If Google is busy or says "slow down", wait and retry."""
    for attempt in range(1, MAX_ATTEMPTS + 1):  # attempts 1, 2, 3
        try:
            return chat.send_message(message)
        except errors.APIError as error:
            # 429 = we sent too many requests, 500 and up = Google's servers have a problem.
            # Anything else (like 400 = bad request) would fail again, so don't retry it.
            can_retry = error.code == 429 or error.code >= 500
            if not can_retry or attempt == MAX_ATTEMPTS:
                raise  # Give up and let the error through
            # Wait longer each time (about 5s, then 10s), plus a little randomness
            # so that many agents don't all come back at the same moment
            wait = attempt * 5 + random.uniform(0, 2)
            print(f"  [busy] Google asked us to wait ({error.code}). Retrying in {wait:.0f}s...")
            time.sleep(wait)
    # The loop always returns or raises, but the type checker can't tell
    raise RuntimeError("send() ran out of attempts")


def run_tool(call: types.FunctionCall) -> str:
    """Run one tool the AI asked for and return the result as text."""
    args = call.args or {}
    print(f"  [tool] {visible(f'{call.name}({args})')}")

    tool = TOOLS.get(call.name or "")
    if tool is None:
        return f"Error: unknown tool '{call.name}'."

    try:
        return tool(**args)
    except Exception as error:  # noqa: BLE001 - tell the AI about any tool failure, don't crash
        return f"Error: tool '{call.name}' failed: {error}"


def run_turn(chat: Chat, message: str) -> str | None:
    """Send one message, run every tool the AI asks for, and return its final answer."""
    response = send(chat, message)

    # The agent loop: while the AI keeps asking for tools, run them
    # and send the results back, until it gives a final text answer
    rounds = 0
    while response.function_calls:
        rounds += 1
        if rounds > MAX_TOOL_ROUNDS + 1:
            # The AI already had its one last chance to sum up, so stop for real
            return "I hit the step limit, so I stopped before finishing."

        results: list[types.PartUnionDict] = []
        for call in response.function_calls:
            if rounds > MAX_TOOL_ROUNDS:
                # Over the limit: don't run the tool, just ask for a summary
                output = "Error: step limit reached. Stop using tools and summarize your progress."
            else:
                output = run_tool(call)
            results.append(
                types.Part.from_function_response(name=call.name or "", response={"result": output})
            )
        response = send(chat, results)

    return response.text


def main() -> None:
    """Start the agent and chat with the user until they quit."""
    # 1. Load the secret key from the .env file
    load_dotenv(override=True)  # override=True: the .env file always wins over old copies
    api_key = os.getenv("GEMINI_API_KEY")

    # Stop early with a clear message if the key is missing
    if not api_key:
        print("Error: GEMINI_API_KEY not found. Add it to your .env file.")
        sys.exit()

    # 2. Create a "client": our phone line to Google's AI
    client = genai.Client(api_key=api_key)

    # 3. Start a chat session that knows about our tools
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        tools=list(TOOLS.values()),
        # We run the tools ourselves (instead of letting the library do it secretly)
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )
    chat = client.chats.create(model=MODEL, config=config)

    print("Coding Agent ready! Type 'exit' to quit.")

    # 4. The chat loop: repeat forever until the user types 'exit' or 'quit'
    while True:
        user_input = input("\nYou: ")

        if user_input.strip().lower() in ("exit", "quit"):
            print("Goodbye!")
            break

        try:
            print(f"\nAgent: {run_turn(chat, user_input)}")
        except errors.APIError as error:
            # Don't crash the whole agent: report the problem and keep chatting
            print(f"\n[error] Couldn't reach the AI ({error.code} {error.status}). Please try again.")


# Only start chatting when you run "python main.py", not when a test imports this file
if __name__ == "__main__":
    main()
