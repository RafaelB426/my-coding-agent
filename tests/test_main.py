"""Tests for the agent loop. They use a fake chat, so they never call the real AI."""

from types import SimpleNamespace

import pytest
from google.genai import errors

import main


class FakeChat:
    """Pretends to be the Gemini chat: gives back ready-made replies, one at a time."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.messages = []  # everything the agent sent to the "AI"

    def send_message(self, message):
        self.messages.append(message)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply  # pretend Google sent back an error
        return reply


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


# --- The step limit: the agent must stop, even if the AI never does ---

@pytest.fixture
def count_tool(monkeypatch):
    """Set the limit to 3 rounds and add a tool that remembers each time it runs."""
    runs = []
    monkeypatch.setattr(main, "MAX_TOOL_ROUNDS", 3)
    monkeypatch.setitem(main.TOOLS, "count", lambda: runs.append("ran") or "ok")
    return runs


def test_step_limit_stops_an_ai_that_never_stops_asking_for_tools(count_tool):
    # If the limit is broken, the AI runs out of replies and says "never stopped"
    chat = FakeChat([tool_reply("count")] * 50 + [text_reply("never stopped")])

    answer = main.run_turn(chat, "loop forever")

    assert "step limit" in answer
    assert len(count_tool) == 3
    # 1 for the user's message + 3 tool rounds + 1 last chance to sum up
    assert len(chat.messages) == 5


def test_step_limit_gives_the_ai_one_last_call_to_sum_up(count_tool):
    chat = FakeChat([tool_reply("count")] * 4 + [text_reply("Here is my progress")])

    assert main.run_turn(chat, "do a lot") == "Here is my progress"
    assert len(count_tool) == 3
    assert len(chat.messages) == 5


# --- Retrying: wait and try again, but only when waiting could help ---

@pytest.fixture
def waits(monkeypatch):
    """Replace the real sleep with a list of how long we would have waited."""
    seconds = []
    monkeypatch.setattr(main.time, "sleep", seconds.append)
    return seconds


def api_error(code):
    """A fake error from Google. Codes in the 400s are ClientError, 500s are ServerError."""
    kind = errors.ServerError if code >= 500 else errors.ClientError
    return kind(code, {"error": {"status": "FAKE", "message": "fake error"}})


def test_rate_limit_is_retried_until_it_works(waits):
    chat = FakeChat([api_error(429), api_error(429), text_reply("made it")])

    assert main.send(chat, "hello").text == "made it"
    assert len(chat.messages) == 3
    assert 0 < waits[0] < waits[1]  # the second wait is longer


def test_other_client_errors_fail_immediately(waits):
    chat = FakeChat([api_error(400), text_reply("should never get here")])

    with pytest.raises(errors.ClientError):
        main.send(chat, "hello")
    assert len(chat.messages) == 1
    assert waits == []


@pytest.mark.parametrize("code", [429, 503])
def test_running_out_of_retries_raises_the_error(waits, code):
    chat = FakeChat([api_error(code)] * 10)

    with pytest.raises(errors.APIError) as caught:
        main.send(chat, "hello")
    assert caught.value.code == code
    assert len(chat.messages) == 3
    assert len(waits) == 2  # no point waiting after the last try


def test_waits_are_a_little_random(waits):
    for _ in range(5):
        main.send(FakeChat([api_error(503), text_reply("ok")]), "hello")
    assert len(set(waits)) > 1


# --- Tool requests are printed safely ---

def test_hidden_codes_in_tool_requests_are_shown(capsys):
    main.run_tool(SimpleNamespace(name="bad\x1b[2K", args={"path": "x\x1b[2K"}))

    screen = capsys.readouterr().out
    assert "\x1b" not in screen
    assert r"bad\x1b[2K({'path': 'x\x1b[2K'})" in screen
