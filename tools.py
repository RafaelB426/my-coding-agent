import os

# Folders the agent doesn't need to see (clutter or private stuff)
IGNORED = {".git", ".venv", "__pycache__", ".pytest_cache"}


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
