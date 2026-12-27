"""Tests for the agent loop. They use a fake chat, so they never call the real AI."""

from collections.abc import Sequence

import pytest
from google.genai import errors, types

import main


class FakeChat:
    """Pretends to be the Gemini chat: gives back ready-made replies, one at a time."""

    def __init__(self, replies: Sequence[types.GenerateContentResponse | Exception]) -> None:
        self.replies = list(replies)
        self.messages: list[main.Message] = []  # everything the agent sent to the "AI"

    def send_message(self, message: main.Message) -> types.GenerateContentResponse:
        self.messages.append(message)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply  # pretend Google sent back an error
        return reply


def fake_reply(part: types.Part) -> types.GenerateContentResponse:
    """Wrap one part (some text or a tool request) the way Gemini does."""
    content = types.Content(role="model", parts=[part])
    return types.GenerateContentResponse(candidates=[types.Candidate(content=content)])


def tool_reply(tool_name: str, **args: object) -> types.GenerateContentResponse:
    """A fake reply where the AI asks for one tool."""
    return fake_reply(types.Part(function_call=types.FunctionCall(name=tool_name, args=args)))


def text_reply(text: str) -> types.GenerateContentResponse:
    """A fake reply where the AI gives its final answer."""
    return fake_reply(types.Part(text=text))


def test_run_turn_runs_the_tool_and_returns_the_final_text(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(main.TOOLS, "greet", lambda name: f"hi {name}")
    chat = FakeChat([tool_reply("greet", name="Sam"), text_reply("All done")])

    assert main.run_turn(chat, "say hi to Sam") == "All done"

    # First the user's message goes to the AI, then the tool's result
    first, second = chat.messages
    assert first == "say hi to Sam"
    assert second == [
        types.Part.from_function_response(name="greet", response={"result": "hi Sam"})
    ]


# --- The step limit: the agent must stop, even if the AI never does ---

@pytest.fixture
def count_tool(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Set the limit to 3 rounds and add a tool that remembers each time it runs."""
    runs: list[str] = []

    def count() -> str:
        runs.append("ran")
        return "ok"

    monkeypatch.setattr(main, "MAX_TOOL_ROUNDS", 3)
    monkeypatch.setitem(main.TOOLS, "count", count)
    return runs


def test_step_limit_stops_an_ai_that_never_stops_asking_for_tools(count_tool: list[str]) -> None:
    # If the limit is broken, the AI runs out of replies and says "never stopped"
    chat = FakeChat([tool_reply("count")] * 50 + [text_reply("never stopped")])

    answer = main.run_turn(chat, "loop forever")

    assert answer is not None
    assert "step limit" in answer
    assert len(count_tool) == 3
    # 1 for the user's message + 3 tool rounds + 1 last chance to sum up
    assert len(chat.messages) == 5


def test_step_limit_gives_the_ai_one_last_call_to_sum_up(count_tool: list[str]) -> None:
    chat = FakeChat([tool_reply("count")] * 4 + [text_reply("Here is my progress")])

    assert main.run_turn(chat, "do a lot") == "Here is my progress"
    assert len(count_tool) == 3
    assert len(chat.messages) == 5


# --- Retrying: wait and try again, but only when waiting could help ---

@pytest.fixture
def waits(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Replace the real sleep with a list of how long we would have waited."""
    seconds: list[float] = []
    monkeypatch.setattr("time.sleep", seconds.append)
    return seconds


def api_error(code: int) -> errors.APIError:
    """A fake error from Google. Codes in the 400s are ClientError, 500s are ServerError."""
    kind = errors.ServerError if code >= 500 else errors.ClientError
    return kind(code, {"error": {"status": "FAKE", "message": "fake error"}})


def test_rate_limit_is_retried_until_it_works(waits: list[float]) -> None:
    chat = FakeChat([api_error(429), api_error(429), text_reply("made it")])

    assert main.send(chat, "hello").text == "made it"
    assert len(chat.messages) == 3
    assert 0 < waits[0] < waits[1]  # the second wait is longer


def test_other_client_errors_fail_immediately(waits: list[float]) -> None:
    chat = FakeChat([api_error(400), text_reply("should never get here")])

    with pytest.raises(errors.ClientError):
        main.send(chat, "hello")
    assert len(chat.messages) == 1
    assert waits == []


@pytest.mark.parametrize("code", [429, 503])
def test_running_out_of_retries_raises_the_error(waits: list[float], code: int) -> None:
    chat = FakeChat([api_error(code)] * 10)

    with pytest.raises(errors.APIError) as caught:
        main.send(chat, "hello")
    assert caught.value.code == code
    assert len(chat.messages) == 3
    assert len(waits) == 2  # no point waiting after the last try


def test_waits_are_a_little_random(waits: list[float]) -> None:
    for _ in range(5):
        main.send(FakeChat([api_error(503), text_reply("ok")]), "hello")
    assert len(set(waits)) > 1


# --- Tool requests are printed safely ---

def test_hidden_codes_in_tool_requests_are_shown(capsys: pytest.CaptureFixture[str]) -> None:
    main.run_tool(types.FunctionCall(name="bad\x1b[2K", args={"path": "x\x1b[2K"}))

    screen = capsys.readouterr().out
    assert "\x1b" not in screen
    assert r"bad\x1b[2K({'path': 'x\x1b[2K'})" in screen
