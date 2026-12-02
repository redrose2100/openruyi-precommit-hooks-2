"""Enforce the openRuyi ``%files`` clauses of a spec file.

The packaging guidelines state the file list rules in the ``%files``
section of the main guidelines, and the ``SplitPackage`` and ``Licenses``
supplements add the placement and license details. Together they supply
five checkpoints:

* F1 - every binary package the spec generates has a ``%files`` section.
* F2 - no file is listed twice across the ``%files`` sections.
* F3 - the spec packages no ``.la`` (libtool archive) file.
* F4 - localised files are handled through ``%find_lang`` instead of a
  locale wildcard in ``%files``.
* F5 - a license text file is marked with ``%license``.

The strength of the underlying wording differs, so each checkpoint names
its source:

* F1 is MUST level. The main guidelines say every binary package the spec
  actually generates must have a corresponding ``%files`` section, and
  allow the main package's section to be omitted only when the spec
  intentionally generates no main package. A ``%files`` section for a
  meta-package may be empty.
* F2 is MUST level. The ``%files`` list must not repeat the same file,
  except for the specific cases the distribution allows.
* F3 is MUST level. A package must not contain a ``.la`` file, and the
  spec must remove one the build produces.
* F4 is MUST level. Localised files must be processed by ``%find_lang``
  in ``%install``; a direct ``%{_datadir}/locale/*`` wildcard in
  ``%files`` is forbidden.
* F5 is MUST level. When a license text file exists in the source, the
  spec must package it with ``%license``. The same section also requires a
  subpackage to state its own license when it differs from the main
  package, which is out of scope here because a spec-only linter cannot
  decide whether the licenses differ.

Deliberately out of scope: whether a file is really a document rather than
a license (F5 only recognises the conventional license file names), whether
the wildcard of one package overlaps the wildcard of another (the linter
does not expand globs), which files a meta-package intentionally omits, and
whether the build really produces the ``.la`` file that the spec removes.
No network access and no ``rpm`` invocation is performed, so the rule works
on a bare checkout.
"""
from __future__ import annotations

import argparse
import re
from collections.abc import Sequence
from typing import NamedTuple


# A "%package" or "%files" header. The argument text is captured verbatim
# because the name may be a suffix ("devel"), an explicit name introduced
# by "-n" ("-n foo-devel"), or a file list ("-f %{name}.lang").
RE_PACKAGE = re.compile(r'^%package\b(?P<rest>.*)$')
RE_FILES = re.compile(r'^%files\b(?P<rest>.*)$')

# The main package name. Only the first field block is searched, so a
# "Name:" line quoted inside "%description" is never read.
RE_NAME_FIELD = re.compile(r'^Name\s*:\s*(?P<value>\S+)')

# A section header. The closed whitelist keeps macro invocations such as
# "%global" and "%if" from ending a block.
RE_SECTION = re.compile(r'^%([a-z]\w*)\b')

# A macro reference inside a name.
RE_MACRO = re.compile(r'%\{[^}]*\}')

# A directive that marks the files on its line as license or documentation.
RE_LICENSE_DIRECTIVE = re.compile(r'^%license\b')
RE_DOC_DIRECTIVE = re.compile(r'^%doc\b')

# A file modifier that precedes the path rather than naming one. The two
# directive forms that need a state of their own are handled above.
RE_MODIFIER = re.compile(
    r'%(?:attr|verify|config|dir|ghost|defattr|lang)\b(?:\([^)]*\))?',
)

# A path that ends in a directory separator or is introduced by "%dir" is a
# directory entry, not a file, and is exempt from the duplicate check.
RE_GLOB = re.compile(r'[*?[]')

# A locale file or directory. The two spellings a spec uses are the macro
# and the expanded path. The trailing separator keeps the bare locale
# directory, which several packages own, out of the checkpoint.
RE_LOCALE = re.compile(r'^(?:%\{_datadir\}|/usr/share)/locale/')

# A conventional license text file name. The optional suffix keeps
# "COPYING.LESSER" and "LICENSE-MIT" in the set.
RE_LICENSE_NAME = re.compile(
    r'^(?:licen[cs]e|copying|copyright|notice|unlicense|patents)'
    r'(?:[._-].*)?$',
    re.IGNORECASE,
)

# The closed set of real RPM sections, mirroring check-spec-basic-fields.
KNOWN_SECTIONS: frozenset[str] = frozenset({
    '%description',
    '%package',
    '%prep',
    '%conf',
    '%build',
    '%install',
    '%check',
    '%clean',
    '%files',
    '%changelog',
    '%pre',
    '%post',
    '%preun',
    '%postun',
    '%pretrans',
    '%posttrans',
    '%triggerprein',
    '%triggerin',
    '%triggerun',
    '%triggerpostun',
    '%verifyscript',
    '%generate_buildrequires',
})

