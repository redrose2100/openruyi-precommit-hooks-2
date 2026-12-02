"""Enforce the openRuyi standard path and compiler flag rules of a spec.

The packaging guidelines ask packagers to reach a standard file system
location through the RPM path macro rather than through a literal path,
and to compile manually with the RPM compiler flags. The rule checks the
places where a literal path is actionable and static:

* P1 - a ``%files`` entry and an explicit file installation command in
  ``%install`` do not hardcode a standard path.
* P2 - a manual ``gcc``, ``cc``, ``g++`` or ``c++`` command uses the RPM
  compiler or linker flags.

P1 accepts a path that starts with the build root, so
``%{buildroot}/usr/bin/foo`` is still reported after the prefix is
removed. The comparison covers the documented path macros only; an
unknown location such as ``/opt`` or ``/usr/local`` is left alone. The
rule checks explicit file commands rather than every command, so a
``sed`` expression or a compiler invocation that merely mentions a
standard path is not reported.

P2 is opt-in because a spec can feed its flags through a variable that
the static text does not resolve. A compile command (``-c`` or a source
file) must carry ``%{optflags}``; a link command must carry
``%{build_ldflags}``. A command that only reports its version is not a
compile command. The rule does not inspect ``make``, ``%{__cc}`` or a
wrapped compiler, because those commands decide their own flags.

No network access and no ``rpm`` invocation is performed, so the rule
works on a bare checkout. Deliberately out of scope: whether the macro
value is correct in the target build root, whether a path is better
placed under a different macro, and whether the flags reach the
compiler through a shell variable.
"""
from __future__ import annotations

import argparse
import re
import shlex
from collections.abc import Sequence
from typing import NamedTuple


# A section header. Arguments such as "%files -f foo.lang" are ignored.
RE_SECTION = re.compile(r'^%([a-z]\w*)\b')

# A shell command boundary inside one logical spec line.
RE_COMMAND_SEPARATOR = re.compile(r'&&|\|\||;|\|')

# The RPM compiler and linker flag references accepted by P2. The
# conditional form is accepted because it is common in shared macros.
RE_OPTFLAGS = re.compile(r'%\{\??optflags\}')
RE_LDFLAGS = re.compile(r'%\{\??build_ldflags\}')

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

# The sections that P1 and P2 read.
_INSTALL_SECTION = '%install'
_FILES_SECTION = '%files'
_BUILD_SECTION = '%build'

# The build root spellings that may prefix a path inside a command.
_BUILD_ROOTS = (
    '%{buildroot}',
    '${RPM_BUILD_ROOT}',
    '$RPM_BUILD_ROOT',
)

# The standard prefixes and the macro that replaces each one. The list is
# ordered longest first so that "/usr/share/man" wins over "/usr/share"
# and "/usr/share" wins over "/usr". "/usr/local" is not a managed
# distribution location and is excluded before the lookup.
_STANDARD_PATHS: tuple[tuple[str, str], ...] = (
    ('/usr/share/man', '%{_mandir}'),
    ('/usr/share/info', '%{_infodir}'),
    ('/usr/share/doc', '%{_docdir}'),
    ('/usr/share', '%{_datadir}'),
    ('/usr/libexec', '%{_libexecdir}'),
    ('/usr/include', '%{_includedir}'),
    ('/usr/lib64', '%{_libdir}'),
    ('/usr/lib', '%{_libdir}'),
    ('/usr/sbin', '%{_sbindir}'),
    ('/usr/bin', '%{_bindir}'),
    ('/usr', '%{_prefix}'),
    ('/etc', '%{_sysconfdir}'),
    ('/var', '%{_localstatedir}'),
    ('/run', '%{_rundir}'),
)

# Commands that install or create a file or directory. The command name is
# matched literally, including the RPM macro spelling of the common ones.
_FILE_COMMANDS: frozenset[str] = frozenset({
    'cp',
    'install',
    'ln',
    'mkdir',
    'mv',
    'touch',
    '%{__cp}',
    '%{__install}',
    '%{__ln_s}',
    '%{__mkdir}',
    '%{__mv}',
    '%{__touch}',
})

