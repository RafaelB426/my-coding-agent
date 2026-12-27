import difflib
import os
import subprocess
import sys
from pathlib import Path

# Folders the agent doesn't need to see (clutter or private stuff)
IGNORED = {".git", ".venv", "__pycache__", ".pytest_cache"}

# The fence: the project folder the agent was started in.
# realpath = the full, real address; normcase = ignore upper/lower case (Windows)
PROJECT_ROOT = os.path.normcase(os.path.realpath(os.getcwd()))


def is_inside_project(path: str) -> bool:
    """Return True only if the path stays inside the project folder."""
    # Turn any path (even sneaky ones with "..") into its full, real address
    full_path = os.path.normcase(os.path.realpath(path))
    try:
        # commonpath = the longest folder both addresses share
        return os.path.commonpath([PROJECT_ROOT, full_path]) == PROJECT_ROOT
    except ValueError:
        # Happens when the paths are on different drives (like C: vs D:)
        return False


def is_secret(path: str) -> bool:
    """Return True if the path is a secret file, like .env or .env.local."""
    # Check the name we were given AND the real file it leads to (it may be a symlink)
    for full_path in (path, os.path.realpath(path)):
        # lower() because Windows treats ".ENV" and ".env" as the same file
        name = os.path.basename(full_path).lower()
        if name == ".env.example":
            continue  # a template with no real secrets in it
        if name == ".env" or name.startswith(".env."):
            return True
    return False


def is_in_git_folder(path: str) -> bool:
    """Return True if the path is the .git folder or anything inside it."""
    # Check the path we were given (abspath tidies up any "..") AND where it really leads
    for full_path in (os.path.abspath(path), os.path.realpath(path)):
        # Split into folder names: "C:/project/.git/config" -> "project", ".git", "config"
        if ".git" in (part.lower() for part in Path(full_path).parts):
            return True
    return False


def ask_permission(question: str) -> bool:
    """Ask the human a yes/no question. Only 'y' or 'yes' counts as yes."""
    answer = input(f"{question} [y/n]: ")
    return answer.strip().lower() in ("y", "yes")


def visible(text: str) -> str:
    """Swap invisible characters for visible text, like \\x1b, so nothing can hide on screen."""
    return "".join(
        # Tabs are fine to print. unicode_escape turns a hidden character into its code.
        char if char.isprintable() or char == "\t" else char.encode("unicode_escape").decode()
        for char in text
    )


def split_lines(text: str) -> list[str]:
    """Split text at normal line breaks only, so other hidden breaks still show up."""
    return text.removesuffix("\n").split("\n") if text else []


def show_diff(path: str, old: str, new: str) -> None:
    """Print the changes between the old and new text: red = removed, green = added."""
    changes = difflib.unified_diff(
        split_lines(old),
        split_lines(new),
        fromfile=f"{path} (before)",
        tofile=f"{path} (after)",
        lineterm="",
    )
    for change in changes:
        line = visible(change)  # do this before adding our own colors
        if line.startswith("+") and not line.startswith("+++"):
            print(f"\033[32m{line}\033[0m")  # green
        elif line.startswith("-") and not line.startswith("---"):
            print(f"\033[31m{line}\033[0m")  # red
        else:
            print(line)


def list_files(directory: str = ".") -> str:
    """List the files and folders inside a directory.

    Args:
        directory: The folder to look in. Use "." for the main project folder.
    """
    if not is_inside_project(directory):
        return f"Error: '{directory}' is outside the project folder. Access denied."

    # Git's own files are off limits: a file in .git/hooks can run code by itself
    if is_in_git_folder(directory):
        return f"Error: '{directory}' is inside the .git folder. Access denied."

    try:
        names = sorted(os.listdir(directory))
    except FileNotFoundError:
        return f"Error: the folder '{directory}' does not exist."

    results = []
    for name in names:
        if name in IGNORED:
            continue
        # Add a "/" to the end of folder names so they're easy to spot
        if os.path.isdir(os.path.join(directory, name)):
            name = name + "/"
        results.append(name)

    return "\n".join(results)


