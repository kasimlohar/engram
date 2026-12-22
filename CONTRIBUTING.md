# Contributing to engram

Thank you for helping improve `engram`! Everyone taking part is expected to follow the [Code of Conduct](CODE_OF_CONDUCT.md). To report a security problem, follow the [Security Policy](SECURITY.md) instead of opening an issue.

## Development Setup

```bash
git clone https://github.com/kasimlohar/engram.git
cd engram
uv sync
```

Or using standard `pip` in a virtual environment:

```bash
python -m venv .venv
.venv/bin/python -m pip install -e . pytest
```

## Verification Checklist

Before opening a pull request, run:

```bash
pytest
engram validate --root examples/demo-vault
engram compile-schema --root examples/demo-vault --check
engram attest --root examples/demo-vault verify
engram bench --root examples/demo-vault --baseline grep --dry-run
```

## Guidelines

- **Zero mandatory runtime deps:** Keep `src/engram/` compatible with Python 3.11+ standard library so core security gates and validators remain portable across Windows, macOS, and Linux.
- **Cross-platform paths:** Always use `pathlib.Path` and UTF-8 / LF handling rather than shell-specific scripts.
- **No personal artifacts:** Never commit personal notes, absolute local filesystem paths, `.sqlite` files, `.neo4j/` volumes, or real credentials.
- **Domain language:** Use the terms defined in [`GLOSSARY.md`](GLOSSARY.md) in docs, help text, and docstrings. Record decisions that are hard to reverse in [`docs/adr/`](docs/adr/).
- **Schema changes:** If you edit `templates/schema/engram.yaml`, regenerate `engram.schema.json` and `engram.shacl.ttl` with `engram compile-schema` and sync `examples/demo-vault/schema/`.

## Releasing

1. Move the `[Unreleased]` notes in `CHANGELOG.md` under a new `## [X.Y.Z]` heading.
2. Set the same version in `pyproject.toml` and in `version` and `date-released` in `CITATION.cff`. For a new minor version, also update the `engram-kg~=` pin in `integrations/github-actions/engram-ci.yml`.
3. Merge to `main`, then push a `vX.Y.Z` tag on that commit. The release workflow tests the wheel, publishes to PyPI, and creates the GitHub Release with that version's changelog notes.
