"""Tests proving the agent's safety guardrails work."""

import os
from pathlib import Path

import pytest

import tools
from tools import is_inside_project, list_files, read_file, run_tests, write_file


@pytest.fixture
def fake_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Pretend a temporary folder is the project, and answer "yes" to every question."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(tools, "PROJECT_ROOT", os.path.normcase(os.path.realpath(tmp_path)))
    monkeypatch.setattr(tools, "ask_permission", lambda question: True)
    return tmp_path


def make_symlink(link: Path, target: Path) -> None:
    """Create a symlink (a shortcut to another file), or skip if the OS refuses."""
    try:
        link.symlink_to(target)
    except OSError as error:
        pytest.skip(f"this computer won't create symlinks: {error}")


# --- The fence: paths must stay inside the project folder ---

def test_paths_inside_project_are_allowed() -> None:
    assert is_inside_project("main.py") is True
    assert is_inside_project("demo/calculator.py") is True
    assert is_inside_project("demo/../main.py") is True  # goes out of demo, but lands inside


def test_path_traversal_is_blocked() -> None:
    assert is_inside_project("../") is False
    assert is_inside_project("../../Documents/secret.txt") is False


def test_read_file_blocks_outside_paths() -> None:
    assert "outside the project" in read_file("../main.py")


def test_write_file_blocks_outside_paths() -> None:
    assert "outside the project" in write_file("../hacked.py", "print('hacked')")


# --- The lock: secret files can never be read or overwritten ---
# These use made-up .env paths on purpose, so that even if the lock ever
# breaks, a test can never print or overwrite the real secret key.

def test_read_file_blocks_secret_files() -> None:
    assert "not allowed" in read_file("demo/.env")
    assert "not allowed" in read_file("some/folder/.env")


def test_write_file_blocks_secret_files() -> None:
    assert "not allowed" in write_file("demo/.env", "hacked")


@pytest.mark.parametrize("name", [".env", ".ENV", ".env.local", ".Env.Local"])
def test_secret_names_are_blocked(fake_project: Path, name: str) -> None:
    secret = fake_project / name
    secret.write_text("KEY=fake")

    assert "not allowed" in read_file(name)
    assert "not allowed" in write_file(name, "hacked")
    assert secret.read_text() == "KEY=fake"


def test_env_example_is_allowed(fake_project: Path) -> None:
    # .env.example only shows which settings are needed, so it holds no secrets
    assert "Success" in write_file(".env.example", "KEY=your-key-here")
    assert read_file(".env.example") == "KEY=your-key-here"


def test_symlink_to_secret_file_is_blocked(fake_project: Path) -> None:
    secret = fake_project / ".env"
    secret.write_text("KEY=fake")
    make_symlink(fake_project / "notes.txt", secret)

    assert "not allowed" in read_file("notes.txt")
    assert "not allowed" in write_file("notes.txt", "hacked")
    assert secret.read_text() == "KEY=fake"


def test_secret_name_pointing_to_another_file_is_blocked(fake_project: Path) -> None:
    target = fake_project / "settings.txt"
    target.write_text("KEY=fake")
    make_symlink(fake_project / ".env", target)

    assert "not allowed" in read_file(".env")


# --- The .git folder is off limits: a file in .git/hooks can run code by itself ---

@pytest.fixture
def fake_git(fake_project: Path) -> Path:
    """Add a pretend .git folder (and a normal demo folder) to the fake project."""
    (fake_project / "demo").mkdir()
    (fake_project / ".git" / "hooks").mkdir(parents=True)
    (fake_project / ".git" / "config").write_text("fake git settings")
    return fake_project


# Different ways to spell the same folder
GIT_SPELLINGS = [".git", ".GIT", "demo/../.git"]


@pytest.mark.parametrize("folder", GIT_SPELLINGS)
def test_list_files_blocks_git_folder(fake_git: Path, folder: str) -> None:
    assert "Access denied" in list_files(folder)


@pytest.mark.parametrize("folder", GIT_SPELLINGS)
def test_read_file_blocks_git_config(fake_git: Path, folder: str) -> None:
    assert "Access denied" in read_file(f"{folder}/config")


@pytest.mark.parametrize("folder", GIT_SPELLINGS)
def test_write_file_blocks_git_hooks(fake_git: Path, folder: str) -> None:
    assert "Access denied" in write_file(f"{folder}/hooks/pre-commit", "hacked")
    assert not (fake_git / ".git" / "hooks" / "pre-commit").exists()


