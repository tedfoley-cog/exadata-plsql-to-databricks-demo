import { createContext, useContext, useEffect, useState } from "react";

export type Disposition = "CONVERT" | "REPLATFORM" | "REPLACE" | "MIGRATE" | "RETIRE";
export type Status = "PASS" | "FAIL" | "PENDING";
export type Kind = "package" | "trigger" | "view" | "mview" | "job" | "mapping" | "workflow" | "paramfile" | "table" | "sequence" | "type";

export interface Flag { flag: string; severity: "info" | "review" | "high"; note: string; lines: number[] }
export interface RunEvent { at: string; status: string; info: string; task?: string }
export interface Runs { runs90d: number; failed90d: number; lastRun: string | null; lastStatus: string | null; lastInfo: string | null; history?: RunEvent[] }
export interface Consumer { name: string; type: string; owner: string; lastAccess: string; access90d: number }

export interface Asset {
  key: string; kind: Kind; id: string; name: string; file: string; line: number; lines: number;
  reads: string[]; writes: string[]; calls: string[]; calledBy: string[]; flags: Flag[]; disposition: Disposition; reason: string;
  target: string | null; runs: Runs | null; consumers: Consumer[]; meta: Record<string, unknown>; source: string;
}
export interface LineageNode { id: string; label: string; kind: string; type?: string; owner?: string; lastAccess?: string; access90d?: number }
export interface ChainStep { id: string; label: string; kind: string; dependsOn: string[]; asset?: string; detail?: string }

export interface Inventory {
  system: string; runDate: string; snapshotAsOf: string; counts: Record<string, number>; dispositionSummary: Record<string, number>;
  flagSummary: Record<string, number>; assets: Asset[];
  reviewQueue: { key: string; kind: Kind; id: string; name: string; disposition: Disposition; flags: Flag[] }[];
  lineage: { nodes: LineageNode[]; edges: { from: string; to: string; kind: string }[] }; closeChain: ChainStep[];
}

export interface OutputRecon {
  name: string; oracle: string; target: string; keys: string[]; status: Status; message?: string; oracleRows?: number; targetRows?: number;
  matchedRows?: number; mismatchedRows?: number; missingInDatabricks?: number; extraInDatabricks?: number;
  duplicateKeys?: { oracle: number; databricks: number }; columnMismatches?: Record<string, number>; missingColumns?: string[]; extraColumns?: string[];
  samples?: { key: Record<string, string>; column: string; oracle: unknown; databricks: unknown }[];
}
export interface Reconciliation { runDate: string; generatedAt: string; summary: Record<Status, number>; outputs: OutputRecon[] }
export interface LandingFile { file: string; header: string[]; rows: string[][]; total: number; tail: string[] | null }
export interface TargetFile { path: string; lines: number; content: string }
export interface PipelineStatus { ok: boolean | null; seconds?: number; flows: { table: string; state: string }[]; errors?: string[]; finishedAt?: string }

export interface WorkbenchData {
  inventory: Inventory; reconciliation: Reconciliation | null; landing: LandingFile[]; targetFiles: TargetFile[]; pipeline: PipelineStatus;
}

async function getJson<T>(name: string, optional = false): Promise<T | null> {
  const res = await fetch(`${import.meta.env.BASE_URL}data/${name}.json`, { cache: "no-store" });
  if (!res.ok) {
    if (optional) return null;
    throw new Error(`data/${name}.json: HTTP ${res.status} (run \`make inventory\` to publish workbench data)`);
  }
  return (await res.json()) as T;
}

export async function loadAll(): Promise<WorkbenchData> {
  const [inventory, reconciliation, landing, targetFiles, pipeline] = await Promise.all([
    getJson<Inventory>("inventory"), getJson<Reconciliation>("reconciliation", true), getJson<LandingFile[]>("landing"),
    getJson<TargetFile[]>("target_files"), getJson<PipelineStatus>("pipeline_status", true),
  ]);
  return { inventory: inventory!, reconciliation, landing: landing!, targetFiles: targetFiles!, pipeline: pipeline ?? { ok: null, flows: [] } };
}

export function useWorkbenchLoader() {
  const [data, setData] = useState<WorkbenchData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  useEffect(() => {
    loadAll().then(setData).catch((e: Error) => setError(e.message));
  }, [version]);
  return { data, error, reload: () => setVersion((v) => v + 1) };
}

export const DataCtx = createContext<{ data: WorkbenchData; reload: () => void } | null>(null);

export function useData(): WorkbenchData {
  const c = useContext(DataCtx);
  if (!c) throw new Error("DataCtx missing");
  return c.data;
}

export function useReload(): () => void {
  const c = useContext(DataCtx);
  if (!c) throw new Error("DataCtx missing");
  return c.reload;
}

export const KIND_LABEL: Record<string, string> = {
  package: "PL/SQL package", trigger: "Trigger", view: "View", mview: "Materialized view", job: "Scheduler job", mapping: "PowerCenter mapping",
  workflow: "PowerCenter workflow", paramfile: "Parameter file", table: "Table", sequence: "Sequence", type: "Object type",
  file: "Landing file", consumer: "Downstream consumer",
};

export const KIND_COLOR: Record<string, string> = {
  package: "#c2410c", trigger: "#b91c1c", view: "#0e7490", mview: "#0e7490", job: "#7c3aed", mapping: "#2563eb", workflow: "#1d4ed8",
  paramfile: "#64748b", table: "#475569", sequence: "#94a3b8", type: "#94a3b8", file: "#15803d", consumer: "#db2777",
};

export function fmtNum(v: unknown, digits = 2): string {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "number") return Number.isInteger(v) ? v.toLocaleString("en-US") : v.toLocaleString("en-US", { maximumFractionDigits: digits + 2 });
  return String(v);
}
