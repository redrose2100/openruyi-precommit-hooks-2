# flake8: noqa: E501  -- spec file contents are reproduced verbatim
# SPDX-FileCopyrightText: 2026 Institute of Software, Chinese Academy of Sciences (ISCAS)  # noqa: E501
# SPDX-License-Identifier: MIT
"""Tests for check-spec-programming-golang."""
from __future__ import annotations

from pathlib import Path

import pytest

from openruyi_precommit_hooks import check_spec_programming_golang as rule

CHECK = rule._check_spec_programming_golang
CHECK_EXT = rule._check_spec_programming_golang_ext


CLEAN_LIBRARY_SPEC = """\
%define go_import_path  github.com/jpillora/backoff

Name:           go-github-jpillora-backoff
Version:        1.0.0
Release:        %autorelease
Summary:        Backoff algorithm for Go
License:        MIT
URL:            https://github.com/jpillora/backoff
Source:         %{url}/archive/v%{version}.tar.gz
BuildArch:      noarch
BuildSystem:    golangmodules

BuildRequires:  go
BuildRequires:  go-rpm-macros
BuildRequires:  go(github.com/stretchr/testify)

Provides:       go(%{go_import_path}) = %{version}

%description
Exponential backoff algorithm in Go.

%files
%{go_sys_gopath}/%{go_import_path}
"""

CLEAN_BINARY_SPEC = """\
%define _name kubectl

Name:           kubectl
Version:        1.31.0
Release:        %autorelease
Summary:        Command line tool for Kubernetes
License:        Apache-2.0
URL:            https://github.com/kubernetes/kubernetes
Source:         %{url}/archive/v%{version}.tar.gz
BuildSystem:    golang

BuildRequires:  go
BuildRequires:  go-rpm-macros

%description
The Kubernetes command line tool.

%install
install -Dpm0755 _output/bin/kubectl %{buildroot}%{_bindir}/%{_name}

%files
%{_bindir}/%{_name}
"""

LIBRARY_WITH_SUBPACKAGE_SPEC = """\
%define _name chroma
%define go_import_path github.com/alecthomas/chroma

Name:           chroma
Version:        2.12.0
Release:        %autorelease
Summary:        Syntax highlighter
License:        MIT
URL:            https://github.com/alecthomas/chroma
Source:         %{url}/archive/v%{version}.tar.gz
BuildSystem:    golang

BuildRequires:  go
BuildRequires:  go-rpm-macros

%description
A general purpose syntax highlighter in pure Go.

%package     -n go-github-alecthomas-chroma-v2
Summary:        Go library github.com/alecthomas/chroma/v2
License:        MIT
BuildArch:      noarch

Provides:       go(github.com/alecthomas/chroma/v2) = %{version}

%description -n go-github-alecthomas-chroma-v2
The Chroma Go library.

%install
install -Dpm0755 %{_name} %{buildroot}%{_bindir}/%{_name}

%files
%{_bindir}/%{_name}

%files -n go-github-alecthomas-chroma-v2
%{go_sys_gopath}/%{go_import_path}/v2
"""

OTHER_BUILD_SYSTEM_SPEC = """\
Name:           demo
Version:        1.0
Release:        1
Summary:        A demo package
License:        MIT
BuildSystem:    cmake
BuildRequires:  cmake

%description
A demo package.

%files
%{_bindir}/demo
"""


def _write(tmp_path: Path, content: str, name: str = 'demo.spec') -> str:
    path = tmp_path / name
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


def _with_macro(content: str, definition: str) -> str:
    return content.replace(
        'BuildRequires:  go(github.com/stretchr/testify)\n',
        'BuildRequires:  go(github.com/stretchr/testify)\n\n'
        f'{definition}\n',
    )


# --------------------------------------------------------------------------
# Scope - only a spec that declares a Go build system is judged.
# --------------------------------------------------------------------------


def test_clean_library_spec_passes(tmp_path: Path) -> None:
    assert CHECK(_write(tmp_path, CLEAN_LIBRARY_SPEC)) == []


def test_clean_binary_spec_passes(tmp_path: Path) -> None:
    assert CHECK(_write(tmp_path, CLEAN_BINARY_SPEC)) == []


def test_library_with_subpackage_passes(tmp_path: Path) -> None:
    assert CHECK(_write(tmp_path, LIBRARY_WITH_SUBPACKAGE_SPEC)) == []


