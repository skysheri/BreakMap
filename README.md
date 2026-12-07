# BreakMap

![BreakMap logo](docs/logo.svg)

**See the dependency paths that a Python change might affect — even when an import or file was removed.**

BreakMap compares a Git baseline with your working tree, parses Python imports without importing your code, and walks the union of the old and new dependency graphs. It exposes base-only edges alongside current edges, so removing a module cannot silently remove its impact evidence. A transparent, heuristic risk score and suggested test files help review changes. No account, API, telemetry, or runtime dependencies.

## Quick start

Python 3.10+ and Git (only for baseline mode).

```bash
python -m breakmap /path/to/project --base HEAD --html report.html --json report.json
python -m breakmap examples --changed service.py --html demo.html
```

Open the HTML locally in a browser. Search or filter impacted files and click a row to inspect its shortest dependency chain. JSON contains edge states, test suggestions and scoring components.

- `--base HEAD~1`: compare Git revision bytes to current files, including deleted files.
- `--changed package/file.py`: manually seed changes (repeatable).
- `--depth 20`: cap traversal depth; truncation is explicitly reported.
- `--fail-risk 60`: return 1 for a score at/above threshold; 2 for invalid input.
- Paths are relative to the project root. Reports can contain sensitive relative paths; do not upload them automatically.

## Risk model

The score (0–100) adds capped reachable-current-file count (40), graph depth (25), absence of reachable tests when dependents exist (20), and incomplete analysis (15). It is **not** a probability of breakage. This tool does not run tests or guarantee test selection completeness. A low score is not evidence that a change is safe.

## Scope

Python file-level imports only; conventional root and src layouts, relative imports, package initializers, and transitive reverse dependency paths. Dynamic imports, aliases in custom module loaders, runtime calls, non-Python configuration, and untracked external code cannot be reliably resolved. Invalid syntax and skipped large files are reported. No dependency or project code is executed. Intended for trusted, ordinary local worktrees, not a sandbox. No external network calls.

## Related tools

Other change-impact tools exist: [pytest-impacted](https://github.com/promptromp/pytest-impacted), [change-impact-analyzer](https://github.com/thepavansai/change-impact-analyzer), and [blast-radius](https://github.com/smarwat/blast-radius). BreakMap focuses on explainable old/new import edges and a static, standalone report, rather than automated test execution or a server.

## Development

```bash
python -m unittest discover -s tests -v
```

MIT license.

## GitHub Action

Checkout history with `fetch-depth: 0`, then run the Action on a Linux runner with Python 3.10+. Example for a pull request:

```yaml
name: Impact
on: pull_request
permissions:
  contents: read
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
          persist-credentials: false
      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'
      - uses: skysheri/BreakMap@v1.0.0
        with:
          base: ${{ github.event.pull_request.base.sha }}
          fail-risk: '80'
```

The Action prints only aggregate counts. Pin to a reviewed commit SHA for production.
