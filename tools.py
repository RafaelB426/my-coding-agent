import os

# Folders the agent doesn't need to see (clutter or private stuff)
IGNORED = {".git", ".venv", "__pycache__", ".pytest_cache"}

# Files the agent is never allowed to read (they hold secrets)
BLOCKED_FILES = {".env"}


def list_files(directory: str = ".") -> str:
    """List the files and folders inside a directory.

    Args:
        directory: The folder to look in. Use "." for the main project folder.
    """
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
    # Lock: refuse to open secret files, even if they're inside another folder
    if os.path.basename(path) in BLOCKED_FILES:
        return f"Error: reading '{path}' is not allowed because it contains secrets."

    try:
        with open(path, "r", encoding="utf-8") as file:
            return file.read()
    except FileNotFoundError:
        return f"Error: the file '{path}' does not exist."
    except Exception as error:
        return f"Error: could not read '{path}': {error}"


def write_file(path: str, content: str) -> str:
    """Create a new file, or completely replace an existing file, with the given content.

    Args:
        path: The file to write, for example "hello.py".
        content: The full text to put in the file.
    """
    # Lock: never let the agent overwrite secret files
    if os.path.basename(path) in BLOCKED_FILES:
        return f"Error: writing to '{path}' is not allowed because it contains secrets."

    try:
        # If the path includes a folder (like "src/app.py"), create that folder first
        folder = os.path.dirname(path)
        if folder:
            os.makedirs(folder, exist_ok=True)

        with open(path, "w", encoding="utf-8") as file:
            file.write(content)
        return f"Success: wrote {len(content)} characters to '{path}'."
    except Exception as error:
        return f"Error: could not write '{path}': {error}"
