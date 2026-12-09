# Contributing to engram

Thank you for helping improve `engram`!

## Development Setup

```bash
git clone <repo-url>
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
- **Schema changes:** If you edit `templates/schema/engram.yaml`, regenerate `engram.schema.json` and `engram.shacl.ttl` with `engram compile-schema` and sync `examples/demo-vault/schema/`.