# Shell keywords that may precede the actual command in one segment.
_COMMAND_PREFIXES: frozenset[str] = frozenset({
    '!',
    '{',
    '(',
    'do',
    'else',
    'if',
    'then',
    'time',
    'until',
    'while',
})

# The compilers that P2 reads, and the input suffixes that mark a command
# as a compile or link rather than a version query.
_COMPILERS: frozenset[str] = frozenset({'cc', 'c++', 'g++', 'gcc'})
_COMPILE_SUFFIXES: tuple[str, ...] = (
    '.c',
    '.cc',
    '.cpp',
    '.cxx',
    '.c++',
    '.S',
    '.s',
    '.o',
)


class _PathFinding(NamedTuple):
    """One hardcoded standard path: its line, path and macro."""

    line: int
    path: str
    macro: str


def _read_lines(filename: str) -> tuple[list[str] | None, str | None]:
    """Return the spec's lines, or (None, error) when it cannot be read."""
    try:
        with open(filename, encoding='utf-8') as f:
            return f.read().splitlines(), None
    except UnicodeDecodeError:
        return None, f'{filename}: file is not valid UTF-8'
    except OSError as exc:
        return None, f'{filename}: {exc}'


def _section_of(line: str) -> str | None:
    """Return the known section name on this line, or None."""
    match = RE_SECTION.match(line)
    if match is None:
        return None
    section = '%' + match.group(1)
    if section in KNOWN_SECTIONS:
        return section
    return None


def _logical_lines(lines: list[str]) -> list[tuple[str | None, int, str]]:
    """Return logical lines as (section, 1-based line, text).

    A logical line joins backslash continuations, which is how an
    ``%install`` command can span physical lines. Blank lines and comment
    lines are dropped.
    """
    result: list[tuple[str | None, int, str]] = []
    section: str | None = None
    buffer: str | None = None
    start = 0

    for index, line in enumerate(lines):
        current = _section_of(line)
        if current is not None:
            if buffer is not None:
                result.append((section, start, buffer))
                buffer = None
            section = current
            continue
        text = line.strip()
        if buffer is None:
            if not text or text.startswith('#'):
                continue
            buffer = text
            start = index + 1
        else:
            buffer = f'{buffer} {text}'
        if buffer.endswith('\\'):
            buffer = buffer[:-1].rstrip()
            continue
        result.append((section, start, buffer))
        buffer = None

    if buffer is not None:
        result.append((section, start, buffer))
    return result


def _split_command(text: str) -> list[str]:
    """Split one shell command into words without raising on bad quotes."""
    try:
        return shlex.split(text, posix=True)
    except ValueError:
        return text.split()


def _hardcoded_path(word: str) -> tuple[str, str] | None:
    """Return (path, macro) when a word hardcodes a standard path.

    The build root is removed first, so an install command that writes
    through ``%{buildroot}/usr/bin/foo`` is still reported. A word that
    does not begin with an absolute path after that step is ignored: a
    macro reference, a relative path and an assignment such as
    ``DESTDIR=/usr`` are all left alone.
    """
    value = word.strip().strip('"\'')
    for root in _BUILD_ROOTS:
        if value.startswith(root):
            value = value[len(root):]
            break
    if not value.startswith('/'):
        return None
    if value == '/usr/local' or value.startswith('/usr/local/'):
        return None
    for prefix, macro in _STANDARD_PATHS:
        if value == prefix or value.startswith(f'{prefix}/'):
            return value, macro
    return None


def _files_paths(
    logical: list[tuple[str | None, int, str]],
) -> list[_PathFinding]:
    """Return the hardcoded paths in every ``%files`` entry."""
    found: list[_PathFinding] = []
    for section, line, text in logical:
        if section != _FILES_SECTION:
            continue
        for word in _split_command(text):
            match = _hardcoded_path(word)
            if match is not None:
                found.append(_PathFinding(line, *match))
    return found


