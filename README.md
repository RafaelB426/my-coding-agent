# My Coding Agent

[![CI](https://github.com/RafaelB426/my-coding-agent/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/RafaelB426/my-coding-agent/actions/workflows/ci.yml)

A lightweight, terminal-based AI coding agent built from scratch in Python, powered by the free Google Gemini API. It's a mini version of tools like Claude Code: it reads your project, edits files, and fixes failing tests by itself, with you approving every file it writes and every test run.

## Features

- **Interactive chat** in the terminal, with conversation memory
- **File tools:** list, read, and create/edit files. The AI decides when to call them.
- **Self-healing tests:** runs `pytest`, reads the failures, fixes the code, and re-runs until the tests pass or it hits the step limit
- **Safety guardrails**
  - **Path fence:** the file tools can't reach outside the project folder (blocks `../` path traversal)
  - **Secret lock:** the file tools refuse to read or write `.env` files (except the `.env.example` template)
  - **Git lock:** the file tools refuse to touch anything inside `.git`
  - **Hidden key:** the API key is removed from the environment before tests run
  - **Human in the loop:** every file write shows a colored diff and needs `[y/n]` approval, and so does every test run. Listing and reading files doesn't ask.
  - **Step limit:** caps tool rounds per message so the agent can't loop forever
- **Resilient:** retries a few times, waiting longer each time, when the AI servers are busy or rate-limit you

## How it works

The AI never runs a tool itself. It *asks* for a tool, and the Python code decides whether to run it:

```
You type a message
      │
      ▼
┌─────────────┐   "run read_file('main.py')"   ┌──────────────────────┐
│  Gemini AI  │ ─────────────────────────────▶ │  Python (main.py)    │
│  (decides)  │                                │  1. safety checks    │
│             │ ◀───────────────────────────── │  2. ask you [y/n]*   │
└─────────────┘        tool result             │  3. run the tool     │
      │                                        └──────────────────────┘
      │  repeats until the AI stops asking for tools
      ▼
Final answer printed
```

\* Only for writing files and running tests.

This **agent loop** lives in `main.py`. The tools and all safety checks live in `tools.py`. The limits on the file tools are enforced in code rather than in the prompt, so they still apply if the AI is confused or tricked by prompt injection. They don't cover everything, though: see [Known limitations](#known-limitations).

## Try the self-healing demo

The `demo/` folder holds a calculator with 3 planted bugs. Start the agent and type:

```
Run the tests in demo, then fix the bugs in demo/calculator.py until all tests pass
```

The agent runs the tests, reads the failures, proposes a fix (shown as a diff for your approval), then re-runs the tests to check it.

## Setup

1. Clone this repository and open the folder.
2. Create and activate a virtual environment (Python 3.12):
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
   On Linux, activate it with `source .venv/bin/activate` instead.
3. Install dependencies:
   ```powershell
   pip install -r requirements-dev.txt
   ```
   This installs the agent plus pytest, which the agent needs to run tests for you. (`requirements.txt` alone is enough for chatting and editing files.)
4. Get a free API key from [Google AI Studio](https://aistudio.google.com/apikey) and create a `.env` file:
   ```
   GEMINI_API_KEY=your-key-here
   ```
5. Run the agent:
   ```powershell
   python main.py
   ```
   Type `exit` or `quit` to leave.

## Running the tests

The safety guardrails have their own unit tests:

```powershell
pytest
ruff check .
mypy --strict main.py tools.py tests
```

`ruff` looks for common code mistakes, and `mypy` checks that the types match (for example, that text isn't used as a number). GitHub runs all three commands on Windows and Linux for every pull request and every push to `main`.

## Project structure

```
main.py              Chat loop + agent loop (talks to Gemini, runs tools, retries)
tools.py             The tools and safety checks (path fence, secret and git locks, diff + approval)
tests/test_tools.py  Unit tests for the safety guardrails
tests/test_main.py   Unit tests for the agent loop (with a fake AI)
demo/                Buggy calculator + tests for the self-healing demo
```

## Known limitations

- **Test code can do anything your user account can.** The fence and locks only cover the file tools. Once you approve a test run, that code can open any file you can, including `.env`, and whatever it prints is sent to Gemini. Removing the key from the environment doesn't stop this. The real fix is to run the tests in a container (a sealed-off mini computer) that has no access to your secrets. Until then, only approve test runs for code you trust.

## Tech Stack

- Python 3.12
- [google-genai](https://pypi.org/project/google-genai/) (Gemini API, function calling)
- pytest (testing)
- python-dotenv (keeps the API key out of the code)
