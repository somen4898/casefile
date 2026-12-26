# Casefile

Read `docs/superpowers/specs/2026-12-26-casefile-design.md` before changing scoring, claims, limits or models.

- Tests: `uv run pytest -q`. Tests that need a live model: `uv run pytest -q -m ollama`.
- Lint: `uv run ruff check . && uv run ruff format --check .`
- Running anything must never cost money, and code must never call Claude. All model calls go to local Ollama. Never add a paid SDK.
- The planted problem, `DAMPLANE` and the true fields must never reach a prompt.
- Tune on `claims/dev.jsonl` only. Do not read `claims/test.jsonl`; it is run once, after the prompts are frozen.
- No payout action. Every run ends by waiting for a person.
- YAGNI, KISS, Ponytail (full).
