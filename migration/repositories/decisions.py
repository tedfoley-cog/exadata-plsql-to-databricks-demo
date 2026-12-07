"""File-backed store for rationalization decisions recorded in the workbench."""
from __future__ import annotations

import json
import re
import threading
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

DISPOSITIONS = {"CONVERT", "REPLATFORM", "REPLACE", "MIGRATE", "RETIRE"}
EMAIL = re.compile(r"^[A-Za-z0-9._%+-]+@kcv\.example$")
ASSET_KEY = re.compile(r"^(package|trigger|view|mview|job|mapping|workflow|paramfile|table|sequence|type):[\w-]+$")


class ValidationError(ValueError):
    def __init__(self, errors: dict[str, str]):
        super().__init__("; ".join(f"{k}: {v}" for k, v in errors.items()))
        self.errors = errors


def validate(payload: dict[str, Any], as_of: str, flagged_assets: set[str]) -> dict[str, Any]:
    errors: dict[str, str] = {}
    key = str(payload.get("assetKey", ""))
    if not ASSET_KEY.match(key):
        errors["assetKey"] = "Choose an asset from the inventory."
    disposition = str(payload.get("disposition", ""))
    if disposition not in DISPOSITIONS:
        errors["disposition"] = "Choose a disposition."
    owner = str(payload.get("owner", "")).strip()
    if not EMAIL.match(owner):
        errors["owner"] = "Owner must be a @kcv.example email address."
    target = str(payload.get("targetDate", ""))
    try:
        if date.fromisoformat(target) < date.fromisoformat(as_of):
            errors["targetDate"] = f"Target date must be on or after the run date ({as_of})."
    except ValueError:
        errors["targetDate"] = "Enter a target date (YYYY-MM-DD)."
    justification = str(payload.get("justification", "")).strip()
    if len(justification) < 20:
        errors["justification"] = "Justification must be at least 20 characters."
    reviewed = bool(payload.get("reviewedFlags"))
    if key in flagged_assets and not reviewed:
        errors["reviewedFlags"] = "This asset has human-review flags; confirm you reviewed them."
    if errors:
        raise ValidationError(errors)
    return {
        "assetKey": key, "assetName": str(payload.get("assetName", key))[:200], "disposition": disposition, "owner": owner,
        "targetDate": target, "justification": justification[:2000], "reviewedFlags": reviewed,
        "recordedAt": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


class DecisionRepository:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()

    def list(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        return json.loads(self.path.read_text(encoding="utf-8"))

    def upsert(self, decision: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            rows = [d for d in self.list() if d["assetKey"] != decision["assetKey"]]
            self._write([decision, *rows])
        return decision

    def delete(self, asset_key: str) -> bool:
        with self._lock:
            rows = self.list()
            kept = [d for d in rows if d["assetKey"] != asset_key]
            self._write(kept)
        return len(kept) != len(rows)

    def _write(self, rows: list[dict[str, Any]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(rows, indent=2), encoding="utf-8")
        tmp.replace(self.path)
