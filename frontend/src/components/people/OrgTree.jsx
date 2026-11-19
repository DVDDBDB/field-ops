import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ChevronRight, Search, UserCog } from "lucide-react";
import { useApi } from "@/lib/hooks";
import { useSession } from "@/lib/auth";
import { Chip, DemoBadge, ErrorBox, Loading } from "@/components/common";
import { ReassignDialog } from "@/components/people/PersonDialogs";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const ROLE_TONE = { super_admin: "error", admin: "orange", regional_manager: "info", supervisor: "success", field_employee: "neutral" };

function countAll(n) {
  return (n.children || []).reduce((s, c) => s + 1 + countAll(c), 0);
}
function filterTree(nodes, q) {
  if (!q) return nodes;
  return nodes
    .map((n) => {
      const kids = filterTree(n.children || [], q);
      return n.name.toLowerCase().includes(q) || kids.length ? { ...n, children: kids, _hit: true } : null;
    })
    .filter(Boolean);
}

function Node({ n, depth, q, onReassign, canReassign }) {
  const [open, setOpen] = useState(depth < 2);
  const navigate = useNavigate();
  const kids = n.children || [];
  const expanded = open || !!q;
  return (
    <li>
      <div className={cn("group flex items-center gap-2 rounded-lg py-1.5 pr-2 transition-colors hover:bg-muted/60")} style={{ paddingLeft: depth * 22 + 8 }} data-testid={`org-node-${n.id}`}>
        <button onClick={() => setOpen((o) => !o)} disabled={!kids.length} aria-label={expanded ? "Collapse" : "Expand"} aria-expanded={expanded} className="flex h-6 w-6 items-center justify-center rounded text-muted-foreground disabled:opacity-0" data-testid={`org-toggle-${n.id}`}>
          <ChevronRight className={cn("h-4 w-4 transition-transform", expanded && "rotate-90")} />
        </button>
        <button onClick={() => n.role === "field_employee" && navigate(`/people/${n.id}`)} className="text-left text-sm font-semibold hover:underline" data-testid={`org-name-${n.id}`}>{n.name}</button>
        <Chip tone={ROLE_TONE[n.role]} plain>{n.role_label}</Chip>
        {n.relation === "additional" ? <Chip tone="info" plain>Additional</Chip> : null}
        <span className="text-xs text-muted-foreground">{n.employee_code} {n.regions?.length ? `· ${n.regions.join(", ")}` : ""}</span>
        <DemoBadge show={n.is_demo} />
        {kids.length ? <span className="ml-auto rounded-full bg-muted px-2 py-px text-xs font-semibold tabular-nums" data-testid={`org-count-${n.id}`}>{n.team_count ?? countAll(n)} in team</span> : <span className="ml-auto" />}
        {canReassign && n.role === "field_employee" ? (
          <Button size="sm" variant="ghost" className="h-7 opacity-0 group-hover:opacity-100 focus:opacity-100" onClick={() => onReassign(n)} data-testid={`org-reassign-${n.id}`}><UserCog className="h-3.5 w-3.5" /> Reassign</Button>
        ) : null}
      </div>
      {expanded && kids.length ? (
        <ul>{kids.map((c) => <Node key={`${n.id}-${c.id}`} n={c} depth={depth + 1} q={q} onReassign={onReassign} canReassign={canReassign} />)}</ul>
      ) : null}
    </li>
  );
}

export function OrgTree() {
  const s = useSession();
  const tree = useApi("/org/tree");
  const [q, setQ] = useState("");
  const [target, setTarget] = useState(null);
  const person = useApi(target ? `/users/${target.id}` : null);
  const roots = useMemo(() => filterTree(tree.data?.roots || [], q.trim().toLowerCase()), [tree.data, q]);
  return (
    <div className="fp-card p-4" data-testid="org-tree">
      <div className="relative mb-3 w-[320px]">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
        <label htmlFor="org-search" className="sr-only">Search the org tree</label>
        <input id="org-search" className="fp-input h-9 pl-9" placeholder="Search people" value={q} onChange={(e) => setQ(e.target.value)} data-testid="org-search-input" />
      </div>
      <ErrorBox error={tree.error} />
      {tree.isLoading ? <Loading /> : <ul>{roots.map((n) => <Node key={n.id} n={n} depth={0} q={q} onReassign={setTarget} canReassign={s.capabilities.reassign} />)}</ul>}
      <ReassignDialog open={!!target && !!person.data} onOpenChange={(o) => !o && setTarget(null)} person={person.data} />
    </div>
  );
}
