"""Paths and run parameters. Everything is overridable through environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _path(env: str, default: Path) -> Path:
    value = os.environ.get(env)
    return Path(value).resolve() if value else default


@dataclass(frozen=True)
class Settings:
    repo_root: Path
    oracle_dir: Path
    informatica_dir: Path
    ops_dir: Path
    snapshot_dir: Path
    landing_dir: Path
    golden_dir: Path
    databricks_dir: Path
    build_dir: Path
    reports_dir: Path
    workbench_data_dir: Path
    run_date: str

    @property
    def pipeline_dir(self) -> Path:
        return self.databricks_dir / "pipelines"

    @property
    def warehouse_dir(self) -> Path:
        return self.build_dir / "spark-warehouse"

    @property
    def migration_map(self) -> Path:
        return self.databricks_dir / "migration_map.yml"


def load_settings() -> Settings:
    root = _path("KCV_REPO_ROOT", Path(__file__).resolve().parent.parent)
    return Settings(
        repo_root=root,
        oracle_dir=_path("KCV_ORACLE_DIR", root / "oracle"),
        informatica_dir=_path("KCV_INFORMATICA_DIR", root / "informatica"),
        ops_dir=_path("KCV_OPS_DIR", root / "legacy_ops"),
        snapshot_dir=_path("KCV_SNAPSHOT_DIR", root / "exadata_snapshot"),
        landing_dir=_path("KCV_LANDING_DIR", root / "landing"),
        golden_dir=_path("KCV_GOLDEN_DIR", root / "golden"),
        databricks_dir=_path("KCV_DATABRICKS_DIR", root / "databricks"),
        build_dir=_path("KCV_BUILD_DIR", root / "build"),
        reports_dir=_path("KCV_REPORTS_DIR", root / "reports"),
        workbench_data_dir=_path("KCV_WORKBENCH_DATA_DIR", root / "workbench" / "public" / "data"),
        run_date=os.environ.get("KCV_RUN_DATE", "2026-11-30"),
    )