def test_other_build_system_is_ignored(tmp_path: Path) -> None:
    assert CHECK(_write(tmp_path, OTHER_BUILD_SYSTEM_SPEC)) == []


# --------------------------------------------------------------------------
# C1 - the go toolchain is declared.
# --------------------------------------------------------------------------


def test_missing_toolchain_is_reported(tmp_path: Path) -> None:
    content = CLEAN_LIBRARY_SPEC.replace(
        'BuildRequires:  go\n', '',
    )
    message = _single_error(tmp_path, content)
    assert 'missing "go"' in message


def test_versioned_toolchain_is_accepted(tmp_path: Path) -> None:
    content = CLEAN_LIBRARY_SPEC.replace(
        'BuildRequires:  go\n', 'BuildRequires:  go >= 1.20\n',
    )
    assert CHECK(_write(tmp_path, content)) == []


def test_toolchain_checker_can_be_disabled(tmp_path: Path) -> None:
    content = CLEAN_LIBRARY_SPEC.replace(
        'BuildRequires:  go\n', '',
    )
    assert CHECK_EXT(
        _write(tmp_path, content), check_toolchain=False,
    ) == []


# --------------------------------------------------------------------------
# C2 - the go-rpm-macros package is declared.
# --------------------------------------------------------------------------


def test_missing_macros_package_is_reported(tmp_path: Path) -> None:
    content = CLEAN_LIBRARY_SPEC.replace(
        'BuildRequires:  go-rpm-macros\n', '',
    )
    message = _single_error(tmp_path, content)
    assert 'missing "go-rpm-macros"' in message


def test_macros_package_extra_does_not_satisfy(tmp_path: Path) -> None:
    content = CLEAN_LIBRARY_SPEC.replace(
        'BuildRequires:  go-rpm-macros\n',
        'BuildRequires:  go-rpm-macros-extra\n',
    )
    message = _single_error(tmp_path, content)
    assert 'missing "go-rpm-macros"' in message


def test_macros_package_checker_can_be_disabled(tmp_path: Path) -> None:
    content = CLEAN_LIBRARY_SPEC.replace(
        'BuildRequires:  go-rpm-macros\n', '',
    )
    assert CHECK_EXT(
        _write(tmp_path, content), check_macros_package=False,
    ) == []


# --------------------------------------------------------------------------
# C3 - a Go library dependency uses the go(<import path>) form.
# --------------------------------------------------------------------------


def test_bare_import_path_is_reported(tmp_path: Path) -> None:
    content = CLEAN_LIBRARY_SPEC.replace(
        'BuildRequires:  go(github.com/stretchr/testify)',
        'BuildRequires:  github.com/stretchr/testify',
    )
    message = _single_error(tmp_path, content)
    assert 'github.com/stretchr/testify' in message


def test_virtual_dependency_is_accepted(tmp_path: Path) -> None:
    content = CLEAN_LIBRARY_SPEC.replace(
        'BuildRequires:  go(github.com/stretchr/testify)',
        'BuildRequires:  go(github.com/stretchr/testify) >= 1.9.0',
    )
    assert CHECK(_write(tmp_path, content)) == []


def test_virtual_dependency_checker_can_be_disabled(
    tmp_path: Path,
) -> None:
    content = CLEAN_LIBRARY_SPEC.replace(
        'BuildRequires:  go(github.com/stretchr/testify)',
        'BuildRequires:  github.com/stretchr/testify',
    )
    assert CHECK_EXT(
        _write(tmp_path, content), check_virtual_dependency=False,
    ) == []


# --------------------------------------------------------------------------
# C4 - a capability states the imported path and its version.
# --------------------------------------------------------------------------


def test_capability_without_version_is_reported(tmp_path: Path) -> None:
    content = CLEAN_LIBRARY_SPEC.replace(
        'Provides:       go(%{go_import_path}) = %{version}',
        'Provides:       go(%{go_import_path})',
    )
    message = _single_error(tmp_path, content)
    assert 'does not state a version' in message


def test_capability_with_version_is_accepted(tmp_path: Path) -> None:
    content = CLEAN_LIBRARY_SPEC.replace(
        'Provides:       go(%{go_import_path}) = %{version}',
        'Provides:       go(%{go_import_path}) = %{version}-%{release}',
    )
    assert CHECK(_write(tmp_path, content)) == []


