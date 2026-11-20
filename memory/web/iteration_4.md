# Web iteration 4 — Phase 8
Pages/routes: /approvals, /leave, /expenses (+ ?view=report, ?id=<expense>). Settings sections: leave, expenses, task-types, integrations (admin), ai (+ask_ai).
Global: AskAI floating button + Sheet (AppShell); Connections dialog + WhatsApp prefs column (Header).
Mobile→web: workload.tsx → WorkloadDialog on Schedule; connections.tsx → ConnectionsDialog; CustomForm answers → CustomFormAnswers in VisitDrawer (web is read-only for forms — managers don't fill reports).
Known/deferred: web has no leave-apply / expense-submit forms (employee-only flows on mobile). Google Calendar & WhatsApp unverifiable without credentials. No completed demo meeting with custom answers exists in the demo company right now, so the filled-answers view was not visually verified (planned Installation visit shows "Not filled in yet").
No new dependencies. No backend changes.
