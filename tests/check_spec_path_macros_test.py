# flake8: noqa: E501  -- spec file contents are reproduced verbatim
# SPDX-FileCopyrightText: 2026 Institute of Software, Chinese Academy of Sciences (ISCAS)  # noqa: E501
# SPDX-License-Identifier: MIT
from __future__ import annotations

from pathlib import Path

import pytest

from openruyi_precommit_hooks.check_spec_path_macros import _check_spec_path_macros
from openruyi_precommit_hooks.check_spec_path_macros import _check_spec_path_macros_ext
from openruyi_precommit_hooks.check_spec_path_macros import main

VALID_SPEC = """\
Name:           example
Version:        1.0
Release:        %autorelease
Summary:        Example package
License:        MulanPSL-2.0

%description
An example package that installs into /usr/share/example.

%install
install -Dm755 example %{buildroot}%{_bindir}/example
install -d %{buildroot}%{_datadir}/example

%files
%{_bindir}/example
%{_datadir}/example

%changelog
"""

FILES_LINE = '%{_bindir}/example'
INSTALL_LINE = 'install -Dm755 example %{buildroot}%{_bindir}/example'


def _write(tmp_path: Path, name: str, content: str) -> str:
    path = tmp_path / name
    path.write_text(content, encoding='utf-8')
    return str(path)


def _findings(tmp_path: Path, content: str) -> list[str]:
    path = _write(tmp_path, 'x.spec', content)
    return [
        err.split('x.spec: ', 1)[-1]
        for err in _check_spec_path_macros_ext(path)
    ]


def _with_build(content: str, command: str) -> str:
    return content.replace(
        '%install\n',
        f'%build\n{command}\n\n%install\n',
        1,
    )


def _use_files_entry(content: str, entry: str) -> str:
    return content.replace(
        f'\n{FILES_LINE}\n',
        f'\n{entry}\n',
        1,
    )


# --- baseline ---------------------------------------------------------------


def test_spec_with_macros_passes(tmp_path: Path) -> None:
    path = _write(tmp_path, 'ok.spec', VALID_SPEC)
    assert _check_spec_path_macros_ext(path) == []


def test_description_path_is_ignored(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        'An example package that installs into /usr/share/example.',
        'An example package that installs into /usr/share/example or '
        '/etc/example.',
    )
    assert _findings(tmp_path, content) == []


def test_main_returns_zero_on_clean_file(tmp_path: Path) -> None:
    path = _write(tmp_path, 'ok.spec', VALID_SPEC)
    assert main([path]) == 0


def test_main_returns_zero_without_filenames() -> None:
    assert main([]) == 0


# --- P1: %files -------------------------------------------------------------


def test_hardcoded_files_path_is_reported(tmp_path: Path) -> None:
    content = _use_files_entry(VALID_SPEC, '/usr/bin/example')
    findings = _findings(tmp_path, content)
    assert len(findings) == 1, findings
    assert 'hardcodes "/usr/bin/example"' in findings[0], findings
    assert 'write it with "%{_bindir}"' in findings[0], findings


def test_decorated_files_entry_is_reported(tmp_path: Path) -> None:
    content = _use_files_entry(
        VALID_SPEC,
        '%attr(0755,root,root) /usr/bin/example',
    )
    findings = _findings(tmp_path, content)
    assert len(findings) == 1, findings
    assert '/usr/bin/example' in findings[0], findings


def test_buildroot_prefixed_files_path_is_reported(tmp_path: Path) -> None:
    content = _use_files_entry(
        VALID_SPEC,
        '%{buildroot}/usr/share/example',
    )
    findings = _findings(tmp_path, content)
    assert len(findings) == 1, findings
    assert 'write it with "%{_datadir}"' in findings[0], findings


def test_files_path_in_subpackage_is_reported(tmp_path: Path) -> None:
    content = VALID_SPEC + """
%package        tools
Summary:        Tools

%files          tools
/usr/bin/tool
"""
    findings = _findings(tmp_path, content)
    assert len(findings) == 1, findings
    assert '/usr/bin/tool' in findings[0], findings


# --- P1: %install -----------------------------------------------------------


