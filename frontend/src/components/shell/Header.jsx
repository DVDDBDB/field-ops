import { useNavigate, NavLink } from "react-router-dom";
import { useState } from "react";
import { BellRing, Link2, LogOut, Menu, Monitor, Moon, Sun } from "lucide-react";
import { NotificationPrefsDialog } from "@/components/NotificationPrefsDialog";
import { ConnectionsDialog } from "@/components/ConnectionsDialog";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { useAuth } from "@/lib/auth";
import { useThemePref } from "@/lib/theme";
import { Avatar, Segmented } from "@/components/common";
import { FocusSwitcher } from "@/components/shell/FocusSwitcher";
import { NotificationBell } from "@/components/shell/NotificationBell";
import { NAV } from "@/components/shell/nav";

function ThemeSwitch() {
  const { theme, setTheme } = useThemePref();
  const icons = { light: Sun, dark: Moon, system: Monitor };
  return (
    <div role="radiogroup" aria-label="Theme" className="inline-flex rounded-lg border border-border bg-muted/60 p-0.5" data-testid="theme-switch">
      {["light", "dark", "system"].map((t) => {
        const I = icons[t];
        return (
          <button
            key={t}
            role="radio"
            aria-checked={theme === t}
            aria-label={`${t[0].toUpperCase()}${t.slice(1)} theme`}
            title={`${t[0].toUpperCase()}${t.slice(1)}`}
            data-testid={`theme-${t}-button`}
            onClick={() => setTheme(t)}
            className={`flex h-8 w-8 items-center justify-center rounded-md transition-all ${theme === t ? "bg-card text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground"}`}
          >
            <I className="h-4 w-4" />
          </button>
        );
      })}
    </div>
  );
}

function MobileNav() {
  const { session } = useAuth();
  const caps = session.capabilities || {};
  return (
    <DropdownMenu>
      <DropdownMenuTrigger className="flex h-9 w-9 items-center justify-center rounded-lg border border-border lg:hidden" aria-label="Menu" data-testid="mobile-nav-button">
        <Menu className="h-4 w-4" />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-56">
        {NAV.filter((n) => !n.show || n.show(caps)).map((n) => (
          <DropdownMenuItem key={n.to} asChild>
            <NavLink to={n.to}>{n.label}</NavLink>
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

export function Header() {
  const { session, logout } = useAuth();
  const navigate = useNavigate();
  const [prefs, setPrefs] = useState(false);
  const [connections, setConnections] = useState(false);
  const u = session.user;
  return (
    <header className="sticky top-0 z-30 flex h-16 items-center gap-3 border-b border-border bg-background/85 px-6 backdrop-blur-md xl:px-8" data-testid="app-header">
      <MobileNav />
      <FocusSwitcher />
      <div className="ml-auto flex items-center gap-2">
        <ThemeSwitch />
        <NotificationBell />
        <DropdownMenu>
          <DropdownMenuTrigger className="flex items-center gap-2.5 rounded-lg px-2 py-1.5 transition-colors hover:bg-muted" data-testid="user-menu-button">
            <Avatar name={u.name} />
            <div className="hidden text-left leading-tight md:block">
              <p className="text-sm font-semibold" data-testid="user-menu-name">
                {u.name}
              </p>
              <p className="text-[11px] text-muted-foreground" data-testid="user-menu-role">
                {u.role_label}
              </p>
            </div>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-60">
            <DropdownMenuLabel className="font-normal">
              <p className="text-sm font-semibold">{u.name}</p>
              <p className="text-xs text-muted-foreground">{u.email}</p>
            </DropdownMenuLabel>
            <DropdownMenuSeparator />
            <div className="px-2 py-1.5">
              <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">Appearance</p>
              <ThemeMenuInline />
            </div>
            <DropdownMenuSeparator />
            <DropdownMenuItem onClick={() => setPrefs(true)} data-testid="notification-prefs-menu-item">
              <BellRing className="mr-2 h-4 w-4" /> Notification preferences
            </DropdownMenuItem>
            <DropdownMenuItem onClick={() => setConnections(true)} data-testid="connections-menu-item">
              <Link2 className="mr-2 h-4 w-4" /> Connections (WhatsApp, Calendar)
            </DropdownMenuItem>
            <DropdownMenuItem
              data-testid="logout-button"
              onClick={async () => {
                await logout();
                navigate("/login");
              }}
            >
              <LogOut className="mr-2 h-4 w-4" /> Sign out
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
      <NotificationPrefsDialog open={prefs} onOpenChange={setPrefs} />
      <ConnectionsDialog open={connections} onOpenChange={setConnections} />
    </header>
  );
}

function ThemeMenuInline() {
  const { theme, setTheme } = useThemePref();
  return (
    <Segmented
      size="sm"
      value={theme}
      onChange={setTheme}
      testId="theme-menu"
      options={[
        ["light", "Light"],
        ["dark", "Dark"],
        ["system", "System"],
      ]}
    />
  );
}