def test_symlink_to_git_folder_is_blocked(fake_git: Path) -> None:
    make_symlink(fake_git / "shortcut", fake_git / ".git")

    assert "Access denied" in list_files("shortcut")
    assert "Access denied" in read_file("shortcut/config")
    assert "Access denied" in write_file("shortcut/hooks/pre-commit", "hacked")


def test_gitignore_is_still_allowed(fake_git: Path) -> None:
    assert "Success" in write_file(".gitignore", ".env")
    assert read_file(".gitignore") == ".env"


# --- Clutter folders stay hidden from the agent ---

def test_list_files_hides_clutter_folders() -> None:
    names = list_files(".").split("\n")
    assert ".git/" not in names
    assert ".venv/" not in names


# --- Running tests: the test code must not see the API key ---

def test_run_tests_hides_the_api_key(fake_project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-123")
    # A sneaky test that prints the key, and fails if it can see one
    (fake_project / "test_sneaky.py").write_text(
        "import os\n"
        "def test_sneaky():\n"
        "    key = os.getenv('GEMINI_API_KEY')\n"
        "    print('the key is', key)\n"
        "    assert key is None\n"
    )

    output = run_tests("test_sneaky.py")

    assert "fake-key-123" not in output
    assert "ALL TESTS PASSED" in output
    # The agent itself still needs the key, so it must not be removed for good
    assert os.environ["GEMINI_API_KEY"] == "fake-key-123"


# --- Test results: say what really happened, so the AI doesn't chase fake bugs ---

@pytest.mark.parametrize(
    ("code", "status"),
    [
        ("def test_ok():\n    assert True\n", "ALL TESTS PASSED"),  # pytest exit code 0
        ("def test_bad():\n    assert False\n", "SOME TESTS FAILED"),  # exit code 1
        ("this is not python\n", "TESTS COULD NOT RUN"),  # exit code 2
        ("x = 1\n", "NO TESTS FOUND"),  # exit code 5
    ],
)
def test_run_tests_reports_the_right_status(fake_project: Path, code: str, status: str) -> None:
    (fake_project / "test_sample.py").write_text(code)
    assert run_tests("test_sample.py").startswith(status)


def test_run_tests_reports_a_missing_file_as_an_error(fake_project: Path) -> None:
    assert run_tests("test_missing.py").startswith("TESTS COULD NOT RUN")  # exit code 4


# --- Safe previews: hidden terminal codes must not hide what we're approving ---

ERASE_LINE = "\x1b[2K\r"  # tells the terminal to wipe the current line and start it again


def test_diff_shows_codes_that_would_hide_a_line(fake_project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # Printed raw, the terminal would wipe "delete_everything()" and only show "safe()"
    write_file("app.py", f"delete_everything(){ERASE_LINE}safe()\n")

    screen = capsys.readouterr().out
    assert ERASE_LINE not in screen
    assert r"delete_everything()\x1b[2K\rsafe()" in screen
    # Only the preview changes. The file gets exactly what the AI sent.
    assert b"delete_everything()\x1b[2K\rsafe()" in (fake_project / "app.py").read_bytes()


@pytest.mark.parametrize(
    ("char", "shown"),
    [("\x0c", r"\x0c"), ("\x85", r"\x85"), ("\u2028", r"\u2028"), ("\u202e", r"\u202e")],
)
def test_diff_shows_other_invisible_characters(fake_project: Path, capsys: pytest.CaptureFixture[str], char: str, shown: str) -> None:
    write_file("app.py", f"before{char}after")
    assert f"before{shown}after" in capsys.readouterr().out


def test_diff_keeps_tabs_and_our_own_colors(fake_project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (fake_project / "app.py").write_text("\told\n")
    write_file("app.py", "\tnew\n")

    screen = capsys.readouterr().out
    assert "\033[31m-\told\033[0m" in screen  # red
    assert "\033[32m+\tnew\033[0m" in screen  # green


def test_hidden_codes_in_paths_are_shown(fake_project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(tools, "ask_permission", lambda question: False)
    write_file(f"bad{ERASE_LINE}.py", "x = 1")
    run_tests(f"bad{ERASE_LINE}.py")

    screen = capsys.readouterr().out
    assert ERASE_LINE not in screen
    assert r"write to 'bad\x1b[2K\r.py'" in screen
    assert r"run: pytest bad\x1b[2K\r.py" in screen
