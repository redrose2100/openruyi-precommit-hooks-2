# flake8: noqa: E501  -- spec file contents are reproduced verbatim
# SPDX-FileCopyrightText: 2026 Institute of Software, Chinese Academy of Sciences (ISCAS)  # noqa: E501
# SPDX-License-Identifier: MIT
from __future__ import annotations

from pathlib import Path

from openruyi_precommit_hooks.check_spec_files import _check_spec_files
from openruyi_precommit_hooks.check_spec_files import main

VALID_SPEC = """\
Name:           foo
Version:        1.0
Release:        %autorelease
Summary:        Example package
License:        MulanPSL-2.0

%description
An example package.

%files
%license LICENSE

%changelog
%autochangelog
"""


def _write(tmp_path: Path, name: str, content: str) -> str:
    path = tmp_path / name
    path.write_text(content, encoding='utf-8')
    return str(path)


def _findings(tmp_path: Path, content: str) -> list[str]:
    path = _write(tmp_path, 'x.spec', content)
    return [err.split('x.spec: ', 1)[-1] for err in _check_spec_files(path)]


def _with_files(files: str, package: str = '') -> str:
    return VALID_SPEC.replace(
        '%files\n%license LICENSE\n',
        f'%files\n{files}\n\n{package}',
    )


# --- baseline ---------------------------------------------------------------


def test_valid_spec_passes(tmp_path: Path) -> None:
    assert _check_spec_files(_write(tmp_path, 'ok.spec', VALID_SPEC)) == []


def test_main_returns_zero_on_clean_file(tmp_path: Path) -> None:
    path = _write(tmp_path, 'ok.spec', VALID_SPEC)
    assert main([path]) == 0


def test_main_returns_one_on_violation(tmp_path: Path) -> None:
    path = _write(tmp_path, 'bad.spec', _with_files('%{_libdir}/libfoo.la'))
    assert main([path]) == 1


def test_main_returns_zero_without_filenames() -> None:
    assert main([]) == 0


# --- F1: every binary package has a %files section --------------------------


def test_subpackage_without_files_is_reported(tmp_path: Path) -> None:
    content = VALID_SPEC + """
%package        devel
Summary:        Development files

%description    devel
Development files.
"""
    findings = _findings(tmp_path, content)
    assert any(
        'subpackage foo-devel' in f and 'has no %files' in f
        for f in findings
    ), findings


def test_subpackage_with_files_passes(tmp_path: Path) -> None:
    content = VALID_SPEC + """
%package        devel
Summary:        Development files

%description    devel
Development files.

%files          devel
%{_includedir}/foo.h
"""
    assert _findings(tmp_path, content) == []


def test_main_files_may_be_omitted(tmp_path: Path) -> None:
    content = """\
Name:           foo
Version:        1.0
Release:        %autorelease
Summary:        Example package
License:        MulanPSL-2.0

%description
An example package.

%package        devel
Summary:        Development files

%description    devel
Development files.

%files          devel
%{_includedir}/foo.h

%changelog
%autochangelog
"""
    assert _findings(tmp_path, content) == []


def test_conditional_subpackage_without_files_passes(tmp_path: Path) -> None:
    content = VALID_SPEC + """
%if 0%{?with_extra}
%package        extra
Summary:        Extra files
%endif
"""
    findings = _findings(tmp_path, content)
    assert not any('subpackage' in f for f in findings), findings


def test_explicit_package_name_matches_files(tmp_path: Path) -> None:
    content = VALID_SPEC + """
%package        -n foo-tools
Summary:        Tools

%description    -n foo-tools
Tools.

%files          -n foo-tools
%{_bindir}/foo-tool
"""
    assert _findings(tmp_path, content) == []


def _with_build_system(content: str, system: str) -> str:
    return content.replace(
        'License:        MulanPSL-2.0',
        f'''License:        MulanPSL-2.0
BuildSystem:    {system}''',
    )