def test_hardcoded_install_path_is_reported(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        INSTALL_LINE,
        'install -Dm755 example %{buildroot}/usr/bin/example',
    )
    findings = _findings(tmp_path, content)
    assert len(findings) == 1, findings
    assert 'install command' in findings[0], findings
    assert '"/usr/bin/example"' in findings[0], findings


def test_mkdir_command_is_reported(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        INSTALL_LINE,
        'mkdir -p /usr/share/example',
    )
    findings = _findings(tmp_path, content)
    assert len(findings) == 1, findings
    assert 'install command' in findings[0], findings


def test_command_after_then_is_reported(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        INSTALL_LINE,
        'if [ -d example ]; then install -d /usr/share/example; fi',
    )
    findings = _findings(tmp_path, content)
    assert len(findings) == 1, findings
    assert '"/usr/share/example"' in findings[0], findings


def test_multiple_paths_on_one_line_are_reported(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        INSTALL_LINE,
        'install -Dm755 example %{buildroot}/usr/bin/example '
        '%{buildroot}/usr/share/example',
    )
    findings = _findings(tmp_path, content)
    assert len(findings) == 2, findings


def test_install_path_in_other_section_is_ignored(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        '%changelog\n',
        '%post\nmkdir -p /var/lib/example\n\n%changelog\n',
    )
    assert _findings(tmp_path, content) == []


def test_commented_install_command_is_ignored(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        INSTALL_LINE,
        '# install -d /usr/share/example',
    )
    assert _findings(tmp_path, content) == []


def test_unknown_and_relative_paths_are_ignored(tmp_path: Path) -> None:
    content = _use_files_entry(
        VALID_SPEC,
        '/opt/example\n/usr/local/share/example\nshare/example',
    ).replace(
        INSTALL_LINE,
        'install -d /opt/example /usr/local/share/example',
    )
    assert _findings(tmp_path, content) == []


# --- P2: compiler flags -----------------------------------------------------


def test_compiler_check_is_off_by_default(tmp_path: Path) -> None:
    content = _with_build(VALID_SPEC, 'gcc -O2 -c example.c')
    path = _write(tmp_path, 'x.spec', content)
    assert _check_spec_path_macros_ext(path) == []


def test_compile_without_optflags_is_reported(tmp_path: Path) -> None:
    content = _with_build(VALID_SPEC, 'gcc -O2 -c example.c')
    path = _write(tmp_path, 'x.spec', content)
    findings = [
        err.split('x.spec: ', 1)[-1]
        for err in _check_spec_path_macros_ext(path, check_compiler=True)
    ]
    assert len(findings) == 1, findings
    assert 'does not use "%{optflags}"' in findings[0], findings


def test_link_without_build_ldflags_is_reported(tmp_path: Path) -> None:
    content = _with_build(VALID_SPEC, 'gcc -O2 -o example example.c')
    path = _write(tmp_path, 'x.spec', content)
    findings = [
        err.split('x.spec: ', 1)[-1]
        for err in _check_spec_path_macros_ext(path, check_compiler=True)
    ]
    assert len(findings) == 1, findings
    assert 'does not use "%{build_ldflags}"' in findings[0], findings


def test_compile_with_optflags_passes(tmp_path: Path) -> None:
    content = _with_build(VALID_SPEC, 'gcc %{optflags} -c example.c')
    path = _write(tmp_path, 'x.spec', content)
    assert _check_spec_path_macros_ext(path, check_compiler=True) == []


def test_link_with_build_ldflags_passes(tmp_path: Path) -> None:
    content = _with_build(
        VALID_SPEC,
        'gcc %{optflags} %{build_ldflags} -o example example.c',
    )
    path = _write(tmp_path, 'x.spec', content)
    assert _check_spec_path_macros_ext(path, check_compiler=True) == []


def test_version_query_is_not_a_compile(tmp_path: Path) -> None:
    content = _with_build(VALID_SPEC, 'gcc --version')
    path = _write(tmp_path, 'x.spec', content)
    assert _check_spec_path_macros_ext(path, check_compiler=True) == []


def test_make_is_not_a_manual_compiler(tmp_path: Path) -> None:
    content = _with_build(VALID_SPEC, 'make CFLAGS=-O2')
    path = _write(tmp_path, 'x.spec', content)
    assert _check_spec_path_macros_ext(path, check_compiler=True) == []


