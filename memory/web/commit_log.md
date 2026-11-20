# Web commit log

## Iteration 1 — Phase 6 Admin Web Dashboard (initial build)
- **Commit**: 7125e25dc54628a8677832c3d13ba9e3f4e22c84 (base HEAD at time of build; changes uncommitted in working tree — auto-commit pending)
- **Date**: 2026-11-19T20:46Z
- **Changes**:
  - Auth (email/password, Emergent Google, demo role buttons), /web/access gate with exact field-employee message, must-change-password screen
  - Shell: role-filtered left nav, Focus switcher (supervisor → team filter on every page; employee → 360), WebSocket notification bell, Light/Dark/System saved via PUT /auth/me/preferences
  - Pages: Overview, Live map, Visits (+ global visit drawer via ?visit=), Schedule (day/week calendar DnD, list, map, bulk Assign to…, fixed confirm, conflict sheet, new meeting, Excel import), Plans, Customers, Customer detail, Follow-ups (month/week DnD + task list), Attendance, Exceptions, People & org (people, org tree, branches, departments, regions, geofences), Employee 360, Reports (PDF/Excel export), Audit log, Settings
  - Google Maps JS canvas with exact "Map unavailable: Google Maps key not configured" fallback (REACT_APP_GOOGLE_MAPS_API_KEY not set)
