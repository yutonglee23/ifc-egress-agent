# Task C4 (Codex): continuous integration

You are working in the repository `<repo>` (Python, managed with uv; `pyproject.toml` and `uv.lock` are committed). Add a GitHub Actions workflow so every push and pull request runs the test suite.

## Files to create (only these)
- `.github/workflows/tests.yml`

Do not modify any other file.

## Requirements
- Trigger on `push` and `pull_request`.
- Run on `ubuntu-latest` and `windows-latest` (the author develops on Windows; IfcOpenShell wheels exist for both).
- Use the official `astral-sh/setup-uv` action, then `uv sync --locked` and `uv run pytest -q`.
- Python version: let uv choose from `requires-python` (the lock file decides); do not hard-code a different one.
- Cache uv downloads with the action's built-in cache option.
- The tests must not need network access beyond installing dependencies; the open IFC models in `data/raw/` are NOT available in CI, and tests that need them already skip themselves. Check this by reading `tests/` and say in your final message if any test would fail without `data/raw/`.

## Done means
The YAML is valid (check it with Python's `yaml.safe_load` via `uv run --no-sync python -c ...`), and `uv run --no-sync pytest -q` passes locally. In your final message, list the commands you ran and their results.
