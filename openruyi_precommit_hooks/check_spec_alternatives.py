"""Enforce the openRuyi alternatives mechanism clauses of a spec file.

The packaging guidelines allow a package to manage a conflicting file
through the ``alternatives`` mechanism. When a spec does that, three
requirements follow, and the rule checks each of them:

* A1 - the managed file is installed under a suffixed path, and the
  original path is created with ``touch``.
* A2 - the alternative link is marked ``%ghost`` in ``%files``.
* A3 - the spec declares an ``alternatives`` dependency.

A1 is reported as two findings, because a spec can install a suffixed
target and still forget the ``touch``, or create the link path and still
point the alternative at the original path. The rule only starts when an
``alternatives --install`` or ``update-alternatives --install`` command is
present, so a spec that does not use the mechanism is never reported.

The managed path is compared after normalising the common path macros and
the build root. That keeps ``%{buildroot}%{_bindir}/sendmail`` in an
``%install`` command comparable with ``%{_bindir}/sendmail`` in
``%files``. The normalisation is textual and deliberately small: it does
not invoke ``rpm``, does not expand arbitrary macros, and does not resolve
symlinks. No network access is performed, so the rule works on a bare
checkout.

Deliberately out of scope: whether alternatives is the right mechanism for
the package, whether the priority and slave links are sensible, and
whether the dependency is available in the target repository. Those need
payload or repository knowledge rather than the spec text.
"""
from __future__ import annotations

import argparse
import fnmatch
import re
import shlex
from collections.abc import Sequence
from typing import NamedTuple


# A top-level "Field: value" line. The field may carry a scriptlet suffix,
# as in "Requires(post): alternatives"; the suffix is ignored.
RE_FIELD = re.compile(r'^([A-Za-z]\w*)(?:\([^)]*\))?\s*:\s*(.*)$')

# A section header. Arguments such as "%files -f foo.lang" are ignored.
RE_SECTION = re.compile(r'^%([a-z]\w*)\b')

# The alternatives installation command. Only the installing form matters;
# "--display", "--remove" and friends do not create the managed link.
RE_ALTERNATIVES = re.compile(
    r'(?<![\w-])(?:update-)?alternatives\s+--install\b(.*)',
)

# A dependency on the alternatives implementation.
RE_ALTERNATIVES_REQUIRES = re.compile(
    r'(?<![\w-])(?:update-)?alternatives(?![\w-])',
    re.IGNORECASE,
)

# A %ghost entry. The directive may sit after %attr and other decorations,
# so it is searched for rather than anchored to the start of the line.
RE_GHOST = re.compile(r'%ghost\s+(\S+)')

# A shell command boundary inside one logical spec line.
RE_COMMAND_SEPARATOR = re.compile(r'&&|\|\||;')

# The closed set of real RPM sections, mirroring check-spec-basic-fields.
# Anything else that starts with "%" is a macro invocation and must never
# be mistaken for a section.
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

# The install and files sections that A1 and A2 read.
_INSTALL_SECTION = '%install'
_FILES_SECTION = '%files'
_BLOCK_SECTION = '%package'

# The sections that may run an alternatives command. Restricting the
# search keeps a command shown as prose in %description from starting the
# rule; the mechanism is a scriptlet or install-time action.
_ALTERNATIVES_SECTIONS: frozenset[str] = frozenset({
    '%install',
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
})

# The build root spellings that may prefix a path inside a command.
_BUILD_ROOTS = (
    '%{buildroot}',
    '${RPM_BUILD_ROOT}',
    '$RPM_BUILD_ROOT',
)

# The standard path macros that can appear on either side of a comparison.
# The values follow the x86_64 openRuyi defaults, which is enough for the
# common "same path written two ways" case. An unknown macro is left as is,
# so a spec that uses one still compares consistently.
_PATH_MACROS = (
    ('%{_prefix}', '/usr'),
    ('%{_exec_prefix}', '/usr'),
    ('%{_bindir}', '/usr/bin'),
    ('%{_sbindir}', '/usr/sbin'),
    ('%{_libdir}', '/usr/lib64'),
    ('%{_libexecdir}', '/usr/libexec'),
    ('%{_datadir}', '/usr/share'),
    ('%{_sysconfdir}', '/etc'),
    ('%{_localstatedir}', '/var'),
    ('%{_rundir}', '/run'),
    ('%{_includedir}', '/usr/include'),
    ('%{_mandir}', '/usr/share/man'),
    ('%{_infodir}', '/usr/share/info'),
    ('%{_docdir}', '/usr/share/doc'),
)


class _Alternative(NamedTuple):
    """One installation command: its line, managed link and target."""

    line: int
    link: str
    target: str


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