_BLOCK_SECTION = '%package'
_NAME_FLAG = '-n'
_FILELIST_FLAG = '-f'

# Conditional directives and the branches they open, switch and close.
_RE_CONDITIONAL = re.compile(
    r'^%(?:if|ifarch|ifnarch|ifos|ifnos|else|elif|endif|end|global|'
    r'define|bcond|undefine|dnl)\b',
)
_RE_CONDITIONAL_KEYWORD = re.compile(r'^%(\w+)')
_OPEN_CONDITIONALS = frozenset(
    {'if', 'ifarch', 'ifnarch', 'ifos', 'ifnos'},
)
_ELSE_CONDITIONALS = frozenset({'else', 'elif'})
_CLOSE_CONDITIONALS = frozenset({'endif', 'end'})


class _PackageBlock(NamedTuple):
    """One ``%package`` header.

    ``mode`` is ``"n"`` for an explicit name after ``-n``, ``"suffix"``
    for a suffix of the main package name, and ``"main"`` when the header
    names no package of its own.
    """

    offset: int
    line: int
    mode: str
    value: str | None


class _FilesBlock(NamedTuple):
    """One ``%files`` header and the entries it lists."""

    line: int
    mode: str
    value: str | None
    entries: list['_Entry']


class _Entry(NamedTuple):
    """One path of a ``%files`` block.

    ``directive`` is ``"license"`` or ``"doc"`` when the line carries the
    matching directive, and ``None`` for a bare path. ``is_dir`` marks a
    directory entry, which is excluded from the duplicate check.
    """

    line: int
    token: str
    directive: str | None
    is_dir: bool


