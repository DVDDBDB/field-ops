# Phase 6: Admin Web Dashboard

Version: phase-6
Surface: **React web app** (`/app/frontend/`) for Super Admin, Admin, Regional Manager and Supervisor, against the shared FastAPI backend. The backend additions for this phase are built first by the backend owner (mobile_dev). The web UI is built by the web specialist. Maps use the Google Maps JavaScript API (key from env; same unavailable fallback).
Product context: `../overview.md` (F-47 … F-56, F-11). Reuses every Phase 1–5 rule. Visibility, permissions, audit, Fixed-meeting protection and AI human-review all apply unchanged.

## Goal
Managers run the whole operation from a desktop browser. The web app gives them a live map of the field, the reporting structure, attendance, every visit by status, drag-and-drop scheduling with bulk assignment and Excel import, the CRM, a follow-up calendar, company structure and settings, the audit log, and exportable PDF/Excel reports. Each manager sees exactly what their role allows.

## Functional requirements

### Access & shell
- REQ-236 [event] When a Super Admin, Admin, Regional Manager or Supervisor signs in on the web (email/password, Google, or demo role buttons), the system shall open the Overview dashboard scoped to their visibility.
- REQ-237 [unwanted] If a Field Employee signs in on the web, then the system shall show "The web dashboard is for managers. Please use the FieldPilot mobile app." and not open the dashboard. (interpreted)
- REQ-238 [always] The system shall provide a left navigation with Overview, Live map, Visits, Schedule, Plans, Customers, Follow-ups, Attendance, Exceptions, People & org, Reports, Audit log and Settings. Items are hidden when the role lacks access.
- REQ-239 [always] The system shall offer a header "Focus" switcher to pick a supervisor (filters every page to their team) or an employee (opens their 360 page). Results come only from the user's scope. (F-11)
- REQ-240 [always] The system shall support Light/Dark/System, saved per user and shared with the mobile setting.
- REQ-241 [always] The system shall show the in-app notification bell from Phase 5 on the web.

### Overview
- REQ-242 [always] The system shall show KPI cards for the selected date range (Today default; Week, Month, Custom): checked in / not checked in, visits Planned / Completed / Report pending / Missed / Urgent, follow-ups overdue, and km travelled.
- REQ-243 [always] The system shall show a live map widget, the latest exceptions, and plans awaiting approval on Overview.
- REQ-244 [event] When a KPI card is clicked, the system shall open the matching filtered list.

### Live map
- REQ-245 [always] The system shall show a full-page Google Map with live employee markers (WebSocket, coloured by status), today's travelled routes as lines, geofences, and a side list.
- REQ-246 [always] The Live map shall have filters for region, branch, supervisor and status.
- REQ-247 [event] When a marker or list row is clicked, the system shall show the employee card (Phase 2 fields) with "Route history" opening date-wise playback (1×/4×/16×).
- REQ-248 [unwanted] If the Maps key is missing, then the system shall show "Map unavailable: Google Maps key not configured" while the side list keeps working.

### People, org, company structure
- REQ-249 [always] The system shall show an expandable org tree (Super Admin → … → Field Employee) with team counts, plus search.
- REQ-250 [always] The system shall provide a People table with add, edit, reassign, deactivate/reactivate and reset password, using the Phase 1 rules and messages.
- REQ-251 [always] The system shall let Super Admins (and Admins) manage Branches (name, city, address, linked office geofence) and Departments (name).
- REQ-252 [always] The system shall let each user have a branch and a department.
- REQ-253 [always] The system shall offer branch and department as filters on People, Visits, Attendance and Reports.
- REQ-254 [always] The system shall manage Regions and Geofences/Locations on web with the Phase 2 rules.
- REQ-255 [event] When an Admin opens an employee's 360 page, the system shall show profile, supervisors, today's status and position, today's plan, recent visits, open follow-ups, attendance for the last 30 days, and route history access.

### Visits & schedule
- REQ-256 [always] The system shall show a Visits board with tabs Planned, In progress, Report pending, Completed, Missed, Urgent and Cancelled, each with a count.
- REQ-257 [always] The Visits board shall have filters for date range, employee, supervisor, customer, priority, region and branch.
- REQ-258 [event] When a visit is opened, the system shall show a detail drawer with the arrival/departure GPS data and flags, the report, photos (lightbox), documents, voice notes with playback, transcript and history.
- REQ-259 [always] The system shall show the Schedule page in Calendar (day and week; rows = employees, columns = time), List and Map views, with priority and status colours.
- REQ-260 [event] When a manager drags a meeting to another time or another employee's row, the system shall reschedule or reassign it. Reassignment uses the Phase 5 rules, including the conflict check.
- REQ-261 [unwanted] If the dragged meeting is Fixed, then the system shall ask "This is a fixed appointment. Move it anyway?" before saving.
- REQ-262 [event] When a manager selects several unassigned or existing meetings and chooses "Assign to…", the system shall assign them all, report "N assigned, M skipped" with reasons, and recalculate affected plans.
- REQ-263 [event] When a manager uploads an Excel file (.xlsx) on Import for Meetings, Customers or People using the downloadable template, the system shall show a preview with row-level errors (e.g. "Row 7: unknown customer 'ABC'") before anything is saved. (Customers and People imports interpreted.)
- REQ-264 [event] When the manager confirms the import, the system shall create only the valid rows and report "N imported, M skipped".
- REQ-265 [unwanted] If an import file is not .xlsx, has more than 2,000 rows, or misses required columns, then the system shall reject it with a specific message. (interpreted)
- REQ-266 [always] The system shall show the Plans page on web with the approvals queue (approve / approve with changes / request changes), plan view and Optimise, using the Phase 4 rules.