def test_rustcrates_subpackage_without_files_passes(
    tmp_path: Path,
) -> None:
    content = _with_build_system(VALID_SPEC, 'rustcrates') + """
%package        -n foo+feature
Summary:        Feature
"""
    assert _findings(tmp_path, content) == []


def test_rustcrates_detection_ignores_case(tmp_path: Path) -> None:
    content = _with_build_system(VALID_SPEC, 'RustCrates') + """
%package        -n foo+feature
Summary:        Feature
"""
    assert _findings(tmp_path, content) == []


def test_macro_build_system_is_not_rustcrates(tmp_path: Path) -> None:
    content = _with_build_system(VALID_SPEC, '%{?rustcrates}') + """
%package        -n foo+feature
Summary:        Feature
"""
    findings = _findings(tmp_path, content)
    assert any('has no %files' in f for f in findings), findings


def test_non_rustcrates_subpackage_without_files_still_reported(
    tmp_path: Path,
) -> None:
    content = _with_build_system(VALID_SPEC, 'autotools') + """
%package        -n foo+feature
Summary:        Feature
"""
    findings = _findings(tmp_path, content)
    assert any('has no %files' in f for f in findings), findings


# --- F2: duplicate files ----------------------------------------------------


def test_duplicate_file_is_reported(tmp_path: Path) -> None:
    content = VALID_SPEC + """
%package        tools
Summary:        Tools

%description    tools
Tools.

%files          tools
%{_bindir}/foo
"""
    content = content.replace(
        '%files\n%license LICENSE\n', '%files\n%{_bindir}/foo\n',
    )
    findings = _findings(tmp_path, content)
    assert any('is listed again' in f for f in findings), findings


def test_directory_listed_twice_is_not_reported(tmp_path: Path) -> None:
    content = _with_files(
        '%dir %{_datadir}/foo\n',
        """
%package        tools
Summary:        Tools

%description    tools
Tools.

%files          tools
%dir %{_datadir}/foo
""",
    )
    findings = _findings(tmp_path, content)
    assert not any('is listed again' in f for f in findings), findings


def test_glob_listed_twice_is_not_reported(tmp_path: Path) -> None:
    content = _with_files(
        '%{_datadir}/foo/*\n',
        """
%package        tools
Summary:        Tools

%description    tools
Tools.

%files          tools
%{_datadir}/foo/*
""",
    )
    findings = _findings(tmp_path, content)
    assert not any('is listed again' in f for f in findings), findings


def test_defattr_directive_is_not_a_file(tmp_path: Path) -> None:
    content = _with_files(
        '%defattr (-,root,root)\n',
        """
%package        tools
Summary:        Tools

%description    tools
Tools.

%files          tools
%defattr (-,root,root)
""",
    )
    findings = _findings(tmp_path, content)
    assert not any('is listed again' in f for f in findings), findings


def test_files_macro_line_is_not_a_file_entry(tmp_path: Path) -> None:
    content = _with_files(
        '%font_files noto-vf ttf\n',
        """
%package        tools
Summary:        Tools

%description    tools
Tools.

%files          tools
%font_files noto-static ttf
""",
    )
    findings = _findings(tmp_path, content)
    assert not any('is listed again' in f for f in findings), findings


def test_modifier_with_space_before_arguments_keeps_path(
    tmp_path: Path,
) -> None:
    content = _with_files(
        '%attr (755,root,root) %{_bindir}/foo\n',
        """
%package        tools
Summary:        Tools

%description    tools
Tools.

%files          tools
%attr (755,root,root) %{_bindir}/foo
""",
    )
    findings = _findings(tmp_path, content)
    assert any('is listed again' in f for f in findings), findings


def test_multiline_macro_block_is_not_a_file_entry(tmp_path: Path) -> None:
    block = '%{expand:\n%{expand_bins %{_bindir}/foo}\n}\n'
    content = _with_files(
        block,
        """
%package        tools
Summary:        Tools

%description    tools
Tools.

%files          tools
"""
        + block,
    )
    findings = _findings(tmp_path, content)
    assert not any('is listed again' in f for f in findings), findings


