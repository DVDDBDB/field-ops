import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ChevronsUpDown, Crosshair, X } from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/command";
import { useFocus } from "@/lib/focus";
import { useEmployees, useSupervisors } from "@/lib/hooks";
import { useSession } from "@/lib/auth";

// REQ-239: pick a supervisor (filters every page to their team) or an employee (opens their 360 page).
export function FocusSwitcher() {
  const [open, setOpen] = useState(false);
  const { focus, setFocus } = useFocus();
  const s = useSession();
  const sups = useSupervisors();
  const emps = useEmployees();
  const navigate = useNavigate();
  const showSups = s.user.role !== "supervisor";

  return (
    <div className="flex items-center gap-1.5">
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger
          data-testid="focus-switcher-button"
          className="flex h-9 min-w-[240px] items-center gap-2 rounded-lg border border-border bg-card px-3 text-sm shadow-sm transition-colors hover:border-ring/50"
        >
          <Crosshair className="h-4 w-4 text-muted-foreground" />
          <span className="text-muted-foreground">Focus:</span>
          <span className="truncate font-semibold" data-testid="focus-current-label">
            {focus ? focus.name : "Everyone in my scope"}
          </span>
          <ChevronsUpDown className="ml-auto h-3.5 w-3.5 text-muted-foreground" />
        </PopoverTrigger>
        <PopoverContent align="start" className="w-[320px] p-0">
          <Command>
            <CommandInput placeholder="Search supervisors or employees…" data-testid="focus-search-input" />
            <CommandList className="max-h-[360px]">
              <CommandEmpty>No one found in your scope.</CommandEmpty>
              {showSups ? (
                <CommandGroup heading="Supervisors — filter every page to their team">
                  {(sups.data?.items || []).map((u) => (
                    <CommandItem
                      key={u.id}
                      value={`sup ${u.name}`}
                      data-testid={`focus-supervisor-${u.id}`}
                      onSelect={() => {
                        setFocus({ id: u.id, name: u.name });
                        setOpen(false);
                      }}
                    >
                      <span className="font-medium">{u.name}</span>
                      <span className="ml-auto text-xs text-muted-foreground">{(u.regions || []).map((r) => r.name).join(", ") || "No region"}</span>
                    </CommandItem>
                  ))}
                </CommandGroup>
              ) : null}
              <CommandGroup heading="Employees — open 360 page">
                {(emps.data?.items || []).map((u) => (
                  <CommandItem
                    key={u.id}
                    value={`emp ${u.name}`}
                    data-testid={`focus-employee-${u.id}`}
                    onSelect={() => {
                      setOpen(false);
                      navigate(`/people/${u.id}`);
                    }}
                  >
                    <span className="font-medium">{u.name}</span>
                    <span className="ml-auto text-xs text-muted-foreground">{u.manager?.name}</span>
                  </CommandItem>
                ))}
              </CommandGroup>
            </CommandList>
          </Command>
        </PopoverContent>
      </Popover>
      {focus ? (
        <button
          aria-label="Clear focus"
          data-testid="focus-clear-button"
          onClick={() => setFocus(null)}
          className="flex h-9 w-9 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
        >
          <X className="h-4 w-4" />
        </button>
      ) : null}
    </div>
  );
}
