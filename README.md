# My Coding Agent

A lightweight, terminal-based AI coding agent built from scratch in Python, powered by the free Google Gemini API. It's a mini version of tools like Claude Code.

> 🚧 **Work in progress.** Built milestone by milestone.

## Features

- [x] Interactive chat loop in the terminal, with conversation memory
- [x] Tools: list, read, and create/edit files (the AI decides when to call them)
- [x] Secret files like `.env` are blocked from being read or overwritten
- [x] Automatic retry when the AI servers are busy
- [x] Path sandbox: tools can't read or write outside the project folder (blocks `../` path traversal)
- [x] Human in the loop: every file write shows a colored diff and needs `[y/n]` approval (safe by default)
- [ ] Self-healing test loop: runs `pytest`, reads errors, fixes code, and re-runs until tests pass

## Setup

1. Clone this repository and open the folder.
2. Create and activate a virtual environment:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
3. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
4. Get a free API key from [Google AI Studio](https://aistudio.google.com/apikey) and create a `.env` file:
   ```
   GEMINI_API_KEY=your-key-here
   ```
5. Run the agent:
   ```powershell
   python main.py
   ```
   Type `exit` or `quit` to leave.

## Tech Stack

- Python 3.12
- [google-genai](https://pypi.org/project/google-genai/) (Gemini API)
- python-dotenv (loads the API key from `.env`)
