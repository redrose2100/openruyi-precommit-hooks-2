"""Check spec files against the openRuyi packaging guidelines.

The rule is limited to the "Basic Fields and Sections" and "Minimal
Skeleton Example" sections of the openRuyi Packaging Specification:

* the fields ``Name`` ``Version`` ``Release`` ``Summary`` ``License`` and
  the sections ``%description`` ``%files`` ``%changelog`` must be present
* those sections must appear in that relative order
* sections on the same conditional branch must be separated by a blank line
  (a conditional branch boundary is itself a separator, so sections in
  mutually exclusive branches need no blank line)
* ``%changelog`` must contain ``%autochangelog``
* ``Release`` should use ``%autorelease``
* inside each field block the five core fields should appear in the
  documented order
* a ``%description`` section is not empty, and every subpackage has one;
  a package generated inside a conditional branch and a package whose
  description comes from a section-providing macro are exempt

Only the five core fields are order checked. The documented relative order
of the fourteen optional fields is not enforced here: the repository writes
``Requires`` before ``Provides`` almost everywhere, which the full order
table contradicts, so enforcing it would report 2319 of 6341 specs for a
style migration rather than a per-file defect. The fields around
``Requires`` are covered by ``check-spec-requires`` and the position of
``Patch`` by ``check-spec-patch-patchlist``.

A missing conditional field or conditional section is not a violation.
Sections emitted by a known section-providing macro (such as
``%linux_package_implementation`` for kernel specs) count as present at
the macro invocation's line.
"""
from __future__ import annotations

import argparse
import re
from collections.abc import Sequence
from typing import NamedTuple


# Fields every spec must contain, in the documented relative order. Order is
# enforced on these five only: they are the fields the repository writes in
# the documented order almost without exception, so a break is a real
# per-file defect rather than a pending style migration.
#
# The remaining fourteen optional fields are deliberately not ordered here.
# ``Provides`` dominates the reason: measured against the corpus, the full
# nineteen field order reports 10402 breaks in 2319 of 6341 specs, and
# ``Provides`` alone accounts for 10138 of them, because the repository
# overwhelmingly writes ``Requires`` before ``Provides`` while the
# documented table places ``Provides`` first. The order of the fields around
# ``Requires`` is covered by the sibling rule ``check-spec-requires``, and
# the position of ``Patch`` by ``check-spec-patch-patchlist``.
CORE_FIELD_ORDER: tuple[str, ...] = (
    'Name',
    'Version',
    'Release',
    'Summary',
    'License',
)

# Sections that must exist and be ordered.
REQUIRED_SECTIONS: tuple[str, ...] = (
    '%description',
    '%files',
    '%changelog',
)

# The closed set of RPM sections. Anything else that starts with "%" is a
# macro invocation (%license, %doc, %systemd_post, %autochangelog, ...)
# and must never be mistaken for a section.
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

# Macro invocations that expand into whole RPM sections. ``rpmbuild``
# expands them before the section structure exists, so the sections they
# emit are present in the expanded spec even though the source shows only
# the macro invocation. A spec that relies on such a macro must not be
# reported as missing the sections it provides. The table is a closed set:
# a new macro is added here explicitly, never guessed from a "%" line.
# The tuple keeps the order in which the macro body emits the sections, so
# the injected headers pair with the surrounding literal sections exactly
# as the expanded spec would.
SECTION_MACROS: dict[str, tuple[str, ...]] = {
    # openRuyi kernel packaging macro (openruyi-linux-build/macros.linux):
    # emits the kernel subpackages, their descriptions, scriptlets and
    # their %files blocks.
    '%linux_package_implementation': (
        '%package',
        '%description',
        '%pretrans',
        '%post',
        '%preun',
        '%posttrans',
        '%files',
    ),
}

# Sections that begin a new field block. Only %package does; every other
# section ends the field-collection phase of the file.
_BLOCK_SECTION = '%package'

# The three mandatory sections define the documented relative order.
_ORDERED_SECTIONS: tuple[str, ...] = REQUIRED_SECTIONS