def test_path_after_macro_block_is_still_checked(tmp_path: Path) -> None:
    block = '%{expand:\n%{expand_bins %{_bindir}/foo}\n}\n'
    content = _with_files(
        block + '%{_bindir}/foo\n',
        """
%package        tools
Summary:        Tools

%description    tools
Tools.

%files          tools
"""
        + block
        + '%{_bindir}/foo\n',
    )
    findings = _findings(tmp_path, content)
    assert any('is listed again' in f for f in findings), findings


def test_conditional_arguments_are_not_file_entries(
    tmp_path: Path,
) -> None:
    content = _with_files('''%ifarch x86_64
%{_bindir}/foo
%endif
%ifarch x86_64
%{_bindir}/bar
%endif
''')
    assert _findings(tmp_path, content) == []


def test_conditional_macro_arguments_are_not_file_entries(
    tmp_path: Path,
) -> None:
    content = _with_files('''%if %{with sqlite}
%{_bindir}/foo
%endif
%if %{with sqlite}
%{_bindir}/bar
%endif
''')
    assert _findings(tmp_path, content) == []


def test_file_in_exclusive_branches_is_not_reported(
    tmp_path: Path,
) -> None:
    content = VALID_SPEC + """
%if 0%{?with_foo}
%package        foo
Summary:        Foo

%description    foo
Foo.

%files          foo
%{_datadir}/foo

%else
%package        bar
Summary:        Bar

%description    bar
Bar.

%files          bar
%{_datadir}/foo
%endif
"""
    findings = _findings(tmp_path, content)
    assert not any('is listed again' in f for f in findings), findings


def test_file_in_separate_conditionals_is_reported(
    tmp_path: Path,
) -> None:
    content = VALID_SPEC + """
%if 0%{?with_foo}
%files          foo
%{_datadir}/foo
%endif

%if 0%{?with_bar}
%files          bar
%{_datadir}/foo
%endif
"""
    findings = _findings(tmp_path, content)
    assert any('is listed again' in f for f in findings), findings


def test_file_twice_in_one_branch_is_reported(tmp_path: Path) -> None:
    content = VALID_SPEC + """
%if 0%{?with_foo}
%files          foo
%{_datadir}/foo
%{_datadir}/foo
%endif
"""
    findings = _findings(tmp_path, content)
    assert any('is listed again' in f for f in findings), findings


def test_license_copies_in_separate_packages_pass(
    tmp_path: Path,
) -> None:
    content = VALID_SPEC.replace(
        '''%files
%license LICENSE
''',
        '''%files
%license COPYING
''',
    ) + """
%package        tools
Summary:        Tools

%description    tools
Tools.

%files          tools
%license COPYING
"""
    findings = _findings(tmp_path, content)
    assert not any('is listed again' in f for f in findings), findings


def test_doc_copies_in_separate_packages_pass(tmp_path: Path) -> None:
    content = _with_files(
        '%doc README.md\n',
        """
%package        tools
Summary:        Tools

%description    tools
Tools.

%files          tools
%doc README.md
""",
    )
    findings = _findings(tmp_path, content)
    assert not any('is listed again' in f for f in findings), findings


def test_doc_listed_twice_in_one_package_is_reported(
    tmp_path: Path,
) -> None:
    content = _with_files('''%doc README.md
%doc README.md
''')
    findings = _findings(tmp_path, content)
    assert any('is listed again' in f for f in findings), findings


def test_license_listed_twice_in_one_package_is_reported(
    tmp_path: Path,
) -> None:
    content = _with_files('''%license COPYING
%license COPYING
''')
    findings = _findings(tmp_path, content)
    assert any('is listed again' in f for f in findings), findings


def test_license_and_doc_of_one_file_pass(tmp_path: Path) -> None:
    content = _with_files('''%license COPYING
%doc README.md COPYING
''')
    assert _findings(tmp_path, content) == []