# --- flags ------------------------------------------------------------------


def test_files_check_can_be_disabled(tmp_path: Path) -> None:
    content = _use_files_entry(VALID_SPEC, '/usr/bin/example')
    path = _write(tmp_path, 'x.spec', content)
    assert _check_spec_path_macros_ext(path, check_files=False) == []


def test_install_check_can_be_disabled(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(INSTALL_LINE, 'mkdir -p /usr/share/example')
    path = _write(tmp_path, 'x.spec', content)
    assert _check_spec_path_macros_ext(path, check_install=False) == []


def test_main_no_check_files_flag(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    content = _use_files_entry(VALID_SPEC, '/usr/bin/example')
    path = _write(tmp_path, 'x.spec', content)
    assert main(['--no-check-files', path]) == 0
    assert capsys.readouterr().out == ''


def test_main_check_compiler_flag(tmp_path: Path) -> None:
    content = _with_build(VALID_SPEC, 'gcc -O2 -c example.c')
    path = _write(tmp_path, 'x.spec', content)
    assert main([path]) == 0
    assert main(['--check-compiler', path]) == 1


# --- file errors ------------------------------------------------------------


def test_missing_file_is_reported(tmp_path: Path) -> None:
    path = str(tmp_path / 'nope.spec')
    errors = _check_spec_path_macros_ext(path)
    assert len(errors) == 1, errors
    assert 'No such file' in errors[0], errors


def test_non_utf8_file_is_reported(tmp_path: Path) -> None:
    path = tmp_path / 'bad.spec'
    path.write_bytes(b'%files\n/usr/bin/tool\n\xff\xfe\n')
    errors = _check_spec_path_macros_ext(str(path))
    assert len(errors) == 1, errors
    assert 'file is not valid UTF-8' in errors[0], errors


# --- logical lines ----------------------------------------------------------


def test_continued_command_is_joined(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        INSTALL_LINE,
        'install -Dm755 -m 644 example ' + '\\' + '\n'
        ' %{buildroot}/usr/bin/example',
    )
    findings = _findings(tmp_path, content)
    assert len(findings) == 1, findings
    assert '"/usr/bin/example"' in findings[0], findings


def test_continuation_before_a_section_is_flushed(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        INSTALL_LINE,
        'install -D %{buildroot}/usr/bin/example ' + '\\' + '\n%files',
    )
    findings = _findings(tmp_path, content)
    assert len(findings) == 1, findings
    assert '"/usr/bin/example"' in findings[0], findings


def test_continuation_at_end_of_file_is_reported(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        'x.spec',
        'Name: x\n%install\n'
        'install -D %{buildroot}/usr/bin/example ' + '\\',
    )
    errors = _check_spec_path_macros_ext(path)
    assert len(errors) == 1, errors
    assert '/usr/bin/example' in errors[0], errors


def test_unbalanced_quote_falls_back_to_whitespace_split(
    tmp_path: Path,
) -> None:
    content = _use_files_entry(VALID_SPEC, "/usr/bin/example'")
    findings = _findings(tmp_path, content)
    assert len(findings) == 1, findings
    assert '/usr/bin/example' in findings[0], findings


# --- compiler command details ------------------------------------------------


def test_compiler_after_a_shell_prefix_is_reported(tmp_path: Path) -> None:
    content = _with_build(
        VALID_SPEC,
        'if true; then gcc -c example.c; fi',
    )
    path = _write(tmp_path, 'x.spec', content)
    errors = _check_spec_path_macros_ext(path, check_compiler=True)
    assert len(errors) == 1, errors
    assert 'optflags' in errors[0], errors


def test_two_compiles_on_one_line_report_once(tmp_path: Path) -> None:
    content = _with_build(
        VALID_SPEC,
        'gcc -c a.c && gcc -c b.c',
    )
    path = _write(tmp_path, 'x.spec', content)
    errors = _check_spec_path_macros_ext(path, check_compiler=True)
    assert len(errors) == 1, errors
    assert errors[0].count('manual gcc') == 1, errors


def test_wrapper_matches_the_extended_check(tmp_path: Path) -> None:
    path = _write(tmp_path, 'x.spec', VALID_SPEC)
    assert _check_spec_path_macros(path) == \
        _check_spec_path_macros_ext(path)
