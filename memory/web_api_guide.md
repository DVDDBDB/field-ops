# FieldPilot AI — API guide for the web dashboard (Phase 6)

Base URL: the same preview host as the mobile app, `https://<preview-host>/api` (all routes are prefixed with `/api`; ingress sends `/api/*` to FastAPI). In the React app read it from `REACT_APP_BACKEND_URL` (set it to the same value as `EXPO_PUBLIC_BACKEND_URL` in `/app/mobile/.env`). Full schema: `GET /api/openapi.json` (version `phase-6`).

## Auth
- **Password:** `POST /api/auth/login {email, password}` with header **`X-Client: web`** → `{token, user, company, capabilities, ...}`. Send `Authorization: Bearer <token>` on every call. Tokens are JWTs; the server also tracks sessions (logout = `POST /api/auth/logout`).
- **Google (Emergent-managed):** redirect to `https://auth.emergentagent.com/?redirect=<your web URL>`; on return read `session_id` from the URL fragment and call `POST /api/auth/google {session_id}` with `X-Client: web`. Only existing active users can sign in.
- **Field employees on web (REQ-237):** login/google return **403** "The web dashboard is for managers. Please use the FieldPilot mobile app." when `X-Client: web` is sent. As a second check call `GET /api/web/access` after restoring a stored token → `{allowed, role, message}`; if `allowed` is false, sign out and show `message`. Every `/api/web/*` and `/api/reports/*` endpoint also rejects field employees with 403.
- **Session restore:** `GET /api/auth/me` → `{user, company, capabilities, permissions}`. `company.ai_features` (5 booleans) and `company.location_retention_days` are included. `user.theme` = `system|light|dark`.
- **Theme (REQ-240):** `PUT /api/auth/me/preferences {theme}`; mobile reads the same value at sign-in.
- **Errors:** JSON `{detail: "<user-facing message>"}`. 401 = sign in again; 403 = out of scope / not allowed; 404 = not in this company; 409 = needs confirmation (e.g. Fixed meeting).
- **CORS:** `*` origins, Bearer header auth (no cookies), so the React app on the main preview URL works as-is.

## Realtime (WebSocket)
`wss://<preview-host>/api/ws?token=<jwt>` — messages are JSON.
- Live map: send `{"type":"subscribe","scope":"team"}` → receive `{"type":"location", ...}` / status updates (same as mobile Live map).
- Notifications (no subscribe needed): `{"type":"notification","notification":{id,kind,title,body,link,actions,read,date,time},"unread":N}`.
- Send `{"type":"ping"}` every ~25 s to keep proxies from closing the socket; reconnect with backoff.

## Maps
Web uses Google Maps JavaScript with **`REACT_APP_GOOGLE_MAPS_API_KEY`** (set it to the same value as `EXPO_PUBLIC_GOOGLE_MAPS_API_KEY`). Until the key exists show "Map unavailable: Google Maps key not configured". Route numbers come from the backend (`GOOGLE_MAPS_API_KEY`); when missing the API returns "Route data unavailable: Google Maps key not configured" — never compute km/ETAs in the browser.

## Common query params
`range=today|week|month|custom` (+ `from`, `to` as `YYYY-MM-DD` for custom, max 93 days), filters `employee_id`, `supervisor_id`, `branch_id`, `department_id`, `region_id`. Everything is limited to the caller's Phase 1 scope (Supervisor → team, RM → regions, Admin/SA → company).

