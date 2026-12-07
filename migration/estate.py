"""Parse the legacy estate as checked out: Oracle DDL/PL/SQL, DBMS_SCHEDULER jobs, PowerCenter XML and parameter files,
plus the operational evidence exported with it (scheduler history, PowerCenter session log, downstream consumers)."""
from __future__ import annotations

import csv
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import Settings


@dataclass
class Asset:
    kind: str
    id: str
    name: str
    file: str
    source: str
    line: int = 1
    reads: set[str] = field(default_factory=set)
    writes: set[str] = field(default_factory=set)
    calls: set[str] = field(default_factory=set)
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def key(self) -> str:
        return f"{self.kind}:{self.id}"


@dataclass
class Estate:
    assets: dict[str, Asset]
    ops: dict[str, list[dict[str, str]]]
    root: Path

    def of(self, kind: str) -> list[Asset]:
        return [a for a in self.assets.values() if a.kind == kind]


def strip_sql_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    return re.sub(r"('(?:[^']|'')*')|--[^\n]*", lambda m: m.group(1) or "", text)


WRITE = re.compile(r"\b(?:INSERT\s+INTO|MERGE\s+INTO|UPDATE|DELETE\s+FROM|TRUNCATE\s+TABLE)\s+(\w+)", re.I)
READ = re.compile(r"\b(?:FROM|JOIN|USING|INTO)\s+(\w+)", re.I)
CALL = re.compile(r"\b(pkg_\w+)\.(\w+)", re.I)
MVIEW_REFRESH = re.compile(r"DBMS_MVIEW\.REFRESH\s*\(\s*'(\w+)'", re.I)


