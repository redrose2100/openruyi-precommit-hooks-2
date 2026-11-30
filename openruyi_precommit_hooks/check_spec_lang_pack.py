"""Check the language pack clauses of the packaging guidelines.

The page
<https://www.openruyi.cn/zh-Hans/docs/guide/packaging-guidelines/LangPacks>
is written in Chinese. The quotations below are translations of the clauses
this rule reads.

The opening section states:

> openRuyi ships an RPM macro called %find_lang. %find_lang locates every
> localized file and writes the list of those files into a separate file.
> That list can then be used during packaging to include all localized
> files.
>
> The %find_lang macro should run inside the %install section of the spec
> file, after all files have been installed into the buildroot.

Section "Recommended form" states:

> A spec file should normally use the form below:
>
>     %install
>     # ...
>     %find_lang %{name} --generate-subpackages
>     %files -f %{name}.lang
>
> The command finds every language file related to %{name} and defines and
> generates, for every language it finds, a standard subpackage such as
> %{name}-lang-de, %{name}-lang-fr or %{name}-lang-zh_CN, and then sorts the
> matching language file into the subpackage it belongs to.

Section "General form" states:

> When the recommended form cannot be used for some reason, the general
> form below may be used:
>
>     %install
>     # ...
>     %find_lang xxx
>     %files -f xxx.lang
>
> You need to add a comment explaining why the recommended form is not used.

The rule therefore supplies three checkpoints:

* C1 - every %find_lang call sits inside %install.
* C2 - a call written in the general form carries a rationale comment.
* C3 - every language file %files reads is produced by the spec.

The half of the first clause that says "after all files have been installed
into the buildroot" is not decidable on a bare checkout: rpm expands
%install into a shell script, and whether the files are in place depends on
macros the rule cannot evaluate. C1 therefore reports the position only.

Tool invocations that bypass the macro - a shell pipeline that writes
%{name}.lang by itself, or a direct call to find-lang.sh - are accepted as
producers by C3, because the page does not forbid them; only the presence
of the file %files reads is checked.

No network access and no rpm invocation is performed, so the rule works on
a bare checkout.
"""
from __future__ import annotations

import argparse
import re
from collections.abc import Sequence
from typing import NamedTuple

# The words that open a section. A %find_lang call and a %files -f header
# reuse macro syntax, so only a word from this list starts a new section and
# every other %-line stays in the body it belongs to.
SECTION_WORDS: frozenset[str] = frozenset({
    'package', 'description', 'prep', 'generate_buildrequires', 'conf',
    'build', 'install', 'check', 'files', 'changelog', 'clean', 'pre',
    'post', 'preun', 'postun', 'triggerpostun', 'trigger', 'triggerin',
    'triggerun', 'verifyscript', 'transfiletriggerin', 'filetrigger',
})

RE_SECTION = re.compile(r'^%(\w+)(?:\s+(.*))?$')
RE_CALL = re.compile(r'^[ \t]*%+find_lang[ \t]+(.*)$')
RE_GENERATE = re.compile(r'--generate-subpackages')
RE_LANG_ARG = re.compile(r'(?:^|\s)-f[ \t]+([^\s;&|]+)')
RE_NAME = re.compile(r'^Name:\s*(.*)$', re.IGNORECASE)
RE_DEFINE = re.compile(r'^%(?:define|global)\s+(\w+)(?:\s+(.*))?$')
RE_MACRO_REF = re.compile(r'%\{(\w+)\}')

# A shell redirect that writes a language list. It covers the pipeline, the
# loop and the single echo the corpus uses.
RE_REDIRECT = re.compile(r'>>?[ \t]*([A-Za-z0-9_.%{}$-]+\.lang)')

# The helper the %find_lang macro wraps. A spec that calls it writes its
# own language list, so every file it names is a legitimate producer.
RE_FIND_LANG_SH = re.compile(r'\bfind-lang\.sh\b')

# The macro names that expand to the package name without a %define.
_NAME_MACROS = ('name', 'pkgname')

_EXPANSIONS = 10

# The lines above a call that a rationale comment may occupy.
_RATIONALE_WINDOW = 3


class _Section(NamedTuple):
    kind: str
    arg: str
    line: int
    body: list[tuple[int, str]]


