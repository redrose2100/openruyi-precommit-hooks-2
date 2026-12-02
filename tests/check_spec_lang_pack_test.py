# SPDX-FileCopyrightText: 2026 Institute of Software, Chinese Academy of Sciences (ISCAS)  # noqa: E501
# SPDX-License-Identifier: MIT
"""Tests for check-spec-lang-pack."""
from __future__ import annotations

from pathlib import Path

import pytest

from openruyi_precommit_hooks import check_spec_lang_pack as rule

CHECK = rule._check_spec_lang_pack
CHECK_EXT = rule._check_spec_lang_pack_ext

FLAGS = (
    'check_find_lang_section',
    'check_rationale',
    'check_lang_source',
)

HEADER = """\
Name:           {name}
Version:        1.0.0
Release:        %autorelease
Summary:        A demo package
License:        MIT
URL:            https://example.org/
Source0:        https://example.org/demo-%{{version}}.tar.gz
BuildArch:      noarch

%description
A demo package.
"""

RECOMMENDED = HEADER.format(name='demo') + """
%install
%find_lang %{name} --generate-subpackages

%files
%license LICENSE
%files -f %{name}.lang

%changelog
%autochangelog
"""


def _write(
    tmp_path: Path, content: str, name: str = 'demo.spec',
) -> str:
    folder = tmp_path / 'demo'
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text(content, encoding='utf-8')
    return str(path)


def _messages(tmp_path: Path, content: str) -> list[str]:
    return [
        err.split(': ', 1)[1] for err in CHECK(_write(tmp_path, content))
    ]


def _isolated(tmp_path: Path, content: str, flag: str) -> list[str]:
    options: dict[str, bool] = {option: False for option in FLAGS}
    options[flag] = True
    return [
        err.split(': ', 1)[1]
        for err in CHECK_EXT(_write(tmp_path, content), **options)
    ]


# --------------------------------------------------------------------------
# Scope
# --------------------------------------------------------------------------


def test_spec_without_find_lang_is_out_of_scope(tmp_path: Path) -> None:
    content = HEADER.format(name='demo') + """
%files
%license LICENSE
%{_bindir}/demo

%changelog
%autochangelog
"""
    assert _messages(tmp_path, content) == []


def test_recommended_form_passes(tmp_path: Path) -> None:
    assert _messages(tmp_path, RECOMMENDED) == []


def test_files_lang_without_find_lang_is_in_scope(tmp_path: Path) -> None:
    content = HEADER.format(name='demo') + """
%files -f %{name}.lang
%license LICENSE

%changelog
%autochangelog
"""
    messages = _messages(tmp_path, content)
    assert len(messages) == 1
    assert 'no %find_lang call' in messages[0]


def test_unreadable_file_is_reported(tmp_path: Path) -> None:
    folder = tmp_path / 'demo'
    folder.mkdir()
    binary = folder / 'demo.spec'
    binary.write_bytes(b'\xff\xfeName: demo\n')
    messages = CHECK(str(binary))
    assert messages and 'not valid UTF-8' in messages[0]


# --------------------------------------------------------------------------
# C1 - %find_lang sits inside %install
# --------------------------------------------------------------------------


def test_find_lang_in_install_passes(tmp_path: Path) -> None:
    assert _isolated(tmp_path, RECOMMENDED, 'check_find_lang_section') == []


def test_find_lang_in_files_is_reported(tmp_path: Path) -> None:
    content = HEADER.format(name='demo') + """
%install
touch %{buildroot}%{_bindir}/demo

%files -f %{name}.lang
%find_lang %{name} --generate-subpackages

%changelog
%autochangelog
"""
    messages = _isolated(tmp_path, content, 'check_find_lang_section')
    assert len(messages) == 1
    assert 'sits in %files instead of %install' in messages[0]


def test_find_lang_in_prep_is_reported(tmp_path: Path) -> None:
    content = HEADER.format(name='demo') + """
%prep
%find_lang %{name} --generate-subpackages

%install
%find_lang %{name} --generate-subpackages

%files -f %{name}.lang

%changelog
%autochangelog
"""
    messages = _isolated(tmp_path, content, 'check_find_lang_section')
    assert len(messages) == 1
    assert 'sits in %prep instead of %install' in messages[0]


def test_install_variant_header_is_accepted(tmp_path: Path) -> None:
    content = HEADER.format(name='demo') + """
%install -a
%find_lang %{name} --generate-subpackages

%files -f %{name}.lang

%changelog
%autochangelog
"""
    assert _isolated(tmp_path, content, 'check_find_lang_section') == []


