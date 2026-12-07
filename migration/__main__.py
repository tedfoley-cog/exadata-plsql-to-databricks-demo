"""CLI: python -m migration {inventory|pipeline|reconcile|publish|all|serve}."""
from __future__ import annotations

import argparse
import json
import os
import sys

from .config import load_settings
from .estate import load_estate
from .inventory import build_inventory


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="migration")
    parser.add_argument("command", choices=["inventory", "pipeline", "reconcile", "publish", "all", "serve"])
    parser.add_argument("--strict", action="store_true", help="exit non-zero if anything is PENDING (default: only on FAIL)")
    parser.add_argument("--host", default=os.environ.get("KCV_WORKBENCH_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("KCV_WORKBENCH_PORT", "8766")))
    args = parser.parse_args(argv)

    settings = load_settings()
    inventory = build_inventory(load_estate(settings), settings.run_date)
    settings.reports_dir.mkdir(parents=True, exist_ok=True)
    (settings.reports_dir / "inventory.json").write_text(json.dumps(inventory, indent=2, default=str), encoding="utf-8")

    def _existing() -> dict | None:
        p = settings.reports_dir / "reconciliation.json"
        return json.loads(p.read_text()) if p.exists() else None

    if args.command == "serve":
        from .server import serve

        if not (settings.workbench_data_dir / "inventory.json").exists():
            from .workbench_data import publish

            publish(inventory, _existing(), settings)
        serve(args.host, args.port)
        return 0

    rc = 0
    reconciliation = None
    if args.command in ("pipeline", "all"):
        from .pipeline import run_pipeline

        status = run_pipeline(settings)
        print(f"pipeline: {'COMPLETED' if status['ok'] else 'FAILED'} in {status['seconds']}s, {len(status['flows'])} flows")
        for err in status["errors"]:
            print("  ", err)
        if not status["ok"]:
            rc = 1
    if args.command in ("reconcile", "all"):
        from .reconcile import reconcile, write_reports

        reconciliation = reconcile(settings)
        write_reports(reconciliation, settings.reports_dir)
        s = reconciliation["summary"]
        print(f"outputs: {s}")
        for item in reconciliation["outputs"]:
            if item["status"] == "FAIL":
                print(f"  FAIL {item['name']}: {item.get('message')} {item.get('columnMismatches') or ''}")
        if s["FAIL"] or (args.strict and s["PENDING"]):
            rc = 1
    if args.command == "inventory":
        print(json.dumps(inventory["dispositionSummary"]), f"review queue: {len(inventory['reviewQueue'])}")
    if args.command in ("publish", "all", "reconcile", "inventory"):
        from .workbench_data import publish

        out = publish(inventory, reconciliation if reconciliation is not None else _existing(), settings)
        print(f"workbench data -> {out.relative_to(settings.repo_root) if out.is_relative_to(settings.repo_root) else out}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
