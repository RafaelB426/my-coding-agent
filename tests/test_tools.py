"""Tests proving the agent's safety guardrails work."""

from tools import is_inside_project, list_files, read_file, write_file


# --- The fence: paths must stay inside the project folder ---

def test_paths_inside_project_are_allowed():
    assert is_inside_project("main.py") is True
    assert is_inside_project("demo/calculator.py") is True
    assert is_inside_project("demo/../main.py") is True  # goes out of demo, but lands inside


def test_path_traversal_is_blocked():
    assert is_inside_project("../") is False
    assert is_inside_project("../../Documents/secret.txt") is False


def test_read_file_blocks_outside_paths():
    assert "outside the project" in read_file("../main.py")


def test_write_file_blocks_outside_paths():
    assert "outside the project" in write_file("../hacked.py", "print('hacked')")


# --- The lock: secret files can never be read or overwritten ---
# These use made-up .env paths on purpose, so that even if the lock ever
# breaks, a test can never print or overwrite the real secret key.

def test_read_file_blocks_secret_files():
    assert "not allowed" in read_file("demo/.env")
    assert "not allowed" in read_file("some/folder/.env")


def test_write_file_blocks_secret_files():
    assert "not allowed" in write_file("demo/.env", "hacked")


# --- Clutter folders stay hidden from the agent ---

def test_list_files_hides_clutter_folders():
    names = list_files(".").split("\n")
    assert ".git/" not in names
    assert ".venv/" not in names
