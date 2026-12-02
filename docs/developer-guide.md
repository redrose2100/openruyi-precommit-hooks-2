# Developer Guide

This guide is for contributors to this repository. It covers the
architecture, local development workflow, testing, CI, and commit
conventions.

## Architecture

The repository publishes pre-commit hooks, not a long-running service.

- `.pre-commit-hooks.yaml` is the public manifest. Each entry maps a hook
  ID to a console command, uses `language: python`, and restricts
  `types_or` to `spec`.
- `setup.cfg` registers the matching console commands under
  `[options.entry_points]`.
- Each rule lives in its own module under `openruyi_precommit_hooks/`, for
  example `check_spec_source.py`. A module exposes
  `main(argv: Sequence[str] | None = None) -> int`; it accepts one or more
  spec paths, prints findings, and returns `1` when any file fails.
- Rules are self-contained. Shared SPDX data lives in `_spdx_ids.py` so
  license checks work offline.
- The hooks read the spec text only. They do not invoke `rpm` and do not
  open network connections by default. `check-spec-name --verify-upstream`
  is the only opt-in network path and is intentionally not registered as a
  hook.
- `scripts/` contains repository-internal tooling. `check_no_chinese.py`
  enforces the no-Chinese repository rule, and `coverage_badge.py` renders
  the coverage SVG used by the README.

## Project Structure

```
openruyi-precommit-hooks/
├── openruyi_precommit_hooks/       # published hook package
│   ├── __init__.py
│   ├── _spdx_ids.py                # vendored SPDX identifier data
│   ├── check_spec_header.py
│   ├── check_spec_basic_fields.py
│   └── ...                         # one module per hook (38 total)
├── scripts/                        # repository-internal checks
│   ├── __init__.py
│   ├── check_no_chinese.py
│   └── coverage_badge.py
├── tests/                          # pytest suite
│   ├── __init__.py
│   ├── check_no_chinese_test.py
│   ├── check_spec_header_test.py
│   └── ...                         # one test module per hook
├── docs/
│   ├── user-guide.md               # installation and hook reference
│   └── developer-guide.md          # this document
├── .github/
│   ├── badges/coverage.svg         # generated coverage badge
│   └── workflows/ci.yml
├── .pre-commit-hooks.yaml          # public hooks manifest
├── .pre-commit-config.yaml         # this repository's own hooks
├── CHANGELOG.md
├── README.md
├── LICENSE
├── setup.cfg                       # packaging, entry points, tool config
├── setup.py
├── tox.ini
└── requirements-dev.txt
```

## Development Environment

```console
$ python -m pip install -r requirements-dev.txt
$ python -m pip install -e .
$ pre-commit install --hook-type pre-commit --hook-type commit-msg
```

The editable install exposes every hook as a console command, so a rule can
be exercised without running pre-commit.

## Testing

Run the full suite:

```console
$ python -m pytest tests
```

Run one rule's tests:

```console
$ python -m pytest tests/check_spec_source_test.py
```

Measure coverage and refresh the local badge:

```console
$ coverage erase
$ coverage run -m pytest tests
$ coverage report
$ python scripts/coverage_badge.py
```

Coverage is restricted to `openruyi_precommit_hooks`; see `[coverage:run]`
and `[coverage:report]` in `setup.cfg`. The `fail_under = 90` gate applies
to `coverage report`, and `scripts/coverage_badge.py` writes
`.github/badges/coverage.svg`.

Run the repository's own checks:

```console
$ pre-commit run --all-files --show-diff-on-failure
```

Tests use inline spec strings written to pytest's `tmp_path`. Add cases for
both clean specs and each diagnostic a rule can produce.

`tox.ini` provides equivalent `py` and `pre-commit` environments for local
use, but CI invokes the underlying commands directly.

## Adding a New Hook

1. Create `openruyi_precommit_hooks/check_spec_<rule>.py` with a
   `main(argv=None) -> int` entry point. Accept spec file names, print one
   finding per line, and return `1` when any input fails.
2. Register the console command in `[options.entry_points]` of
   `setup.cfg`.
3. Add a manifest entry to `.pre-commit-hooks.yaml` with the hook ID,
   description, `entry`, `language: python`, `types_or: [spec]`, and
   `pass_filenames: true`.
4. Add `tests/check_spec_<rule>_test.py` with inline spec fixtures covering
   the clean path and every diagnostic.