def test_capability_version_checker_can_be_disabled(
    tmp_path: Path,
) -> None:
    content = CLEAN_LIBRARY_SPEC.replace(
        'Provides:       go(%{go_import_path}) = %{version}',
        'Provides:       go(%{go_import_path})',
    )
    assert CHECK_EXT(
        _write(tmp_path, content), check_capability_version=False,
    ) == []


# --------------------------------------------------------------------------
# C5 - a library installs its files under the Go source tree.
# --------------------------------------------------------------------------


def test_library_file_outside_gopath_is_reported(tmp_path: Path) -> None:
    content = LIBRARY_WITH_SUBPACKAGE_SPEC.replace(
        '%files -n go-github-alecthomas-chroma-v2\n'
        '%{go_sys_gopath}/%{go_import_path}/v2\n',
        '%files -n go-github-alecthomas-chroma-v2\n'
        '%{_datadir}/%{_name}/v2\n',
    )
    message = _single_error(tmp_path, content)
    assert 'installs outside the Go source tree' in message


def test_datadir_gocode_root_is_accepted(tmp_path: Path) -> None:
    content = LIBRARY_WITH_SUBPACKAGE_SPEC.replace(
        '%files -n go-github-alecthomas-chroma-v2\n'
        '%{go_sys_gopath}/%{go_import_path}/v2\n',
        '%files -n go-github-alecthomas-chroma-v2\n'
        '%{_datadir}/gocode/src/%{go_import_path}/v2\n',
    )
    assert CHECK(_write(tmp_path, content)) == []


def test_binary_entry_of_the_main_package_is_not_reported(
    tmp_path: Path,
) -> None:
    assert CHECK(_write(tmp_path, LIBRARY_WITH_SUBPACKAGE_SPEC)) == []


def test_files_location_checker_can_be_disabled(tmp_path: Path) -> None:
    content = LIBRARY_WITH_SUBPACKAGE_SPEC.replace(
        '%files -n go-github-alecthomas-chroma-v2\n'
        '%{go_sys_gopath}/%{go_import_path}/v2\n',
        '%files -n go-github-alecthomas-chroma-v2\n'
        '%{_datadir}/%{_name}/v2\n',
    )
    assert CHECK_EXT(
        _write(tmp_path, content), check_files_location=False,
    ) == []


# --------------------------------------------------------------------------
# C6 - the package name is derived from the import path.
# --------------------------------------------------------------------------


def test_misspelled_name_is_reported(tmp_path: Path) -> None:
    content = CLEAN_LIBRARY_SPEC.replace(
        'Name:           go-github-jpillora-backoff',
        'Name:           go-github-jpillora-backhof',
    )
    message = _single_error(tmp_path, content)
    assert 'is not derived from the import path' in message


def test_host_identifier_is_part_of_the_name(tmp_path: Path) -> None:
    content = CLEAN_LIBRARY_SPEC.replace(
        'Name:           go-github-jpillora-backoff',
        'Name:           go-jpillora-backoff',
    )
    message = _single_error(tmp_path, content)
    assert 'go-github-jpillora-backoff' in message


def test_major_version_suffix_is_accepted(tmp_path: Path) -> None:
    content = CLEAN_LIBRARY_SPEC.replace(
        'Name:           go-github-jpillora-backoff',
        'Name:           go-github-jpillora-backoff-v2',
    )
    assert CHECK(_write(tmp_path, content)) == []


def test_go_library_path_is_named_by_its_vanity_host(
    tmp_path: Path,
) -> None:
    content = CLEAN_LIBRARY_SPEC.replace(
        '%define go_import_path  github.com/jpillora/backoff',
        '%define go_import_path  golang.org/x/oauth2',
    ).replace(
        'Name:           go-github-jpillora-backoff',
        'Name:           go-golang-x-oauth2',
    )
    assert CHECK(_write(tmp_path, content)) == []


def test_unlisted_host_is_skipped(tmp_path: Path) -> None:
    content = CLEAN_LIBRARY_SPEC.replace(
        '%define go_import_path  github.com/jpillora/backoff',
        '%define go_import_path  gopkg.in/yaml.v3',
    )
    assert CHECK(_write(tmp_path, content)) == []