def _rel(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix() if path.is_relative_to(root) else path.as_posix()


def _sql_deps(asset: Asset, relations: set[str]) -> None:
    body = strip_sql_comments(asset.source)
    asset.writes |= {m.upper() for m in WRITE.findall(body) if m.upper() in relations}
    asset.reads |= {m.upper() for m in READ.findall(body) if m.upper() in relations} - asset.writes
    asset.calls |= {p.upper() for p, _ in CALL.findall(body) if p.upper() != asset.id}
    asset.calls |= {m.upper() for m in MVIEW_REFRESH.findall(body)}


def _subprograms(source: str) -> list[dict[str, Any]]:
    body_at = re.search(r"CREATE\s+OR\s+REPLACE\s+PACKAGE\s+BODY", source, re.I)
    if not body_at:
        return []
    offset = source[: body_at.start()].count("\n")
    body = source[body_at.start():]
    out = []
    for m in re.finditer(r"^\s{4}(PROCEDURE|FUNCTION)\s+(\w+)", body, re.M | re.I):
        end = re.search(rf"^\s{{4}}END\s+{m.group(2)}\s*;", body[m.end():], re.M | re.I)
        text = body[m.start(): m.end() + (end.end() if end else 0)]
        line = offset + body[: m.start()].count("\n") + 1
        out.append({"name": m.group(2).upper(), "type": m.group(1).upper(), "line": line, "lines": text.count("\n") + 1,
                    "recursive": bool(re.search(rf"\b{m.group(2)}\s*\(", text[len(m.group(0)):], re.I))})
    return out


def _parse_oracle(settings: Settings, assets: dict[str, Asset]) -> None:
    ora, root = settings.oracle_dir, settings.repo_root
    tables: dict[str, Asset] = {}
    for f in sorted((ora / "schema").glob("*.sql")):
        text = f.read_text(encoding="utf-8")
        for m in re.finditer(r"CREATE\s+TABLE\s+(\w+)\s*\((.*?)\n\);", text, re.S | re.I):
            cols = [c.strip().split()[0] for c in m.group(2).split("\n")
                    if c.strip() and not re.match(r"\s*(CONSTRAINT|--)", c.strip(), re.I)]
            name = m.group(1).upper()
            comment = re.findall(r"^--\s*(.*)$", text[: m.start()].rsplit(";", 1)[-1], re.M)
            tables[name] = Asset("table", name, name.lower(), _rel(f, root), m.group(0), text[: m.start()].count("\n") + 1,
                                 meta={"columns": len(cols), "comment": " ".join(comment)})
        for m in re.finditer(r"CREATE\s+SEQUENCE\s+(\w+)", text, re.I):
            name = m.group(1).upper()
            assets[f"sequence:{name}"] = Asset("sequence", name, name.lower(), _rel(f, root), m.group(0), text[: m.start()].count("\n") + 1)
    assets.update({t.key: t for t in tables.values()})

    objects: list[Asset] = []
    for sub, kind, pattern in [("types", "type", r"CREATE\s+OR\s+REPLACE\s+TYPE\s+(\w+)"),
                               ("packages", "package", r"CREATE\s+OR\s+REPLACE\s+PACKAGE\s+(\w+)"),
                               ("triggers", "trigger", r"CREATE\s+OR\s+REPLACE\s+TRIGGER\s+(\w+)"),
                               ("views", "view", r"CREATE\s+OR\s+REPLACE\s+VIEW\s+(\w+)"),
                               ("mviews", "mview", r"CREATE\s+MATERIALIZED\s+VIEW\s+(\w+)")]:
        for f in sorted((ora / sub).glob("*.sql")):
            text = f.read_text(encoding="utf-8")
            m = re.search(pattern, text, re.I)
            if not m:
                continue
            name = m.group(1).upper()
            a = Asset(kind, name, name.lower(), _rel(f, root), text, meta={"lines": text.count("\n") + 1})
            if kind == "package":
                a.meta["subprograms"] = _subprograms(text)
                a.meta["header"] = re.findall(r"^\s*--\s*(.*)$", text.split("PACKAGE BODY")[0], re.M)
            if kind == "trigger":
                on = re.search(r"\bON\s+(\w+)", text, re.I)
                a.meta["table"] = on.group(1).upper() if on else None
            objects.append(a)
    relations = set(tables) | {o.id for o in objects if o.kind in ("view", "mview")}
    for a in objects:
        _sql_deps(a, relations)
        if a.kind == "trigger" and a.meta.get("table"):
            a.writes.add(a.meta["table"])
        assets[a.key] = a

    jobs_file = ora / "jobs" / "scheduler_jobs.sql"
    if jobs_file.exists():
        text = jobs_file.read_text(encoding="utf-8")
        for m in re.finditer(r"DBMS_SCHEDULER\.CREATE_JOB\((.*?)\);\s*$", text, re.S | re.I | re.M):
            args = dict(re.findall(r"(\w+)\s*=>\s*('(?:[^']|'')*'|[^,\n]+)", m.group(1)))
            val = {k.lower(): v.strip().strip("'").replace("''", "'") for k, v in args.items()}
            name = val["job_name"].upper()
            a = Asset("job", name, name, _rel(jobs_file, root), m.group(0), text[: m.start()].count("\n") + 1,
                      meta={"action": val.get("job_action"), "repeat": val.get("repeat_interval"),
                            "enabled": val.get("enabled", "TRUE").upper() == "TRUE", "comments": val.get("comments", "")})
            a.calls |= {p.upper() for p, _ in CALL.findall(val.get("job_action", ""))}
            _sql_deps(a, set(tables))
            assets[a.key] = a


def _attrs(el: ET.Element) -> dict[str, str]:
    return {a.get("NAME", ""): a.get("VALUE", "") for a in el.findall("ATTRIBUTE") + el.findall("TABLEATTRIBUTE")}


def _parse_informatica(settings: Settings, assets: dict[str, Asset]) -> None:
    root = settings.repo_root
    for f in sorted(settings.informatica_dir.rglob("*.XML")):
        text = f.read_text(encoding="utf-8")
        tree = ET.fromstring(re.sub(r"<!DOCTYPE[^>]*>", "", text))
        folder = tree.find(".//FOLDER")
        for mp in tree.iter("MAPPING"):
            name = mp.get("NAME", "")
            trans = [{"name": t.get("NAME"), "type": t.get("TYPE"), "description": t.get("DESCRIPTION", ""),
                      "fields": [{"name": p.get("NAME"), "port": p.get("PORTTYPE"), "expression": p.get("EXPRESSION")}
                                 for p in t.findall("TRANSFORMFIELD") if p.get("EXPRESSION") and p.get("EXPRESSION") != p.get("NAME")],
                      "attributes": {k: v for k, v in _attrs(t).items() if v and k != "Tracing Level"},
                      "groups": [{"name": g.get("NAME"), "expression": g.get("EXPRESSION")} for g in t.findall("GROUP") if g.get("EXPRESSION")]}
                     for t in mp.findall("TRANSFORMATION")]
            sources = [s.get("NAME") for s in tree.iter("SOURCE")]
            targets = [t.get("NAME").upper() for t in tree.iter("TARGET")]
            flat = {s.get("NAME"): {k.lower(): v for k, v in (s.find("FLATFILE").attrib if s.find("FLATFILE") is not None else {}).items()}
                    for s in tree.iter("SOURCE")}
            a = Asset("mapping", name, name, _rel(f, root), text, meta={
                "folder": folder.get("NAME") if folder is not None else "", "description": mp.get("DESCRIPTION", ""),
                "sources": sources, "sourceFormat": flat, "targets": targets, "transformations": trans,
                "variables": [v.get("NAME") for v in mp.findall("MAPPINGVARIABLE")],
                "connectors": len(mp.findall("CONNECTOR"))})
            a.writes |= set(targets)
            lookup_tables = {t["attributes"].get("Lookup table name", "").upper() for t in trans if t["type"] == "Lookup Procedure"}
            a.reads |= {x for x in lookup_tables if x}
            assets[a.key] = a
        for wf in tree.iter("WORKFLOW"):
            name = wf.get("NAME", "")
            sessions = [{"name": s.get("NAME"), "mapping": s.get("MAPPINGNAME"),
                         "reader": {k: v for x in s.findall("SESSIONEXTENSION") if x.get("TYPE") == "READER" for k, v in _attrs(x).items()},
                         "attributes": _attrs(s)} for s in tree.iter("SESSION")]
            tasks = [{"name": t.get("NAME"), "type": t.get("TYPE"), "description": t.get("DESCRIPTION", ""),
                      "command": " ".join(v.get("VALUE", "") for v in t.findall("VALUEPAIR"))} for t in wf.findall("TASK")]
            links = [{"from": li.get("FROMTASK"), "to": li.get("TOTASK"), "condition": li.get("CONDITION", "")} for li in wf.findall("WORKFLOWLINK")]
            sched = wf.find("SCHEDULER/SCHEDULEINFO")
            start = sched.find("STARTOPTIONS") if sched is not None else None
            a = Asset("workflow", name, name, _rel(f, root), text, meta={
                "description": wf.get("DESCRIPTION", ""), "sessions": sessions, "tasks": tasks, "links": links,
                "schedule": {"type": sched.get("SCHEDULETYPE") if sched is not None else None,
                             "start": f"{start.get('STARTDATE')} {start.get('STARTTIME')}" if start is not None else None},
                "server": wf.get("SERVERNAME")})
            a.calls |= {s["mapping"] for s in sessions}
            assets[a.key] = a
    for f in sorted(settings.informatica_dir.rglob("*.par")):
        text = f.read_text(encoding="utf-8")
        sections: dict[str, dict[str, str]] = {}
        current = ""
        for line in text.splitlines():
            if line.startswith("["):
                current = line.strip("[]")
                sections[current] = {}
            elif "=" in line and current:
                k, v = line.split("=", 1)
                sections[current][k.strip()] = v.strip()
        a = Asset("paramfile", f.stem, f.name, _rel(f, root), text, meta={"sections": sections})
        assets[a.key] = a


def _read_ops(settings: Settings) -> dict[str, list[dict[str, str]]]:
    out = {}
    for name in ("dba_scheduler_job_run_details", "infa_rep_sess_log", "downstream_consumers"):
        p = settings.ops_dir / f"{name}.csv"
        out[name] = list(csv.DictReader(p.open(encoding="utf-8"))) if p.exists() else []
    return out


def load_estate(settings: Settings) -> Estate:
    assets: dict[str, Asset] = {}
    _parse_oracle(settings, assets)
    _parse_informatica(settings, assets)
    return Estate(assets, _read_ops(settings), settings.repo_root)
