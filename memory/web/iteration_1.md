# Web iteration 1 — Phase 6 Admin Web Dashboard

## Stack
React 19 + react-router-dom v7 + Tailwind + shadcn/Radix + @tanstack/react-query v5 (installed) + sonner toasts. Font: Plus Jakarta Sans. Palette = mobile/design_guidelines forest green (not navy/teal).

## Structure
- `src/lib/api.js` — fetch client (`X-Client: web`, Bearer token in localStorage `fp_token`), `download()` for xlsx/pdf, `qs()`
- `src/lib/auth.jsx` — AuthProvider (restore, Google `#session_id` exchange, `/web/access` check after every sign-in), `useAuth/useSession`
- `src/lib/theme.jsx` — server-saved theme (session.user.theme wins), `.dark` on <html>
- `src/lib/focus.jsx` — header Focus supervisor (sessionStorage `fp_focus`)
- `src/lib/realtime.jsx` — one WS per tab (`subscribe team`, ping 25 s, backoff); `useSocket(cb)`
- `src/lib/hooks.js` — `useApi(path)` (queryKey=[path]), `useFilters` (URL search params), `useScopeParams` (adds focus supervisor_id), `useTeamFilter` (client-side team filter for endpoints without supervisor param: /tracking/live, /meetings, /exceptions, /plans/awaiting-approval, /customers), `useRun` (mutate+toast+invalidate all)
- `src/lib/maps.jsx` — `MapCanvas` (Google Maps JS markers/polylines/circles) + `MapUnavailable`
- `src/components/VisitDrawer.jsx` — global drawer mounted in AppShell, opened with `?visit=<id>`
- Dynamic colour classes `tone-*` / `bar-*` live OUTSIDE @layer in index.css (Tailwind would purge them otherwise)

## Route map (mobile → web)
| Web route | API |
|---|---|
| /login | /auth/login, /auth/demo-login, /auth/google, /web/access |
| / | /web/overview, /tracking/live |
| /live | /tracking/live + WS position, /geofences, /tracking/users/{id}/route |
| /visits | /web/visits, /meetings/{id} |
| /schedule | /meetings?from&to, /web/visits/{id}/move, /web/visits/bulk-assign, /meetings (POST), /imports/* |
| /plans | /plans/awaiting-approval, /plans/{emp}/{date} (+ /order, /optimise, /why, /approve, /request-changes, PATCH) |
| /customers, /customers/:id | /customers, /customers/meta, /customers/{id}, contacts, sites, /files |
| /follow-ups | /web/follow-ups, /web/follow-ups/{id}/reschedule, PATCH /follow-ups/{id} |
| /attendance | /web/attendance |
| /exceptions | /exceptions → /live?focus=<uid>&lat&lng |
| /people (?tab=people/org/branches/departments/regions/geofences) | /users, /users/{id}/*, /org/tree, /org/branches, /org/departments, /regions, /geofences |
| /people/:id | /web/employees/{id}/360 |
| /reports | /reports/{attendance|visits|follow-ups|travel} (+format=pdf|xlsx) |
| /audit | /audit, /audit/actions, /audit/export |
| /settings (?section=) | /company, /tracking/settings, /permissions, /customer-categories, /consent/disclosure |

## Decisions / known limits
- Week-view drop keeps the start time (changes day and/or employee); Day view drop sets time (15-min snap).
- Unassigned meetings can only be urgent (backend rule) — New meeting dialog forces Urgent when "Leave unassigned" is ticked.
- "Plan tomorrow with AI" (field-employee flow) not on web; "Why this order" is (hidden when ai_features.why_order is false).
- Maps not verifiable without key; all map areas show the exact unavailable copy.
- No backend changes.