- **Files modified**: frontend/src/** (App.js, index.css, App.css, lib/*, components/*, pages/*), frontend/public/index.html (font + title), frontend/package.json (@tanstack/react-query)
- **Mobile files referenced**: mobile/src/api.ts, auth.tsx, theme.ts, live.ts, notifications.tsx, visits/types.ts, app/(app)/plan.tsx, person-form.tsx, person/[id].tsx, reassign.tsx, geofences.tsx, permissions.tsx

## Iteration 2 — Phase 7 web UI + custom-range bug fix
- **Commit**: see `git log` after auto-commit (base HEAD at start of iteration recorded below)
- **Date**: 2026-11-19T22:35Z
- **Changes**:
  - BUG FIX: `useFilters.set` now builds from `window.location.search` (live URL) instead of render-time params, so quick successive updates (custom From → To, Audit from/to) no longer drop each other. Affects every page using RangeControl/useFilters.
  - Overview: Needs attention panel (`/assistant/needs-attention`, Open / Reassign / Remind employee via `/assistant/remind`), hidden when assistant AI toggle off or 403
  - Exceptions: Open/Acknowledged/Resolved counts + filter, escalation column, AlertDialog (`/alerts/{id}`, acknowledge/resolve with note, escalation history); `?alert=<id>` deep link
  - New pages: /summaries (list + detail, ai_text / ai_note) and /analytics (recharts, AI insights card linking to chart sections, PDF/Excel export, route_note)
  - Customer detail: AI insights card (`/customers/{id}/insights`, refresh, apply actions)
  - Header user menu: Notification preferences dialog (`/me/notification-prefs`)
  - Settings: "Alerts & summaries" section + 5 new AI toggles
  - Plans (today) + Employee 360: PredictionPanel (`/plans/{id}/today/prediction`), shows "Prediction unavailable"
  - Notification bell links: alert / summary / customer
- **Files modified**: lib/hooks.js, App.js, components/shell/{nav.js,Header.jsx,NotificationBell.jsx}, pages/{Overview,Exceptions,CustomerDetail,Plans,Employee360,Settings}.jsx; new: components/{NeedsAttention,AlertDialog,NotificationPrefsDialog,CustomerInsights,PredictionPanel}.jsx, pages/{Summaries,Analytics}.jsx
- **Mobile files referenced**: none (Phase 7 web built from backend API + requirements)

## Iteration 3 — Keyboard-typed date fix
- **Date**: 2026-11-19T22:56Z
- **Changes**: new `components/DateInput.jsx` (`DateInput` keeps keystrokes local; commits only a full YYYY-MM-DD with year ≥ 2000 after a 600 ms pause, or immediately on blur/Enter; incomplete input reverts on blur. `DateRangeInputs` rejects from > to with "Start date must be before end date"). Used by RangeControl (Overview, Visits, Attendance, Reports, Analytics), Audit from/to, Schedule date, Plans date, Route history date. Functional-update fix in `useFilters` kept.
- **Files modified**: components/DateInput.jsx (new), components/filters.jsx, components/RouteHistoryDialog.jsx, pages/Audit.jsx, pages/Plans.jsx, pages/Schedule.jsx

## Iteration 4 — Phase 8 web UI (Ask AI, Approvals, Leave, Expenses, Task types/forms, Workload, Integrations)
- **Commit**: base 1e41c6ddc2067f9bb29a9a5c9a95bddda7cc66ea (changes uncommitted in working tree — auto-commit pending)
- **Date**: 2026-11-20T04:20Z
- **Changes**:
  - Floating Ask AI (components/AskAI.jsx) in AppShell: history, cards with deep links (employee card → /live?focus=), Confirm/Cancel action cards, rate-limit/unavailable notices; hidden when `ai_features.ask_ai` false or `/ask-ai/status` disabled. Fixed "destroy is not a function" (useEffect returned scrollIntoView's value).
  - Routes /approvals (tabs Plans/Leave/Expenses + counts, nav badge), /leave (team table, balances, who's-off calendar), /expenses (claims, detail w/ receipt via AuthImage, Admin "Mark paid", report with status totals + PDF/Excel)
  - Settings: new sections Leave & holidays (leave types, holidays, max break), Expenses (rates ₹/km, daily limits), Task types & forms (form builder with DnD reorder, versions), Integrations (WhatsApp Cloud API + test, Google Calendar setup notes; admins only); AI features adds "Ask AI" toggle + Ask AI messages/hour
  - PATCH /task-types and /leave-types replace the whole doc → web always sends every field
  - MeetingDialog: Task type select (default "Visit", sets default duration); sends task_type_id
  - VisitDrawer: custom form answers (CustomFormAnswers.jsx, version chip, photo/signature via authenticated blob) + "Employee on leave — reassign" banner; MeetingCard plane icon for leave_flag
  - Schedule: "Balance workload" (WorkloadDialog.jsx: /workload?date=tomorrow → Apply → preview /workload/apply confirm:false → Confirm)
  - Header user menu: Connections dialog (WhatsApp opt-in via /me/whatsapp, Google Calendar connect/disconnect/reconnect); Notification prefs gets WhatsApp column only when the company connected WhatsApp, otherwise shows "WhatsApp not connected — …"
  - PersonDialog (edit, field employee): Vehicle (travel allowance rate) select → travel_mode
  - Reports: new "Visit custom forms" kind (/reports/visit-forms, PDF/Excel)
- **Files modified**: App.js, components/{AskAI,AuthImage,Decisions,WorkloadDialog,ConnectionsDialog,CustomFormAnswers,NotificationPrefsDialog,MeetingDialog,VisitDrawer}.jsx, components/shell/{AppShell.jsx,Header.jsx,nav.js}, components/people/PersonDialogs.jsx, components/schedule/MeetingCard.jsx, pages/{Approvals,Leave,Expenses,Settings,Schedule,Reports,Attendance}.jsx, pages/settings/Phase8Settings.jsx, lib/{api.js,fmt.js}
- **Mobile files referenced**: mobile/app/(app)/{workload,connections,approvals,leave,expenses,ask-ai,notification-settings,person-form,meeting/[id]}.tsx, mobile/src/phase8/{CustomForm,AskAIButton,DecideSheet}.tsx

## Iteration 5 — Mark paid date defaults to today
- **Date**: 2026-11-20T04:53Z
- **Changes**: Expenses detail "Paid on" defaults to today in the company timezone (useToday); Detail keyed by expense id so the form resets per expense.
- **Files modified**: frontend/src/pages/Expenses.jsx
