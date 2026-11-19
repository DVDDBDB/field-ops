import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { ArrowRight, Navigation, ShieldCheck } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { Field, Spinner } from "@/components/common";
import { Button } from "@/components/ui/button";

const DEMO = [
  ["super_admin", "Super Admin", "Vikram Mehta"],
  ["admin", "Admin", "Priya Sharma"],
  ["regional_manager", "Regional Manager", "Ananya Iyer"],
  ["supervisor", "Supervisor", "Sneha Patil"],
];

function BrandPanel() {
  return (
    <div className="relative hidden overflow-hidden bg-[#16241a] p-12 text-white lg:flex lg:w-[46%] lg:flex-col">
      <div className="pointer-events-none absolute -right-40 -top-40 h-[520px] w-[520px] rounded-full border border-white/5" />
      <div className="pointer-events-none absolute -right-20 -top-20 h-[360px] w-[360px] rounded-full border border-white/5" />
      <div className="flex items-center gap-2.5">
        <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#8DB295] text-[#0A120D]">
          <Navigation className="h-5 w-5" />
        </span>
        <span className="text-lg font-bold">FieldPilot AI</span>
      </div>
      <div className="mt-auto max-w-md">
        <p className="text-[11px] font-semibold uppercase tracking-[0.2em] text-[#8DB295]">Admin dashboard</p>
        <h2 className="mt-4 text-4xl font-bold leading-tight tracking-tight">Run the whole field operation from one screen.</h2>
        <p className="mt-4 text-base leading-relaxed text-white/60">
          Live positions, visits by status, drag-and-drop schedules, follow-ups and exportable reports — each manager sees exactly what their role allows.
        </p>
        <div className="mt-10 grid grid-cols-3 gap-3">
          {[
            ["Live map", "WebSocket"],
            ["Schedules", "Drag & drop"],
            ["Reports", "PDF · Excel"],
          ].map(([a, b]) => (
            <div key={a} className="rounded-xl border border-white/10 bg-white/5 p-3">
              <p className="text-sm font-semibold">{a}</p>
              <p className="text-xs text-white/50">{b}</p>
            </div>
          ))}
        </div>
      </div>
      <p className="mt-12 flex items-center gap-2 text-xs text-white/40">
        <ShieldCheck className="h-3.5 w-3.5" /> Real GPS and mapping data only. Nothing is made up.
      </p>
    </div>
  );
}

export default function Login() {
  const { status, login, demoLogin, googleLogin, authError, setAuthError } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);
  if (status === "signedIn") return <Navigate to="/" replace />;

  const go = async (key, fn) => {
    setBusy(key);
    setError(null);
    setAuthError(null);
    try {
      await fn();
      navigate("/", { replace: true });
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(null);
    }
  };
  const shown = error || authError;

  return (
    <div className="flex min-h-screen bg-background">
      <BrandPanel />
      <div className="flex flex-1 items-center justify-center px-6 py-12">
        <div className="w-full max-w-[400px] fade-up">
          <h1 className="text-3xl font-bold tracking-tight">Sign in</h1>
          <p className="mt-2 text-sm text-muted-foreground">For Super Admins, Admins, Regional Managers and Supervisors.</p>
          {shown ? (
            <div role="alert" data-testid="login-error-message" className="tone-error mt-6 rounded-lg px-4 py-3 text-sm font-medium">
              {shown}
            </div>
          ) : null}
          <form
            className="mt-6 space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              go("password", () => login(email.trim(), password));
            }}
          >
            <Field label="Work email" htmlFor="login-email">
              <input id="login-email" type="email" autoComplete="email" required className="fp-input h-11" value={email} onChange={(e) => setEmail(e.target.value)} data-testid="login-email-input" placeholder="you@company.in" />
            </Field>
            <Field label="Password" htmlFor="login-password">
              <input id="login-password" type="password" autoComplete="current-password" required className="fp-input h-11" value={password} onChange={(e) => setPassword(e.target.value)} data-testid="login-password-input" />
            </Field>
            <Button type="submit" className="h-11 w-full text-sm font-semibold" disabled={!!busy} data-testid="login-submit-button">
              {busy === "password" ? <Spinner /> : <>Sign in <ArrowRight className="ml-1 h-4 w-4" /></>}
            </Button>
          </form>
          <div className="my-5 flex items-center gap-3 text-xs text-muted-foreground">
            <span className="h-px flex-1 bg-border" /> or <span className="h-px flex-1 bg-border" />
          </div>
          <Button variant="outline" className="h-11 w-full gap-2 font-semibold" onClick={googleLogin} disabled={!!busy} data-testid="login-google-button">
            <svg viewBox="0 0 48 48" className="h-4 w-4" aria-hidden="true">
              <path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.9 1.2 8 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z" />
              <path fill="#FF3D00" d="M6.3 14.7l6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.9 1.2 8 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z" />
              <path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z" />
              <path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z" />
            </svg>
            Continue with Google
          </Button>
          <div className="mt-8">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
              Demo logins · Acme Field Services <span className="text-[var(--c-warning)]">(Demo)</span>
            </p>
            <div className="mt-3 grid grid-cols-2 gap-2">
              {DEMO.map(([role, label, name]) => (
                <button
                  key={role}
                  disabled={!!busy}
                  onClick={() => go(role, () => demoLogin(role))}
                  data-testid={`demo-login-${role}`}
                  className="group flex flex-col items-start rounded-xl border border-border bg-card px-3.5 py-3 text-left shadow-sm transition-all hover:-translate-y-px hover:border-ring/50 hover:shadow-md disabled:opacity-60"
                >
                  <span className="flex w-full items-center justify-between text-sm font-semibold">
                    {label}
                    {busy === role ? <Spinner className="h-3.5 w-3.5" /> : <ArrowRight className="h-3.5 w-3.5 opacity-0 transition-opacity group-hover:opacity-60" />}
                  </span>
                  <span className="text-xs text-muted-foreground">{name}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