def test_doc_license_in_other_package_is_reported(
    tmp_path: Path,
) -> None:
    content = _with_files(
        '%license COPYING\n',
        """
%package        tools
Summary:        Tools

%description    tools
Tools.

%files          tools
%doc COPYING
""",
    )
    findings = _findings(tmp_path, content)
    assert any('COPYING' in f and 'is not marked' in f for f in findings), findings


def test_ghost_file_in_two_packages_passes(tmp_path: Path) -> None:
    ghost = '%ghost %attr(0755,root,root) %{_sbindir}/ip{,6}tables{,-save,-restore}\n'
    content = _with_files(
        ghost,
        """
%package        tools
Summary:        Tools

%description    tools
Tools.

%files          tools
"""
        + ghost,
    )
    assert _findings(tmp_path, content) == []


# --- F3: libtool archives ---------------------------------------------------


def test_libtool_archive_is_reported(tmp_path: Path) -> None:
    findings = _findings(tmp_path, _with_files('%{_libdir}/libfoo.la\n'))
    assert len(findings) == 1, findings
    assert 'libtool archive %{_libdir}/libfoo.la' in findings[0], findings


def test_ghost_libtool_archive_is_not_reported(tmp_path: Path) -> None:
    findings = _findings(tmp_path, _with_files('%ghost %{_libdir}/libfoo.la\n'))
    assert findings == []


# --- F4: locale files -------------------------------------------------------


def test_locale_wildcard_is_reported(tmp_path: Path) -> None:
    findings = _findings(tmp_path, _with_files('%{_datadir}/locale/*\n'))
    assert len(findings) == 1, findings
    assert 'locale wildcard' in findings[0], findings
    assert '%find_lang' in findings[0], findings


def test_locale_file_list_passes(tmp_path: Path) -> None:
    content = VALID_SPEC.replace(
        '%files\n%license LICENSE\n',
        '%files -f %{name}.lang\n%license LICENSE\n',
    )
    assert _findings(tmp_path, content) == []


# --- F5: license files ------------------------------------------------------


def test_bare_license_file_is_reported(tmp_path: Path) -> None:
    findings = _findings(tmp_path, _with_files('LICENSE\n'))
    assert len(findings) == 1, findings
    assert 'license file LICENSE' in findings[0], findings
    assert 'is not marked with %license' in findings[0], findings


def test_doc_license_file_is_reported(tmp_path: Path) -> None:
    findings = _findings(tmp_path, _with_files('%doc COPYING\n'))
    assert len(findings) == 1, findings
    assert 'license file COPYING' in findings[0], findings


def test_license_suffix_is_reported(tmp_path: Path) -> None:
    findings = _findings(tmp_path, _with_files('COPYING.LESSER\n'))
    assert len(findings) == 1, findings
    assert 'COPYING.LESSER' in findings[0], findings


# --- flags and file errors --------------------------------------------------


def test_duplicates_can_be_disabled(tmp_path: Path) -> None:
    content = VALID_SPEC + """
%package        tools
Summary:        Tools

%description    tools
Tools.

%files          tools
%{_bindir}/foo
"""
    content = content.replace(
        '%files\n%license LICENSE\n', '%files\n%{_bindir}/foo\n',
    )
    path = _write(tmp_path, 'x.spec', content)
    assert main(['--no-check-duplicates', path]) == 0


def test_missing_file_is_reported(tmp_path: Path) -> None:
    path = str(tmp_path / 'nope.spec')
    errors = _check_spec_files(path)
    assert len(errors) == 1, errors
    assert 'No such file' in errors[0], errors


def test_non_utf8_file_is_reported(tmp_path: Path) -> None:
    path = tmp_path / 'bad.spec'
    path.write_bytes(b'%files\n\xff\xfe\n')
    errors = _check_spec_files(str(path))
    assert len(errors) == 1, errors
    assert 'file is not valid UTF-8' in errors[0], errors


def test_empty_file_passes(tmp_path: Path) -> None:
    path = _write(tmp_path, 'empty.spec', '')
    assert _check_spec_files(path) == []
