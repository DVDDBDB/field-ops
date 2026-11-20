import "@/App.css";
import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClientProvider } from "@tanstack/react-query";
import { Toaster } from "sonner";
import { AuthProvider, useAuth } from "@/lib/auth";
import { ThemeProvider } from "@/lib/theme";
import { FocusProvider } from "@/lib/focus";
import { SocketProvider } from "@/lib/realtime";
import { queryClient } from "@/lib/query";
import { AppShell } from "@/components/shell/AppShell";
import { RouteErrorBoundary } from "@/components/ErrorBoundary";
import { Loading, Spinner } from "@/components/common";
import Login from "@/pages/Login";
import ChangePassword from "@/pages/ChangePassword";

const Overview = lazy(() => import("@/pages/Overview"));
const LiveMap = lazy(() => import("@/pages/LiveMap"));
const Visits = lazy(() => import("@/pages/Visits"));
const Schedule = lazy(() => import("@/pages/Schedule"));
const Plans = lazy(() => import("@/pages/Plans"));
const Customers = lazy(() => import("@/pages/Customers"));
const CustomerDetail = lazy(() => import("@/pages/CustomerDetail"));
const FollowUps = lazy(() => import("@/pages/FollowUps"));
const Attendance = lazy(() => import("@/pages/Attendance"));
const Exceptions = lazy(() => import("@/pages/Exceptions"));
const People = lazy(() => import("@/pages/People"));
const Employee360 = lazy(() => import("@/pages/Employee360"));
const Reports = lazy(() => import("@/pages/Reports"));
const Audit = lazy(() => import("@/pages/Audit"));
const Settings = lazy(() => import("@/pages/Settings"));
const Summaries = lazy(() => import("@/pages/Summaries"));
const Analytics = lazy(() => import("@/pages/Analytics"));
const Approvals = lazy(() => import("@/pages/Approvals"));
const Leave = lazy(() => import("@/pages/Leave"));
const Expenses = lazy(() => import("@/pages/Expenses"));

function Gate() {
  const { status, session, retry } = useAuth();
  if (status === "loading")
    return (
      <div className="flex h-screen items-center justify-center text-muted-foreground" data-testid="app-loading">
        <Spinner className="h-6 w-6" />
      </div>
    );
  if (status === "offline")
    return (
      <div className="flex h-screen flex-col items-center justify-center gap-3" data-testid="offline-state">
        <p className="font-semibold">{"Can't reach the server. Check your connection and try again."}</p>
        <button className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground" onClick={retry} data-testid="offline-retry-button">
          Retry
        </button>
      </div>
    );
  if (status !== "signedIn") return <Navigate to="/login" replace />;
  if (session?.must_change_password) return <ChangePassword />;
  return (
    <SocketProvider>
      <AppShell />
    </SocketProvider>
  );
}

const page = (El) => (
  <RouteErrorBoundary>
    <Suspense fallback={<Loading rows={6} />}>
      <El />
    </Suspense>
  </RouteErrorBoundary>
);

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <ThemeProvider>
          <FocusProvider>
            <BrowserRouter>
              <Routes>
                <Route path="/login" element={<Login />} />
                <Route element={<Gate />}>
                  <Route index element={page(Overview)} />
                  <Route path="live" element={page(LiveMap)} />
                  <Route path="visits" element={page(Visits)} />
                  <Route path="schedule" element={page(Schedule)} />
                  <Route path="plans" element={page(Plans)} />
                  <Route path="customers" element={page(Customers)} />
                  <Route path="customers/:id" element={page(CustomerDetail)} />
                  <Route path="follow-ups" element={page(FollowUps)} />
                  <Route path="attendance" element={page(Attendance)} />
                  <Route path="exceptions" element={page(Exceptions)} />
                  <Route path="people" element={page(People)} />
                  <Route path="people/:id" element={page(Employee360)} />
                  <Route path="reports" element={page(Reports)} />
                  <Route path="audit" element={page(Audit)} />
                  <Route path="settings" element={page(Settings)} />
                  <Route path="summaries" element={page(Summaries)} />
                  <Route path="analytics" element={page(Analytics)} />
                  <Route path="approvals" element={page(Approvals)} />
                  <Route path="leave" element={page(Leave)} />
                  <Route path="expenses" element={page(Expenses)} />
                  <Route path="*" element={<Navigate to="/" replace />} />
                </Route>
              </Routes>
            </BrowserRouter>
            <Toaster position="bottom-right" richColors closeButton />
          </FocusProvider>
        </ThemeProvider>
      </AuthProvider>
    </QueryClientProvider>
  );
}

export default App;