def test_package_name_checker_can_be_disabled(tmp_path: Path) -> None:
    content = CLEAN_LIBRARY_SPEC.replace(
        'Name:           go-github-jpillora-backoff',
        'Name:           go-github-jpillora-backhof',
    )
    assert CHECK_EXT(
        _write(tmp_path, content), check_package_name=False,
    ) == []


# --------------------------------------------------------------------------
# C7 - a binary package name does not carry the go- prefix.
# --------------------------------------------------------------------------


def test_binary_name_with_go_prefix_is_reported(tmp_path: Path) -> None:
    content = CLEAN_BINARY_SPEC.replace(
        'Name:           kubectl', 'Name:           go-kubectl',
    )
    message = _single_error(tmp_path, content)
    assert 'drop the "go-" prefix' in message


def test_binary_named_after_the_project_passes(tmp_path: Path) -> None:
    assert CHECK(_write(tmp_path, CLEAN_BINARY_SPEC)) == []


def test_library_subpackage_with_go_prefix_is_not_reported(
    tmp_path: Path,
) -> None:
    assert CHECK(_write(tmp_path, LIBRARY_WITH_SUBPACKAGE_SPEC)) == []


def test_binary_name_checker_can_be_disabled(tmp_path: Path) -> None:
    content = CLEAN_BINARY_SPEC.replace(
        'Name:           kubectl', 'Name:           go-kubectl',
    )
    assert CHECK_EXT(
        _write(tmp_path, content), check_binary_name=False,
    ) == []


# --------------------------------------------------------------------------
# C9 - a test include macro names a single library.
# --------------------------------------------------------------------------


def test_test_include_with_several_libraries_is_reported(
    tmp_path: Path,
) -> None:
    content = CLEAN_LIBRARY_SPEC.replace(
        'BuildRequires:  go(github.com/stretchr/testify)\n',
        'BuildRequires:  go(github.com/stretchr/testify)\n\n'
        '# Explain why the test include is used.\n'
        '%define go_test_include %{shrink:\n'
        '    %{go_import_path}\n'
        '    github.com/spf13/afero\n'
        '}\n',
    )
    message = _single_error(tmp_path, content)
    assert 'names 2 libraries' in message


def test_test_include_of_one_library_passes(tmp_path: Path) -> None:
    content = CLEAN_LIBRARY_SPEC.replace(
        'BuildRequires:  go(github.com/stretchr/testify)\n',
        'BuildRequires:  go(github.com/stretchr/testify)\n\n'
        '# Explain why the test include is used.\n'
        '%define go_test_include %{shrink:\n'
        '    %{go_import_path}\n'
        '    %{go_import_path}/internal\n'
        '}\n',
    )
    assert CHECK(_write(tmp_path, content)) == []


def test_test_include_checker_can_be_disabled(tmp_path: Path) -> None:
    content = CLEAN_LIBRARY_SPEC.replace(
        'BuildRequires:  go(github.com/stretchr/testify)\n',
        'BuildRequires:  go(github.com/stretchr/testify)\n\n'
        '# Explain why the test include is used.\n'
        '%define go_test_include %{shrink:\n'
        '    %{go_import_path}\n'
        '    github.com/spf13/afero\n'
        '}\n',
    )
    assert CHECK_EXT(
        _write(tmp_path, content), check_test_include=False,
    ) == []


# --------------------------------------------------------------------------
# C11 - a Go test macro definition carries a comment above it.
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ('macro', 'value'),
    [
        ('go_test_exclude', 'github.com/spf13/afero'),
        ('go_test_exclude_glob', 'github.com/spf13/*'),
        ('go_test_include', '%{go_import_path}'),
        ('go_test_include_glob', '%{go_import_path}/...'),
        ('go_test_ignore_failure', '1'),
    ],
)
def test_test_macro_without_comment_is_reported(
    tmp_path: Path, macro: str, value: str,
) -> None:
    content = _with_macro(CLEAN_LIBRARY_SPEC, f'%define {macro} {value}')
    message = _single_error(tmp_path, content)
    assert f'test macro "{macro}"' in message
    assert 'has no comment directly above it' in message


