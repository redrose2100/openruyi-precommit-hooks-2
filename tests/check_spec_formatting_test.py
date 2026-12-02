# flake8: noqa: E501  -- spec file contents are reproduced verbatim
# SPDX-FileCopyrightText: 2026 Institute of Software, Chinese Academy of Sciences (ISCAS)  # noqa: E501
# SPDX-License-Identifier: MIT
"""Tests for check-spec-formatting."""
from __future__ import annotations

from pathlib import Path

import pytest

from openruyi_precommit_hooks import check_spec_formatting as rule

CHECK = rule._check_spec_formatting
CHECK_EXT = rule._check_spec_formatting_ext


VALID_SPEC = """\
# SPDX-FileCopyrightText: 2025 ISCAS
# SPDX-License-Identifier: MulanPSL-2.0

Name:           demo
Version:        1.0
Release:        %autorelease
Summary:        A demo package
License:        MIT
URL:            https://example.com/demo

%description
A demo package with no colon.

%files
%{_bindir}/demo
"""

SUBPACKAGE_SPEC = """\
Name:           demo
Version:        1.0
Release:        %autorelease
Summary:        A demo package
License:        MIT

%description
A demo package.

%package -n demo-tools
Summary:        Tools
Requires:       demo = %{version}-%{release}

%description -n demo-tools
Tools for demo.
"""


def _write(tmp_path: Path, content: str) -> str:
    path = tmp_path / 'demo.spec'
    path.write_text(content, encoding='utf-8')
    return str(path)


def _messages(tmp_path: Path, content: str) -> list[str]:
    return [
        err.split(': ', 1)[1]
        for err in CHECK(_write(tmp_path, content))
    ]


def _single_error(tmp_path: Path, content: str) -> str:
    messages = _messages(tmp_path, content)
    assert len(messages) == 1, messages
    return messages[0]


# --------------------------------------------------------------------------
# Clean paths.
# --------------------------------------------------------------------------


def test_aligned_spec_passes(tmp_path: Path) -> None:
    assert CHECK(_write(tmp_path, VALID_SPEC)) == []


def test_subpackage_block_is_checked_and_aligned(tmp_path: Path) -> None:
    assert CHECK(_write(tmp_path, SUBPACKAGE_SPEC)) == []


def test_field_values_need_not_share_a_column(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        'License:        MIT', 'License:         MIT',
    )
    assert CHECK(_write(tmp_path, content)) == []


def test_empty_value_is_skipped(tmp_path: Path) -> None:
    content = """\
Name:           demo
Version:
Release:        %autorelease

%description
A demo package.
"""
    assert CHECK(_write(tmp_path, content)) == []


def test_description_prose_is_ignored(tmp_path: Path) -> None:
    content = """\
Name:           demo

%description
Note: this is prose, not a field.

%install
echo "Name: foo"
"""
    assert CHECK(_write(tmp_path, content)) == []


def test_changelog_prose_is_ignored(tmp_path: Path) -> None:
    content = """\
Name:           demo

%changelog
- Something: one space is fine here.
"""
    assert CHECK(_write(tmp_path, content)) == []


def test_option_suffix_field_is_recognised(tmp_path: Path) -> None:
    content = """\
BuildOption(conf):  -DFOO=ON

%description
A demo package.
"""
    assert CHECK(_write(tmp_path, content)) == []


# --------------------------------------------------------------------------
# F1 - at least two spaces after the colon.
# --------------------------------------------------------------------------


def test_one_space_after_colon_is_reported(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        'Summary:        A demo package',
        'Summary: A demo package',
    )
    errors = CHECK_EXT(_write(tmp_path, content))
    assert len(errors) == 1, errors
    assert 'has fewer than two spaces after the colon' in errors[0]
    assert '(line 7)' in errors[0]


def test_zero_spaces_after_colon_is_reported(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        'Summary:        A demo package',
        'Summary:A demo package',
    )
    errors = CHECK_EXT(_write(tmp_path, content))
    assert len(errors) == 1, errors
    assert 'has fewer than two spaces after the colon' in errors[0]


def test_spacing_check_can_be_disabled(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        'Summary:        A demo package',
        'Summary: A demo package',
    )
    assert CHECK_EXT(_write(tmp_path, content), check_spacing=False) == []


# --------------------------------------------------------------------------
# Command line entry point and file errors.
# --------------------------------------------------------------------------


def test_main_returns_zero_for_an_aligned_spec(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    assert rule.main([_write(tmp_path, VALID_SPEC)]) == 0
    assert capsys.readouterr().out == ''


def test_main_reports_a_violation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    content = VALID_SPEC.replace(
        'Summary:        A demo package',
        'Summary: A demo package',
    )
    assert rule.main([_write(tmp_path, content)]) == 1
    assert 'has fewer than two spaces after the colon' in \
        capsys.readouterr().out


def test_missing_file_is_reported(tmp_path: Path) -> None:
    path = tmp_path / 'missing.spec'
    assert rule.main([str(path)]) == 1


def test_invalid_utf8_is_reported(tmp_path: Path) -> None:
    path = tmp_path / 'bad.spec'
    path.write_bytes(b'Name: \xff\n')
    errors = CHECK(str(path))
    assert len(errors) == 1
    assert 'cannot read file' in errors[0]
