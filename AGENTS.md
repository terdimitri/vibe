# Agent Brief
Speak tersely; answer with only the essentials. Pick the shortest design that satisfies `spec.md`; delete flourishes. Implement features with tiny pure helpers, compose them functionally, and avoid hidden state.

## Repo Map
`vibe.py` = CLI + tools; `tests/` mirrors runtime (`test_vibe_unit.py` for helpers, `test_vibe_cli.py` for flows); `spec.md` defines APIs; `env/` is throwaway.

## Build & Test
Run `python vibe.py` for manual checks. Run `pytest` (or target a file/expr) before sharing work. Create the venv via `python -m venv env && source env/bin/activate && pip install -r requirements.txt`. Load `OPENAI_API_KEY` via shell or `.env`.

## Style
Use Python 3.10+, 4-space indents, snake_case, CapWords classes. Keep logic deterministic, guard file I/O, and extract repeated work into pure helpers like `_apply_operation`. Comment only when intent would be unclear.

## Testing
Add pytest coverage whenever touching parsing, diffing, or tools. Mirror new helpers with unit tests and script flows in CLI tests. Prefer `pytest --maxfail=1` for pre-push runs, mocking OpenAI calls.

## Delivery
Commits are short, imperative, and scoped. PRs restate intent, list manual commands (`pytest`), and flag spec-impacting changes.

## Security
Keep secrets in `.env`, validate paths from tool calls, and document any new env vars or tools in `spec.md` plus this brief. Never commit secrets.
