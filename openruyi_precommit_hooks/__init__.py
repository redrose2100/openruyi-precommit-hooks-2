# SPDX-FileCopyrightText: 2026 Institute of Software, Chinese Academy of Sciences (ISCAS)  # noqa: E501
# SPDX-License-Identifier: MIT
"""openRuyi spec-file pre-commit hooks."""
from __future__ import annotations

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version

try:
    __version__ = version('openruyi-precommit-hooks')
except PackageNotFoundError:  # pragma: no cover - source tree without install
    __version__ = '0.0.0'
