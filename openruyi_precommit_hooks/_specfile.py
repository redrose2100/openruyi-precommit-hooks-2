# SPDX-FileCopyrightText: 2026 Institute of Software, Chinese Academy of Sciences (ISCAS)  # noqa: E501
# SPDX-License-Identifier: MIT
"""Shared spec-file parsing primitives used by the rule modules.

The rule modules are independent, but they all read the same file format.
Keeping the reader, the section table and the message de-duplication here
means a change to the file handling reaches every rule at once.
"""
from __future__ import annotations

import re
from collections.abc import Iterable

# A section header. Arguments such as "%files -f foo.lang" are captured in
# the second group; the first group is the lower-case section name.
RE_SECTION = re.compile(r'^%([a-z]\w*)\b(.*)$')

# The closed set of real RPM sections the rules recognise. Bumped only when
# the packaging guidelines add a section the checks must read.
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


def read_lines(filename: str) -> tuple[list[str] | None, str | None]:
    """Return the spec's lines, or (None, error) when it cannot be read."""
    try:
        with open(filename, encoding='utf-8') as f:
            return f.read().splitlines(), None
    except UnicodeDecodeError:
        return None, f'{filename}: file is not valid UTF-8'
    except OSError as exc:
        return None, f'{filename}: {exc}'


def section_of(line: str) -> str | None:
    """Return the known section name on this line, or None."""
    match = RE_SECTION.match(line)
    if match is None:
        return None
    section = '%' + match.group(1)
    if section in KNOWN_SECTIONS:
        return section
    return None


def section_header(line: str) -> tuple[str, str] | None:
    """Return ``(section name, suffix)`` for a known section header."""
    match = RE_SECTION.match(line)
    if match is None:
        return None
    name = '%' + match.group(1)
    if name not in KNOWN_SECTIONS:
        return None
    return name, match.group(2).strip()


def dedup_messages(errors: Iterable[str]) -> list[str]:
    """Drop repeated findings while preserving their order."""
    seen: set[str] = set()
    out: list[str] = []
    for err in errors:
        if err not in seen:
            seen.add(err)
            out.append(err)
    return out