class _Spec(NamedTuple):
    name: str
    macros: dict[str, str]
    sections: list[_Section]
    lines: list[str]


def _dedup(errors: list[str]) -> list[str]:
    seen: dict[str, None] = {}
    for err in errors:
        seen.setdefault(err, None)
    return list(seen)


def _read_lines(filename: str) -> tuple[list[str] | None, str | None]:
    try:
        with open(filename, encoding='utf-8') as handle:
            return handle.read().splitlines(), None
    except UnicodeDecodeError:
        return None, f'{filename}: file is not valid UTF-8'
    except OSError as exc:
        return None, f'{filename}: {exc}'


def _definitions(lines: Sequence[str]) -> dict[str, str]:
    """Return the first value of every %define and %global macro."""
    macros: dict[str, str] = {}
    index = 0
    while index < len(lines):
        match = RE_DEFINE.match(lines[index])
        if match is None:
            index += 1
            continue
        value = (match.group(2) or '').strip()
        while value.endswith('\\') and index + 1 < len(lines):
            index += 1
            value = value[:-1].rstrip() + ' ' + lines[index].strip()
        macros.setdefault(match.group(1), value)
        index += 1
    return macros


def _sections(lines: Sequence[str]) -> list[_Section]:
    """Split a spec into the sections a %word line opens."""
    sections: list[_Section] = []
    kind = ''
    arg = ''
    header = 0
    body: list[tuple[int, str]] = []
    for index, text in enumerate(lines, start=1):
        match = RE_SECTION.match(text)
        if match is not None and match.group(1) in SECTION_WORDS:
            if kind:
                sections.append(_Section(kind, arg, header, body))
            kind = match.group(1)
            arg = (match.group(2) or '').strip()
            header = index
            body = []
            continue
        if kind:
            body.append((index, text))
    if kind:
        sections.append(_Section(kind, arg, header, body))
    return sections


def _spec_of(lines: Sequence[str]) -> _Spec:
    """Return the name, macros and sections of a spec."""
    macros = _definitions(lines)
    name = ''
    for text in lines:
        match = RE_NAME.match(text)
        if match is not None:
            name = match.group(1).strip()
            break
    table = dict(macros)
    for key in _NAME_MACROS:
        table.setdefault(key, name)
    return _Spec(
        name=_expand(name, table),
        macros=table,
        sections=_sections(lines),
        lines=list(lines),
    )


def _substitute(match: re.Match[str], macros: dict[str, str]) -> str:
    value = macros.get(match.group(1))
    return match.group(0) if value is None else value


def _expand(text: str, macros: dict[str, str]) -> str:
    """Expand the %{...} references a spec defines."""
    result = text
    for _pass in range(_EXPANSIONS):
        expanded = RE_MACRO_REF.sub(
            lambda match: _substitute(match, macros), result,
        )
        if expanded == result:
            return result
        result = expanded
    return result


def _calls(spec: _Spec) -> list[tuple[_Section, int, str, str]]:
    """Return ``(section, line, text, arguments)`` of every %find_lang call."""
    found: list[tuple[_Section, int, str, str]] = []
    for section in spec.sections:
        for line, text in section.body:
            match = RE_CALL.match(text)
            if match is None:
                continue
            found.append((section, line, text.strip(), match.group(1)))
    return found


def _lang_targets(spec: _Spec) -> list[tuple[int, str]]:
    """Return ``(line, target)`` of every language list %files reads."""
    found: list[tuple[int, str]] = []
    for section in spec.sections:
        if section.kind != 'files':
            continue
        for target in RE_LANG_ARG.findall(section.arg):
            if not target.endswith('.lang'):
                continue
            if '$' in target:
                continue
            found.append((section.line, _expand(target, spec.macros)))
    return found


def _producers(spec: _Spec) -> tuple[set[str], bool]:
    """Return the language lists the spec writes and whether it shells out.

    The boolean reports a direct find-lang.sh call, which writes a list
    whose name the arguments decide at build time.
    """
    names: set[str] = set()
    for _section, _line, _text, arguments in _calls(spec):
        parts = arguments.split()
        if not parts:
            continue
        domain = parts[0]
        if '$' in domain:
            continue
        names.add(_expand(domain, spec.macros) + '.lang')
    for text in spec.lines:
        for match in RE_REDIRECT.finditer(text):
            names.add(_expand(match.group(1), spec.macros))
    helper = any(
        RE_FIND_LANG_SH.search(text) and not text.lstrip().startswith('#') and
        not text.lstrip().lower().startswith('patch')
        for text in spec.lines
    )
    return names, helper


