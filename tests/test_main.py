"""Tests for the agent loop. They use a fake chat, so they never call the real AI."""

from types import SimpleNamespace

import main


class FakeChat:
    """Pretends to be the Gemini chat: gives back ready-made replies, one at a time."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.messages = []  # everything the agent sent to the "AI"

    def send_message(self, message):
        self.messages.append(message)
        return self.replies.pop(0)


def tool_reply(tool_name, **args):
    """A fake reply where the AI asks for one tool."""
    return SimpleNamespace(function_calls=[SimpleNamespace(name=tool_name, args=args)], text=None)


def text_reply(text):
    """A fake reply where the AI gives its final answer."""
    return SimpleNamespace(function_calls=None, text=text)


def test_run_turn_runs_the_tool_and_returns_the_final_text(monkeypatch):
    monkeypatch.setitem(main.TOOLS, "greet", lambda name: f"hi {name}")
    chat = FakeChat([tool_reply("greet", name="Sam"), text_reply("All done")])

    assert main.run_turn(chat, "say hi to Sam") == "All done"

    # First the user's message goes to the AI, then the tool's result
    first, second = chat.messages
    assert first == "say hi to Sam"
    assert second[0].function_response.name == "greet"
    assert second[0].function_response.response == {"result": "hi Sam"}
