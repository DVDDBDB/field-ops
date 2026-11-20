import { NavLink, Outlet } from "react-router-dom";
import { Navigation } from "lucide-react";
import { NAV } from "@/components/shell/nav";
import { useSession } from "@/lib/auth";
import { DemoBadge } from "@/components/common";
import { Header } from "@/components/shell/Header";
import { cn } from "@/lib/utils";
import { VisitDrawerHost } from "@/components/VisitDrawer";
import { AskAI } from "@/components/AskAI";
import { useApi } from "@/lib/hooks";



function ApprovalsBadge() {
  const q = useApi("/approvals", { refetchInterval: 60000 });
  const n = q.data?.counts?.total || 0;
  return n ? <span data-testid="nav-approvals-badge" className="ml-auto rounded-full bg-[#8DB295] px-1.5 text-[10px] font-bold leading-[18px] text-[#0A120D]">{n}</span> : null;
}

function Sidebar() {
  const s = useSession();
  const caps = s.capabilities || {};
  return (
    <aside className="sticky top-0 hidden h-screen w-[244px] shrink-0 flex-col bg-[var(--sidebar)] text-white/80 lg:flex" data-testid="sidebar">
      <div className="flex items-center gap-2.5 px-5 pb-6 pt-6">
        <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#8DB295] text-[#0A120D]">
          <Navigation className="h-4 w-4" />
        </span>
        <div className="leading-tight">
          <p className="text-[15px] font-bold text-white">FieldPilot AI</p>
          <p className="text-[11px] font-medium text-white/50">Admin dashboard</p>
        </div>
      </div>
      <nav className="flex-1 space-y-0.5 overflow-y-auto px-3" aria-label="Main">
        {NAV.filter((n) => !n.show || n.show(caps)).map((n) => (
          <NavLink
            key={n.to}
            to={n.to}
            end={n.to === "/"}
            data-testid={`nav-${n.id}`}
            className={({ isActive }) =>
              cn(
                "group flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                isActive ? "bg-white/10 text-white" : "text-white/65 hover:bg-white/5 hover:text-white",
              )
            }
          >
            {({ isActive }) => (
              <>
                <n.icon className={cn("h-[18px] w-[18px]", isActive ? "text-[#8DB295]" : "text-white/45 group-hover:text-white/80")} />
                {n.label}
                {n.badge ? <ApprovalsBadge /> : null}
              </>
            )}
          </NavLink>
        ))}
      </nav>
      <div className="m-3 rounded-xl bg-white/5 p-3">
        <p className="truncate text-xs font-semibold text-white" data-testid="sidebar-company-name">
          {s.company?.name}
        </p>
        <div className="mt-1 flex items-center gap-2 text-[11px] text-white/50">
          {s.company?.timezone} · {s.company?.currency}
          <DemoBadge show={s.company?.is_demo} className="border-[#F2C14E] text-[#F2C14E]" />
        </div>
      </div>
    </aside>
  );
}

export function AppShell() {
  return (
    <div className="flex min-h-screen bg-background">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <Header />
        <main className="mx-auto w-full max-w-[1680px] flex-1 px-6 py-6 xl:px-8" data-testid="main-content">
          <Outlet />
        </main>
        <VisitDrawerHost />
        <AskAI />
      </div>
    </div>
  );
}