def test_commented_call_is_ignored(tmp_path: Path) -> None:
    content = HEADER.format(name='demo') + """
%install
# %%find_lang %{name} --generate-subpackages
%find_lang %{name} --generate-subpackages

%files -f %{name}.lang

%changelog
%autochangelog
"""
    assert _isolated(tmp_path, content, 'check_find_lang_section') == []


def test_conditional_body_inside_install_is_accepted(tmp_path: Path) -> None:
    content = HEADER.format(name='demo') + """
%install
%if %{with_lang}
%find_lang %{name} --generate-subpackages
%endif

%files -f %{name}.lang

%changelog
%autochangelog
"""
    assert _isolated(tmp_path, content, 'check_find_lang_section') == []


# --------------------------------------------------------------------------
# C2 - the general form carries a rationale comment
# --------------------------------------------------------------------------


def test_recommended_form_needs_no_comment(tmp_path: Path) -> None:
    assert _isolated(tmp_path, RECOMMENDED, 'check_rationale') == []


def test_general_form_without_comment_is_reported(tmp_path: Path) -> None:
    content = HEADER.format(name='demo') + """
%install
%find_lang %{name}

%files -f %{name}.lang

%changelog
%autochangelog
"""
    messages = _isolated(tmp_path, content, 'check_rationale')
    assert len(messages) == 1
    assert 'no comment explains why' in messages[0]


def test_general_form_with_comment_passes(tmp_path: Path) -> None:
    content = HEADER.format(name='demo') + """
%install
# The project keeps its own *.qm catalogues, so --generate-subpackages
# cannot find them.
%find_lang %{name}

%files -f %{name}.lang

%changelog
%autochangelog
"""
    assert _isolated(tmp_path, content, 'check_rationale') == []


def test_comment_four_lines_above_is_too_far(tmp_path: Path) -> None:
    content = HEADER.format(name='demo') + """
%install
# A comment that is not adjacent.
install -m 0644 a %{buildroot}%{_bindir}/a
install -m 0644 b %{buildroot}%{_bindir}/b

%find_lang %{name}

%files -f %{name}.lang

%changelog
%autochangelog
"""
    messages = _isolated(tmp_path, content, 'check_rationale')
    assert len(messages) == 1
    assert 'no comment explains why' in messages[0]


def test_extra_domain_calls_are_not_reported(tmp_path: Path) -> None:
    content = HEADER.format(name='demo') + """
%install
%find_lang %{name} --generate-subpackages
%find_lang demo-extra

%files -f %{name}.lang -f demo-extra.lang

%changelog
%autochangelog
"""
    assert _isolated(tmp_path, content, 'check_rationale') == []


def test_dynamic_domain_is_skipped(tmp_path: Path) -> None:
    content = HEADER.format(name='demo') + """
%install
%for part in alpha beta
%find_lang demo-$part
%endfor

%files -f %{name}.lang

%changelog
%autochangelog
"""
    assert _isolated(tmp_path, content, 'check_rationale') == []


def test_defined_name_macro_is_resolved(tmp_path: Path) -> None:
    content = """\
%global pkgname demo
""" + HEADER.format(name='demo') + """
%install
%find_lang %{pkgname} --generate-subpackages

%files -f %{pkgname}.lang

%changelog
%autochangelog
"""
    assert _isolated(tmp_path, content, 'check_rationale') == []


def test_general_form_on_another_name_is_reported(tmp_path: Path) -> None:
    content = HEADER.format(name='demo') + """
%install
%find_lang other

%files -f other.lang

%changelog
%autochangelog
"""
    assert _isolated(tmp_path, content, 'check_rationale') == []


# --------------------------------------------------------------------------
# C3 - %files reads a language list the spec writes
# --------------------------------------------------------------------------


def test_recommended_form_produces_the_list(tmp_path: Path) -> None:
    assert _isolated(tmp_path, RECOMMENDED, 'check_lang_source') == []


def test_list_without_producer_is_reported(tmp_path: Path) -> None:
    content = HEADER.format(name='demo') + """
%install
install -m 0644 demo %{buildroot}%{_bindir}/demo

%files -f %{name}.lang
%{_bindir}/demo

%changelog
%autochangelog
"""
    messages = _isolated(tmp_path, content, 'check_lang_source')
    assert len(messages) == 1
    assert 'no %find_lang call' in messages[0]
    assert 'demo.lang' in messages[0]


def test_redirect_written_list_passes(tmp_path: Path) -> None:
    content = HEADER.format(name='demo') + """
%install
for lang in de fr; do
  echo "%%lang($lang) %{_datadir}/locale/$lang/LC_MESSAGES/demo.mo"
done > %{name}.lang

%files -f %{name}.lang

%changelog
%autochangelog
"""
    assert _isolated(tmp_path, content, 'check_lang_source') == []


