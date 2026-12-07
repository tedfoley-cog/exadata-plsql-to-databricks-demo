import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import { DataCtx, useWorkbenchLoader } from "./data";
import { StoreProvider } from "./store";
import Overview from "./pages/Overview";
import Inventory from "./pages/Inventory";
import Lineage from "./pages/Lineage";
import CloseChain from "./pages/CloseChain";
import Decisions from "./pages/Decisions";
import Conversion from "./pages/Conversion";
import Reconciliation from "./pages/Reconciliation";

const NAV = [
  { to: "/", label: "Overview", id: "overview", step: "" },
  { to: "/inventory", label: "Inventory", id: "inventory", step: "1 Assess" },
  { to: "/lineage", label: "Lineage", id: "lineage", step: "1 Assess" },
  { to: "/close", label: "Nightly close", id: "close", step: "1 Assess" },
  { to: "/decisions", label: "Decisions", id: "decisions", step: "2 Rationalize" },
  { to: "/conversion", label: "Conversion", id: "conversion", step: "3 Convert" },
  { to: "/reconciliation", label: "Reconciliation", id: "reconciliation", step: "4 Reconcile" },
];

export default function App() {
  const { data, error, reload } = useWorkbenchLoader();
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">KCV</div>
          <div>
            <div className="brand-title">Migration Workbench</div>
            <div className="brand-sub">Exadata + PowerCenter → Databricks</div>
          </div>
        </div>
        <nav>
          {NAV.map((n) => (
            <NavLink key={n.to} to={n.to} end={n.to === "/"} className={({ isActive }) => `nav-link${isActive ? " active" : ""}`} data-testid={`nav-${n.id}`}>
              <span>{n.label}</span>
              {n.step && <span className="nav-step">{n.step}</span>}
            </NavLink>
          ))}
        </nav>
        {data && (
          <div className="sidebar-foot">
            <div>{data.inventory.system}</div>
            <div>Snapshot {data.inventory.snapshotAsOf} · run date {data.inventory.runDate}</div>
          </div>
        )}
      </aside>
      <main className="main">
        {error && <div className="error-banner" data-testid="load-error">{error}</div>}
        {!data && !error && <div className="loading">Loading estate…</div>}
        {data && (
          <DataCtx.Provider value={{ data, reload }}>
            <StoreProvider>
              <Routes>
                <Route path="/" element={<Overview />} />
                <Route path="/inventory" element={<Inventory />} />
                <Route path="/lineage" element={<Lineage />} />
                <Route path="/close" element={<CloseChain />} />
                <Route path="/decisions" element={<Decisions />} />
                <Route path="/conversion" element={<Conversion />} />
                <Route path="/reconciliation" element={<Reconciliation />} />
                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
            </StoreProvider>
          </DataCtx.Provider>
        )}
      </main>
    </div>
  );
}