## Endpoints per page
| Page | Endpoints |
|---|---|
| Overview | `GET /api/web/overview?range=&filters` → `kpis {employees, checked_in, not_checked_in, planned, in_progress, completed, missed, report_pending, cancelled, urgent, overdue_follow_ups, km_travelled}`, `latest_exceptions[]`, `plans_awaiting_approval[]` |
| Live map | `GET /api/tracking/live`, WebSocket `subscribe team`, `GET /api/tracking/users/{user_id}/route?date=` (route history), `GET /api/tracking/users/{user_id}/locations`, `GET /api/exceptions`, `GET /api/geofences` |
| Employees | `GET /api/users?q=&role=&status=&region_id=&branch_id=&department_id=&supervisor_id=` · `POST /api/users` · `PATCH /api/users/{id}` (`branch_id`, `department_id` included) · `POST /api/users/{id}/deactivate|reactivate|reset-password` · 360: `GET /api/web/employees/{id}/360` (profile, live, today_plan, recent_visits, open_follow_ups, attendance_30_days, route_history_dates) |
| Hierarchy | `GET /api/org/tree`, Phase 1 reassignment endpoints (`POST /api/users/{id}/reassign`) |
| Branches / Departments | `GET|POST /api/org/branches`, `PATCH|DELETE /api/org/branches/{id}` (`{name, city, address, geofence_id}`); same for `/api/org/departments` (`{name}`). Write = Admin/Super Admin. |
| Customers & sites | Phase 3: `GET /api/customers`, `GET /api/customers/{id}`, `POST/PATCH /api/customers`, sites/contacts/documents endpoints |
| Visits board | `GET /api/web/visits?tab=planned|in_progress|report_pending|completed|missed|urgent|cancelled&range=&customer_id=&priority=&filters` → `{counts per tab, items}` · drag/drop: `POST /api/web/visits/{id}/move {date?, start_time?, employee_id?, confirm_fixed?, assign_anyway?}` (409 "This is a Fixed appointment…" until `confirm_fixed:true`; reassignment uses the Phase 5 conflict check → 409 with the conflict text unless `assign_anyway`) · `POST /api/web/visits/bulk-assign {meeting_ids, employee_id}` → `{message: "N assigned, M skipped", skipped:[{meeting_id, reason}]}` · detail `GET /api/meetings/{id}` · dispatcher `POST /api/meetings/{id}/dispatch/candidates`, `POST /api/meetings/{id}/assign/preview`, `POST /api/meetings/{id}/assign` |
| Plans | `GET /api/plans/{employee_id}/{today|tomorrow|YYYY-MM-DD}`, `GET /api/plans/awaiting-approval`, approve / request-changes (Phase 4) |
| Follow-up calendar | `GET /api/web/follow-ups?range=month&filters` · drag: `POST /api/web/follow-ups/{id}/reschedule {date, time?}` (400 "Follow-up date must be in the future") |
| Attendance | `GET /api/web/attendance?range=&filters` → one row per employee per day (`status_label` Checked in / Checked out / Not checked in / Day off) |
| Reports | `GET /api/reports/{attendance|visits|follow-ups|travel}?range=&filters[&group_by=employee|customer|supervisor]` (JSON `{title, header[], columns, rows, totals}`); add `&format=pdf` or `&format=xlsx` to download (same rows/totals; header = company, range, generated time, user; Demo rows marked "Demo") |
| Import | `GET /api/imports/{meetings|customers|people}/template` (xlsx) · `POST /api/imports/{kind}/preview` multipart `file` → `{token, total_rows, valid_rows, error_rows, errors["Row N: …"], rows[]}` (nothing saved; max 2,000 rows; duplicates: customers by name + site address, people by email) · `POST /api/imports/confirm/{token}` → `{message: "N imported, M skipped", skipped[]}` (token valid 2 h, single use) |
| Settings | `GET|PUT /api/tracking/settings` — tracking + working hours (Phase 2), `auto_carry_forward`, `plans_require_approval`, `follow_up_reminder_min`, **`default_plan_mode`** (shortest/fastest/balanced), **`default_travel_mode`** (car/two_wheeler), **`location_retention_days`** (30–730, Super Admin), **`ai_features`** `{why_order, plan_ai, dispatch_reason, fill_ai, follow_up_suggestions}` (Super Admin). Turned-off AI endpoints return 403 "This AI feature is turned off by your admin". Categories: `/api/customer-categories`; office geofences: `/api/geofences`; consent text: `GET /api/consent/disclosure` |
| Audit log | `GET /api/audit?action=&actor_id=&target_type=&target_id=&from=&to=&limit=&before_id=` (Admin/SA) · `GET /api/audit/actions` (labels) · `GET /api/audit/export?…same filters` (xlsx) |
| Notifications | `GET /api/notifications`, `POST /api/notifications/{id}/read`, `POST /api/notifications/read-all` |

---

## Phase 7: Notifications, Analytics & Automation

