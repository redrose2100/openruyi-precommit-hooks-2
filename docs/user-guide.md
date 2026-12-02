# User Guide

This guide is for users of the hooks in this repository. The hooks validate
openRuyi RPM `.spec` files against the
[openRuyi packaging guidelines](https://www.openruyi.cn/zh-Hans/docs/guide/packaging-guidelines).
They run through [pre-commit](https://pre-commit.com) and are also available
as standalone commands.

## Requirements

- Python 3.10 or newer.
- pre-commit 2.9 or newer (`types_or` support).
- Linux or Windows; both are covered by CI.

## Installing pre-commit

All hooks in this repository are used through the
[pre-commit](https://pre-commit.com) framework. If pre-commit is not yet
installed in your project, install it first:

```console
$ python -m pip install pre-commit
```

## Adding the Hooks

Add this repository to the `.pre-commit-config.yaml` at the root of your
project:

```yaml
-   repo: https://github.com/openRuyi-Project/openruyi-precommit-hooks
    rev: main  # pin a release tag for reproducible checks
    hooks:
    -   id: check-spec-header
    -   id: check-spec-basic-fields
    -   id: check-spec-source
    -   id: check-spec-buildsystem
```

`main` tracks development; pin `rev` to a release tag for stable,
reproducible runs once one is published.

Every hook in the manifest declares `types_or: [spec]`, so pre-commit only
passes files that are identified as RPM spec files. Enable any subset of the
hook IDs listed in the [hook reference](#supported-hooks-38-in-total).

## Running the Hooks

Install the Git hook and run all configured checks once:

```console
$ pre-commit install
$ pre-commit run --all-files
```

After installation, pre-commit runs the configured hooks on staged files
whenever you run `git commit`. To run a single hook:

```console
$ pre-commit run check-spec-source --all-files
```

To check specific files:

```console
$ pre-commit run --files SPECS/foo.spec SPECS/bar.spec
```

A hook exits with status `1` when it reports a finding; pre-commit then
blocks the commit until the finding is fixed or the hook is skipped. Avoid
`git commit --no-verify` for normal development, because it bypasses every
configured check.

## Supported Hooks (38 in total)

Each hook accepts one or more spec files and reports one finding per line.
The hooks are grouped by the part of the spec they validate.

### Header and package metadata

| Hook ID | What it validates |
| --- | --- |
| `check-spec-header` | Required SPDX copyright and `MulanPSL-2.0` license header; the contributor line is optional and the license line ends the header block |
| `check-spec-basic-fields` | Required fields and sections, section order and blank-line separation, `%autochangelog`, `%autorelease`, core field order, and a non-empty `%description` for the main package and every subpackage |
| `check-spec-name` | `Name` syntax, separators, reuse by subpackages, lower-case preference, and case evidence from `Source` URLs |
| `check-spec-version` | `Version` is non-empty, avoids `-` and `_`, and uses only `[A-Za-z0-9.+~]`; snapshot and macro forms are recognised |
| `check-spec-release` | `Release` is present, uses `%autorelease`, avoids hard-coded distribution suffixes, and does not override `%{dist}` |
| `check-spec-epoch` | `Epoch` is a non-negative integer without a leading sign, carries an adjacent comment explaining the bump, and is not set to `0` |
| `check-spec-summary` | `Summary` is present, non-empty, English-only, and does not end with a period; subpackage summaries are checked |
| `check-spec-license` | `License` is a valid SPDX expression with existing, canonical identifiers; `LicenseRef-*` and macro values are accepted |
| `check-spec-url` | `URL` is an absolute URL or the documented `# URL:` comment, is not macro-built, and is spelled `URL`; subpackage lines are checked |
| `check-spec-vcs` | `VCS` is required unless `URL` already points at a source repository; it must be cloneable or the documented comment, and must be spelled `VCS` |

### Sources and patches

| Hook ID | What it validates |
| --- | --- |
| `check-spec-source` | `Source`/`SourceN`/`%sourcelist`: remote assets need a `sha256` `#!RemoteAsset:` comment, VCS fetches need `#!CreateArchive`, googlesource archives must come from a Git tag, indices are contiguous, and URLs must yield a tarball name |
| `check-spec-patch-patchlist` | `Patch`/`PatchN`/`%patchlist`: a comment above each group, four-digit `0001`-`2999` prefixes, `%patchlist` for more than three patches, the documented placement, and a reason comment for a hand-written `%prep` patch application |

### Build declarations

| Hook ID | What it validates |
| --- | --- |
| `check-spec-buildarch` | Optional `BuildArch`: one bare lower-case token or macro, at most once, after sources and before `BuildSystem`; `noarch` packages cannot use host-specific path macros |
| `check-spec-buildsystem` | Optional `BuildSystem`: one literal lower-case name from the documented set, at most once, after sources, after `BuildArch`, and before `BuildRequires` |
| `check-spec-buildoption` | `BuildOption`: spelling, one lower-case stage token, two spaces after the colon, a non-empty argument, position, and stage order |
| `check-spec-buildrequires` | `BuildRequires`: at least one dependency, one per line, no repeated clause, documented position, and bare `pkg-config` modules |
| `check-spec-requires` | `Requires`: non-empty, one per line, no repeated clause, documented position, and the subpackage pin to the main package version/release with `%{?_isa}` |
| `check-spec-subpackaging` | Subpackage naming (`-` over `_` or `.`), explicit `%package -n` names prefixed with the main package name, `-devel` file placement, no versioned `.so` in `-devel`, unversioned `lib*.so` link placement, and the base version pin |
| `check-spec-script` | Scriptlets: the `-p` header form, explicit transaction status, range-based transaction tests, and no erase branch in install-side scriptlets |
| `check-spec-condition-build` | Conditional builds: `%bcond` with an explicit default instead of `%bcond_with` or `%bcond_without` |

### File lists

| Hook ID | What it validates |
| --- | --- |
| `check-spec-files` | Every subpackage has a `%files` section except the feature metapackages of a `rustcrates` spec, no file is listed twice except `%license`/`%doc` entries, which install under the package's own license or doc directory and may repeat across packages or appear once in each of the two, `%ghost` entries, which are not shipped and are shared by the alternatives targets of several packages, and entries in mutually exclusive conditional branches, no `.la` libtool archive is packaged, locale data is collected with `%find_lang`, and license files use `%license` |

### Installation mechanisms

| Hook ID | What it validates |
| --- | --- |
| `check-spec-alternatives` | `alternatives --install`: the variant uses a suffixed path, `%install` creates the original link path with `touch`, `%files` marks the link with `%ghost`, and the spec declares an alternatives `Requires` |
| `check-spec-path-macros` | `%files` entries and explicit `%install` file commands reach standard locations through path macros; the opt-in compiler check requires `%{optflags}` for compilation and `%{build_ldflags}` for linking |

### Text and formatting

| Hook ID | What it validates |
| --- | --- |
| `check-spec-english-text` | Full-line comments and `%description` bodies contain no CJK characters; accented Latin letters, typographic punctuation and other non-ASCII characters are accepted |
| `check-spec-formatting` | Optional field style: at least two spaces after a field colon; it is not part of the minimal configuration |

### Build-system supplements

| Hook ID | What it validates |
| --- | --- |
| `check-spec-build-autotools` | autotools specs declare `autoconf`, `automake`, `libtool`, and `make` in `BuildRequires` |
| `check-spec-build-cmake` | CMake specs declare `cmake`, avoid a `%check` whose only statement is a bare `ctest`, and do not repeat cmake-defined `BuildOption(conf)` values |
| `check-spec-build-go` | Go specs declare `go` and `go-rpm-macros`, and define the `_name` and `go_import_path` macros |
| `check-spec-build-meson` | Meson specs declare `meson`, use `-D` options in `BuildOption(conf)`, and avoid plain `%build` or `%install` bodies |
| `check-spec-build-perl` | Perl specs declare the shared Perl build dependencies, the implied module, and read the generated file list with `%files -f` |
| `check-spec-build-pyproject` | pyproject specs declare the pyproject macro package and a Python development dependency, pass the module to the install stage, keep `%check` non-empty, and explain `BuildOption(check)` groups |
| `check-spec-build-rust` | Rust specs declare the Rust macro package and toolchain, keep registry configuration when overriding `%prep`, and avoid a hand-written `%install` for rustcrates |

### Language packaging

| Hook ID | What it validates |
| --- | --- |
| `check-spec-programming-golang` | Go packaging: toolchain and `go-rpm-macros`, `go(...)` dependencies, capability versions, file placement, naming, one library per test include, a comment above each Go test macro definition, and shared import path exclusion |
| `check-spec-programming-perl` | CPAN packaging: distribution-based name, non-versioned metacpan URL, shared Perl macro packages, `perl(MODULE)` dependencies, declarative stages, generated file list, and `.h` placement |
| `check-spec-programming-python` | Python packaging: `python-` prefix, `srcname` with PEP 503 normalisation, `python3-` capability, no explicit `python3` runtime dependency, and `pkgconfig(python3)` for every spec that uses Python |
| `check-spec-programming-rust` | Rust packaging: `rust-` prefix, provider consistency, `pkgname`, compatibility grouping, `crate(...)` capability, build dependency versions, and the toolchain for pyproject extensions |

### Fonts and language packs

| Hook ID | What it validates |
| --- | --- |
| `check-spec-fonts` | Font packaging: `fonts-` prefix, redistributable license, install directories, extension/container match, `bdf` to `pcf` conversion, `pcf` gzip, font macros, directory macros, and `%font_files` extensions |
| `check-spec-lang-pack` | Language packs: `%find_lang` inside `%install`, a rationale comment for the non-subpackage form, and every `.lang` list written by the spec |

## Configuring Checkpoints

Individual hooks expose `--no-check-*` flags for their own checkpoints.
Pass them through `args` in `.pre-commit-config.yaml`. `check-spec-formatting`
is a purely stylistic hook, so enable it only when the project wants the
two-space field style; every other hook targets a packaging defect.

```yaml
-   id: check-spec-name
    args: [--no-check-upstream-case]
-   id: check-spec-vcs
    args: [--no-check-doc-site]
-   id: check-spec-patch-patchlist
    args: [--no-check-position]
```

Run the hook command with `--help` for the complete list of flags. Keep such
exceptions in the project configuration so they are visible and reviewable,
and prefer fixing the spec over disabling a checkpoint.

## Standalone CLI Usage

Each hook is also installed as a console command. Install the package from
the repository, then run the command named after the hook:

```console
$ python -m pip install "git+https://github.com/openRuyi-Project/openruyi-precommit-hooks"
$ check-spec-header path/to/foo.spec
$ check-spec-basic-fields path/to/foo.spec
$ check-spec-source path/to/foo.spec
```

Every hook ID in the reference above is a command. Standalone commands check
exactly the files you pass; they do not apply pre-commit's `spec` type
filter.

An exit status of `1` means at least one finding; `0` means the files pass.

`check-spec-name` additionally exposes `--verify-upstream`, which probes the
`Source` URLs and the owning package indexes for names that the spec itself
cannot settle:

```console
$ check-spec-name --verify-upstream path/to/foo.spec
```

This mode is intentionally not registered as a hook because it opens network
connections. Use `--upstream-workers` and `--upstream-timeout` to control
concurrency and the request timeout.

## Troubleshooting

**A hook does not run on a file.** The manifest accepts only files identified
as `spec`. Confirm the file uses a `.spec` extension and run
`pre-commit run --all-files` to check the complete tree.

**A hook reports a finding, but the spec looks correct.** Run the same hook
as a standalone command to see the full diagnostic, then run it with
`--help` to identify the checkpoint that fired. Some rules intentionally
skip a checkpoint when a macro or a build-time value makes it undecidable.

**`rev` cannot be resolved.** Use an existing release tag, or use `main`
until the first release tag is published.

**I need upstream name verification in CI.** `--verify-upstream` is a
standalone mode, not a hook, because it performs network requests. Run it as
a separate CI step when your environment allows network access.
