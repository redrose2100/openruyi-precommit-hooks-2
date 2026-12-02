# flake8: noqa: E501  -- spec file contents are reproduced verbatim
# SPDX-FileCopyrightText: 2026 Institute of Software, Chinese Academy of Sciences (ISCAS)  # noqa: E501
# SPDX-License-Identifier: MIT
from __future__ import annotations

from pathlib import Path

import pytest

from openruyi_precommit_hooks.check_spec_alternatives import (
    _check_spec_alternatives_ext,
)
from openruyi_precommit_hooks.check_spec_alternatives import main

VALID_SPEC = """\
Name:           foo
Version:        1.0
Release:        %autorelease
Summary:        Example package
License:        MulanPSL-2.0
Requires:       alternatives

%description
An example package.

%install
install -Dm755 sendmail %{buildroot}%{_bindir}/sendmail.postfix
touch %{buildroot}%{_bindir}/sendmail

%files
%{_bindir}/sendmail.postfix
%ghost %{_bindir}/sendmail

%post
alternatives --install %{_bindir}/sendmail mta %{_bindir}/sendmail.postfix 30

%changelog
"""

ALTERNATIVES_LINE = (
    'alternatives --install %{_bindir}/sendmail mta '
    '%{_bindir}/sendmail.postfix 30'
)
TOUCH_LINE = 'touch %{buildroot}%{_bindir}/sendmail'
GHOST_LINE = '%ghost %{_bindir}/sendmail'
REQUIRES_LINE = 'Requires:       alternatives'


def _write(tmp_path: Path, name: str, content: str) -> str:
    path = tmp_path / name
    path.write_text(content, encoding='utf-8')
    return str(path)


def _findings(tmp_path: Path, content: str) -> list[str]:
    path = _write(tmp_path, 'x.spec', content)
    return [
        err.split('x.spec: ', 1)[-1]
        for err in _check_spec_alternatives_ext(path)
    ]


def _drop(content: str, line: str) -> str:
    return content.replace(f'{line}\n', '')


# --- baseline ---------------------------------------------------------------


def test_complete_alternatives_spec_passes(tmp_path: Path) -> None:
    path = _write(tmp_path, 'ok.spec', VALID_SPEC)
    assert _check_spec_alternatives_ext(path) == []


def test_spec_without_alternatives_passes(tmp_path: Path) -> None:
    content = _drop(VALID_SPEC, ALTERNATIVES_LINE)
    content = _drop(content, TOUCH_LINE)
    content = _drop(content, GHOST_LINE)
    content = _drop(content, REQUIRES_LINE)
    assert _findings(tmp_path, content) == []


def test_update_alternatives_is_recognised(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        'alternatives --install',
        'update-alternatives --install',
    )
    assert _findings(tmp_path, content) == []


def test_main_returns_zero_on_clean_file(tmp_path: Path) -> None:
    path = _write(tmp_path, 'ok.spec', VALID_SPEC)
    assert main([path]) == 0


def test_main_returns_one_on_violation(tmp_path: Path) -> None:
    path = _write(tmp_path, 'bad.spec', _drop(VALID_SPEC, TOUCH_LINE))
    assert main([path]) == 1


def test_main_returns_zero_without_filenames() -> None:
    assert main([]) == 0


# --- A1a: suffixed target ---------------------------------------------------


def test_target_equal_to_link_is_reported(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        '%{_bindir}/sendmail.postfix 30',
        '%{_bindir}/sendmail 30',
    )
    findings = _findings(tmp_path, content)
    assert len(findings) == 1, findings
    assert 'points' in findings[0], findings
    assert 'suffixed path' in findings[0], findings


# --- A1b: touch -------------------------------------------------------------


def test_missing_touch_is_reported(tmp_path: Path) -> None:
    findings = _findings(tmp_path, _drop(VALID_SPEC, TOUCH_LINE))
    assert len(findings) == 1, findings
    assert 'never runs "touch %{_bindir}/sendmail"' in findings[0], findings


def test_touch_with_flags_passes(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        TOUCH_LINE,
        'touch -c %{buildroot}%{_bindir}/sendmail',
    )
    assert _findings(tmp_path, content) == []


def test_rpm_build_root_variable_is_normalised(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        TOUCH_LINE,
        'touch ${RPM_BUILD_ROOT}%{_bindir}/sendmail',
    )
    assert _findings(tmp_path, content) == []


def test_touch_in_another_section_is_not_accepted(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        TOUCH_LINE + '\n',
        '',
    ).replace(
        '%post\n',
        '%post\ntouch %{buildroot}%{_bindir}/sendmail\n',
    )
    findings = _findings(tmp_path, content)
    assert any('never runs "touch' in f for f in findings), findings


# --- A2: ghost --------------------------------------------------------------


def test_missing_ghost_is_reported(tmp_path: Path) -> None:
    findings = _findings(tmp_path, _drop(VALID_SPEC, GHOST_LINE))
    assert len(findings) == 1, findings
    assert 'does not mark it with %ghost' in findings[0], findings


