# flake8: noqa: E501  -- spec file contents are reproduced verbatim
# SPDX-FileCopyrightText: 2026 Institute of Software, Chinese Academy of Sciences (ISCAS)  # noqa: E501
# SPDX-License-Identifier: MIT
from __future__ import annotations

from pathlib import Path

from openruyi_precommit_hooks.check_spec_epoch import _check_spec_epoch
from openruyi_precommit_hooks.check_spec_epoch import main

VALID_SPEC = """\
Name:           foo
Version:        1.0
Release:        %autorelease
Summary:        Example package
License:        MulanPSL-2.0

%description
An example package.

%files

%changelog
%autochangelog
"""


def _write(tmp_path: Path, name: str, content: str) -> str:
    path = tmp_path / name
    path.write_text(content, encoding='utf-8')
    return str(path)


def _with_epoch(text: str) -> str:
    return VALID_SPEC.replace(
        'Version:        1.0\n',
        f'Version:        1.0\n{text}\n',
    )


def _findings(tmp_path: Path, text: str) -> list[str]:
    path = _write(tmp_path, 'x.spec', _with_epoch(text))
    return [err.split('x.spec: ', 1)[-1] for err in _check_spec_epoch(path)]


# --- baseline ---------------------------------------------------------------


def test_spec_without_epoch_passes(tmp_path: Path) -> None:
    path = _write(tmp_path, 'ok.spec', VALID_SPEC)
    assert _check_spec_epoch(path) == []


def test_epoch_with_reason_passes(tmp_path: Path) -> None:
    assert _findings(
        tmp_path,
        '# Upstream reset its version after 2.0.\nEpoch:          1',
    ) == []


def test_macro_value_is_not_judged(tmp_path: Path) -> None:
    assert _findings(
        tmp_path,
        '# The epoch comes from the build configuration.\nEpoch:          %{pkg_epoch}',
    ) == []


def test_main_returns_zero_on_clean_file(tmp_path: Path) -> None:
    path = _write(tmp_path, 'ok.spec', VALID_SPEC)
    assert main([path]) == 0


def test_main_returns_one_on_violation(tmp_path: Path) -> None:
    path = _write(tmp_path, 'bad.spec', _with_epoch('Epoch:          1'))
    assert main([path]) == 1


def test_main_returns_zero_without_filenames() -> None:
    assert main([]) == 0


# --- E1: value --------------------------------------------------------------


def test_non_integer_value_is_reported(tmp_path: Path) -> None:
    findings = _findings(
        tmp_path,
        '# Needed after the upstream reset.\nEpoch:          1.0',
    )
    assert len(findings) == 1, findings
    assert 'is not a non-negative integer' in findings[0], findings


def test_negative_value_is_reported(tmp_path: Path) -> None:
    findings = _findings(
        tmp_path,
        '# Needed after the upstream reset.\nEpoch:          -1',
    )
    assert len(findings) == 1, findings
    assert 'is not a non-negative integer' in findings[0], findings


def test_empty_value_is_reported(tmp_path: Path) -> None:
    findings = _findings(tmp_path, '# Missing value.\nEpoch:')
    assert len(findings) == 1, findings
    assert 'is empty' in findings[0], findings


# --- E2: reason comment -----------------------------------------------------


def test_missing_reason_comment_is_reported(tmp_path: Path) -> None:
    findings = _findings(tmp_path, 'Epoch:          1')
    assert len(findings) == 1, findings
    assert 'has no reason comment directly above it' in findings[0], findings


def test_blank_line_between_comment_and_field_is_reported(
    tmp_path: Path,
) -> None:
    findings = _findings(
        tmp_path,
        '# Reason.\n\nEpoch:          1',
    )
    assert len(findings) == 1, findings
    assert 'has no reason comment directly above it' in findings[0], findings


# --- E3: zero ---------------------------------------------------------------


def test_zero_epoch_is_reported(tmp_path: Path) -> None:
    findings = _findings(
        tmp_path,
        '# Keep the field for a future reset.\nEpoch:          0',
    )
    assert len(findings) == 1, findings
    assert 'is the default value' in findings[0], findings


# --- scope ------------------------------------------------------------------


def test_epoch_inside_description_is_not_read(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        'An example package.\n',
        'An example package.\nEpoch:          1\n',
    )
    path = _write(tmp_path, 'ok.spec', content)
    assert _check_spec_epoch(path) == []


def test_epoch_in_package_block_is_read(tmp_path: Path) -> None:
    content = VALID_SPEC + """
%package        tools
Summary:        Tools
Epoch:          1

%description    tools
Tools.
"""
    path = _write(tmp_path, 'x.spec', content)
    findings = [
        err.split('x.spec: ', 1)[-1]
        for err in _check_spec_epoch(path)
    ]
    assert any('has no reason comment' in f for f in findings), findings


# --- flags and file errors --------------------------------------------------


def test_comment_check_can_be_disabled(tmp_path: Path) -> None:
    path = _write(tmp_path, 'x.spec', _with_epoch('Epoch:          1'))
    assert main(['--no-check-comment', path]) == 0


def test_zero_check_can_be_disabled(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        'x.spec',
        _with_epoch('# Keep the field.\nEpoch:          0'),
    )
    assert main(['--no-check-zero', path]) == 0


def test_missing_file_is_reported(tmp_path: Path) -> None:
    path = str(tmp_path / 'nope.spec')
    errors = _check_spec_epoch(path)
    assert len(errors) == 1, errors
    assert 'No such file' in errors[0], errors


def test_non_utf8_file_is_reported(tmp_path: Path) -> None:
    path = tmp_path / 'bad.spec'
    path.write_bytes(b'Epoch: 1\n\xff\xfe\n')
    errors = _check_spec_epoch(str(path))
    assert len(errors) == 1, errors
    assert 'file is not valid UTF-8' in errors[0], errors