_RE_FIELD = re.compile(r'^([A-Za-z]\w*)\s*:')
_RE_SECTION = re.compile(r'^%([a-z]\w*)\b')
_RE_CONDITIONAL = re.compile(
    r'^%(?:if|ifarch|ifnarch|ifos|ifnos|else|elif|endif|end|global|'
    r'define|bcond|undefine|dnl)\b',
)
# Keyword of a conditional directive, without the leading "%".
_RE_CONDITIONAL_KEYWORD = re.compile(r'^%(\w+)')

# Conditional directives that open a branch.
_OPEN_CONDITIONALS = frozenset(
    {'if', 'ifarch', 'ifnarch', 'ifos', 'ifnos'},
)
# Conditional directives that switch to the next branch of the innermost
# open conditional.
_ELSE_CONDITIONALS = frozenset({'else', 'elif'})
# Conditional directives that close the innermost open conditional.
_CLOSE_CONDITIONALS = frozenset({'endif', 'end'})

_RE_SOURCE_N = re.compile(r'^Source(\d+)$')
_RE_PATCH_N = re.compile(r'^Patch(\d+)$')
_RE_BUILD_OPTION = re.compile(r'^BuildOption\(')
_RE_RELEASE_AUTO = re.compile(r'^%(?:autorelease|\{autorelease\})$')
_RE_CHANGELOG_AUTO = re.compile(
    r'^%(?:autochangelog|\{autochangelog\}|\{\?autochangelog\})$',
)

# A "%package" or "%description" header. The argument text is captured
# verbatim because the package may be named by a suffix ("devel") or by an
# explicit name after "-n".
_RE_PACKAGE_REST = re.compile(r'^%package\b(.*)$')
_RE_DESCRIPTION_REST = re.compile(r'^%description\b(.*)$')

# A macro reference in a resolved package name. A name that still carries
# one after "%{name}" is replaced cannot be compared without expanding it.
_RE_MACRO = re.compile(r'%\{[^}]*\}')


class _DescriptionBlock(NamedTuple):
    """One ``%description`` section and the lines of its body."""

    offset: int
    mode: str
    value: str | None
    body: list[str]


def _package_head(rest: str) -> tuple[str, str | None]:
    """Split a ``%package`` argument list into ``(mode, name)``.

    ``mode`` is ``"n"`` for an explicit name, ``"suffix"`` for a bare
    suffix and ``"main"`` when the header names no package.
    """
    tokens = rest.split()
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token == '-n' and index + 1 < len(tokens):
            return 'n', tokens[index + 1]
        if token == '-l' and index + 1 < len(tokens):
            # A locale qualifier ("%description -l en") names no package.
            index += 2
            continue
        if token.startswith('-'):
            index += 1
            continue
        return 'suffix', token
    return 'main', None


