import os

# Folders the agent doesn't need to see (clutter or private stuff)
IGNORED = {".git", ".venv", "__pycache__", ".pytest_cache"}

# Files the agent is never allowed to read (they hold secrets)
BLOCKED_FILES = {".env"}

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


def list_files(directory: str = ".") -> str:
    """List the files and folders inside a directory.

    Args:
        directory: The folder to look in. Use "." for the main project folder.
    """
    if not is_inside_project(directory):
        return f"Error: '{directory}' is outside the project folder. Access denied."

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
    # Fence: refuse anything outside the project folder
    if not is_inside_project(path):
        return f"Error: '{path}' is outside the project folder. Access denied."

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