def test_append_redirect_passes(tmp_path: Path) -> None:
    content = HEADER.format(name='demo') + """
%install
echo > %{name}.lang
echo "%%lang(de) %{_datadir}/locale/de/LC_MESSAGES/demo.mo" >> %{name}.lang

%files -f %{name}.lang

%changelog
%autochangelog
"""
    assert _isolated(tmp_path, content, 'check_lang_source') == []


def test_find_lang_helper_call_passes(tmp_path: Path) -> None:
    content = HEADER.format(name='demo') + """
%install
bash %{_prefix}/lib/rpm/find-lang.sh %{buildroot} demo

%files -f %{name}.lang

%changelog
%autochangelog
"""
    assert _isolated(tmp_path, content, 'check_lang_source') == []


def test_patch_named_like_helper_is_ignored(tmp_path: Path) -> None:
    content = """\
""" + HEADER.format(name='demo') + """
Patch0:         0001-find-lang.sh-drop-empty-lists.patch

%install
install -m 0644 demo %{buildroot}%{_bindir}/demo

%files -f %{name}.lang

%changelog
%autochangelog
"""
    messages = _isolated(tmp_path, content, 'check_lang_source')
    assert len(messages) == 1
    assert 'no %find_lang call' in messages[0]


def test_non_lang_files_are_ignored(tmp_path: Path) -> None:
    content = HEADER.format(name='demo') + """
%install
%find_lang %{name} --generate-subpackages

%files -f runtime.files
%files -f %{name}.lang

%changelog
%autochangelog
"""
    assert _isolated(tmp_path, content, 'check_lang_source') == []


def test_dynamic_target_is_skipped(tmp_path: Path) -> None:
    content = HEADER.format(name='demo') + """
%install
%find_lang %{name} --generate-subpackages

%files -f $part.lang

%changelog
%autochangelog
"""
    assert _isolated(tmp_path, content, 'check_lang_source') == []


def test_several_lists_one_missing(tmp_path: Path) -> None:
    content = HEADER.format(name='demo') + """
%install
%find_lang %{name} --generate-subpackages
%find_lang demo-extra

%files -f %{name}.lang -f demo-extra.lang -f demo-missing.lang

%changelog
%autochangelog
"""
    messages = _isolated(tmp_path, content, 'check_lang_source')
    assert len(messages) == 1
    assert 'demo-missing.lang' in messages[0]


def test_duplicate_sections_do_not_repeat_a_finding(
    tmp_path: Path,
) -> None:
    content = HEADER.format(name='demo') + """
%install
install -m 0644 demo %{buildroot}%{_bindir}/demo

%files -f %{name}.lang
%files -f %{name}.lang

%changelog
%autochangelog
"""
    messages = _isolated(tmp_path, content, 'check_lang_source')
    assert len(messages) == 1


# --------------------------------------------------------------------------
# Flags
# --------------------------------------------------------------------------


def test_flag_off_reports_nothing(tmp_path: Path) -> None:
    content = HEADER.format(name='demo') + """
%install
install -m 0644 demo %{buildroot}%{_bindir}/demo

%files -f %{name}.lang

%changelog
%autochangelog
"""
    assert _isolated(tmp_path, content, 'check_find_lang_section') == []


def test_all_flags_off_reports_nothing(tmp_path: Path) -> None:
    content = HEADER.format(name='demo') + """
%prep
%find_lang %{name}

%install
install -m 0644 demo %{buildroot}%{_bindir}/demo

%files -f missing.lang

%changelog
%autochangelog
"""
    messages = [
        err.split(': ', 1)[1]
        for err in CHECK_EXT(
            _write(tmp_path, content),
            check_find_lang_section=False,
            check_rationale=False,
            check_lang_source=False,
        )
    ]
    assert messages == []


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------


def test_main_returns_zero_on_clean_spec(tmp_path: Path) -> None:
    assert rule.main([_write(tmp_path, RECOMMENDED)]) == 0


def test_main_returns_one_on_finding(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    content = HEADER.format(name='demo') + """
%install
%find_lang %{name}

%files -f %{name}.lang

%changelog
%autochangelog
"""
    assert rule.main([_write(tmp_path, content)]) == 1
    out = capsys.readouterr().out
    assert 'no comment explains why' in out


def test_main_honours_flag(tmp_path: Path) -> None:
    content = HEADER.format(name='demo') + """
%install
%find_lang %{name}

%files -f %{name}.lang

%changelog
%autochangelog
"""
    path = _write(tmp_path, content)
    assert rule.main([path]) == 1
    assert rule.main([path, '--no-check-rationale']) == 0
