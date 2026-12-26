# My Coding Agent

[![CI](https://github.com/RafaelB426/my-coding-agent/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/RafaelB426/my-coding-agent/actions/workflows/ci.yml)

A lightweight, terminal-based AI coding agent built from scratch in Python, powered by the free Google Gemini API. It's a mini version of tools like Claude Code: it reads your project, edits files, and fixes failing tests by itself, with you approving every change.

## Features

- **Interactive chat** in the terminal, with conversation memory
- **File tools:** list, read, and create/edit files. The AI decides when to call them.
- **Self-healing tests:** runs `pytest`, reads the failures, fixes the code, and re-runs until all tests pass
- **Safety guardrails**
  - **Path sandbox:** tools can't reach outside the project folder (blocks `../` path traversal)
  - **Secret lock:** `.env` files can never be read or overwritten
  - **Human in the loop:** every file write shows a colored diff, and every command needs `[y/n]` approval (safe by default)
  - **Step limit:** caps tool rounds per message so the agent can't loop forever
- **Resilient:** retries a few times, waiting longer each time, when the AI servers are busy or rate-limit you

## How it works

The AI never touches your computer directly. It *asks* for a tool, and the Python code decides whether to run it:

```
You type a message
      │
      ▼
┌─────────────┐   "run read_file('main.py')"   ┌──────────────────────┐
│  Gemini AI  │ ─────────────────────────────▶ │  Python (main.py)    │
│  (decides)  │                                │  1. safety checks    │
│             │ ◀───────────────────────────── │  2. ask you [y/n]    │
└─────────────┘        tool result             │  3. run the tool     │
      │                                        └──────────────────────┘
      │  repeats until the AI stops asking for tools
      ▼
Final answer printed
```

This **agent loop** lives in `main.py`. The tools and all safety checks live in `tools.py`. Safety is enforced in code rather than in the prompt, so the agent stays protected even if the AI is confused or tricked by prompt injection.

## Try the self-healing demo

The `demo/` folder holds a calculator with 3 planted bugs. Start the agent and type:

```
Run the tests in demo, then fix the bugs in demo/calculator.py until all tests pass
```

The agent runs the tests, reads the failures, proposes a fix (shown as a diff for your approval), then re-runs the tests until they all pass.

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
```

`ruff` looks for common code mistakes. GitHub runs both commands on Windows and Linux for every pull request and every push to `main`.

## Project structure

```
main.py              Chat loop + agent loop (talks to Gemini, runs tools, retries)
tools.py             The tools and safety checks (sandbox, secret lock, diff + approval)
tests/test_tools.py  Unit tests for the safety guardrails
tests/test_main.py   Unit tests for the agent loop (with a fake AI)
demo/                Buggy calculator + tests for the self-healing demo
```

## Tech Stack

- Python 3.12
- [google-genai](https://pypi.org/project/google-genai/) (Gemini API, function calling)
- pytest (testing)
- python-dotenv (keeps the API key out of the code)
