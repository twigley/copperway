"""The setup makes the environment of scripts/env-lite.yml and then looks for it by path. The two names must agree.

Between 2026-12-25 and 2026-12-31 they did not, and each new install failed.
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NAME = re.search(r"^name: *(\S+)", (ROOT / "scripts/env-lite.yml").read_text(encoding="utf-8"), re.M).group(1)


@pytest.mark.parametrize("script", ["setup_env.sh", "setup_env.ps1", "start_windows.ps1", "copperway-ui.sh"])
def test_scripts_look_for_the_environment_that_the_setup_makes(script):
    used = set(re.findall(r"envs[/\\\\]([\w.-]+)", (ROOT / "scripts" / script).read_text(encoding="utf-8")))
    assert used == {NAME}