### Customers & follow-ups
- REQ-267 [always] The system shall show a Customers table with Phase 3 search and filters, a customer detail page (sites, contacts, documents, upcoming meetings, open follow-ups, visit history), and create/edit.
- REQ-268 [always] The system shall show Follow-ups as a month/week calendar and a task list with status changes, responsible-employee filter, and overdue highlighted.
- REQ-269 [event] When a follow-up is dragged to a new day in the calendar, the system shall reschedule it.
- REQ-270 [unwanted] If the target day is in the past, then the system shall reject the drop with "Follow-up date must be in the future".

### Attendance & exceptions
- REQ-271 [always] The system shall show an Attendance table by date or range with status, check-in/out time and place, working hours, and low-accuracy flags, filterable by region, branch, department and supervisor.
- REQ-272 [always] The system shall show an Exceptions page with Phase 2–5 exception types, filters and "View on map".

### Reports & exports
- REQ-273 [always] The system shall provide reports for Daily, Weekly, Monthly or Custom date ranges: Attendance, Visits (by employee, by customer/location, by supervisor), Follow-ups, and Travel (km from GPS, time on site, stops per employee per day).
- REQ-274 [event] When the user clicks "Export PDF" or "Export Excel", the system shall download the report as it is filtered, with company name, date range, generated time and the generating user.
- REQ-275 [always] The system shall include only data inside the user's visibility scope in reports and exports.
- REQ-276 [always] The system shall label demo data in exports as "Demo".

### Settings
- REQ-277 [always] The system shall provide a Settings area for Company profile, Tracking (all Phase 2–5 settings), GPS radius, Route preferences (default optimisation mode, default travel mode, carry-forward, plan approval), Permissions (Phase 1 matrix), Categories, and AI features.
- REQ-278 [event] When a Super Admin turns an AI feature off (Why this order, Plan with AI, Dispatcher AI reason, Fill with AI, Follow-up suggestions), the system shall hide that feature on web and mobile.
- REQ-279 [unwanted] If an AI feature is off, then the API shall reject calls to it with "This AI feature is turned off by your admin". The deterministic engine keeps working.
- REQ-280 [event] When a Super Admin sets location data retention (30–730 days, default 180), the system shall delete location points older than that daily and log the purge in the audit log.
- REQ-281 [event] When retention is changed, the system shall update the consent disclosure text to state the new period.

### Audit log
- REQ-282 [always] The system shall show an Audit log table with filters (action, actor, target, date range), a detail view with before/after, and Excel export. Access is Admin and Super Admin only.

## Quality requirements
```
Q-41  Tag: Security.WebScope   (breaks: exposure)
      Scale: out-of-scope rows in any web page, report or export
      Meter: tester per manager role, compare to API scope
      Must: 0   Plan: 0
Q-42  Tag: Performance.Overview
      Scale: seconds to render Overview with KPIs (demo data)
      Meter: tester 5 trials, desktop 1440x900
      Must: 4 s   Plan: 2 s
Q-43  Tag: Reliability.Import   (breaks: lost my stuff)
      Scale: rows silently dropped or duplicated by an Excel import (500 rows, 20 invalid)
      Meter: tester
      Must: 0   Plan: 0
Q-44  Tag: Performance.Export
      Scale: seconds to generate a monthly Visits PDF/Excel (demo data)
      Meter: tester 3 trials
      Must: 15 s   Plan: 5 s
Q-45  Tag: Correctness.ExportMatch   (breaks: trust)
      Scale: totals differing between on-screen report and exported file
      Meter: tester
      Must: 0   Plan: 0
Q-46  Tag: Usability.DragSchedule   (breaks: trust)
      Scale: drag-reassign/reschedule actions that fail or land in the wrong slot, per 10 attempts
      Meter: tester
      Must: 1   Plan: 0
Q-47  Tag: Look.Dashboard   (breaks: cosmetic)
      Scale: overlapping/cut-off elements at 1280, 1440 and 1920 widths, light + dark
      Meter: tester screenshots
      Must: 0   Plan: 0
Q-48  Tag: Compliance.Retention
      Scale: location points older than the retention period still stored after the daily purge
      Meter: backend test with shortened retention
      Must: 0   Plan: 0
```
