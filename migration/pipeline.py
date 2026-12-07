"""Run the Lakeflow pipeline locally with the OSS `spark-pipelines` CLI (Spark 4.1)."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .config import Settings

FLOW_LINE = re.compile(r"Flow (?:spark_catalog\.)?(?:\w+\.)?(?P<name>\w+) has (?P<state>COMPLETED|FAILED|SKIPPED|STARTING|RUNNING)")


def _cli() -> str:
    local = Path(sys.executable).parent / "spark-pipelines"
    if local.exists():
        return str(local)
    found = shutil.which("spark-pipelines")
    if not found:
        raise RuntimeError("spark-pipelines not found; run `make setup` (installs pyspark[pipelines]).")
    return found


def resolved_spec(settings: Settings) -> Path:
    spec = (settings.pipeline_dir / "spark-pipeline.yml").read_text(encoding="utf-8")
    spec = spec.replace("file:///${REPO_ROOT}/build", settings.build_dir.as_uri())
    spec = spec.replace("kcv.snapshot_dir: exadata_snapshot", f"kcv.snapshot_dir: {settings.snapshot_dir}")
    spec = spec.replace("kcv.landing_dir: landing", f"kcv.landing_dir: {settings.landing_dir}")
    spec = spec.replace('kcv.run_date: "2026-11-30"', f'kcv.run_date: "{settings.run_date}"')
    out = settings.pipeline_dir / ".spark-pipeline.local.yml"
    out.write_text(spec, encoding="utf-8")
    return out


def run_pipeline(settings: Settings, full_refresh: bool = True) -> dict:
    # The local catalog is in-memory, so every run rebuilds the warehouse from scratch.
    for stale in (settings.warehouse_dir, settings.build_dir / "pipeline-storage"):
        shutil.rmtree(stale, ignore_errors=True)
    settings.build_dir.mkdir(parents=True, exist_ok=True)
    spec = resolved_spec(settings)
    cmd = [_cli(), "run", "--spec", str(spec)]
    if full_refresh:
        cmd.append("--full-refresh-all")
    started = time.time()
    bindir = str(Path(sys.executable).parent)
    env = {**os.environ, "PYSPARK_PYTHON": sys.executable, "PATH": bindir + os.pathsep + os.environ.get("PATH", "")}
    proc = subprocess.run(cmd, cwd=settings.build_dir, capture_output=True, text=True, env=env)
    log = proc.stdout + proc.stderr
    (settings.build_dir / "pipeline.log").write_text(log, encoding="utf-8")
    flows: dict[str, str] = {}
    for m in FLOW_LINE.finditer(log):
        flows[m.group("name")] = m.group("state")
    errors = [line for line in log.splitlines() if "Exception" in line or "Error:" in line][:10]
    status = {
        "ok": proc.returncode == 0 and "Run is COMPLETED" in log,
        "returncode": proc.returncode,
        "seconds": round(time.time() - started, 1),
        "flows": [{"table": k, "state": v} for k, v in sorted(flows.items())],
        "errors": errors,
        "finishedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    (settings.build_dir / "pipeline_status.json").write_text(json.dumps(status, indent=2), encoding="utf-8")
    return status
