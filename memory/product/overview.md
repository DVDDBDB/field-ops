# Requirements: FieldPilot AI — Field Workforce Management & Smart Route Optimization

(Working name "FieldPilot AI"; rename anytime.)

## Core Value
Field teams spend less time travelling and more time at customer sites, while managers see where everyone is, what got done, and what needs attention, with AI planning routes, writing reports and flagging problems. Real GPS and real mapping data only. Locations, distances and ETAs are never made up.

## Personas & Roles
Hierarchy: **Super Admin → Admin → Regional Manager (optional level) → Supervisor → Field Employee**. Every user belongs to exactly one company (multi-company SaaS, data isolated per company).

| Role | Sees | Can do |
|---|---|---|
| Super Admin | Everything in their company | Company settings, staff management, role permissions, AI configuration, analytics |
| Admin | All employees, supervisors, sites, meetings, schedules, routes, reports in company | Manage all of the above |
| Regional Manager | Their assigned regions, the supervisors in them and those supervisors' employees | Manage supervisors and employees in their regions |
| Supervisor | Only their assigned field employees (live location, schedules, meetings, performance, follow-ups) | Manage/approve for assigned employees |
| Field Employee | Only their own assignments, routes, meetings, reports, performance | Do their own work |

- Multiple supervisors per employee (one primary plus optional additional supervisors), reassignment, multi-level reporting, configurable role permissions. Everything is enforced on the backend.
- Primary surface: **Expo mobile app (Android/iOS) for all roles**, built first. **Admin web dashboard** (React) built after the mobile core, against the same backend.