All endpoints require `Authorization: Bearer <token>` unless marked public. Scope is always the caller's Phase 1 visibility.

| Web page / feature | Endpoints |
|---|---|
| Notification preferences | `GET /api/me/notification-prefs` → `{categories:[{key,label,in_app:true,push,email}], note}` · `PUT /api/me/notification-prefs {categories:{<key>:{push?:bool,email?:bool}}}` (in-app can't be turned off → 400). Category keys: `meetings, urgent, follow_ups, alerts, summaries`. Email for `alerts` is sent only on escalation. |
| Email unsubscribe (public) | `GET /api/email/unsubscribe?t=<signed token>` → HTML page; turns off that category's email |
| Push tokens (mobile) | `POST /api/push/tokens {token, platform}` · `DELETE /api/push/tokens?token=` (no token = this session's tokens) · `GET /api/push/tokens`. Logout and deactivation remove tokens. |
| Alerts (Exceptions list) | `GET /api/alerts?status=open|acknowledged|resolved` → `{items, counts}` · `GET /api/alerts/{id}` (includes `escalations[]`, `acknowledged`, `resolution`) · `POST /api/alerts/{id}/acknowledge {note}` · `POST /api/alerts/{id}/resolve {note}` (managers only; audited). `GET /api/exceptions` still lists everything; items now carry `is_alert`, `escalation_level`, status `acknowledged`. Alert types: `missed_checkin, late_arrival, incomplete_report, overdue_follow_up, likely_late, likely_miss`. |
| Summaries list | `GET /api/summaries?kind=daily|team|briefing|weekly` → own summaries · `GET /api/summaries/{id}` → `{stats, rows, ai_text, ai_note}`; `ai_note` = "AI briefing unavailable today" when AI is off or failed. |
| Overview → Needs attention | `GET /api/assistant/needs-attention` → `{items:[{id,type,title,line,ai,employee,link,actions}], message}`; types `escalation, delayed, incomplete_report, overdue_follow_up, unproductive`; actions `open, reassign, remind`. `POST /api/assistant/remind {employee_id, item_id?, message?}`. Returns 403 + "This AI feature is turned off by your admin" when `assistant` is off. |
| Analytics page | `GET /api/analytics?range=today|week|month|custom&from&to&region_id&branch_id&department_id&supervisor_id&employee_id` → `{totals, completion_trend, per_employee, workload, location, branch, supervisor, route_efficiency, route_note, travel_efficiency}` · `GET /api/analytics/insights?…` → `{items:[{text, link:{section, employee_id}}], message}` · `GET /api/analytics/export?format=pdf|xlsx&…` |
| Performance cards | `GET /api/analytics/me?range=week` → My performance (field employee) / Team performance (managers) |
| Customer insights | `GET /api/customers/{id}/insights` (cached) · `POST /api/customers/{id}/insights/refresh` · `POST /api/customers/{id}/insights/actions/{action_id}/apply {date?, time?}` → creates the follow-up / visit (default tomorrow 10:00); audited "AI customer action applied". Empty: `{empty:true, message:"Not enough history for insights yet"}`. |
| Predictive | `GET /api/plans/{employee_id}/today/prediction` → `{available, message, stops:[{meeting_id, customer, eta, late_min, fits_day}]}`; without the Google key: `{available:false, message:"Prediction unavailable"}`. |
| Settings | `GET/PUT /api/tracking/settings` adds `missed_checkin_min, late_tolerance_min, report_threshold_min, escalation_employee_min, escalation_supervisor_min, unproductive_min_visits, unproductive_idle_min, daily_summary_offset_min, briefing_offset_min, weekly_summary_time, email_summaries`; `ai_features` adds `assistant, predictive, customer_insights, ai_summaries, analytics_insights` (Super Admin only). |

WebSocket: new notification kinds arrive as the existing `{"type":"notification", ...}` events: `alert`, `escalation`, `nudge`, `predictive`, `summary`, `meeting_rescheduled`, `meeting_cancelled`. `link.type` can now be `alert`, `summary` or `customer`.

## Phase 8: Ask AI & Workforce Ops
All under `/api`, Bearer auth, scoped by the Phase 1 visibility service. Exact copy comes from the server — render `detail` / `message` as-is.
- **Ask AI panel:** `GET /ask-ai/status` → `{enabled, message, limit_per_hour}` (hide the floating button when `enabled` is false). `POST /ask-ai/messages {text, conversation_id?}` → `{conversation_id, question, answer: {id, text, cards[], actions[], time}}` or `{rate_limited|unavailable: true, message}`. Card types: `employee {title, subtitle, status, link}`, `list {title, items[{title, subtitle, link}]}`, `table {title, columns[], rows[][]}`; `link {type: employee|meeting|customer|follow_up|visits|leave|expense|plan, id}`. Actions `{id, type, text, status: pending|done|cancelled|failed, result}` → `POST /ask-ai/actions/{id}/confirm` / `/cancel` (409 if already handled). History: `GET /ask-ai/conversations`, `GET|DELETE /ask-ai/conversations/{id}`.
- **Approvals inbox:** `GET /approvals` → `{plans[{employee_id, employee, date, stops}], leave[], expenses[], counts{plans, leave, expenses, total}}`. Plans use the existing `/plans/{employee_id}/{date}/approve|...` endpoints; leave `POST /leave/{id}/decide {decision: approve|reject, comment}` (comment required on reject); expenses `POST /expenses/{id}/decide {decision, comment, approved_amount?, reduce_reason?}` then Admin-only `POST /expenses/{id}/paid {reference, paid_date}`.
- **Holidays:** `GET /holidays?year=`, `POST /holidays {name, date, branch_ids[]}` (Admin), `DELETE /holidays/{id}`.
- **Leave types:** `GET /leave-types`, `POST /leave-types {name, quota, active}`, `PATCH /leave-types/{id}` (Unpaid quota is always null). **Leave pages:** `GET /leave?mine=false&status=` (team), `GET /leave/balances?user_id=`.
- **Expenses page:** `GET /expenses?mine=false&status=`; report `GET /reports/expenses?range=&from=&to=&employee_id=&format=pdf|xlsx` → `{rows, columns, totals, by_status}`. Receipts: upload with `POST /files` (`owner_type=receipt`, `owner_id=<own user id>`, `kind=photo`), then pass `receipt_file_id`; view via the file's signed URL.
- **Expense rates / limits / breaks / Ask AI limit:** `PUT /tracking/settings {expense_rates: {two_wheeler, car}, expense_limits: {Fuel, Food, Lodging, "Parking/Toll", Other}, max_break_min, ask_ai_rate_per_hour}`; AI toggle key `ask_ai` in `ai_features` (label "Ask AI").
- **Task types & form builder:** `GET|POST /task-types`, `PATCH /task-types/{id} {name, colour, default_duration, form_id, active}`; `GET|POST /forms {name, fields[{id?, label, type, required, options[]}]}`, `PUT /forms/{id}` publishes a new version. Field types: short_text, long_text, number, dropdown, multi_select, checkbox, date, photo, signature (photo/signature answers are file ids). Meetings accept `task_type_id` on create. **Visit drawer:** `GET /meetings/{id}/form` → `{form, answers, submitted}`; `meeting.report.custom {form_id, version, answers, labels}`. Export `GET /reports/visit-forms?range=&format=pdf|xlsx`. Web signature pad: draw on a canvas, upload as PNG via `/files` with `owner_type=meeting`.
- **Workload balancing:** `GET /workload?date=tomorrow|YYYY-MM-DD` → `{items[{id, line, from, to, count, km_closer, moves[{meeting_id, customer, start_time}]}], message}`; `POST /workload/apply {moves[{meeting_id, to_employee_id}], confirm: false}` → `{confirm_required, changes[{customer, time, from, to, allowed, reason}]}`; repeat with `confirm: true` → `{moved, skipped, message}`.
- **Integrations settings (Admin):** `GET /integrations`, `PUT /integrations/whatsapp {phone_number_id, waba_id, access_token?, templates{urgent, follow_ups, alerts, summaries}, language}` (token returned masked), `POST /integrations/whatsapp/test`, `DELETE /integrations/whatsapp`. Notification prefs now include `whatsapp` + `whatsapp_available` per category.