def _rationale(spec: _Spec, line: int) -> bool:
    """Return whether a comment sits in the lines above a call."""
    start = max(0, line - 1 - _RATIONALE_WINDOW)
    return any(
        text.lstrip().startswith('#')
        for text in spec.lines[start:line - 1]
    )


def _in_scope(spec: _Spec) -> bool:
    return bool(_calls(spec)) or bool(_lang_targets(spec))


def _check_find_lang_section(spec: _Spec) -> list[str]:
    """C1: every %find_lang call sits inside %install."""
    found: list[str] = []
    for section, line, text, _arguments in _calls(spec):
        if section.kind == 'install':
            continue
        where = (
            f'%{section.kind}' if section.kind else 'the spec header'
        )
        found.append(
            f'{text} (line {line}) sits in {where} instead of %install; '
            f'the page states that %find_lang should run inside the %install '
            f'section, after all files have been installed into the buildroot',
        )
    return found


def _check_rationale(spec: _Spec) -> list[str]:
    """C2: the general form carries a comment explaining why it is used."""
    found: list[str] = []
    for _section, line, text, arguments in _calls(spec):
        if RE_GENERATE.search(arguments):
            continue
        parts = arguments.split()
        if not parts:
            continue
        domain = parts[0]
        if '$' in domain:
            continue
        if _expand(domain, spec.macros) != spec.name:
            continue
        if _rationale(spec, line):
            continue
        found.append(
            f'{text} (line {line}) uses the general form without '
            f'--generate-subpackages and no comment explains why; the page '
            f'requires a comment stating the reason the recommended form '
            f'cannot be used',
        )
    return found


def _check_lang_source(spec: _Spec) -> list[str]:
    """C3: every language list %files reads is written by the spec."""
    produced, helper = _producers(spec)
    if helper:
        return []
    found: list[str] = []
    seen: set[str] = set()
    for line, target in _lang_targets(spec):
        if target in produced or target in seen:
            continue
        seen.add(target)
        found.append(
            f'%files reads "{target}" (line {line}) but no %find_lang call '
            f'or shell redirect in this spec writes that file; the language '
            f'list has to exist before %files reads it',
        )
    return found


def _check_spec_lang_pack_ext(
    filename: str,
    *,
    check_find_lang_section: bool = True,
    check_rationale: bool = True,
    check_lang_source: bool = True,
) -> list[str]:
    lines, error = _read_lines(filename)
    if error is not None:
        return [error]
    assert lines is not None
    if not (
        check_find_lang_section or check_rationale or check_lang_source
    ):
        return []

    spec = _spec_of(lines)
    if not _in_scope(spec):
        return []

    errors: list[str] = []
    if check_find_lang_section:
        errors.extend(_check_find_lang_section(spec))
    if check_rationale:
        errors.extend(_check_rationale(spec))
    if check_lang_source:
        errors.extend(_check_lang_source(spec))

    return _dedup([f'{filename}: {err}' for err in errors])


def _check_spec_lang_pack(filename: str) -> list[str]:
    return _check_spec_lang_pack_ext(filename)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description='Check the requirements of the language pack guideline.',
    )
    parser.add_argument(
        'filenames', nargs='*', help='spec files to check',
    )
    parser.add_argument(
        '--no-check-find-lang-section',
        action='store_true',
        help='do not report a %find_lang call that sits outside %install',
    )
    parser.add_argument(
        '--no-check-rationale',
        action='store_true',
        help='do not report the general form without a rationale comment',
    )
    parser.add_argument(
        '--no-check-lang-source',
        action='store_true',
        help='do not report a %files language list that the spec never '
             'writes',
    )
    args = parser.parse_args(argv)

    ret = 0
    for filename in args.filenames:
        errors = _check_spec_lang_pack_ext(
            filename,
            check_find_lang_section=not args.no_check_find_lang_section,
            check_rationale=not args.no_check_rationale,
            check_lang_source=not args.no_check_lang_source,
        )
        if errors:
            ret = 1
            for err in errors:
                print(err)
    return ret
