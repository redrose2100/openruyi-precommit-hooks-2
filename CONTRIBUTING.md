# Contributing

Contributions are welcome. This document describes the local workflow and
the conventions every change follows. Read `docs/developer-guide.md` for the
architecture and the design of a rule module.

## Development setup

```console
$ python -m venv .venv
$ . .venv/bin/activate          # Windows: .venv\Scripts\activate
$ python -m pip install -r requirements-dev.txt
$ python -m pip install -e .
```

## Checks before sending a change

Run the same gates as CI:

```console
$ python -m pytest tests
$ coverage erase && coverage run -m pytest tests && coverage report
$ pre-commit run --all-files --show-diff-on-failure
```

`pre-commit` enforces import order, formatting, `flake8`, `mypy`, and the
repository-wide English-only rule. Coverage is measured on the package and
must stay at or above the `fail_under` value in `setup.cfg`.

Because `pre-commit run --all-files` only visits files known to Git, stage
new files before running it.

## Adding a rule

1. Add the rule module under `openruyi_precommit_hooks/`, exporting
   `main(argv: Sequence[str] | None = None) -> int`.
2. Register the hook in `.pre-commit-hooks.yaml` and the console command in
   `setup.cfg`.
3. Add a test module under `tests/` and keep the package coverage above the
   gate.
4. Document the hook in `docs/user-guide.md` and describe it in
   `CHANGELOG.md`.
5. Keep the rule offline by default. Any network access must be opt-in,
   documented, and covered by a timeout.

## Conventions

- Use English in code, comments, documentation, and commit messages. The
  repository rejects Chinese characters in any checked file.
- Follow Conventional Commits, for example `feat: add check-spec-foo`.
  `commit-msg` enforces this format.
- Keep lines within the style configured for `flake8`; type annotations are
  required on package code.
- Squash a pull request into one commit before it is merged.
- Report security issues as described in `SECURITY.md`, never in a public
  issue.
