# FieldPilot AI — PRD

## Original problem statement
Expo (React Native) mobile app + FastAPI + MongoDB. AI field workforce management SaaS for India (8 phases, see /app/memory/product/overview.md). **Phase 1 (Foundation)** only: F-1..F-11 — JWT email/password login (bcrypt, server-side sessions, 5-fail/15-min lockout, forced temp-password change), Emergent-managed Google sign-in (existing active users only, never auto-create), company registration (multi-tenant), 5-role hierarchy + regions, employee onboarding/edit/deactivate/reassign/password reset, multiple supervisors, configurable role permissions enforced on backend, role-based homes for 5 roles, team switcher, audit log, Light/Dark/System, demo data ("Acme Field Services Pvt Ltd (Demo)"). Architecture must be ready for Phases 2–8 (company_id everywhere, central visibility service, reusable audit service, WebSocket/2dsphere-ready). OpenAPI at /api/openapi.json. Must work on Expo web + Expo Go.

## Personas
Super Admin, Admin, Regional Manager, Supervisor, Field Employee (one company each).

## Architecture
- Backend `/app/backend`: `core/` (db+index registry, models w/ BaseDocument, security, deps = auth ctx + tenant scoping, realtime scaffold), `services/` (visibility = who-sees-whom, permissions, audit, people rules), `routers/` (auth, users, org, admin = company/permissions/audit/dashboard), `seed.py` (idempotent demo seed).
- Sessions: JWT carries `sid`; `sessions` collection (TTL) is source of truth → logout/deactivate/reset revoke.
- Mobile `/app/mobile`: expo-router; `src/auth.tsx` (token in secure storage), `src/api.ts`, `src/theme.ts` (light+dark+persisted pref), `src/ui.tsx`; tabs Home/People/Org/Profile (NativeTabs on iOS 26+, JS Tabs elsewhere; FE sees Home/Profile only).

## Implemented (2026-09)
- Phase 2 (Attendance & Live GPS, F-12..F-20): consent/disclosure + withdraw, tracking settings, one-tap check-in/out with GPS, foreground tracking + native background task (installable builds), offline queue with idempotent sync, WebSocket live map (Google Maps JS in iframe/WebView; key via env), route history + playback, geofences + enter/exit events, exceptions (inactive, no signal, outside work area, GPS risk mock/jump/accuracy), sample routes. Tested: 66/66 backend tests + mobile web journeys.
- All Phase 1 REQ-1..56; journeys JRN-1..37 verified by testing agent (36/36 backend tests, all web flows) except Google completion (human-only).
- Seed: 1 SA, 1 Admin, 2 RM, 4 Supervisors, 12 FEs; Nikhil Pawar has additional supervisor Karthik Reddy; Meera Nair reports directly to Admin.

## Backlog
- P0 next: Phase 3 Customers & Site Visits. Human-verify Phase 2 background tracking/battery on an installable build; add Google Maps keys.
- P1: Phase 3 Customers & Site Visits; Phase 4 AI planner (Claude Sonnet 5.5).
- P2: Admin web dashboard (Phase 6), notifications/analytics (Phase 7), Ask AI (Phase 8).
- Small: region rename UI, audit log export, demo-data reset action.

## Phase 3 — Customers & Site Visits (2026-11-19) — DONE
- Customer/site CRM: customers (category, status Lead/Active/On hold/Inactive, tags, notes), multiple sites (address, lat/lng required, radius default = company GPS radius), contacts (+91, tap-to-call/email), Admin-managed categories, documents; scoped by Phase 1 visibility (403 out of scope / 404 cross-company).
- Meetings: priority (Urgent/High/Medium/Low) + status colours, Fixed/Flexible, overlap warning for Fixed, List / Calendar (Day/Week) / Map views. Phase 4-ready fields: sequence, eta_at, recurrence_id, carried_from_id.
- GPS-verified arrival (radius check, "Check in with reason" flag), departure with time on site, mandatory report (notes, work completed, requirements, outcome, photos, documents, voice notes), read-only after submit, manager edit logged in the audit log.
- Follow-ups (My/Team, overdue highlighting), customer and employee visit history, missed-visit detection (grace in Tracking settings) feeding Exceptions, today's meetings on employee home.
- Offline queue (time-ordered, client ids, idempotent) for arrival/departure/report/files with "N items waiting to sync" and "Synced later".
- Files in Emergent Object Storage; downloads need Bearer auth or a signed link valid 10–20 min.
- Backend files: routers/crm.py, routers/visits.py, services/crm.py, services/storage.py, seed_crm.py. Tests: tests/test_fieldpilot_phase3.py (29/29).