def test_plain_files_entry_is_not_ghost(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(GHOST_LINE, '%{_bindir}/sendmail')
    findings = _findings(tmp_path, content)
    assert len(findings) == 1, findings
    assert 'does not mark it with %ghost' in findings[0], findings


def test_ghost_outside_files_is_not_accepted(tmp_path: Path) -> None:
    content = _drop(VALID_SPEC, GHOST_LINE).replace(
        'An example package.',
        'An example package that mentions %ghost %{_bindir}/sendmail.',
    )
    findings = _findings(tmp_path, content)
    assert len(findings) == 1, findings
    assert 'does not mark it with %ghost' in findings[0], findings


def test_ghost_glob_covers_the_link(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        GHOST_LINE,
        '%ghost %{_bindir}/sendmail*',
    )
    assert _findings(tmp_path, content) == []


# --- A3: Requires -----------------------------------------------------------


def test_missing_requires_is_reported(tmp_path: Path) -> None:
    findings = _findings(tmp_path, _drop(VALID_SPEC, REQUIRES_LINE))
    assert len(findings) == 1, findings
    assert 'declares no alternatives Requires' in findings[0], findings


def test_versioned_requires_passes(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        REQUIRES_LINE,
        'Requires:       alternatives >= 1.19',
    )
    assert _findings(tmp_path, content) == []


# --- parsing and scope ------------------------------------------------------


def test_multiline_command_is_joined(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        ALTERNATIVES_LINE,
        'alternatives --install \\\n'
        '    %{_bindir}/sendmail mta \\\n'
        '    %{_bindir}/sendmail.postfix 30',
    )
    assert _findings(tmp_path, content) == []


def test_commented_command_does_not_trigger(tmp_path: Path) -> None:
    content = _drop(VALID_SPEC, ALTERNATIVES_LINE)
    content = _drop(content, TOUCH_LINE)
    content = _drop(content, GHOST_LINE)
    content = _drop(content, REQUIRES_LINE)
    content = content.replace(
        '%post\n',
        '%post\n# ' + ALTERNATIVES_LINE + '\n',
    )
    assert _findings(tmp_path, content) == []


def test_command_in_description_does_not_trigger(tmp_path: Path) -> None:
    content = _drop(VALID_SPEC, ALTERNATIVES_LINE)
    content = _drop(content, TOUCH_LINE)
    content = _drop(content, GHOST_LINE)
    content = _drop(content, REQUIRES_LINE)
    content = content.replace(
        'An example package.',
        f'An example package that runs {ALTERNATIVES_LINE}.',
    )
    assert _findings(tmp_path, content) == []


def test_duplicate_commands_report_once(tmp_path: Path) -> None:
    content = _drop(VALID_SPEC, TOUCH_LINE).replace(
        ALTERNATIVES_LINE,
        f'{ALTERNATIVES_LINE}\n{ALTERNATIVES_LINE}',
    )
    findings = _findings(tmp_path, content)
    assert len(findings) == 1, findings
    assert 'never runs "touch' in findings[0], findings


# --- flags ------------------------------------------------------------------


def test_suffix_check_can_be_disabled(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        '%{_bindir}/sendmail.postfix 30',
        '%{_bindir}/sendmail 30',
    )
    path = _write(tmp_path, 'x.spec', content)
    assert _check_spec_alternatives_ext(path, check_suffix=False) == []


def test_touch_check_can_be_disabled(tmp_path: Path) -> None:
    path = _write(tmp_path, 'x.spec', _drop(VALID_SPEC, TOUCH_LINE))
    assert _check_spec_alternatives_ext(path, check_touch=False) == []


def test_ghost_check_can_be_disabled(tmp_path: Path) -> None:
    path = _write(tmp_path, 'x.spec', _drop(VALID_SPEC, GHOST_LINE))
    assert _check_spec_alternatives_ext(path, check_ghost=False) == []


def test_requires_check_can_be_disabled(tmp_path: Path) -> None:
    path = _write(tmp_path, 'x.spec', _drop(VALID_SPEC, REQUIRES_LINE))
    assert _check_spec_alternatives_ext(path, check_requires=False) == []


def test_main_no_check_flags(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    content = _drop(VALID_SPEC, TOUCH_LINE)
    path = _write(tmp_path, 'x.spec', content)
    assert main(['--no-check-touch', path]) == 0
    assert capsys.readouterr().out == ''


# --- file errors ------------------------------------------------------------


def test_missing_file_is_reported(tmp_path: Path) -> None:
    path = str(tmp_path / 'nope.spec')
    errors = _check_spec_alternatives_ext(path)
    assert len(errors) == 1, errors
    assert 'No such file' in errors[0], errors


def test_non_utf8_file_is_reported(tmp_path: Path) -> None:
    path = tmp_path / 'bad.spec'
    path.write_bytes(b'alternatives --install /usr/bin/x x /x 1\n\xff\xfe\n')
    errors = _check_spec_alternatives_ext(str(path))
    assert len(errors) == 1, errors
    assert 'file is not valid UTF-8' in errors[0], errors
