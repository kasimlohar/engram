# Contributing to engram

Thank you for contributing to `engram`!

## Development Setup

`engram` keeps Tier 1 strictly zero-dependency (Python 3.11+ stdlib). Development and testing require `pytest`:

```bash
git clone https://github.com/kasimlohar/engram.git
cd engram
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

## Running Tests & Demo Checks

```bash
# Run the full Tier 1-5 test suite
pytest

# Verify base zero-dependency clean-room CLI works in isolation
pip install --no-deps .
engram init /tmp/test-vault --tier 1
engram validate /tmp/test-vault

# Run demo-vault benchmark against grep baseline
engram bench examples/demo-vault --baseline grep --no-metrics
```

## Design Rules

1. **Zero required runtime dependencies for base/Tier 1:** Keep core validation, search fallback, ingress/write-gate/egress, dreaming, and attestation runnable using Python 3.11+ standard library modules. Optional extras (`tier3`, `tier4`) may enhance functionality without breaking offline/stdlib execution.
2. **Git-tracked Markdown as source of truth:** Never commit `.neo4j/`, `.qmd/`, `.worktrees/`, or SQLite caches.
3. **Deterministic gates before prompts:** Prefer deterministic checks in code over adding long natural-language rules to `AGENTS.md` templates.
4. **Keep templates clean:** Avoid personal emails, machine-specific paths, or real API tokens in `templates/`, `examples/`, and `tests/`.

## Submitting Changes

1. Branch from `main`.
2. Add tests under `tests/` covering any new gate, validator check, CLI command, or security regression.
3. Ensure `pytest` passes and commit messages concisely explain *why* the change is needed.
4. Open a pull request against `main`.