## Backlog
- P1 (Phase 4): route optimisation, ETAs, recurring meetings, carry-forward, reminders.
- P1 (Phase 5): AI transcription and summaries for voice notes and reports.
- P2: native date/time pickers; a persistent offline queue for files on web (the in-browser copy is lost if the page is reloaded).

## Phase 4 — AI Planning & Route Optimisation (2026-11-19) — DONE (route numbers pending Google key)
- Day plans (Today/Tomorrow + any date) per employee: start point Office / Home base / Current location, start time, Car / Two-wheeler, Shortest / Fastest / Balanced. List / Map (polyline) / Timeline views. Google Maps navigation deep links (per stop + full route).
- Own deterministic optimiser (`services/optimizer.py`): insertion + 2-opt + or-opt with time windows, Fixed = hard start, Urgent/High early-placement penalty, working-hours conflicts. Google Routes API (`computeRouteMatrix` + `computeRoutes`, TRAFFIC_AWARE) behind an injectable provider with a 5-min cache; optional Route Optimization adapter when `GOOGLE_ROUTE_OPTIMIZATION_SA_JSON` is set. "Optimised by …" label. Q-25: 0 Fixed times moved; Q-26: optimal in 20/20 vs brute force (≤8 stops).
- No key → "Route data unavailable: Google Maps key not configured", no km/min/ETAs.
- AI (Claude Sonnet 5.5, emergentintegrations, server-side): "Why this order" (numbers validated against engine facts) and "Plan tomorrow with AI" (structured draft, server-validated, Edit by dropping stops / Apply / Discard; audit "AI plan applied"). Failure → "AI assistant is unavailable right now".
- Drag/drop + up/down reorder, supervisor remove / Add back (Fixed can't be removed), pending follow-ups → "Add to plan", approval workflow (Submit / Approve / Request changes / Approved with changes / back to Submitted), Running late + live recalculation from latest GPS (fallback: last completed stop).
- Recurring meetings (Daily / Weekly weekdays / Monthly, optional end date), edit "This meeting only" / "This and future", "Stop repeating after this meeting". End-of-day carry-forward job (Flexible → next working day, Fixed → Needs rescheduling, dismissable), Tracking settings toggles "Auto carry-forward" and "Plans require supervisor approval". Home base on Profile.
- Tested: iterations 6–7 (backend + mobile web); remaining fixes from iteration 7 verified with curl.

## Next
- P0: add Google Maps keys (GOOGLE_MAPS_API_KEY with Routes API, EXPO_PUBLIC_GOOGLE_MAPS_API_KEY) and verify ETAs/totals/polyline; then Phase 5 (emergencies/dispatcher).
- P1: drag/drop check on a physical phone; default start time near midnight in the meeting form.

## Phase 5 — Emergencies & AI Field Assistants (2026-11-20) — DONE (road ETAs pending Google key)
- In-app notification centre: bell + unread count on Home, Notifications screen, realtime over the existing WebSocket (`type: notification`), 30 s polling fallback. Events stored with `kind` + `channels` so Phase 7 can add push/email.
- Urgent visits: managers may create them unassigned; "Find best employee" (deterministic ranking: road ETA via Routes matrix or straight-line km without key, current activity, remaining load, Fixed conflicts, stale penalty, assigned-employee bonus; Claude writes one-line reason validated to engine numbers); "Assign to…"/reassign A→B; Previous vs revised preview; insertion from latest real position (stale >15 min → last completed stop); Fixed-meeting conflict guard (409 / Assign anyway / Choose another / Cancel) + supervisor & RM alerts; Accept / Can't take it with reason.
- Fill with AI (Whisper whisper-1 + Claude Sonnet 5.5): English/Hindi/Hinglish → English report fields with "AI draft" badges, transcript stored on the report, follow-up suggestions (Add/Dismiss, dates resolved from meeting date, never past). Audits "AI dispatch accepted", "AI follow-up accepted".
- Reminders job every minute (due-soon with configurable lead time, overdue, 30-min next visit; dedupe keys) + recurring follow-ups (weekly/monthly).
- Tests: Q-33 (0 shifted / 0 hidden over 20 injected scenarios), Q-39 (20/20 once), iterations 8–9 passed; final cancel-guard fix verified by curl.

## Next
- P0: Google Maps keys → verify road ETAs, comparison numbers, conflict guard UI end-to-end. Phase 6 (web dashboard), Phase 7 (push/email channels).
- P1: preserve user edits of AI draft between visits; plan screen error state for invalid employee id.

## Phase 5 polish + Phase 6 backend (Sep 2026)
- Phase 5 polish: Hinglish transcripts in Latin/Devanagari (never Urdu script), demo-safe tests (fixture companies/dates), urgent decline → "Sent back to your manager", pluralisation, AI-fill toast, draft persistence, invalid plan ID error, growing multiline inputs.
- Phase 6 backend (web dashboard APIs, no web UI): branches/departments CRUD + filters, overview KPIs, employee 360, visits list/counts/move/bulk-assign (fixed-meeting confirm), Excel import (template/preview/confirm, 2,000 rows, duplicates), follow-up reschedule, attendance/visits/follow-ups/travel reports + PDF/XLSX exports, AI feature toggles (Super Admin), location retention 30–730 days with daily purge + audit, audit export, web guard for field employees (X-Client: web), server-side theme preference synced to mobile.
- Docs: /app/memory/web_api_guide.md (page→endpoint map, auth, WebSocket, REACT_APP_GOOGLE_MAPS_API_KEY).
- Tests: tests/test_fieldpilot_phase6.py (8/8); testing agent iteration 11 passed; e1_tests conftest cleans demo data after runs.
### Next
- P0: Web dashboard UI (separate specialist) using web_api_guide.md.
- P1: Add GOOGLE_MAPS_API_KEY to enable road routes/ETAs.
- P2: Multiline input shrink-back on web.

## Phase 7 — Notifications, Analytics & Automation (Sep 2026)
- Part A: demo data now rolls with the calendar (today/tomorrow, Siddharth's Fixed Powai Lake 12:00 tomorrow, weekly Western Pharma review re-anchored each day, past week completed visits, demo follow-ups); dispatcher tests use throwaway checked-in fixture employees; Phase 5 suite purges what it creates (rerunnable); test residue removed.
- Backend: Expo push (FCM/APNs) with per-company capture mode for tests, dead-token cleanup, deep links; Resend email (Emergent-managed) with per-category signed unsubscribe; per-category push/email preferences; alerts (missed check-in, late arrival, incomplete report, overdue follow-up, likely late / likely miss) with ack/resolve, auto-resolve and 2-level escalation (idempotent); daily/team summaries, AI end-of-day briefing, weekly narrative; Supervisor Assistant "Needs attention"; predictive alerts (needs Google key, cost cap 6 calls/employee/hour); analytics + AI insights + exports; AI customer insights with tap-to-apply actions; new settings and AI toggles.
- Mobile: push permission prompt, Notifications preferences, Needs attention panel, My/Team performance card, Summaries list/detail, Alert detail (ack/resolve, escalation history), customer AI insights, new Tracking settings.
- Docs: web_api_guide.md (Phase 7), push_setup.md, test_credentials.md (Phase 7 triggers). Tests: tests/test_fieldpilot_phase7.py.
### Next
- P0: Web UI for Phase 7 (web specialist).
- P1: GOOGLE_MAPS_API_KEY (predictive alerts, routes); Firebase google-services.json + FCM V1 key + EAS build for real push.

## Phase 8 — Ask AI & Workforce Ops (Nov 2026, backend + Expo mobile)
- Ask AI (Claude Sonnet 5.5 tool calling, 12 scoped tools, data cards, confirm-only actions audited, number guard, rate limit, toggle, Hinglish, stored conversations) — `routers/askai.py`, mobile `ask-ai.tsx` + floating button.
- Holidays, leave types/requests/balances (computed), half days, breaks + long-break alert; integrated with alerts, carry-forward, dispatcher, working hours, attendance report — `routers/hr.py`, `services/hr.py`.
- Expenses (TA = GPS km × per-vehicle rate snapshot, receipts in object storage, policy flags, supervisor approve/reduce, Admin Paid), expense report PDF/XLSX, Approvals inbox.
- Task types (default Visit migration), versioned form builder, server-side required fields, signature pad (PNG to object storage), visit-forms export.
- Workload balancing (deterministic, AI-worded, preview → confirm, fixed excluded).
- WhatsApp Cloud API channel + Google Calendar one-way sync — built, OFF until connected (`whatsapp_setup.md`, `google_calendar_setup.md`).
- Backlog: web UI for Phase 8 (web specialist); real WhatsApp/Calendar onboarding; offline queue for form photo/signature uploads.