def _resolve_package(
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
    """Replace ``%{name}`` so two headers can be compared."""
    if name is None or main is None:
        return name
    return name.replace('%{name}', main)


def _description_blocks(
    lines: list[str],
    sections: list[tuple[str, int]],
) -> list[_DescriptionBlock]:
    """Return every literal ``%description`` section with its body.

    A section-providing macro emits descriptions that are not visible in
    the source; those are represented by the macro line itself and cannot
    be attributed to a package name, so only a literal header is returned.
    """
    offsets = sorted({index for _, index in sections})
    blocks: list[_DescriptionBlock] = []
    for index, line in enumerate(lines):
        if _is_section(line) != '%description':
            continue
        match = _RE_DESCRIPTION_REST.match(line)
        assert match is not None
        mode, value = _package_head(match.group(1))
        end = next(
            (offset for offset in offsets if offset > index),
            len(lines),
        )
        blocks.append(
            _DescriptionBlock(
                offset=index,
                mode=mode,
                value=value,
                body=lines[index + 1:end],
            ),
        )
    return blocks


def _has_content(body: list[str]) -> bool:
    """Return whether a description body holds a non-comment line."""
    return any(
        line.strip() and not line.lstrip().startswith('#')
        for line in body
    )


def _package_headers(lines: list[str]) -> list[tuple[int, str, str | None]]:
    """Return ``(offset, mode, value)`` for every ``%package`` header."""
    found: list[tuple[int, str, str | None]] = []
    for index, line in enumerate(lines):
        if _is_section(line) != '%package':
            continue
        match = _RE_PACKAGE_REST.match(line)
        if match is None:
            continue
        mode, value = _package_head(match.group(1))
        found.append((index, mode, value))
    return found


def _section_macro_present(lines: list[str]) -> bool:
    """Return whether a macro expands into whole sections."""
    return any(_macro_sections(line) is not None for line in lines)


def _check_descriptions(
    lines: list[str],
    sections: list[tuple[str, int]],
    main: str | None,
) -> list[str]:
    """B7: a ``%description`` is not empty and every subpackage has one.

    The main package is only judged when a description exists, because a
    missing main section is already reported by the missing-section check.
    A subpackage is exempt from the presence check while a section-providing
    macro may generate its description, and while the package itself is
    written inside a conditional branch, because a missing conditional
    section is not a violation.
    """
    blocks = _description_blocks(lines, sections)
    by_name: dict[str | None, list[_DescriptionBlock]] = {}
    for block in blocks:
        name = _canonical(
            _resolve_package(main, block.mode, block.value),
            main,
        )
        by_name.setdefault(name, []).append(block)

    errors: list[str] = []
    main_key = main
    main_blocks = by_name.get(main_key)
    if main_key is not None and main_blocks is not None:
        if not any(_has_content(block.body) for block in main_blocks):
            first = main_blocks[0]
            errors.append(
                f'%description (line {first.offset + 1}) is empty; add a '
                'description of the package',
            )

    macro_present = _section_macro_present(lines)
    paths = _conditional_branch_paths(lines)
    for offset, mode, value in _package_headers(lines):
        if mode == 'main':
            continue
        name = _canonical(_resolve_package(main, mode, value), main)
        if name is None:
            continue
        found = by_name.get(name)
        if found is not None:
            if not any(_has_content(block.body) for block in found):
                first = found[0]
                errors.append(
                    f'%description for subpackage {name} '
                    f'(line {first.offset + 1}) is empty; add a '
                    'description of the subpackage',
                )
            continue
        if (
            macro_present or paths[offset] or
            _RE_MACRO.search(name) is not None
        ):
            continue
        errors.append(
            f'subpackage {name} (line {offset + 1}) has no %description '
            'section; every package the spec generates needs one',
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


def _normalize_field(name: str) -> str:
    """Map numbered and parameterised field names to one canonical name."""
    if _RE_SOURCE_N.match(name):
        return 'Source'
    if _RE_PATCH_N.match(name):
        return 'Patch'
    if _RE_BUILD_OPTION.match(name):
        return 'BuildOption'
    return name


def _is_section(line: str) -> str | None:
    """Return the known section name on this line, or None."""
    match = _RE_SECTION.match(line)
    if match is None:
        return None
    section = '%' + match.group(1)
    if section in KNOWN_SECTIONS:
        return section
    return None


def _macro_sections(line: str) -> tuple[str, ...] | None:
    """Return the sections a macro invocation on this line expands to.

    A known section-providing macro (see ``SECTION_MACROS``) expands into
    whole RPM sections. ``rpmbuild`` expands the macro before the section
    structure exists, so the sections it emits are present in the expanded
    spec even though the source shows only the macro invocation.
    """
    match = _RE_SECTION.match(line)
    if match is None:
        return None
    return SECTION_MACROS.get('%' + match.group(1))


def _blocks_of(
    lines: list[str],
) -> tuple[list[dict[str, int]], list[tuple[str, int]]]:
    """Split the file into field blocks and collect its sections.

    Returns ``(blocks, sections)`` where ``blocks`` is a list of
    ``{field: first_line_index}`` mappings (the main preamble first, then
    one per ``%package``) and ``sections`` is a list of
    ``(section_name, line_index)`` pairs in file order.

    ``blocks[0]`` is always the main preamble, even when it contains no
    fields; empty ``%package`` blocks are dropped so that the subpackage
    block numbers stay contiguous.
    """
    blocks: list[dict[str, int]] = []
    sections: list[tuple[str, int]] = []
    current: dict[str, int] = {}
    ended = False

    for index, line in enumerate(lines):
        section = _is_section(line)
        macro_sections = _macro_sections(line)
        if section is not None or macro_sections is not None:
            if section is not None:
                sections.append((section, index))
            if macro_sections is not None:
                # The macro expands into whole sections at this line, in
                # the order the macro body emits them.
                sections.extend((name, index) for name in macro_sections)
            if section == _BLOCK_SECTION:
                # A %package section opens a fresh field block.
                blocks.append(current)
                current = {}
                ended = False
                continue
            if not ended:
                blocks.append(current)
                current = {}
                ended = True
            continue
        if ended:
            continue
        if _RE_CONDITIONAL.match(line) or line.lstrip().startswith('#'):
            continue
        match = _RE_FIELD.match(line)
        if match is not None:
            name = _normalize_field(match.group(1))
            current.setdefault(name, index)

    blocks.append(current)
    # Keep the main preamble (blocks[0]) even when empty so that its index
    # and the subpackage block numbers stay meaningful.
    return [blocks[0]] + [block for block in blocks[1:] if block], sections


def _all_fields(blocks: list[dict[str, int]]) -> set[str]:
    names: set[str] = set()
    for block in blocks:
        names.update(block)
    return names


def _check_missing_fields(blocks: list[dict[str, int]]) -> list[str]:
    present = _all_fields(blocks)
    return [
        f'missing required field "{name}"'
        for name in CORE_FIELD_ORDER
        if name not in present
    ]


def _check_missing_sections(
    sections: list[tuple[str, int]],
) -> list[str]:
    present = {name for name, _ in sections}
    return [
        f'missing required section "{name}"'
        for name in REQUIRED_SECTIONS
        if name not in present
    ]


def _check_section_order(
    sections: list[tuple[str, int]],
) -> list[str]:
    first: dict[str, int] = {}
    for name, index in sections:
        first.setdefault(name, index)
    for previous, following in zip(
        _ORDERED_SECTIONS, _ORDERED_SECTIONS[1:],
    ):
        if previous in first and following in first:
            if first[previous] > first[following]:
                return [
                    f'section "{previous}" (line {first[previous] + 1}) '
                    f'must appear before "{following}" '
                    f'(line {first[following] + 1})',
                ]
    return []


def _has_blank_separator(
    lines: list[str], prev_line: int, line: int,
) -> bool:
    """Report whether a blank line separates the two section headers.

    Comment lines and conditional directives are skipped: a comment placed
    directly above a section reads as part of that section's header, which
    is the dominant style in the repository.
    """
    for index in range(line - 1, prev_line, -1):
        text = lines[index]
        if not text.strip():
            return True
        if (
            _RE_CONDITIONAL.match(text) or
            _macro_sections(text) is not None or
            text.lstrip().startswith('#')
        ):
            continue
        return False
    return False


def _conditional_branch_paths(lines: list[str]) -> list[tuple[int, ...]]:
    """Return the conditional branch path in effect on each line.

    The path is the list of branch numbers of the conditionals that are
    open on that line: the first branch of a conditional is 0, the branch
    after a ``%else`` is 1, and so on. Two lines on different paths belong
    to mutually exclusive branches, so ``rpmbuild`` can never emit them as
    adjacent lines of the expanded spec.
    """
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


def _check_section_blank_lines(
    lines: list[str], sections: list[tuple[str, int]],
) -> list[str]:
    """Adjacent differently named sections need a blank line between them.

    Two sections that live in mutually exclusive conditional branches are
    never adjacent in the expanded spec, so they are treated as separated: a
    conditional boundary is at least as strong a separator as a blank line.
    """
    paths = _conditional_branch_paths(lines)
    errors: list[str] = []
    for (prev_name, prev_line), (name, line) in zip(
        sections, sections[1:],
    ):
        if prev_line == line:
            # Both headers come from the same macro invocation line and
            # cannot be separated in the source.
            continue
        if name == prev_name:
            # Consecutive blocks of the same section are normal, e.g. the
            # %files sections of several subpackages.
            continue
        if paths[prev_line] != paths[line]:
            # The sections belong to different conditional branches.
            continue
        if _has_blank_separator(lines, prev_line, line):
            continue
        errors.append(
            f'section "{name}" (line {line + 1}) must be separated '
            f'from "{prev_name}" (line {prev_line + 1}) by a blank line',
        )
    return errors


def _check_changelog(
    lines: list[str], sections: list[tuple[str, int]],
) -> list[str]:
    index = None
    for name, line_index in sections:
        if name == '%changelog':
            index = line_index
            break
    if index is None:
        return []
    for line in lines[index + 1:]:
        if not line.strip():
            continue
        if _RE_CHANGELOG_AUTO.match(line.strip()):
            return []
        return [
            f'%changelog (line {index + 1}) must contain '
            f'"%autochangelog", found "{line.strip()}"',
        ]
    return ['%changelog must contain "%autochangelog"']


def _check_field_order(blocks: list[dict[str, int]]) -> list[str]:
    """Core fields must keep their relative order inside each block."""
    order = {name: i for i, name in enumerate(CORE_FIELD_ORDER)}
    errors: list[str] = []
    for block_index, block in enumerate(blocks):
        present = [name for name in block if name in order]
        present.sort(key=lambda name: block[name])
        for previous, following in zip(present, present[1:]):
            if order[previous] > order[following]:
                if block_index == 0:
                    where = 'main block'
                else:
                    where = f'field block {block_index}'
                errors.append(
                    f'field "{following}" (line {block[following] + 1}) '
                    f'must appear before "{previous}" '
                    f'(line {block[previous] + 1}) in the {where}',
                )
    return errors


def _check_release(
    blocks: list[dict[str, int]], lines: list[str],
) -> list[str]:
    if not blocks:
        return []
    index = blocks[0].get('Release')
    if index is None:
        return []
    value = lines[index].split(':', 1)[1].strip()
    if _RE_RELEASE_AUTO.match(value):
        return []
    return [
        f'Release (line {index + 1}) should use "%autorelease", '
        f'found "{value}"',
    ]


def _name_value(
    lines: list[str], blocks: list[dict[str, int]],
) -> str | None:
    """Return the main package name, or None when the field is absent."""
    if not blocks:
        return None
    index = blocks[0].get('Name')
    if index is None:
        return None
    return lines[index].split(':', 1)[1].strip()


def _check_spec_basic_fields_ext(
    filename: str,
    *,
    check_description: bool = True,
) -> list[str]:
    try:
        with open(filename, encoding='utf-8') as f:
            lines = f.read().splitlines()
    except UnicodeDecodeError:
        return [f'{filename}: file is not valid UTF-8']
    except OSError as exc:
        return [f'{filename}: {exc}']

    blocks, sections = _blocks_of(lines)

    errors: list[str] = []
    errors.extend(_check_missing_fields(blocks))
    errors.extend(_check_missing_sections(sections))
    errors.extend(_check_section_order(sections))
    errors.extend(_check_section_blank_lines(lines, sections))
    errors.extend(_check_changelog(lines, sections))
    errors.extend(_check_field_order(blocks))
    errors.extend(_check_release(blocks, lines))
    if check_description:
        errors.extend(
            _check_descriptions(lines, sections, _name_value(lines, blocks)),
        )

    return _dedup([f'{filename}: {err}' for err in errors])


def _check_spec_basic_fields(filename: str) -> list[str]:
    return _check_spec_basic_fields_ext(filename)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('filenames', nargs='*', help='spec files to check')
    parser.add_argument(
        '--no-check-description',
        action='store_true',
        help='do not report an empty description or a subpackage without one',
    )
    args = parser.parse_args(argv)

    retv = 0
    for filename in args.filenames:
        for err in _check_spec_basic_fields_ext(
            filename,
            check_description=not args.no_check_description,
        ):
            print(err)
            retv = 1
    return retv


if __name__ == '__main__':
    raise SystemExit(main())