def test_test_macro_with_comment_passes(tmp_path: Path) -> None:
    content = _with_macro(
        CLEAN_LIBRARY_SPEC,
        '# Keep the repository itself in the test include.\n'
        '%define go_test_include %{go_import_path}',
    )
    assert CHECK(_write(tmp_path, content)) == []


def test_comment_separated_by_a_blank_line_does_not_count(
    tmp_path: Path,
) -> None:
    content = _with_macro(
        CLEAN_LIBRARY_SPEC,
        '# Keep the repository itself in the test include.\n'
        '\n'
        '%define go_test_include %{go_import_path}',
    )
    message = _single_error(tmp_path, content)
    assert 'has no comment directly above it' in message


def test_global_definition_is_checked(tmp_path: Path) -> None:
    content = _with_macro(
        CLEAN_LIBRARY_SPEC,
        '%global go_test_ignore_failure 1',
    )
    message = _single_error(tmp_path, content)
    assert 'test macro "go_test_ignore_failure"' in message


def test_test_macro_comment_checker_can_be_disabled(
    tmp_path: Path,
) -> None:
    content = _with_macro(
        CLEAN_LIBRARY_SPEC,
        '%define go_test_include %{go_import_path}',
    )
    assert CHECK_EXT(
        _write(tmp_path, content), check_test_macro_comment=False,
    ) == []


# --------------------------------------------------------------------------
# C10 - a spec that shares an import path with another declares it.
# --------------------------------------------------------------------------


def test_shared_import_path_without_conflicts_is_reported(
    tmp_path: Path,
) -> None:
    first = _write(tmp_path, LIBRARY_WITH_SUBPACKAGE_SPEC, 'first.spec')
    second = _write(tmp_path, LIBRARY_WITH_SUBPACKAGE_SPEC, 'second.spec')
    capabilities = rule._capability_index([first, second])
    errors = CHECK_EXT(
        first, check_toolchain=False, check_macros_package=False,
        check_virtual_dependency=False, check_capability_version=False,
        check_files_location=False, check_package_name=False,
        check_binary_name=False, check_test_include=False,
        check_shared_import_path=False, capabilities=capabilities,
    )
    assert errors == []
    errors = CHECK_EXT(
        first, check_toolchain=False, check_macros_package=False,
        check_virtual_dependency=False, check_capability_version=False,
        check_files_location=False, check_package_name=False,
        check_binary_name=False, check_test_include=False,
        capabilities=capabilities,
    )
    assert len(errors) == 1, errors
    assert 'declare "Conflicts: go(github.com/alecthomas/chroma/v2)"' in \
        errors[0]


def test_shared_import_path_with_conflicts_passes(tmp_path: Path) -> None:
    content = LIBRARY_WITH_SUBPACKAGE_SPEC.replace(
        'Provides:       go(github.com/alecthomas/chroma/v2) = %{version}',
        'Provides:       go(github.com/alecthomas/chroma/v2) = %{version}\n'
        'Conflicts:      go(github.com/alecthomas/chroma/v2)',
    )
    first = _write(tmp_path, content, 'first.spec')
    second = _write(tmp_path, content, 'second.spec')
    capabilities = rule._capability_index([first, second])
    errors = CHECK_EXT(
        first,
        check_toolchain=False,
        check_macros_package=False,
        check_virtual_dependency=False,
        check_capability_version=False,
        check_files_location=False,
        check_package_name=False,
        check_binary_name=False,
        check_test_include=False,
        capabilities=capabilities,
    )
    assert errors == []


def test_shared_import_path_is_not_reported_without_an_index(
    tmp_path: Path,
) -> None:
    assert CHECK(_write(tmp_path, LIBRARY_WITH_SUBPACKAGE_SPEC)) == []


# --------------------------------------------------------------------------
# Command line entry point.
# --------------------------------------------------------------------------