def _dedup(errors: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for err in errors:
        if err not in seen:
            seen.add(err)
            out.append(err)
    return out


def _read_lines(filename: str) -> tuple[list[str] | None, str | None]:
    """Return the spec's lines, or (None, error) when it cannot be read."""
    try:
        with open(filename, encoding='utf-8') as f:
            return f.read().splitlines(), None
    except UnicodeDecodeError:
        return None, f'{filename}: file is not valid UTF-8'
    except OSError as exc:
        return None, f'{filename}: {exc}'


def _is_section(line: str) -> str | None:
    """Return the known section name on this line, or None."""
    match = RE_SECTION.match(line)
    if match is None:
        return None
    section = '%' + match.group(1)
    if section in KNOWN_SECTIONS:
        return section
    return None


def _marks(lines: list[str]) -> list[tuple[int, str]]:
    """Return the offset and name of every known section header."""
    out: list[tuple[int, str]] = []
    for index, line in enumerate(lines):
        section = _is_section(line)
        if section is not None:
            out.append((index, section))
    return out


def _head(rest: str) -> tuple[str, str | None]:
    """Split a ``%package`` or ``%files`` argument list.

    Returns ``("n", name)`` for an explicit name, ``("suffix", suffix)``
    for a bare suffix, and ``("main", None)`` when the header names no
    package. A flag that takes a value swallows the token behind it, so
    ``%files -f %{name}.lang`` is not read as a package called
    ``%{name}.lang``.
    """
    tokens = rest.split()
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token == _NAME_FLAG and index + 1 < len(tokens):
            return 'n', tokens[index + 1]
        if token == _FILELIST_FLAG:
            index += 2
            continue
        if token.startswith('-'):
            index += 1
            continue
        return 'suffix', token
    return 'main', None


def _resolve(
    main: str | None,
    mode: str,
    value: str | None,
) -> str | None:
    """Return the package name a header declares, as written."""
    if mode == 'main':
        return main
    if value is None:
        return None
    if mode == 'n':
        return value
    if main is None:
        return value
    return f'{main}-{value}'


def _canonical(name: str | None, main: str | None) -> str | None:
    """Replace the ``%{name}`` spelling so two headers can be compared."""
    if name is None or main is None:
        return name
    return name.replace('%{name}', main)


def _opaque(name: str | None, main: str | None) -> bool:
    """True when a name hides behind a macro other than ``%{name}``."""
    if name is None:
        return False
    if main is not None and name == main:
        return False
    return RE_MACRO.search(name) is not None and '%{name}' not in name


def _main_name(lines: list[str], marks: list[tuple[int, str]]) -> str | None:
    """Return the main package name, or None when the spec declares none."""
    limit = marks[0][0] if marks else len(lines)
    for index in range(limit):
        match = RE_NAME_FIELD.match(lines[index])
        if match is not None:
            return match.group('value')
    return None


def _package_blocks(
    lines: list[str],
    marks: list[tuple[int, str]],
) -> list[_PackageBlock]:
    """Return every ``%package`` block."""
    blocks: list[_PackageBlock] = []
    for index, section in marks:
        if section != _BLOCK_SECTION:
            continue
        match = RE_PACKAGE.match(lines[index])
        if match is None:
            continue
        mode, value = _head(match.group('rest'))
        blocks.append(
            _PackageBlock(
                offset=index,
                line=index + 1,
                mode=mode,
                value=value,
            ),
        )
    return blocks


def _entries_of(
    lines: list[str],
    start: int,
    end: int,
) -> list[_Entry]:
    """Return the entries of one ``%files`` section body.

    A comment is dropped, and ``%exclude`` removes a path rather than
    packaging it, so both are skipped entirely. The ``%license`` and
    ``%doc`` directives keep a state for the paths on their line, while the
    remaining modifiers (``%attr``, ``%config``, ``%dir``) are removed
    before the paths are split.
    """
    out: list[_Entry] = []
    for index in range(start, end):
        stripped = lines[index].strip()
        if not stripped or stripped.startswith('#'):
            continue
        if stripped.startswith('%exclude'):
            continue
        directive: str | None = None
        text = stripped
        license_match = RE_LICENSE_DIRECTIVE.match(text)
        if license_match is not None:
            directive = 'license'
            text = text[license_match.end():]
        else:
            doc_match = RE_DOC_DIRECTIVE.match(text)
            if doc_match is not None:
                directive = 'doc'
                text = text[doc_match.end():]
        is_dir = text.lstrip().startswith('%dir')
        text = RE_MODIFIER.sub(' ', text)
        for token in text.split():
            if token.startswith('%') and not token.startswith(('%{', '%!')):
                continue
            out.append(
                _Entry(
                    line=index + 1,
                    token=token,
                    directive=directive,
                    is_dir=is_dir or token.rstrip().endswith('/'),
                ),
            )
    return out


def _files_blocks(
    lines: list[str],
    marks: list[tuple[int, str]],
) -> list[_FilesBlock]:
    """Return every ``%files`` block with the package it belongs to."""
    blocks: list[_FilesBlock] = []
    for position, (index, section) in enumerate(marks):
        if section != '%files':
            continue
        match = RE_FILES.match(lines[index])
        if match is None:
            continue
        mode, value = _head(match.group('rest'))
        if position + 1 < len(marks):
            end = marks[position + 1][0]
        else:
            end = len(lines)
        blocks.append(
            _FilesBlock(
                line=index + 1,
                mode=mode,
                value=value,
                entries=_entries_of(lines, index + 1, end),
            ),
        )
    return blocks


def _conditional_paths(lines: list[str]) -> list[tuple[int, ...]]:
    """Return the conditional branch path in effect on each line."""
    paths: list[tuple[int, ...]] = []
    stack: list[int] = []
    for line in lines:
        if _RE_CONDITIONAL.match(line):
            keyword = _RE_CONDITIONAL_KEYWORD.match(line)
            if keyword is not None:
                name = keyword.group(1)
                if name in _OPEN_CONDITIONALS:
                    stack.append(0)
                elif name in _ELSE_CONDITIONALS:
                    if stack:
                        stack[-1] += 1
                elif name in _CLOSE_CONDITIONALS:
                    if stack:
                        stack.pop()
        paths.append(tuple(stack))
    return paths


def _check_files_present(
    lines: list[str],
    main: str | None,
    packages: list[_PackageBlock],
    files: list[_FilesBlock],
) -> list[str]:
    """F1: every binary package has its own ``%files`` section.

    The main package is exempt because the guidelines allow its section to
    be omitted when the spec intentionally generates no main package. A
    package written inside a conditional branch is exempt too, because a
    missing conditional section is not a violation. A package whose name
    hides behind a macro other than ``%{name}`` is skipped, since the
    ``%files`` header it would match cannot be resolved without expansion.
    """
    present = {
        _canonical(_resolve(main, block.mode, block.value), main)
        for block in files
    }
    paths = _conditional_paths(lines)
    errors: list[str] = []
    for block in packages:
        if block.mode == 'main':
            continue
        name = _canonical(_resolve(main, block.mode, block.value), main)
        if name is None or name in present:
            continue
        if _opaque(name, main) or paths[block.offset]:
            continue
        errors.append(
            f'subpackage {name} (line {block.line}) has no %files section; '
            'every binary package the spec generates must list its files',
        )
    return errors


def _check_duplicates(
    main: str | None,
    files: list[_FilesBlock],
) -> list[str]:
    """F2: a file is not listed twice across the ``%files`` sections.

    Directory entries and globs are skipped: a directory is commonly listed
    by more than one package that owns a file below it, and two globs may
    or may not overlap without the linter expanding them.
    """
    seen: dict[str, int] = {}
    errors: list[str] = []
    for block in files:
        owner = _resolve(main, block.mode, block.value) or '%{name}'
        for entry in block.entries:
            if entry.is_dir or RE_GLOB.search(entry.token) is not None:
                continue
            first = seen.get(entry.token)
            if first is None:
                seen[entry.token] = entry.line
                continue
            errors.append(
                f'file {entry.token} (line {entry.line}) is listed again; '
                f'it already appears on line {first} of the same spec, and '
                f'%files must not repeat a file (package {owner})',
            )
    return errors


def _check_libtool_archive(files: list[_FilesBlock]) -> list[str]:
    """F3: the spec packages no ``.la`` file."""
    errors: list[str] = []
    for block in files:
        for entry in block.entries:
            if not entry.token.endswith('.la'):
                continue
            errors.append(
                f'libtool archive {entry.token} (line {entry.line}) is '
                'packaged; remove the .la file and exclude it from %files',
            )
    return errors


def _check_locale(files: list[_FilesBlock]) -> list[str]:
    """F4: localised files go through ``%find_lang``, not a wildcard."""
    errors: list[str] = []
    for block in files:
        for entry in block.entries:
            if entry.is_dir or RE_LOCALE.match(entry.token) is None:
                continue
            if RE_GLOB.search(entry.token) is not None:
                detail = 'wildcard'
            else:
                detail = 'path'
            errors.append(
                f'locale {detail} {entry.token} (line {entry.line}) is '
                'listed directly in %files; process the translations with '
                '%find_lang in %install and include the generated file list '
                'instead',
            )
    return errors


def _check_license(
    files: list[_FilesBlock],
) -> list[str]:
    """F5: a license text file is marked with ``%license``."""
    errors: list[str] = []
    for block in files:
        for entry in block.entries:
            if entry.directive == 'license' or entry.is_dir:
                continue
            base = entry.token.rstrip('/').rsplit('/', 1)[-1]
            if RE_MACRO.search(base) is not None:
                continue
            if RE_LICENSE_NAME.match(base) is None:
                continue
            errors.append(
                f'license file {entry.token} (line {entry.line}) is not '
                'marked with %license; write "%license '
                f'{entry.token}" so the license text is packaged as such',
            )
    return errors


def _check_spec_files_ext(
    filename: str,
    *,
    check_files_present: bool = True,
    check_duplicates: bool = True,
    check_libtool_archive: bool = True,
    check_locale: bool = True,
    check_license: bool = True,
) -> list[str]:
    """Run the checkpoints of this rule against one spec file."""
    lines, error = _read_lines(filename)
    if error is not None:
        return [error]
    assert lines is not None

    marks = _marks(lines)
    packages = _package_blocks(lines, marks)
    files = _files_blocks(lines, marks)
    main = _main_name(lines, marks)

    errors: list[str] = []
    if check_files_present:
        errors.extend(_check_files_present(lines, main, packages, files))
    if check_duplicates:
        errors.extend(_check_duplicates(main, files))
    if check_libtool_archive:
        errors.extend(_check_libtool_archive(files))
    if check_locale:
        errors.extend(_check_locale(files))
    if check_license:
        errors.extend(_check_license(files))

    return _dedup([f'{filename}: {err}' for err in errors])


def _check_spec_files(filename: str) -> list[str]:
    """Run every checkpoint of this rule against one spec file."""
    return _check_spec_files_ext(filename)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            'Check the %files clauses of an openRuyi spec file: the '
            'presence of a file list for every binary package, duplicate '
            'entries, libtool archives, locale wildcards and license files.'
        ),
    )
    parser.add_argument('filenames', nargs='*', help='spec files to check')
    parser.add_argument(
        '--no-check-files',
        action='store_true',
        help='skip the check that every binary package has a %files section',
    )
    parser.add_argument(
        '--no-check-duplicates',
        action='store_true',
        help='skip the duplicate file check',
    )
    parser.add_argument(
        '--no-check-libtool',
        action='store_true',
        help='skip the check that no .la file is packaged',
    )
    parser.add_argument(
        '--no-check-locale',
        action='store_true',
        help='skip the check that locale files are handled by %find_lang',
    )
    parser.add_argument(
        '--no-check-license',
        action='store_true',
        help='skip the check that a license file is marked with %license',
    )
    args = parser.parse_args(argv)

    ret = 0
    for filename in args.filenames:
        errors = _check_spec_files_ext(
            filename,
            check_files_present=not args.no_check_files,
            check_duplicates=not args.no_check_duplicates,
            check_libtool_archive=not args.no_check_libtool,
            check_locale=not args.no_check_locale,
            check_license=not args.no_check_license,
        )
        if errors:
            ret = 1
            for err in errors:
                print(err)
    return ret


if __name__ == '__main__':
    raise SystemExit(main())
