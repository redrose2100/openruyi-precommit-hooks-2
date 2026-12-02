# flake8: noqa: E501  -- spec file contents are reproduced verbatim
# SPDX-FileCopyrightText: 2026 Institute of Software, Chinese Academy of Sciences (ISCAS)  # noqa: E501
# SPDX-License-Identifier: MIT
from __future__ import annotations

from pathlib import Path

import pytest

from openruyi_precommit_hooks.check_spec_english_text import (
    _check_spec_english_text_ext,
)
from openruyi_precommit_hooks.check_spec_english_text import main

CJK = '\u4e2d\u6587'

VALID_SPEC = """\
# This package provides the example command.
Name:           example
Version:        1.0
Release:        %autorelease
Summary:        Example package
License:        MulanPSL-2.0

%description
An example package.

%changelog
%autochangelog
"""


def _write(tmp_path: Path, name: str, content: str) -> str:
    path = tmp_path / name
    path.write_text(content, encoding='utf-8')
    return str(path)


def _findings(tmp_path: Path, content: str) -> list[str]:
    path = _write(tmp_path, 'x.spec', content)
    return [
        err.split('x.spec: ', 1)[-1]
        for err in _check_spec_english_text_ext(path)
    ]


# --- baseline ---------------------------------------------------------------


def test_ascii_spec_passes(tmp_path: Path) -> None:
    path = _write(tmp_path, 'ok.spec', VALID_SPEC)
    assert _check_spec_english_text_ext(path) == []


def test_non_cjk_unicode_passes(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        '# This package provides the example command.',
        '# Copyright \u00a9 2024, a na\u00efve example.',
    ).replace(
        'An example package.',
        'An example package with an en dash \u2013 and a na\u00efve name.',
    )
    assert _findings(tmp_path, content) == []


def test_main_returns_zero_on_clean_file(tmp_path: Path) -> None:
    path = _write(tmp_path, 'ok.spec', VALID_SPEC)
    assert main([path]) == 0


def test_main_returns_zero_without_filenames() -> None:
    assert main([]) == 0


# --- E1: comments -----------------------------------------------------------


def test_cjk_in_comment_is_reported(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        '# This package provides the example command.',
        f'# {CJK}',
    )
    findings = _findings(tmp_path, content)
    assert len(findings) == 1, findings
    assert 'comment (line 1) contains CJK characters' in findings[0], findings


def test_indented_comment_is_reported(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        '# This package provides the example command.',
        f'    # {CJK}',
    )
    findings = _findings(tmp_path, content)
    assert len(findings) == 1, findings
    assert 'comment (line 1)' in findings[0], findings


def test_cjk_in_changelog_comment_is_reported(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        '%changelog\n',
        f'%changelog\n# {CJK}\n',
    )
    findings = _findings(tmp_path, content)
    assert len(findings) == 1, findings
    assert 'comment (line 12)' in findings[0], findings


# --- E2: %description -------------------------------------------------------


def test_cjk_in_description_is_reported(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        'An example package.',
        f'An example package. {CJK}',
    )
    findings = _findings(tmp_path, content)
    assert len(findings) == 1, findings
    assert '%description (line 9) contains CJK characters' in findings[0], findings


def test_cjk_in_subpackage_description_is_reported(tmp_path: Path) -> None:
    content = VALID_SPEC + f"""
%package        tools
Summary:        Tools
License:        MulanPSL-2.0

%description    tools
{CJK}
"""
    findings = _findings(tmp_path, content)
    assert len(findings) == 1, findings
    assert '%description (line 19)' in findings[0], findings


def test_multiple_description_lines_are_reported(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        'An example package.',
        f'{CJK}\n{CJK}',
    )
    findings = _findings(tmp_path, content)
    assert len(findings) == 2, findings


@pytest.mark.parametrize(
    'text',
    [
        '\u3053\u3093\u306b\u3061\u306f',  # Hiragana
        '\uc548\ub155',  # Hangul
        '\u3002',  # CJK punctuation
    ],
)
def test_cjk_scripts_are_reported(tmp_path: Path, text: str) -> None:
    content = VALID_SPEC.replace('An example package.', text)
    findings = _findings(tmp_path, content)
    assert len(findings) == 1, findings
    assert 'contains CJK characters' in findings[0], findings


# --- scope ------------------------------------------------------------------


def test_cjk_in_field_value_is_not_checked(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        'Summary:        Example package', f'Summary:        {CJK}',
    )
    assert _findings(tmp_path, content) == []


def test_cjk_in_changelog_prose_is_not_checked(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        '%autochangelog',
        f'%autochangelog {CJK}',
    )
    assert _findings(tmp_path, content) == []


def test_comment_inside_description_is_reported_once(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        'An example package.',
        f'# {CJK}',
    )
    findings = _findings(tmp_path, content)
    assert len(findings) == 1, findings
    assert findings[0].startswith('comment (line 9)'), findings


# --- flags and file errors --------------------------------------------------


def test_comment_check_can_be_disabled(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        '# This package provides the example command.',
        f'# {CJK}',
    )
    path = _write(tmp_path, 'x.spec', content)
    assert _check_spec_english_text_ext(path, check_comments=False) == []


def test_description_check_can_be_disabled(tmp_path: Path) -> None:
    content = VALID_SPEC.replace('An example package.', CJK)
    path = _write(tmp_path, 'x.spec', content)
    assert _check_spec_english_text_ext(path, check_description=False) == []


def test_main_no_check_comments_flag(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    content = VALID_SPEC.replace(
        '# This package provides the example command.',
        f'# {CJK}',
    )
    path = _write(tmp_path, 'x.spec', content)
    assert main(['--no-check-comments', path]) == 0
    assert capsys.readouterr().out == ''


def test_missing_file_is_reported(tmp_path: Path) -> None:
    path = str(tmp_path / 'nope.spec')
    errors = _check_spec_english_text_ext(path)
    assert len(errors) == 1, errors
    assert 'No such file' in errors[0], errors


def test_non_utf8_file_is_reported(tmp_path: Path) -> None:
    path = tmp_path / 'bad.spec'
    path.write_bytes(b'# comment\n\xff\xfe\n')
    errors = _check_spec_english_text_ext(str(path))
    assert len(errors) == 1, errors
    assert 'file is not valid UTF-8' in errors[0], errors