5. Add the hook to the user guide's reference table, update its total count,
   and add an entry under `## [Unreleased]` in `CHANGELOG.md`.
6. Run `pre-commit run --all-files --show-diff-on-failure` and the full
   pytest/coverage commands above.

Keep hook IDs stable. Renaming an ID or removing a flag is a breaking change
for users and must be called out in the changelog.

## Coding Conventions

- Target Python 3.10+ and include `from __future__ import annotations`.
- Use the standard library only at runtime; do not add a third-party
  dependency to a published hook.
- Keep checks deterministic and file-scoped. Diagnostics should identify
  the file and, where the rule can attribute one, the line.
- Return `1` when a rule reports a finding and `0` otherwise.
- Most checkpoints can be disabled with a per-hook `--no-check-*` flag.
  Add an opt-out only when the checkpoint is a style or policy preference;
  keep data-integrity checks unconditional.
- Do not perform network access in a manifest hook. A network-assisted mode
  must be opt-in, must remain standalone, and must be documented.
- Write code, comments, and documentation in English. The repository-local
  `check-no-chinese` hook enforces the no-Chinese part of this rule on every
  checked text file.
- Keep user-facing docs in sync with flags and hook IDs; the user guide is
  the single hook reference.

## Continuous Integration

CI is defined in `.github/workflows/ci.yml` and runs on every push, pull
request, and manual dispatch. Concurrency is scoped to the workflow and ref,
so a newer run cancels an outdated one.

```
Lint / pre-commit
  -> Test / Ubuntu 3.10
     Test / Ubuntu 3.11
     Test / Ubuntu 3.12
     Test / Windows 3.13
       -> Coverage / Ubuntu 3.13
            -> Publish coverage badge / main only
```

- **Lint / pre-commit** runs first and executes
  `pre-commit run --all-files --show-diff-on-failure` with a cached
  pre-commit environment.
- **Test** fans out into four independent jobs after lint. The matrix covers
  Ubuntu 3.10-3.12 and Windows 3.13, with `fail-fast: false` so all
  combinations report.
- **Coverage** runs after every test job. It measures
  `openruyi_precommit_hooks` only, enforces the `fail_under` gate from
  `setup.cfg`, generates the badge, and uploads it as an artifact.
- **Publish coverage badge** runs after coverage, only for pushes to
  `main`. It downloads the artifact, commits the SVG if it changed, and
  uses `[skip ci]` to avoid a second pipeline.

The workflow defaults to read-only `contents` permission; only the publish
job requests `contents: write`. Pull requests run lint, tests, and coverage
but skip the publish job.

## Commit Conventions

This repository follows
[Conventional Commits](https://www.conventionalcommits.org/v1.0.0/) with the
format:

```
<type>(<scope>): <description>
```

The scope is optional. Use it when it clarifies the affected area, for
example `source`, `name`, `buildsystem`, `docs`, or `ci`.

Common types:

| type | Purpose |
|------|---------|
| `feat` | New hook or new capability |
| `fix` | Bug fix |
| `docs` | Documentation changes |
| `style` | Formatting changes that do not affect logic |
| `refactor` | Refactoring without changing external behavior |
| `perf` | Performance improvement |
| `test` | Adding or modifying tests |
| `build` | Packaging or dependency changes |
| `ci` | CI configuration changes |
| `chore` | Maintenance work that does not fit the other types |
| `revert` | Reverting an earlier commit |

Write the description in the imperative mood, without a trailing period.
Explain the reason in the body when it is not obvious from the subject.

A breaking change is marked with `!` after the type or scope and described
in a `BREAKING CHANGE:` footer:

```
feat(api)!: rename check-spdx-header to check-spec-header

BREAKING CHANGE: the old hook ID is no longer registered; update the
`id` in existing .pre-commit-config.yaml files.
```

The convention is enforced by `conventional-pre-commit` v4.4.0 in
`--strict` mode as a commit-msg hook. Install both hook types locally so the
check runs on commit:

```console
$ pre-commit install --hook-type pre-commit --hook-type commit-msg
```

## Versioning and Releases

The package version lives in `setup.cfg` and follows
[Semantic Versioning](https://semver.org/spec/v2.0.0.html). Record notable
changes under `## [Unreleased]` in `CHANGELOG.md`, then move them into the
release section when tagging `vX.Y.Z`.

For hook users, a renamed hook ID, a removed flag, or a changed default is a
breaking change and requires a major release. Release tags are immutable;
user-facing examples should pin a published tag instead of `main`.