def _install_paths(
    logical: list[tuple[str | None, int, str]],
) -> list[_PathFinding]:
    """Return the hardcoded paths in explicit ``%install`` commands."""
    found: list[_PathFinding] = []
    for section, line, text in logical:
        if section != _INSTALL_SECTION:
            continue
        for segment in RE_COMMAND_SEPARATOR.split(text):
            words = _split_command(segment)
            while words and words[0] in _COMMAND_PREFIXES:
                words.pop(0)
            if not words or words[0] not in _FILE_COMMANDS:
                continue
            for word in words[1:]:
                match = _hardcoded_path(word)
                if match is not None:
                    found.append(_PathFinding(line, *match))
    return found


def _is_compile_command(words: list[str]) -> bool:
    """Return whether a compiler invocation compiles or links an input."""
    if '-c' in words:
        return True
    return any(
        word.endswith(_COMPILE_SUFFIXES)
        for word in words[1:]
        if not word.startswith('-')
    )


def _compiler_findings(
    logical: list[tuple[str | None, int, str]],
) -> list[str]:
    """P2: a manual compiler command carries the matching RPM flags."""
    errors: list[str] = []
    seen: set[tuple[int, str]] = set()
    for section, line, text in logical:
        if section not in {_BUILD_SECTION, _INSTALL_SECTION}:
            continue
        for segment in RE_COMMAND_SEPARATOR.split(text):
            words = _split_command(segment)
            while words and words[0] in _COMMAND_PREFIXES:
                words.pop(0)
            if not words or words[0] not in _COMPILERS:
                continue
            if not _is_compile_command(words):
                continue
            compile_only = '-c' in words
            flag = 'optflags' if compile_only else 'build_ldflags'
            pattern = RE_OPTFLAGS if compile_only else RE_LDFLAGS
            if pattern.search(segment) is not None:
                continue
            key = (line, flag)
            if key in seen:
                continue
            seen.add(key)
            errors.append(
                f'manual {words[0]} command (line {line}) does not use '
                f'"%{{{flag}}}"; pass the RPM compiler flags instead of '
                'hardcoding them',
            )
    return errors


def _dedup(errors: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for err in errors:
        if err not in seen:
            seen.add(err)
            out.append(err)
    return out


def _check_spec_path_macros_ext(
    filename: str,
    *,
    check_files: bool = True,
    check_install: bool = True,
    check_compiler: bool = False,
) -> list[str]:
    lines, error = _read_lines(filename)
    if error is not None:
        return [error]
    assert lines is not None

    logical = _logical_lines(lines)
    errors: list[str] = []
    if check_files:
        for finding in _files_paths(logical):
            errors.append(
                f'%files entry (line {finding.line}) hardcodes '
                f'"{finding.path}"; write it with "{finding.macro}"',
            )
    if check_install:
        for finding in _install_paths(logical):
            errors.append(
                f'install command (line {finding.line}) hardcodes '
                f'"{finding.path}"; write it with "{finding.macro}"',
            )
    if check_compiler:
        errors.extend(_compiler_findings(logical))
    return _dedup([f'{filename}: {err}' for err in errors])


def _check_spec_path_macros(filename: str) -> list[str]:
    return _check_spec_path_macros_ext(filename)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description='Check standard path macros and compiler flags in '
                    'openRuyi spec files.',
    )
    parser.add_argument(
        'filenames', nargs='*', help='spec files to check',
    )
    parser.add_argument(
        '--no-check-files',
        action='store_true',
        help='do not report a hardcoded path in %%files',
    )
    parser.add_argument(
        '--no-check-install',
        action='store_true',
        help='do not report a hardcoded path in an %%install command',
    )
    parser.add_argument(
        '--check-compiler',
        action='store_true',
        help='also report a manual compiler command that omits the RPM '
             'compiler or linker flags',
    )
    args = parser.parse_args(argv)

    ret = 0
    for filename in args.filenames:
        errors = _check_spec_path_macros_ext(
            filename,
            check_files=not args.no_check_files,
            check_install=not args.no_check_install,
            check_compiler=args.check_compiler,
        )
        if errors:
            ret = 1
            for err in errors:
                print(err)
    return ret


if __name__ == '__main__':
    raise SystemExit(main())
