"""Enforce the American English requirement for explanatory spec text.

The packaging guidelines state that the explanatory text in a spec, such
as ``Summary``, comments and ``%description``, should use American
English. ``Summary`` is covered by check-spec-summary. This rule covers
the other two places:

* E1 - a full-line ``#`` comment contains CJK characters.
* E2 - a ``%description`` body contains CJK characters.

The rule looks for CJK characters rather than for any non-ASCII
character. That keeps legitimate English text such as ``naive`` with a
diaeresis, a copyright sign or an en dash from being reported, while
still catching Han, Hiragana, Katakana, Hangul, Bopomofo and the CJK
punctuation and fullwidth forms.

Only a line whose first non-space character is ``#`` is a comment.
``#`` inside a URL, a field value or a shell command is not a comment
and is left alone. A comment that sits inside a ``%description`` is
checked once, as a comment, so the same line is not reported twice.

Deliberately out of scope: grammar, spelling, British-versus-American
word choice, text in scripts that are not CJK, field values other than
``%description`` and ``Summary``, and ``%changelog`` prose. Those need a
dictionary or a human decision rather than a character range.

No network access and no ``rpm`` invocation is performed, so the rule
works on a bare checkout.
"""
from __future__ import annotations

import argparse
import re
from collections.abc import Sequence


# A section header. Arguments such as "%description -n foo" are ignored.
RE_SECTION = re.compile(r'^%([a-z]\w*)\b')

# The CJK ranges that carry meaningful text. The list covers the blocks
# that a Chinese, Japanese or Korean sentence can use, together with the
# punctuation and fullwidth forms that accompany them. Latin letters with
# diacritics are intentionally absent.
RE_CJK = re.compile(
    '['
    '\u1100-\u11ff'  # Hangul Jamo
    '\u2e80-\u2fdf'  # CJK radicals and Kangxi radicals
    '\u3000-\u303f'  # CJK symbols and punctuation
    '\u3040-\u30ff'  # Hiragana and Katakana
    '\u3100-\u312f'  # Bopomofo
    '\u3130-\u318f'  # Hangul compatibility Jamo
    '\u31a0-\u31bf'  # Bopomofo extended
    '\u31c0-\u31ef'  # CJK strokes
    '\u31f0-\u31ff'  # Katakana phonetic extensions
    '\u3400-\u4dbf'  # CJK unified ideographs extension A
    '\u4e00-\u9fff'  # CJK unified ideographs
    '\ua960-\ua97f'  # Hangul Jamo extended A
    '\uac00-\ud7af'  # Hangul syllables
    '\uf900-\ufaff'  # CJK compatibility ideographs
    '\ufe10-\ufe1f'  # Vertical forms
    '\ufe30-\ufe4f'  # CJK compatibility forms
    '\uff01-\uff60'  # Fullwidth forms
    '\uffe0-\uffe6'  # Fullwidth signs
    '\U00020000-\U0002fa1f'  # CJK extensions B-F and supplement
    '\U00030000-\U000323af'  # CJK extensions G and H
    ']',
)

# The closed set of real RPM sections, mirroring check-spec-basic-fields.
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

_DESCRIPTION_SECTION = '%description'


def _read_lines(filename: str) -> tuple[list[str] | None, str | None]:
    """Return the spec's lines, or (None, error) when it cannot be read."""
    try:
        with open(filename, encoding='utf-8') as f:
            return f.read().splitlines(), None
    except UnicodeDecodeError:
        return None, f'{filename}: file is not valid UTF-8'
    except OSError as exc:
        return None, f'{filename}: {exc}'


def _section_of(line: str) -> str | None:
    """Return the known section name on this line, or None."""
    match = RE_SECTION.match(line)
    if match is None:
        return None
    section = '%' + match.group(1)
    if section in KNOWN_SECTIONS:
        return section
    return None


def _is_comment(line: str) -> bool:
    """Return whether the line is a full-line comment."""
    return line.lstrip().startswith('#')


def _comment_findings(
    lines: list[str],
) -> list[str]:
    """E1: a full-line comment contains CJK characters."""
    errors: list[str] = []
    for index, line in enumerate(lines, 1):
        if _is_comment(line) and RE_CJK.search(line) is not None:
            errors.append(
                f'comment (line {index}) contains CJK characters; write it '
                'in American English',
            )
    return errors


def _description_findings(
    lines: list[str],
) -> list[str]:
    """E2: a ``%description`` body contains CJK characters.

    A comment inside the body is left to E1 so one line is reported once.
    """
    errors: list[str] = []
    in_description = False
    for index, line in enumerate(lines, 1):
        section = _section_of(line)
        if section is not None:
            in_description = section == _DESCRIPTION_SECTION
            continue
        if not in_description or _is_comment(line):
            continue
        if RE_CJK.search(line) is not None:
            errors.append(
                f'%description (line {index}) contains CJK characters; '
                'write it in American English',
            )
    return errors


def _check_spec_english_text_ext(
    filename: str,
    *,
    check_comments: bool = True,
    check_description: bool = True,
) -> list[str]:
    lines, error = _read_lines(filename)
    if error is not None:
        return [error]
    assert lines is not None

    errors: list[str] = []
    if check_comments:
        errors.extend(_comment_findings(lines))
    if check_description:
        errors.extend(_description_findings(lines))
    return [f'{filename}: {err}' for err in errors]


def _check_spec_english_text(filename: str) -> list[str]:
    return _check_spec_english_text_ext(filename)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description='Check American English in openRuyi spec comments and '
                    '%description text.',
    )
    parser.add_argument(
        'filenames', nargs='*', help='spec files to check',
    )
    parser.add_argument(
        '--no-check-comments',
        action='store_true',
        help='do not report CJK characters in comments',
    )
    parser.add_argument(
        '--no-check-description',
        action='store_true',
        help='do not report CJK characters in %%description bodies',
    )
    args = parser.parse_args(argv)

    ret = 0
    for filename in args.filenames:
        errors = _check_spec_english_text_ext(
            filename,
            check_comments=not args.no_check_comments,
            check_description=not args.no_check_description,
        )
        if errors:
            ret = 1
            for err in errors:
                print(err)
    return ret


if __name__ == '__main__':
    raise SystemExit(main())
