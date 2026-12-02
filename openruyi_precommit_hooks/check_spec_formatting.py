#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Institute of Software, Chinese Academy of Sciences (ISCAS)  # noqa: E501
# SPDX-License-Identifier: MIT
"""Check that spec fields use the aligned field style.

The openRuyi packaging guidelines present every field with at least two
spaces after the colon. The main ``check-spec-basic-fields`` hook already
owns field order and section separation, so this module checks one
stylistic point only:

* F1: a field with a value has at least two spaces after the colon.

The checkpoint is a style preference, not a defect in the package data.
This module is therefore an optional hook: it is not part of the minimal
configuration.

Only the main preamble and the preamble of a ``%package`` subpackage are
judged. Comments, prose inside ``%description``, and the bodies of the build
and scriptlet sections are ignored, because a colon there is not a field.
A field with no value is skipped: the missing value belongs to the rule that
owns that field.
"""
from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import NamedTuple

RE_FIELD = re.compile(r'^([A-Za-z][A-Za-z0-9_]*)(?:\([^)]*\))?[ \t]*:')

KNOWN_SECTIONS = frozenset({
    '%description', '%prep', '%build', '%install', '%check', '%clean',
    '%files', '%changelog', '%package', '%pre', '%post', '%preun',
    '%postun', '%pretrans', '%posttrans', '%triggerin', '%triggerun',
    '%triggerpostun', '%triggerprein', '%verifyscript',
    '%generate_buildrequires',
})


class _Field(NamedTuple):
    name: str
    line: int
    spaces: int
    value: str


def _section(line: str) -> str | None:
    token = line.split(None, 1)[0] if line.strip() else ''
    return token if token in KNOWN_SECTIONS else None


def _field_of(line: str, number: int) -> _Field | None:
    if not line or line.lstrip().startswith('#'):
        return None
    match = RE_FIELD.match(line)
    if match is None:
        return None
    rest = line[match.end():]
    stripped = rest.lstrip(' \t')
    value = stripped.rstrip()
    if not value:
        return None
    spacing = rest[:len(rest) - len(stripped)]
    return _Field(match.group(1), number, spacing.count(' '), value)


def _blocks(lines: list[str]) -> list[list[_Field]]:
    blocks: list[list[_Field]] = []
    current: list[_Field] = []
    inside_preamble = True
    for number, line in enumerate(lines, 1):
        section = _section(line)
        if section is not None:
            if current:
                blocks.append(current)
                current = []
            inside_preamble = section == '%package'
            continue
        if not inside_preamble:
            continue
        field = _field_of(line, number)
        if field is not None:
            current.append(field)
    if current:
        blocks.append(current)
    return blocks


def _spacing_errors(field: _Field) -> list[str]:
    if field.spaces >= 2:
        return []
    return [
        f'field "{field.name}" (line {field.line}) has fewer than two '
        'spaces after the colon; write at least two spaces',
    ]


def _check_spec_formatting_ext(
    filename: str,
    *,
    check_spacing: bool = True,
) -> list[str]:
    try:
        text = Path(filename).read_text(encoding='utf-8')
    except (OSError, UnicodeError) as exc:
        return [f'{filename}: cannot read file: {exc}']
    lines = text.splitlines()
    errors: list[str] = []
    for block in _blocks(lines):
        if check_spacing:
            for field in block:
                errors.extend(_spacing_errors(field))
    return [f'{filename}: {error}' for error in errors]


def _check_spec_formatting(filename: str) -> list[str]:
    return _check_spec_formatting_ext(filename)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description='Check aligned field style in RPM spec files.',
    )
    parser.add_argument('filenames', nargs='+')
    parser.add_argument(
        '--no-check-spacing', action='store_false', dest='check_spacing',
        help='allow fewer than two spaces after a field colon',
    )
    args = parser.parse_args(argv)
    status = 0
    for filename in args.filenames:
        errors = _check_spec_formatting_ext(
            filename,
            check_spacing=args.check_spacing,
        )
        for error in errors:
            print(error)
        if errors:
            status = 1
    return status


if __name__ == '__main__':
    sys.exit(main())