def _statements(lines: list[str]) -> list[tuple[str | None, int, str]]:
    """Return logical lines as (section, 1-based line, text).

    A logical line joins backslash continuations, which is how a
    multi-line ``alternatives`` invocation appears in a spec. Blank lines
    and comment lines are dropped, and the section at the first physical
    line is the one recorded.
    """
    statements: list[tuple[str | None, int, str]] = []
    section: str | None = None
    buffer: str | None = None
    start = 0

    for index, line in enumerate(lines):
        current = _section_of(line)
        if current is not None:
            if buffer is not None:
                statements.append((section, start, buffer))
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
        statements.append((section, start, buffer))
        buffer = None

    if buffer is not None:
        statements.append((section, start, buffer))
    return statements


def _fields(lines: list[str]) -> list[tuple[str, str, int]]:
    """Return the preamble fields as (name, value, 1-based line).

    Only the main preamble and ``%package`` preambles are read, so a line
    that looks like a field inside ``%description`` prose is not mistaken
    for one. A subpackage preamble is a preamble for the same reason.
    """
    fields: list[tuple[str, str, int]] = []
    section: str | None = None
    for index, line in enumerate(lines):
        current = _section_of(line)
        if current is not None:
            section = current
            continue
        if section is not None and section != _BLOCK_SECTION:
            continue
        if line.lstrip().startswith('#'):
            continue
        match = RE_FIELD.match(line)
        if match is not None:
            fields.append((match.group(1), match.group(2).strip(), index + 1))
    return fields


def _split_command(text: str) -> list[str]:
    """Split one shell command into words without raising on bad quotes."""
    try:
        return shlex.split(text, posix=True)
    except ValueError:
        return text.split()


def _arguments(text: str) -> list[str]:
    """Return the non-option words of a command tail."""
    return [word for word in _split_command(text) if not word.startswith('-')]


def _alternatives(
    statements: list[tuple[str | None, int, str]],
) -> list[_Alternative]:
    """Return every alternatives installation command in the spec."""
    found: list[_Alternative] = []
    for section, line, text in statements:
        if section not in _ALTERNATIVES_SECTIONS:
            continue
        for match in RE_ALTERNATIVES.finditer(text):
            args = _arguments(match.group(1))
            if len(args) < 3:
                continue
            found.append(_Alternative(line, args[0], args[2]))
    return found


def _canonical(path: str) -> str:
    """Normalise a path for comparison across spec sections.

    The build root, the documented path macros and redundant separators
    are removed. The result stays textual so that the check does not need
    the build environment.
    """
    value = path.strip().strip('"\'')
    for root in _BUILD_ROOTS:
        if value.startswith(root):
            value = value[len(root):]
            break
    for macro, replacement in _PATH_MACROS:
        value = value.replace(macro, replacement)
    absolute = value.startswith('/')
    parts: list[str] = []
    for part in value.split('/'):
        if part in ('', '.'):
            continue
        if part == '..':
            if parts:
                parts.pop()
            continue
        parts.append(part)
    joined = '/'.join(parts)
    return f'/{joined}' if absolute else joined


def _touched_paths(
    statements: list[tuple[str | None, int, str]],
) -> set[str]:
    """Return the canonical paths that ``%install`` creates with touch."""
    touched: set[str] = set()
    for section, _line, text in statements:
        if section != _INSTALL_SECTION:
            continue
        for command in RE_COMMAND_SEPARATOR.split(text):
            words = _split_command(command)
            if not words or words[0] not in {'touch', '%{__touch}'}:
                continue
            for word in words[1:]:
                if word.startswith('-'):
                    continue
                touched.add(_canonical(word))
    return touched


def _ghost_paths(lines: list[str]) -> set[str]:
    """Return the canonical paths that ``%files`` marks with ``%ghost``."""
    ghosts: set[str] = set()
    section: str | None = None
    for line in lines:
        current = _section_of(line)
        if current is not None:
            section = current
            continue
        if section != _FILES_SECTION:
            continue
        if line.lstrip().startswith('#'):
            continue
        for match in RE_GHOST.finditer(line):
            path = match.group(1)
            if path.startswith('%dir'):
                continue
            ghosts.add(_canonical(path))
    return ghosts


def _has_alternatives_requires(
    fields: list[tuple[str, str, int]],
) -> bool:
    """Return whether a Requires field names the alternatives package."""
    return any(
        name.lower() == 'requires' and
        RE_ALTERNATIVES_REQUIRES.search(value) is not None
        for name, value, _line in fields
    )


