# SPDX-FileCopyrightText: 2026 Institute of Software, Chinese Academy of Sciences (ISCAS)  # noqa: E501
# SPDX-License-Identifier: MIT
"""Every hook must render its help without an argparse error.

argparse interpolates the help strings with the argument attributes, so a
literal percent sign has to be written as "%%". An unescaped "%files" is
read as the "%f" conversion and raises a TypeError.
"""

from __future__ import annotations

import importlib
import pkgutil

import pytest

import openruyi_precommit_hooks


def _cli_modules() -> list[str]:
    return sorted(
        module.name
        for module in pkgutil.iter_modules(openruyi_precommit_hooks.__path__)
        if module.name.startswith('check_')
    )


@pytest.mark.parametrize('module', _cli_modules())
def test_help_is_rendered(
    module: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    hook = importlib.import_module(f'openruyi_precommit_hooks.{module}')
    with pytest.raises(SystemExit) as exit_info:
        hook.main(['--help'])
    assert exit_info.value.code == 0
    assert 'usage:' in capsys.readouterr().out
