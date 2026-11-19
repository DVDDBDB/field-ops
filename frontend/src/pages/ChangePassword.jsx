import { useState } from "react";
import { useAuth } from "@/lib/auth";
import { ErrorBox, Field, Spinner } from "@/components/common";
import { Button } from "@/components/ui/button";

export default function ChangePassword() {
  const { changePassword, logout } = useAuth();
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const submit = async (e) => {
    e.preventDefault();
    if (pw !== pw2) return setError(new Error("Passwords don't match"));
    setBusy(true);
    setError(null);
    try {
      await changePassword(pw);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="flex min-h-screen items-center justify-center bg-background px-6">
      <form onSubmit={submit} className="fp-card w-full max-w-md space-y-4 p-8" data-testid="change-password-form">
        <h1 className="text-2xl font-bold">Set a new password</h1>
        <p className="text-sm text-muted-foreground">You signed in with a temporary password. Choose a new one to continue.</p>
        <ErrorBox error={error} />
        <Field label="New password" htmlFor="new-password">
          <input id="new-password" type="password" className="fp-input" value={pw} onChange={(e) => setPw(e.target.value)} data-testid="new-password-input" required />
        </Field>
        <Field label="Confirm password" htmlFor="confirm-password">
          <input id="confirm-password" type="password" className="fp-input" value={pw2} onChange={(e) => setPw2(e.target.value)} data-testid="confirm-password-input" required />
        </Field>
        <div className="flex gap-2">
          <Button type="submit" disabled={busy} className="flex-1" data-testid="change-password-submit">
            {busy ? <Spinner /> : "Save password"}
          </Button>
          <Button type="button" variant="outline" onClick={logout} data-testid="change-password-logout">
            Sign out
          </Button>
        </div>
      </form>
    </div>
  );
}
