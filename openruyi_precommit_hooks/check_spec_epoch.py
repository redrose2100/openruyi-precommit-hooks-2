"""Enforce the openRuyi ``Epoch`` clause of a spec file.

The packaging guidelines state the clause in the ``Epoch`` section of the
main guideline and repeat it on the Versioning supplement page:

> ``Epoch`` is normally used to resolve version ambiguity. Because it is
> irreversible, ``Epoch`` should be avoided. When ``Epoch`` is used, the
> spec must explain the reason in a comment in an adjacent position, and
> the later version policy must be sustainable.

Four checkpoints are implemented:

* E1 - the value is a non-negative integer.
* E2 - a comment line sits directly above the ``Epoch`` field.
* E3 - ``Epoch: 0`` is reported, because zero is the default and the field
  only adds an irreversible promise.
* E4 - the value does not decrease across versions, which needs the package
  history rather than its current text, is out of scope.

E1 and E2 are MUST level. RPM accepts only an integer for the field, and the
sentence requires an adjacent comment whenever the field is used. E3 is the
SHOULD-level "use it only to avoid a version problem" arm: a value of zero
does not solve any version problem and can never be removed once released.

The value may be written through a macro; such a value is skipped by E1
because it cannot be resolved on a bare checkout, while E2 still applies.
No network access and no ``rpm`` invocation is performed, so the rule works
on a bare checkout.
"""
from __future__ import annotations

import argparse
import re
from collections.abc import Sequence


# Any top-level "Field: value" line.
RE_FIELD = re.compile(r'^([A-Za-z]\w*)\s*:\s*(.*)$')

# A section header. The closed whitelist keeps macro invocations such as
# "%global" and "%if" from ending the field block.
RE_SECTION = re.compile(r'^%([a-z]\w*)\b')

# A macro reference. A value that holds one cannot be resolved without
# expanding the spec.
RE_MACRO = re.compile(r'%\{[^}]*\}')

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
_FIELD_NAME = 'epoch'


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


def _epoch_fields(lines: list[str]) -> list[tuple[str, int]]:
    """Return ``(value, 0-based offset)`` for every ``Epoch`` field.

    Only a field block is scanned: the main preamble before the first
    section, and the preamble of each ``%package`` block. An ``Epoch:``
    line quoted inside ``%description`` is prose and is never read.
    """
    found: list[tuple[str, int]] = []
    in_fields = True
    for index, line in enumerate(lines):
        section = _is_section(line)
        if section is not None:
            in_fields = section == _BLOCK_SECTION
            continue
        if not in_fields:
            continue
        match = RE_FIELD.match(line)
        if match is None or match.group(1).lower() != _FIELD_NAME:
            continue
        found.append((match.group(2).strip(), index))
    return found


def _check_value(value: str, line: int) -> list[str]:
    """E1: the value is a non-negative integer."""
    if not value:
        return [f'Epoch field (line {line}) is empty; write an integer']
    if RE_MACRO.search(value) is not None:
        return []
    if re.fullmatch(r'\d+', value) is not None:
        return []
    return [
        f'Epoch: {value} (line {line}) is not a non-negative integer; '
        'write a decimal number such as "Epoch: 1"',
    ]


def _check_comment(lines: list[str], offset: int) -> list[str]:
    """E2: a comment line sits directly above the field."""
    if offset >= 1 and lines[offset - 1].lstrip().startswith('#'):
        return []
    return [
        f'Epoch (line {offset + 1}) has no reason comment directly above '
        'it; add one line explaining why the field is needed',
    ]


def _check_zero(value: str, line: int) -> list[str]:
    """E3: ``Epoch: 0`` adds an irreversible field without a reason."""
    if value != '0':
        return []
    return [
        f'Epoch: 0 (line {line}) is the default value; remove the field, '
        'because an epoch can never be removed or decreased once released',
    ]


def _check_spec_epoch_ext(
    filename: str,
    *,
    check_value: bool = True,
    check_comment: bool = True,
    check_zero: bool = True,
) -> list[str]:
    """Run the checkpoints of this rule against one spec file."""
    lines, error = _read_lines(filename)
    if error is not None:
        return [error]
    assert lines is not None

    errors: list[str] = []
    for value, offset in _epoch_fields(lines):
        line = offset + 1
        if check_value:
            errors.extend(_check_value(value, line))
        if check_comment:
            errors.extend(_check_comment(lines, offset))
        if check_zero:
            errors.extend(_check_zero(value, line))

    return _dedup([f'{filename}: {err}' for err in errors])


def _check_spec_epoch(filename: str) -> list[str]:
    """Run every checkpoint of this rule against one spec file."""
    return _check_spec_epoch_ext(filename)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            'Check the Epoch field of an openRuyi spec file: its integer '
            'value, the adjacent reason comment and the pointless zero.'
        ),
    )
    parser.add_argument('filenames', nargs='*', help='spec files to check')
    parser.add_argument(
        '--no-check-value',
        action='store_true',
        help='do not report an Epoch that is not a non-negative integer',
    )
    parser.add_argument(
        '--no-check-comment',
        action='store_true',
        help='do not report an Epoch without a reason comment above it',
    )
    parser.add_argument(
        '--no-check-zero',
        action='store_true',
        help='do not report an explicit Epoch: 0',
    )
    args = parser.parse_args(argv)

    ret = 0
    for filename in args.filenames:
        errors = _check_spec_epoch_ext(
            filename,
            check_value=not args.no_check_value,
            check_comment=not args.no_check_comment,
            check_zero=not args.no_check_zero,
        )
        if errors:
            ret = 1
            for err in errors:
                print(err)
    return ret


if __name__ == '__main__':
    raise SystemExit(main())
