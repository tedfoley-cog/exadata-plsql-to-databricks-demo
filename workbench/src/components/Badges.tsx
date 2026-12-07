import type { Disposition, Flag, Status } from "../data";

export function DispositionBadge({ value }: { value: Disposition }) {
  return <span className={`badge disp-${value.toLowerCase()}`} data-testid="disposition-badge">{value}</span>;
}

export function StatusBadge({ value }: { value: Status }) {
  return <span className={`badge status-${value.toLowerCase()}`} data-testid="status-badge">{value}</span>;
}

export function RunBadge({ value }: { value: string | null }) {
  if (!value) return <span className="muted">—</span>;
  const cls = value === "SUCCEEDED" ? "pass" : value === "FAILED" ? "fail" : "pending";
  return <span className={`badge status-${cls}`} data-testid="run-badge">{value}</span>;
}

export function FlagChips({ flags, all = false }: { flags: Flag[]; all?: boolean }) {
  const shown = all ? flags : flags.filter((f) => f.severity !== "info");
  if (!shown.length) return <span className="muted">—</span>;
  return (
    <span className="chips">
      {shown.map((f) => (
        <span key={f.flag} className={`chip sev-${f.severity}`} title={f.note} data-testid="flag-chip">{f.flag}</span>
      ))}
    </span>
  );
}
