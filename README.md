# openruyi-precommit-hooks

[![CI](https://github.com/openRuyi-Project/openruyi-precommit-hooks/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/openRuyi-Project/openruyi-precommit-hooks/actions/workflows/ci.yml)
[![Coverage](.github/badges/coverage.svg)](docs/developer-guide.md#testing)
[![License](https://img.shields.io/github/license/openRuyi-Project/openruyi-precommit-hooks)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](setup.cfg)

Pre-commit hooks that validate RPM `.spec` files against the
[openRuyi packaging guidelines](https://www.openruyi.cn/zh-Hans/docs/guide/packaging-guidelines).
Catch packaging defects before review or a build.

## What it covers

The repository provides 38 independent hooks. They cover:

- **Header and package metadata** — SPDX header, required fields and
  sections, `Name`, `Version`, `Release`, `Epoch`, `Summary`, `License`,
  `URL`, and `VCS`.
- **Sources and patches** — `Source` / `SourceN` / `%sourcelist`,
  remote asset checksums, googlesource Git-tag archives, `Patch` /
  `PatchN` / `%patchlist`.
- **Build declarations** — `BuildArch`, `BuildSystem`, `BuildOption`,
  `BuildRequires`, `Requires`, subpackages, scriptlets, and conditional
  builds.
- **File lists** — a `%files` section per package, duplicate entries,
  libtool archives, locale data, and `%license`.
- **Installation mechanisms** — alternatives links and the standard path
  and compiler flag macros.
- **Text and formatting** — English-only comments and descriptions, and an
  optional two-space field style.
- **Build-system supplements** — autotools, CMake, Go, Meson, Perl,
  pyproject, and Rust.
- **Language guidelines** — Go, Perl, Python, and Rust packaging.
- **Fonts and language packs**.

See the [hook reference](docs/user-guide.md#supported-hooks-38-in-total)
for every hook ID and its rules.

## Highlights

- **Offline by default.** The checks read the spec file only; no RPM
  toolchain is required. `check-spec-name --verify-upstream` is the only
  opt-in network path.
- **No runtime dependencies.** The package uses the Python standard
  library only, including a vendored SPDX license list.
- **Composable.** Enable any subset of hooks, and use per-hook flags to
  relax individual checkpoints.
- **Actionable.** Findings identify the offending file, and every hook
  exits non-zero when a check fails.
- **Cross-platform.** CI runs on Ubuntu and Windows with Python 3.10-3.13.

## Requirements

- Python 3.10 or newer.
- pre-commit 2.9 or newer (`types_or` support).
- Linux or Windows; both are covered by CI.

## Quick start

Install pre-commit:

```console
$ python -m pip install pre-commit
```

Add the hooks to `.pre-commit-config.yaml`:

```yaml
-   repo: https://github.com/openRuyi-Project/openruyi-precommit-hooks
    rev: main  # switch to the release tag once the first release is published
    hooks:
    -   id: check-spec-header
    -   id: check-spec-basic-fields
    -   id: check-spec-source
    -   id: check-spec-buildsystem
```

Install the Git hook and run the checks:

```console
$ pre-commit install
$ pre-commit run --all-files
```

Only `.spec` files are passed to these hooks. Add any other hook IDs from
the [hook reference](docs/user-guide.md#supported-hooks-38-in-total); to
run one directly:

```console
$ pre-commit run check-spec-source --all-files
```

`main` tracks development. Pin `rev` to a release tag for stable,
reproducible runs; until a release tag is published, `main` is the
supported revision.

## Standalone CLI

Each hook is also installed as a command:

```console
$ python -m pip install "git+https://github.com/openRuyi-Project/openruyi-precommit-hooks"
$ check-spec-header path/to/foo.spec
$ check-spec-source path/to/foo.spec
```

An exit code of `1` means at least one finding; `0` means the files pass.
`check-spec-name --help` documents the opt-in `--verify-upstream` mode,
which queries the host and is intentionally not enabled as a hook.

## Development

```console
$ python -m pip install -r requirements-dev.txt
$ python -m pip install -e .
$ pre-commit install --hook-type pre-commit --hook-type commit-msg
$ python -m pytest tests
$ pre-commit run --all-files
```

The [developer guide](docs/developer-guide.md) covers the project layout,
the CI pipeline, and commit conventions.

## Documentation

- [User guide](docs/user-guide.md) — installation, hook reference, and
  standalone usage.
- [Developer guide](docs/developer-guide.md) — development, testing, and
  CI.
- [Changelog](CHANGELOG.md) — notable changes and versioning policy.
- [openRuyi packaging guidelines](https://www.openruyi.cn/zh-Hans/docs/guide/packaging-guidelines)
  — the rules these hooks enforce.

## Contributing

Contributions are welcome. Run `pre-commit run --all-files` and
`python -m pytest tests` before opening a pull request, and use
[Conventional Commits](https://www.conventionalcommits.org/v1.0.0/) for
commit messages.

## License

Released under the [MIT License](LICENSE).
