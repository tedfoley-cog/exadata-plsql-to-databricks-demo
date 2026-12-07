import os
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def estate():
    from migration.config import load_settings
    from migration.estate import load_estate

    return load_estate(load_settings())


@pytest.fixture(scope="session")
def inventory(estate):
    from migration.inventory import build_inventory

    return build_inventory(estate, "2026-11-30")


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """Isolated copy of the Databricks target + build/report dirs; returns Settings."""
    shutil.copytree(ROOT / "databricks", tmp_path / "databricks")
    for name, sub in [("KCV_DATABRICKS_DIR", "databricks"), ("KCV_BUILD_DIR", "build"), ("KCV_REPORTS_DIR", "reports"),
                      ("KCV_WORKBENCH_DATA_DIR", "wb")]:
        monkeypatch.setenv(name, str(tmp_path / sub))
    from migration.config import load_settings

    return load_settings()


def spark_available() -> bool:
    return shutil.which("java") is not None or bool(os.environ.get("JAVA_HOME"))
