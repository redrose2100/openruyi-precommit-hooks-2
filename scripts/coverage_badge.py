# SPDX-FileCopyrightText: 2026 Institute of Software, Chinese Academy of Sciences (ISCAS)  # noqa: E501
# SPDX-License-Identifier: MIT
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

DEFAULT_OUTPUT = '.github/badges/coverage.svg'

COLORS = (
    (90, '#4c1'),
    (75, '#dfb317'),
    (60, '#fe7d37'),
    (0, '#e05d44'),
)

SVG_TEMPLATE = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
    'height="20" role="img" aria-label="coverage: {total}%">\n'
    '    <title>coverage: {total}%</title>\n'
    '    <linearGradient id="s" x2="0" y2="100%">\n'
    '        <stop offset="0" stop-color="#bbb" stop-opacity=".1"/>\n'
    '        <stop offset="1" stop-opacity=".1"/>\n'
    '    </linearGradient>\n'
    '    <clipPath id="r">\n'
    '        <rect width="{width}" height="20" rx="3" fill="#fff"/>\n'
    '    </clipPath>\n'
    '    <g clip-path="url(#r)">\n'
    '        <rect width="{label_width}" height="20" fill="#555"/>\n'
    '        <rect x="{label_width}" width="{value_width}" '
    'height="20" fill="{color}"/>\n'
    '        <rect width="{width}" height="20" fill="url(#s)"/>\n'
    '    </g>\n'
    '    <g fill="#fff" text-anchor="middle" font-size="11"\n'
    '       font-family="Verdana,Geneva,DejaVu Sans,sans-serif">\n'
    '        <text x="{label_center}" y="14">coverage</text>\n'
    '        <text x="{value_center}" y="14">{total}%</text>\n'
    '    </g>\n'
    '</svg>\n'
)


def color_for(total: int) -> str:
    return next(color for threshold, color in COLORS if total >= threshold)


def _text_width(text: str) -> int:
    return len(text) * 7 + 10


def render_badge(total: int) -> str:
    label_width = _text_width('coverage')
    value_width = _text_width(f'{total}%')
    return SVG_TEMPLATE.format(
        width=label_width + value_width,
        label_width=label_width,
        value_width=value_width,
        label_center=label_width / 2,
        value_center=label_width + value_width / 2,
        color=color_for(total),
        total=total,
    )


def total_coverage(data_file: str) -> float:
    result = subprocess.run(
        [
            sys.executable,
            '-m',
            'coverage',
            'report',
            '--format=total',
            f'--data-file={data_file}',
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return float(result.stdout.strip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description='Generate an SVG coverage badge from coverage data.',
    )
    parser.add_argument('--data-file', default='.coverage')
    parser.add_argument('--output', default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    try:
        total = round(total_coverage(args.data_file))
    except subprocess.CalledProcessError as exc:
        print(f'error: cannot read coverage data: {exc}', file=sys.stderr)
        return 1
    except ValueError:
        print('error: invalid coverage report output', file=sys.stderr)
        return 1
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(render_badge(total).encode('utf-8'))
    print(f'coverage: {total}% -> {output}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
