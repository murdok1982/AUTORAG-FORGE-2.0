import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import {
  Activity,
  BookOpenText,
  Boxes,
  Cpu,
  FlaskConical,
  LayoutDashboard,
  Library,
  Menu,
  MessageSquareText,
  Network,
  UploadCloud,
  X,
} from "lucide-react";
import { useHealth } from "../../hooks/useApi";
import { Badge } from "../ui/Badge";

const NAV = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard, code: "01" },
  { to: "/ingestion", label: "Ingesta", icon: UploadCloud, code: "02" },
  { to: "/chat", label: "Knowledge Chat", icon: MessageSquareText, code: "03" },
  { to: "/library", label: "Biblioteca", icon: Library, code: "04" },
  { to: "/graph", label: "Grafo", icon: Network, code: "05" },
  { to: "/master-index", label: "Índice maestro", icon: BookOpenText, code: "06" },
  { to: "/evaluation", label: "Evaluación", icon: FlaskConical, code: "07" },
  { to: "/system", label: "Control", icon: Cpu, code: "08" },
];

function Brand() {
  return (
    <div className="flex items-center gap-2.5">
      <div className="relative flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--accent-border)] bg-accent-soft">
        <Boxes size={16} className="text-accent" />
        <span className="absolute -right-0.5 -top-0.5 h-1.5 w-1.5 rounded-full bg-accent shadow-[0_0_8px_var(--accent)]" />
      </div>
      <div className="leading-none">
        <p className="font-display text-[13px] font-semibold tracking-tight text-ink">
          AutoRAG<span className="text-accent">·</span>Forge
        </p>
        <p className="mt-1 font-mono text-[9px] uppercase tracking-[0.22em] text-muted">
          Local knowledge
        </p>
      </div>
    </div>
  );
}

function HealthFooter() {
  const { data, isError } = useHealth();
  const status = isError ? "offline" : (data?.status ?? "…");
  const tone = status === "ok" ? "success" : status === "offline" ? "danger" : "warning";
  return (
    <div className="space-y-2 rounded-xl border border-line bg-white/[0.015] p-3">
      <div className="flex items-center justify-between">
        <span className="flex items-center gap-1.5 text-[10px] uppercase tracking-[0.14em] text-muted">
          <Activity size={11} /> Sistema
        </span>
        <Badge tone={tone} dot>
          {status}
        </Badge>
      </div>
      <div className="space-y-1 font-mono text-[10px] text-[var(--text-dim)]">
        <p className="flex justify-between gap-2">
          <span>embed</span>
          <span className="truncate text-muted">{data?.embeddings.backend ?? "—"}</span>
        </p>
        <p className="flex justify-between gap-2">
          <span>worker</span>
          <span className="truncate text-muted">
            {String(data?.engines.worker?.status ?? "—")}
          </span>
        </p>
        <p className="flex justify-between gap-2">
          <span>docs</span>
          <span className="truncate text-muted">{data?.counts.documents ?? 0}</span>
        </p>
      </div>
    </div>
  );
}

function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <div className="flex h-full flex-col gap-6 p-4">
      <div className="px-1 pt-1">
        <Brand />
      </div>
      <nav className="flex-1 space-y-0.5" aria-label="Navegación principal">
        {NAV.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            onClick={onNavigate}
            className={({ isActive }) =>
              `group relative flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[12.5px] transition-colors ${
                isActive
                  ? "bg-accent-soft text-ink"
                  : "text-muted hover:bg-white/[0.035] hover:text-ink"
              }`
            }
          >
            {({ isActive }) => (
              <>
                <span
                  className={`absolute left-0 top-1/2 h-4 w-[2px] -translate-y-1/2 rounded-full transition-opacity ${
                    isActive ? "bg-accent opacity-100" : "opacity-0"
                  }`}
                />
                <item.icon
                  size={15}
                  className={isActive ? "text-accent" : "text-[var(--text-dim)] group-hover:text-muted"}
                />
                <span className="flex-1">{item.label}</span>
                <span className="font-mono text-[9px] tracking-widest text-[var(--text-dim)]">
                  {item.code}
                </span>
              </>
            )}
          </NavLink>
        ))}
      </nav>
      <div className="space-y-3">
        <HealthFooter />
        <p className="px-1 font-mono text-[9px] leading-relaxed text-[var(--text-dim)]">
          100% local · sin telemetría
          <br />
          v3.0.0 · loopback
        </p>
      </div>
    </div>
  );
}

export function AppShell() {
  const [open, setOpen] = useState(false);
  return (
    <div className="relative z-10 min-h-screen">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[258px] border-r border-line bg-[rgba(11,15,14,0.82)] backdrop-blur-xl lg:block">
        <SidebarContent />
      </aside>

      <header className="sticky top-0 z-30 flex items-center justify-between border-b border-line bg-[rgba(11,15,14,0.9)] px-4 py-3 backdrop-blur-xl lg:hidden">
        <Brand />
        <button
          type="button"
          aria-label="Abrir menú"
          aria-expanded={open}
          onClick={() => setOpen(true)}
          className="rounded-lg border border-line bg-raised p-2 text-muted"
        >
          <Menu size={18} />
        </button>
      </header>

      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <button
            type="button"
            aria-label="Cerrar menú"
            className="absolute inset-0 bg-black/70"
            onClick={() => setOpen(false)}
          />
          <aside className="absolute inset-y-0 left-0 w-[280px] animate-rise border-r border-line bg-[var(--bg)]">
            <button
              type="button"
              aria-label="Cerrar menú"
              onClick={() => setOpen(false)}
              className="absolute right-3 top-3 rounded-md p-1 text-muted hover:text-ink"
            >
              <X size={16} />
            </button>
            <SidebarContent onNavigate={() => setOpen(false)} />
          </aside>
        </div>
      )}

      <main className="px-4 py-6 sm:px-6 lg:ml-[258px] lg:px-8 lg:py-8">
        <div className="mx-auto w-full max-w-[1480px]">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