## Features
| id | Feature | Persona | Phase |
|---|---|---|---|
| F-1 | Email + password login (JWT) with secure sessions, lockout on repeated failures | All | 1 |
| F-2 | Google sign-in (Emergent-managed) for users already invited to a company | All | 1 |
| F-3 | Multi-company tenancy: company registration creates company + Super Admin; data isolated per company | Super Admin | 1 |
| F-4 | Configurable org hierarchy (5 levels, RM optional), regions, multi-level reporting | Admin | 1 |
| F-5 | Employee onboarding (add, temp password, edit, deactivate), reassignment, multiple supervisors | Admin / RM | 1 |
| F-6 | Configurable role-based permissions, enforced on the backend | Super Admin | 1 |
| F-7 | Role-based home dashboards on mobile for all 5 roles | All | 1 |
| F-8 | Demo accounts for every role + clearly labelled India demo data | All | 1 |
| F-9 | Audit log of logins, staff changes, permission changes (and later AI actions) | Admin | 1 |
| F-10 | Light/dark mode | All | 1 |
| F-11 | Easy switching: one-tap demo role logins + team switcher on manager dashboards (interpreted) | All | 1 |
| F-12 | Location consent and clear disclosure; tracking only during authorised working hours | Employee | 2 |
| F-13 | GPS-based day check-in/check-out attendance with working hours | Employee | 2 |
| F-14 | Live GPS tracking (foreground in preview; native background tracking in installable build), battery-aware intervals | Employee | 2 |
| F-15 | Offline GPS collection and sync | Employee | 2 |
| F-16 | Live team map over WebSockets: locations, movement, last-known position, timestamps, activity status (scope-limited) | Supervisor / Admin | 2 |
| F-17 | Date-wise route history: route travelled, distance covered, stops, playback | Supervisor / Admin | 2 |
| F-18 | Geofencing for sites and offices with enter/exit events | Admin | 2 |
| F-19 | Prolonged inactivity and unexpected deviation detection | Supervisor | 2 |
| F-20 | GPS spoofing risk indicators and location accuracy monitoring | Supervisor / Admin | 2 |
| F-21 | Customer/site CRM: company/site details, Google Maps location (Places search), contacts, status, categories, tags, search filters, assigned employee + supervisor, documents | All | 3 |
| F-22 | Meetings: site, customer, address, GPS location, contact, purpose, priority, scheduled time, duration, fixed/flexible time | All | 3 |
| F-23 | GPS-verified arrival check-in and departure check-out at the site (configurable radius) | Employee | 3 |
| F-24 | Meeting report: notes, work completed, customer requirements, outcome, photos, documents, attachments, voice recording; mandatory before completion | Employee | 3 |
| F-25 | Follow-ups: date, time, remarks, responsible employee, status; pending-task tracking | Employee / Supervisor | 3 |
| F-26 | Customer-wise and employee-wise visit history | All | 3 |
| F-27 | Offline meeting form submission and sync | Employee | 3 |
| F-28 | Missed-visit detection | Supervisor | 3 |
| F-29 | Calendar, list and map views; colour-coded priorities and statuses; one-tap check-in/out | All | 3 |
| F-30 | Daily and next-day schedules created by employees, supervisors, admins | All | 4 |
| F-31 | Recurring meetings, pending tasks, automatic carry-forward of unfinished visits | All | 4 |
| F-32 | AI Route Planner: sequence visits by travel distance, live traffic, priority, availability, proximity, deadlines; shortest / fastest / balanced modes | Employee / Supervisor | 4 |
| F-33 | Suggested departure and arrival times / ETAs per stop | Employee | 4 |
| F-34 | Supervisor approves or modifies employee schedules | Supervisor | 4 |
| F-35 | Automatic route recalculation when meetings are added, cancelled, delayed or completed | Employee | 4 |
| F-36 | Google Maps turn-by-turn navigation handoff | Employee | 4 |
| F-37 | AI Scheduling Assistant: generate next-day plan from appointments, locations, availability, unfinished tasks | All | 4 |
| F-38 | Drag-and-drop schedule reorder on mobile | All | 4 |
| F-39 | Google Route Optimization API when service account is provided; otherwise deterministic in-house optimizer on Google Routes distance/time matrix | System | 4 |
| F-40 | Urgent meeting insertion into remaining route from live location, re-optimising later visits | Supervisor / Employee | 5 |
| F-41 | AI Emergency Dispatcher: recommend nearest suitable available employee; reassignment after human review | Supervisor / Admin | 5 |
| F-42 | Respect fixed appointments; detect conflicts and notify managers | Supervisor | 5 |
| F-43 | Previous vs revised route comparison (distance, ETA) | All | 5 |
| F-44 | AI Meeting Assistant: voice/text → speech-to-text → structured meeting report | Employee | 5 |
| F-45 | AI Follow-up Assistant: detect commitments, suggest follow-up tasks | Employee | 5 |
| F-46 | Automatic reminders and recurring follow-ups | Employee | 5 |
| F-47 | Web dashboard: live Google Map with employee locations and routes | Admin / Supervisor | 6 |
| F-48 | Web: expandable org hierarchy, onboarding and hierarchy management | Admin | 6 |
| F-49 | Web: attendance, activity status, working hours | Admin / Supervisor | 6 |
| F-50 | Web: planned / completed / pending / missed / urgent visit boards | Admin / Supervisor | 6 |
| F-51 | Web: drag-and-drop schedule management in calendar/list/map views, bulk assignment, Excel import | Admin / Supervisor | 6 |
| F-52 | Web: customer/site CRM, follow-up calendar and task management | Admin / Supervisor | 6 |
| F-53 | Web: companies, branches, departments, locations | Super Admin | 6 |
| F-54 | Web: settings for tracking intervals, GPS radius, route preferences, employee permissions, AI features, location data retention | Super Admin | 6 |
| F-55 | Web: audit log viewer | Admin | 6 |
| F-56 | Web: daily / weekly / monthly / custom-date reports with PDF and Excel export | Admin / Supervisor | 6 |
| F-57 | Push notifications (Firebase Cloud Messaging) for meetings, schedule changes, urgent assignments, follow-ups | All | 7 |
| F-58 | Alerts: late arrival, missed check-in, overdue follow-up, incomplete meeting report | Supervisor / Admin | 7 |
| F-59 | Escalation of unresolved tasks: employee → supervisor → admin | All | 7 |
| F-60 | Automatic daily work summaries (employees, supervisors) and end-of-day AI summaries (admins), in-app + email | All | 7 |
| F-61 | AI Supervisor Assistant: delayed visits, incomplete reports, unproductive schedules, missed deadlines | Supervisor | 7 |
| F-62 | AI Performance Analytics: completion trends, travel efficiency, workload distribution; location-, employee- and supervisor-wise productivity; route efficiency; time at sites | Admin / Supervisor | 7 |
| F-63 | AI Customer Insights: analyse meeting history, suggest next actions, AI customer summaries | All | 7 |
| F-64 | AI Predictive Alerts: likely delays / missed appointments from GPS + traffic | Supervisor | 7 |
| F-65 | Automated management summaries | Admin | 7 |
| F-66 | Floating "Ask AI" chatbot (mobile + web), natural-language queries within the user's permissions | All | 8 |
| F-67 | AI-generated actions require human review, permission checks, audit history | All | 8 (applies from 4) |
| F-68 | Leave, break time, holidays | All | 8 |
| F-69 | Travel expense and reimbursement tracking | Employee / Supervisor | 8 |
| F-70 | Supervisor approval workflows (leave, expenses) | Supervisor | 8 |
| F-71 | Custom forms and task types | Admin | 8 |
| F-72 | Optional WhatsApp Business API and Google Calendar integration (needs user's accounts) | Admin | 8 |
| F-73 | AI workforce optimisation: workload balancing recommendations | Admin | 8 |

## Phases
- **Phase 1: Foundation** (mobile + backend). Login, companies, hierarchy, permissions, role dashboards, demo data. F-1…F-11. [requirement](phase1/requirement.md) · [journeys](phase1/journeys.md)
- **Phase 2: Attendance & Live GPS** (mobile). F-12…F-20. Needs Google Maps key before testing. [requirement](phase2/requirement.md) · [journeys](phase2/journeys.md)
- **Phase 3: Customers & Site Visits** (mobile). F-21…F-29. [requirement](phase3/requirement.md) · [journeys](phase3/journeys.md)
- **Phase 4: AI Planning & Route Optimization** (mobile). F-30…F-39. [requirement](phase4/requirement.md) · [journeys](phase4/journeys.md)
- **Phase 5: Emergencies & AI Field Assistants** (mobile). F-40…F-46. [requirement](phase5/requirement.md) · [journeys](phase5/journeys.md)
- **Phase 6: Admin Web Dashboard** (web, mirrors backend). F-47…F-56. [requirement](phase6/requirement.md) · [journeys](phase6/journeys.md)
- **Phase 7: Notifications, Analytics & Automation** (mobile + web). F-57…F-65. Needs Firebase project for push. [requirement](phase7/requirement.md) · [journeys](phase7/journeys.md)
- **Phase 8: Ask AI & Workforce Ops** (mobile + web). F-66…F-73. [requirement](phase8/requirement.md) · [journeys](phase8/journeys.md)

## UI/UX Rules
- Clean, premium, modern SaaS look. Simple employee interface, minimal taps for everyday actions (one-tap check-in/out).
- Colour-coded priorities (Urgent, High, Medium, Low) and statuses (Planned, In progress, Completed, Pending, Missed, Cancelled).
- Calendar, list and map views where schedules appear. Drag-and-drop reorder of schedules.
- Floating AI assistant button (Phase 8), light/dark mode from Phase 1.
- India defaults: timezone Asia/Kolkata, currency INR (₹), Indian phone format (+91), km.
- Demo data always visibly labelled "Demo".
- Never show a fabricated location, distance or ETA. When mapping data is unavailable, say so plainly.

## Integrations
| Need | Choice | Credentials |
|---|---|---|
| Auth | JWT email/password **and** Emergent-managed Google sign-in | None from user |
| AI text (planner, dispatcher, summaries, chatbot) | **Claude Sonnet 5.5** via Emergent Universal Key | Universal Key |
| Speech-to-text | OpenAI Whisper via Emergent Universal Key | Universal Key |
| Maps, Places, Routes (computeRoutes, route matrix, traffic) | Google Maps Platform | **User's Google Maps API key**, to be added before Phase 2 map testing |
| Route Optimization API | Google Route Optimization (optional) | User's Google Cloud service account JSON. Without it: in-house deterministic optimizer using Google Routes matrix |
| Navigation | Google Maps deep link (turn-by-turn) | None |
| File storage (photos, documents, voice) | Emergent Object Storage | None |
| Email | Resend (Emergent-managed) | None |
| Push notifications | Firebase Cloud Messaging via Expo notifications (installable build) | User's Firebase project (Phase 7) |
| Real-time | FastAPI WebSockets | None |
| Database | MongoDB with 2dsphere geospatial indexes (platform standard; replaces requested PostgreSQL/PostGIS) | None |
| Optional | WhatsApp Business API, Google Calendar | User's accounts (Phase 8) |

## Edge Cases
- Tracking only during working hours and after consent; turned-off location or denied permission shows a clear prompt, never fake data.
- GPS spoofing, low accuracy and mock-location flags shown as risk indicators.
- Offline: GPS points and forms queue locally and sync in order when back online, with no duplicates.
- Fixed appointments never get moved by optimisation; conflicts are flagged to managers.
- Reporting loops are blocked (a person can't report to someone below them).
- Deactivating a manager with active reports requires reassignment first.
- Cross-company access always returns "not found".
- Google key missing: map areas show "Map unavailable: Google Maps key not configured" and routing shows "Route data unavailable" instead of guessed numbers.

## Seed Data
- One company: **"Acme Field Services Pvt Ltd (Demo)"**, labelled Demo, timezone Asia/Kolkata, INR.
- Regions: North (Delhi NCR), West (Mumbai & Pune), South (Bengaluru & Chennai).
- Demo logins (password shared in test_credentials.md): 1 Super Admin, 1 Admin, 2 Regional Managers (North, West+South), 4 Supervisors (one reporting directly to Admin to show the optional RM level), ~12 Field Employees with Indian names, at least one employee with an additional supervisor.
- Later phases add demo customers/sites at real Indian addresses, meetings, and follow-ups. No fabricated GPS tracks are presented as real live tracking.
