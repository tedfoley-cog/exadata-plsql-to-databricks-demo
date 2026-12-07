import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import type { Disposition } from "./data";

export interface Decision {
  assetKey: string;          // e.g. "beastMode:3103"
  assetName: string;
  disposition: Disposition;
  owner: string;
  targetDate: string;
  justification: string;
  reviewedFlags: boolean;
  recordedAt: string;
}

export type FieldErrors = Partial<Record<keyof Decision | "body", string>>;

interface Store {
  decisions: Decision[];
  loaded: boolean;
  saveDecision: (d: Omit<Decision, "recordedAt">) => Promise<FieldErrors | null>;
  removeDecision: (assetKey: string) => Promise<void>;
  decisionFor: (assetKey: string) => Decision | undefined;
}

const Ctx = createContext<Store | null>(null);

export function StoreProvider({ children }: { children: ReactNode }) {
  const [decisions, setDecisions] = useState<Decision[]>([]);
  const [loaded, setLoaded] = useState(false);
  useEffect(() => {
    fetch("/api/decisions", { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : []))
      .then((rows: Decision[]) => setDecisions(rows))
      .catch(() => setDecisions([]))
      .finally(() => setLoaded(true));
  }, []);
  const saveDecision = useCallback(async (d: Omit<Decision, "recordedAt">) => {
    const res = await fetch("/api/decisions", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(d) });
    if (res.status === 422) return ((await res.json()) as { errors: FieldErrors }).errors;
    if (!res.ok) return { body: `Server error (HTTP ${res.status}).` };
    const saved = (await res.json()) as Decision;
    setDecisions((prev) => [saved, ...prev.filter((x) => x.assetKey !== saved.assetKey)]);
    return null;
  }, []);
  const removeDecision = useCallback(async (k: string) => {
    await fetch(`/api/decisions/${encodeURIComponent(k)}`, { method: "DELETE" });
    setDecisions((prev) => prev.filter((x) => x.assetKey !== k));
  }, []);
  const value = useMemo(
    () => ({ decisions, loaded, saveDecision, removeDecision, decisionFor: (k: string) => decisions.find((d) => d.assetKey === k) }),
    [decisions, loaded, saveDecision, removeDecision],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useStore(): Store {
  const s = useContext(Ctx);
  if (!s) throw new Error("StoreProvider missing");
  return s;
}