def read_file(path: str) -> str:
    """Read and return the full text contents of a file.

    Args:
        path: The file to read, for example "main.py".
    """
    # Fence: refuse anything outside the project folder
    if not is_inside_project(path):
        return f"Error: '{path}' is outside the project folder. Access denied."

    # Git's own files are off limits: a file in .git/hooks can run code by itself
    if is_in_git_folder(path):
        return f"Error: '{path}' is inside the .git folder. Access denied."

    # Lock: refuse to open secret files, even if they're inside another folder
    if is_secret(path):
        return f"Error: reading '{path}' is not allowed because it contains secrets."

    try:
        with open(path, "r", encoding="utf-8") as file:
            return file.read()
    except FileNotFoundError:
        return f"Error: the file '{path}' does not exist."
    except Exception as error:  # noqa: BLE001 - tell the AI about any failure, don't crash
        return f"Error: could not read '{path}': {error}"


def write_file(path: str, content: str) -> str:
    """Create a new file, or completely replace an existing file, with the given content.

    Args:
        path: The file to write, for example "hello.py".
        content: The full text to put in the file.
    """
    # Fence: refuse anything outside the project folder
    if not is_inside_project(path):
        return f"Error: '{path}' is outside the project folder. Access denied."

    # Git's own files are off limits: a file in .git/hooks can run code by itself
    if is_in_git_folder(path):
        return f"Error: '{path}' is inside the .git folder. Access denied."

    # Lock: never let the agent overwrite secret files
    if is_secret(path):
        return f"Error: writing to '{path}' is not allowed because it contains secrets."

    try:
        # Get the file's current text (empty if it's a brand-new file)
        old_content = ""
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as file:
                old_content = file.read()

        if old_content == content:
            return f"No changes needed: '{path}' already has this content."

        # Show the human a preview and ask before changing anything
        print(f"\n  The agent wants to write to '{visible(path)}':")
        show_diff(path, old_content, content)
        if not ask_permission("  Apply this change?"):
            return "The user declined this change. Ask them what they would like instead."

        # If the path includes a folder (like "src/app.py"), create that folder first
        folder = os.path.dirname(path)
        if folder:
            os.makedirs(folder, exist_ok=True)

        with open(path, "w", encoding="utf-8") as file:
            file.write(content)
        return f"Success: wrote {len(content)} characters to '{path}'."
    except Exception as error:  # noqa: BLE001 - tell the AI about any failure, don't crash
        return f"Error: could not write '{path}': {error}"


def run_tests(path: str = ".") -> str:
    """Run the pytest tests in a file or folder and return the results.

    Args:
        path: The test file or folder to run, for example "demo".
    """
    # Fence: only run tests inside the project (and don't allow sneaky "-" options)
    if path.startswith("-") or not is_inside_project(path):
        return f"Error: '{path}' is not a valid test path inside the project."

    # Human in the loop: running commands needs permission too
    print(f"\n  The agent wants to run: pytest {visible(path)}")
    if not ask_permission("  Run this command?"):
        return "The user declined to run the tests."

    # sys.executable = the same Python that's running this agent (from .venv)
    command = [sys.executable, "-m", "pytest", path, "-q", "--tb=short"]

    # Give the tests a copy of our settings without the API key, because whatever
    # they print is sent to the AI. It's a copy, so the agent keeps its own key.
    test_env = os.environ.copy()
    test_env.pop("GEMINI_API_KEY", None)

    try:
        # check=False: failing tests are a normal result here, not a crash
        result = subprocess.run(
            command, check=False, capture_output=True, text=True, timeout=60, env=test_env
        )
    except subprocess.TimeoutExpired:
        return "Error: the tests took longer than 60 seconds and were stopped."

    # pytest's exit code says how it went
    if result.returncode == 0:
        status = "ALL TESTS PASSED"
    elif result.returncode == 1:
        status = "SOME TESTS FAILED"
    elif result.returncode == 5:
        status = "NO TESTS FOUND"
    else:
        # For example, a typo stopped pytest from loading the test file
        status = f"TESTS COULD NOT RUN (pytest exit code {result.returncode})"

    output = result.stdout + result.stderr
    print(f"  [tests] {status}")
    # Only send the last 4000 characters so we don't flood the AI
    return f"{status}\n\n{output[-4000:]}"
