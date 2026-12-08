"""sdk/: generated contract types match contracts.json, and the backend accepts the same
permission kinds and Platform API version as the contract."""

import json
import subprocess
import sys
from pathlib import Path

from backend.plugin_runtime import PERMISSION_KINDS
from shared.plugins import PLATFORM_API

SDK = Path(__file__).resolve().parents[3] / "sdk"


def test_generated_contracts_are_up_to_date() -> None:
    for script in (SDK / "contracts" / "generate.py", SDK / "catalog" / "build.py"):
        run = subprocess.run(
            [sys.executable, str(script), "--check"], capture_output=True, text=True
        )
        assert run.returncode == 0, run.stdout + run.stderr


def test_backend_follows_the_contract() -> None:
    contracts = json.loads((SDK / "contracts" / "contracts.json").read_text())
    assert contracts["platform_api"] == PLATFORM_API
    assert list(PERMISSION_KINDS) == contracts["permission_kinds"]