def _check_suffix(
    alternative: _Alternative,
    seen: set[str],
) -> list[str]:
    """A1a: the target is not the link path itself."""
    key = _canonical(alternative.link)
    if key != _canonical(alternative.target) or key in seen:
        return []
    seen.add(key)
    return [
        f'alternatives --install (line {alternative.line}) points '
        f'"{alternative.link}" at the same path; install the variant under '
        f'a suffixed path such as "{alternative.link}.variant"',
    ]


def _check_touch(
    alternative: _Alternative,
    touched: set[str],
    seen: set[str],
) -> list[str]:
    """A1b: ``%install`` creates the original link path with touch."""
    key = _canonical(alternative.link)
    if key in touched or key in seen:
        return []
    seen.add(key)
    return [
        f'alternatives --install (line {alternative.line}) manages '
        f'"{alternative.link}", but %install never runs '
        f'"touch {alternative.link}"; create the original path with touch',
    ]


def _ghost_covers(path: str, ghosts: set[str]) -> bool:
    """Return whether a ``%ghost`` entry names or globs the link path."""
    if path in ghosts:
        return True
    return any(
        fnmatch.fnmatchcase(path, ghost)
        for ghost in ghosts
        if any(char in ghost for char in '*?[')
    )


def _check_ghost(
    alternative: _Alternative,
    ghosts: set[str],
    seen: set[str],
) -> list[str]:
    """A2: ``%files`` marks the link path with ``%ghost``."""
    key = _canonical(alternative.link)
    if _ghost_covers(key, ghosts) or key in seen:
        return []
    seen.add(key)
    return [
        f'alternatives --install (line {alternative.line}) manages '
        f'"{alternative.link}", but %files does not mark it with %ghost; '
        f'add "%ghost {alternative.link}"',
    ]


def _check_requires(
    alternative: _Alternative,
    has_requires: bool,
    reported: list[bool],
) -> list[str]:
    """A3: the spec declares an alternatives dependency."""
    if has_requires or reported:
        return []
    reported.append(True)
    return [
        f'alternatives --install (line {alternative.line}) uses the '
        'alternatives mechanism, but the spec declares no alternatives '
        'Requires; add the dependency on the alternatives implementation',
    ]


def _check_spec_alternatives_ext(
    filename: str,
    *,
    check_suffix: bool = True,
    check_touch: bool = True,
    check_ghost: bool = True,
    check_requires: bool = True,
) -> list[str]:
    lines, error = _read_lines(filename)
    if error is not None:
        return [error]
    assert lines is not None

    statements = _statements(lines)
    alternatives = _alternatives(statements)
    if not alternatives:
        return []

    touched = _touched_paths(statements)
    ghosts = _ghost_paths(lines)
    has_requires = _has_alternatives_requires(_fields(lines))

    errors: list[str] = []
    suffix_seen: set[str] = set()
    touch_seen: set[str] = set()
    ghost_seen: set[str] = set()
    requires_reported: list[bool] = []

    for alternative in alternatives:
        if check_suffix:
            errors.extend(
                _check_suffix(alternative, suffix_seen),
            )
        if check_touch:
            errors.extend(
                _check_touch(alternative, touched, touch_seen),
            )
        if check_ghost:
            errors.extend(
                _check_ghost(alternative, ghosts, ghost_seen),
            )
        if check_requires:
            errors.extend(
                _check_requires(
                    alternative,
                    has_requires,
                    requires_reported,
                ),
            )
    return [f'{filename}: {err}' for err in errors]


def _check_spec_alternatives(filename: str) -> list[str]:
    return _check_spec_alternatives_ext(filename)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description='Check the alternatives mechanism of openRuyi specs.',
    )
    parser.add_argument(
        'filenames', nargs='*', help='spec files to check',
    )
    parser.add_argument(
        '--no-check-suffix',
        action='store_true',
        help='do not report a target that is the managed link path',
    )
    parser.add_argument(
        '--no-check-touch',
        action='store_true',
        help='do not report a missing touch of the managed link path',
    )
    parser.add_argument(
        '--no-check-ghost',
        action='store_true',
        help='do not report a managed link that %%files does not mark '
             'as %%ghost',
    )
    parser.add_argument(
        '--no-check-requires',
        action='store_true',
        help='do not report a missing alternatives Requires',
    )
    args = parser.parse_args(argv)

    ret = 0
    for filename in args.filenames:
        errors = _check_spec_alternatives_ext(
            filename,
            check_suffix=not args.no_check_suffix,
            check_touch=not args.no_check_touch,
            check_ghost=not args.no_check_ghost,
            check_requires=not args.no_check_requires,
        )
        if errors:
            ret = 1
            for err in errors:
                print(err)
    return ret


if __name__ == '__main__':
    raise SystemExit(main())