def test_main_returns_zero_for_a_clean_spec(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    path = _write(tmp_path, CLEAN_LIBRARY_SPEC)
    assert rule.main([path]) == 0
    assert capsys.readouterr().out == ''


def test_main_reports_a_violation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    content = CLEAN_LIBRARY_SPEC.replace(
        'Name:           go-github-jpillora-backoff',
        'Name:           go-github-jpillora-backhof',
    )
    path = _write(tmp_path, content)
    assert rule.main([path]) == 1
    assert 'is not derived from the import path' in \
        capsys.readouterr().out


def test_main_reports_nothing_for_an_ignored_spec(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    path = _write(tmp_path, OTHER_BUILD_SYSTEM_SPEC)
    assert rule.main([path]) == 0
    assert capsys.readouterr().out == ''


# --------------------------------------------------------------------------
# Helper branches
# --------------------------------------------------------------------------


def test_derived_names_rejects_a_path_without_a_repository_segment() -> None:
    assert rule._derived_names('github.com') is None
    assert rule._derived_names('example.com/foo') is None


def test_matches_derived_accepts_the_tail_of_a_candidate() -> None:
    candidates = rule._derived_names('google.golang.org/api')
    assert candidates == [('go-google-api', [])]
    assert rule._matches_derived('go-google-api-support', candidates)


def test_dependency_names_treats_with_as_a_joiner() -> None:
    assert rule._dependency_names('foo with bar') == {'foo'}


def test_dependency_names_skips_an_operator_and_its_version() -> None:
    assert rule._dependency_names('foo >= 1.0') == {'foo'}


def test_entry_path_skips_a_non_text_directive() -> None:
    assert rule._entry_path('%doc /usr/lib/foo') is None


def test_entry_path_skips_an_unclosed_directive_argument() -> None:
    assert rule._entry_path('%attr(0644 /usr/lib/foo') is None


def test_entry_path_strips_text_directives() -> None:
    assert rule._entry_path('%attr(0644,root,root) /usr/lib/foo') == \
        '/usr/lib/foo'


def test_go_capabilities_skips_a_non_capability_item() -> None:
    package = rule._Package(
        '', 0, [('Provides', 'go(foo), other', 1)], [],
    )
    assert rule._go_capabilities(package, {}) == [('foo', 1, 'go(foo)')]


def test_conflicts_capabilities_falls_back_to_the_first_token() -> None:
    package = rule._Package('', 0, [('Conflicts', 'some-name >= 1', 3)], [])
    assert rule._conflicts_capabilities([package], {}) == {'some-name'}


def test_go_system_requires_a_build_system() -> None:
    with pytest.raises(ValueError):
        rule._go_system_of({})


def test_files_location_skips_a_subpackage_without_capabilities() -> None:
    main = rule._Package('', 0, [], [])
    sub = rule._Package('%package sub', 2, [], [(4, '/usr/lib/foo')])
    assert rule._check_files_location([main, sub], {}) == []


def test_files_location_skips_a_documentation_entry() -> None:
    main = rule._Package('', 0, [], [])
    sub = rule._Package(
        '%package sub', 2, [('Provides', 'go(example.com/x)', 3)],
        [(4, '%doc README')],
    )
    assert rule._check_files_location([main, sub], {}) == []


def test_capability_version_skips_a_non_go_provides_item() -> None:
    package = rule._Package('', 0, [('Provides', 'foo', 1)], [])
    assert rule._check_capability_version([package]) == []


def test_package_name_returns_early_without_capabilities() -> None:
    main = rule._Package('', 0, [('Name', 'go-any', 2)], [])
    systems = {rule.GOLANGMODULES: 1}
    assert rule._check_package_name(systems, [main], {}) == []


def test_package_name_returns_early_for_a_macro_name() -> None:
    main = rule._Package(
        '', 0,
        [('Name', 'go-%{name}', 2), ('Provides', 'go(example.com/x)', 3)],
        [],
    )
    systems = {rule.GOLANGMODULES: 1}
    assert rule._check_package_name(systems, [main], {}) == []


def test_binary_name_skips_a_header_without_a_name() -> None:
    main = rule._Package('', 0, [], [])
    sub = rule._Package('%package', 2, [], [])
    systems = {rule.GOLANG: 1}
    assert rule._check_binary_name(systems, [main, sub], {}) == []


def test_read_error_for_a_directory(tmp_path: Path) -> None:
    errors = CHECK(str(tmp_path))
    assert len(errors) == 1, errors
    assert 'Errno' in errors[0] or 'Is a directory' in errors[0], errors


def test_capability_index_skips_bad_inputs(tmp_path: Path) -> None:
    good = _write(tmp_path, CLEAN_LIBRARY_SPEC, 'good.spec')
    with_macro = _write(
        tmp_path,
        CLEAN_LIBRARY_SPEC.replace(
            'go(%{go_import_path})', 'go(%{undefined_macro})',
        ),
        'macro.spec',
    )
    generic = _write(
        tmp_path,
        'Name:           plain\nVersion:        1.0\n'
        'Release:        %autorelease\nSummary:        Plain\n'
        'License:        MIT\n%description\nPlain.\n',
        'plain.spec',
    )
    index = rule._capability_index(
        [good, with_macro, generic, str(tmp_path)],
    )
    assert '%' not in ''.join(index.provided)
    assert index.provided['github.com/jpillora/backoff'] == {good}


def test_non_utf8_spec_is_reported(tmp_path: Path) -> None:
    path = tmp_path / 'bad.spec'
    path.write_bytes(b'%files\n\xff\xfe\n')
    errors = CHECK(str(path))
    assert len(errors) == 1, errors
    assert 'file is not valid UTF-8' in errors[0], errors


def test_macro_continuation_is_joined() -> None:
    macros = rule._definitions(['%define x foo ' + '\\', ' bar'])
    assert macros['x'].value == 'foo  bar'


def test_unclosed_macro_at_end_of_file_is_kept() -> None:
    macros = rule._definitions(['%define x {'])
    assert 'x' in macros


def test_expansion_stops_at_the_depth_limit() -> None:
    macros = {}
    for index in range(12):
        macros[f'm{index}'] = rule._Macro(f'%{{m{index + 1}}}', index + 1)
    assert '%' in rule._expand('%{m0}', macros)


def test_macro_block_lines_are_skipped_when_splitting_packages() -> None:
    packages = rule._packages_of(['Name: {', 'junk', '}'])
    assert len(packages) == 1
    assert packages[0].fields == [('Name', '{', 1)]


def test_files_with_a_file_list_belongs_to_the_main_package() -> None:
    packages = rule._packages_of(['%files -f x.lang'])
    assert len(packages) == 1


def test_files_with_an_unknown_name_belongs_to_the_last_package() -> None:
    packages = rule._packages_of(
        ['%package sub', '%files -n missing'],
    )
    assert len(packages) == 2


def test_shared_import_path_skips_unique_and_macro_paths(
    tmp_path: Path,
) -> None:
    macro_spec = _write(
        tmp_path,
        CLEAN_LIBRARY_SPEC.replace(
            'go(%{go_import_path})', 'go(%{undefined_macro})',
        ),
        'macro.spec',
    )
    unique_spec = _write(tmp_path, LIBRARY_WITH_SUBPACKAGE_SPEC, 'u.spec')
    capabilities = rule._capability_index([macro_spec, unique_spec])
    assert CHECK_EXT(
        macro_spec,
        check_toolchain=False,
        check_macros_package=False,
        check_virtual_dependency=False,
        check_capability_version=False,
        check_files_location=False,
        check_package_name=False,
        check_binary_name=False,
        check_test_include=False,
        check_test_macro_comment=False,
        capabilities=capabilities,
    ) == []
    assert CHECK_EXT(
        unique_spec,
        check_toolchain=False,
        check_macros_package=False,
        check_virtual_dependency=False,
        check_capability_version=False,
        check_files_location=False,
        check_package_name=False,
        check_binary_name=False,
        check_test_include=False,
        check_test_macro_comment=False,
        capabilities=capabilities,
    ) == []


def test_every_check_can_be_disabled_at_once(tmp_path: Path) -> None:
    path = _write(tmp_path, LIBRARY_WITH_SUBPACKAGE_SPEC)
    assert CHECK_EXT(
        path,
        check_toolchain=False,
        check_macros_package=False,
        check_virtual_dependency=False,
        check_capability_version=False,
        check_files_location=False,
        check_package_name=False,
        check_binary_name=False,
        check_test_include=False,
        check_test_macro_comment=False,
        check_shared_import_path=False,
    ) == []


def test_main_builds_the_index_for_several_files(tmp_path: Path) -> None:
    first = _write(tmp_path, LIBRARY_WITH_SUBPACKAGE_SPEC, 'first.spec')
    second = _write(tmp_path, LIBRARY_WITH_SUBPACKAGE_SPEC, 'second.spec')
    assert rule.main([first, second]) == 1


def test_files_with_an_unknown_option_belongs_to_the_main_package() -> None:
    packages = rule._packages_of(['%files --exclude x'])
    assert len(packages) == 1
