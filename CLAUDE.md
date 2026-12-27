# Working in Keptwise

How to work here. Not a status log: state lives in issues, PRs and the CHANGELOG.

- **Python:** follow the modern-python, code-standards and python-standards skills. Exceptions
  are in `docs/decisions/`.
- **Checks before a commit:** `uvx prek run --all-files` and `uv run pytest`. Install the hooks
  once with `uvx prek install`.
- **Contributing rules** (test data, migrations, `importer.fingerprint`, style) are in
  [CONTRIBUTING.md](CONTRIBUTING.md).
- **Git:** branch and open a PR; never force-push; Jamie merges and releases.
