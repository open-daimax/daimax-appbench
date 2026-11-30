# Contributing to daimax-appbench

Thank you for your interest in contributing to **daimax-appbench**! We welcome
contributions of all kinds — bug reports, feature requests, documentation
improvements, and code. This guide will help you get started and make the
contribution process smooth for everyone.

## How to Contribute

We follow a standard GitHub workflow:

1. **Open an Issue** — Before starting significant work, please
   [open an issue](../../issues) to describe the bug you found or the feature
   you would like to add. This lets us discuss the approach and avoid
   duplicated effort.
2. **Fork the repository** — Create your own fork of the project.
3. **Create a branch** — Base your work on `main` and use a descriptive branch
   name, e.g. `fix/scoring-edge-case` or `feat/new-metric`.
4. **Make your changes** — Keep commits focused and write clear commit messages.
5. **Open a Pull Request** — Push your branch to your fork and open a PR against
   the upstream `main` branch. Reference the related issue in the PR
   description.

## Development Setup

From the root of your clone, create a virtual environment with Python 3.10
or newer. On macOS or Linux, run:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
evalapp --help
```

On Windows PowerShell, create the environment with `py -m venv .venv`
and activate it with `.\.venv\Scripts\Activate.ps1` before running the
same install and help commands.

## Code Style

- Follow [PEP 8](https://peps.python.org/pep-0008/) for all Python code.
- **Type hints are required** for all function signatures and public
  interfaces.
- Public APIs must include **docstrings written in English** that describe the
  purpose, parameters, and return values.
- Keep functions small and focused; prefer readability over cleverness.

## Testing

- **All new features must include tests.** Bug fixes should include a
  regression test that fails before the fix and passes after.
- While iterating, run the tests for the component you changed. For example,
  to check configuration loading:

  ```bash
  python -m pytest tests/test_config.py -q
  ```

- Run the full suite using the same options as CI before submitting:

  ```bash
  python -m pytest --tb=short -q
  ```

- Ensure all tests pass locally. PRs with failing tests will not be merged.

## Pull Request Guidelines

- Use a **descriptive title** that summarizes the change.
- **Link to the related issue** (e.g. `Closes #123`) in the description.
- Prefer **small, focused changes** — large PRs are harder to review and slower
  to merge. Split unrelated changes into separate PRs.
- Update documentation when your change affects user-facing behavior.
- Make sure your branch is up to date with `main` before requesting review.

## Code of Conduct

We are committed to providing a welcoming and respectful environment for
everyone. Please communicate constructively, assume good intent, and treat all
contributors with courtesy. Harassment or disrespectful behavior of any kind
will not be tolerated.

Thank you for helping make daimax-appbench better!
