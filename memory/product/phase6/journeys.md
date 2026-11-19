# Phase 6 Journeys: Admin Web Dashboard

Web app at the main preview URL (desktop 1440×900 unless stated). Phase 1–5 mobile journeys stay valid.

## Access & shell
- **JRN-167**
  - steps: Sign in on the web as demo Admin.
  - expected: Overview opens with company-wide KPIs, the live map widget, latest exceptions and plans awaiting approval.
- **JRN-168**
  - steps: Sign in on the web as Supervisor Sneha.
  - expected: KPIs, lists and map show only her team. Audit log and Settings → Permissions are absent from the navigation.
- **JRN-169**
  - steps: Sign in on the web as field employee Siddharth.
  - expected: "The web dashboard is for managers. Please use the FieldPilot mobile app." and no dashboard opens. (interpreted)
- **JRN-170**
  - steps: As Admin, use the Focus switcher: pick Supervisor Arjun, then pick employee Amit.
  - expected: After picking Arjun, every page filters to North. Picking Amit opens his 360 page.
- **JRN-171**
  - steps: Switch to Dark and reload. Then sign in on mobile as the same user.
  - expected: Dark persists on the web, and the mobile app shows the same saved preference.

## Overview & live map
- **JRN-172**
  - steps: Change the Overview range to Week, then click the "Missed" KPI.
  - expected: The KPIs update for the week. Clicking Missed opens the Visits board on the Missed tab with the same count.
- **JRN-173**
  - steps: Open Live map while a West employee posts a position (simulated).
  - expected: The marker moves within 5 s. Clicking it shows the employee card. "Route history" plays back a day. Without the key, the map area shows "Map unavailable: Google Maps key not configured" and the side list still works.
- **JRN-174**
  - steps: Filter Live map by branch and by status.
  - expected: The list and markers show only the matching employees.

## People & structure
- **JRN-175**
  - steps: Create Branch "Pune Branch" (city Pune) and Department "Sales". Assign Kavya to both.
  - expected: Kavya's profile shows the branch and department. Filtering People by Pune Branch lists her.
- **JRN-176**
  - steps: In People, add a field employee without a supervisor, then with one.
  - expected: Without a supervisor: "Choose a supervisor for this field employee". With one: created with a one-time temporary password.
- **JRN-177**
  - steps: Reassign an employee to another supervisor from the org tree or People.
  - expected: The team counts update and the audit log records the reassignment.
- **JRN-178**
  - steps: Open Siddharth's 360 page.
  - expected: Profile, supervisors, today's status, today's plan, recent visits, open follow-ups, 30-day attendance and a route history link are shown.

## Visits & schedule
- **JRN-179**
  - steps: Open the Visits board and filter by Sneha's team and priority High.
  - expected: Each tab shows only matching visits, with counts.
- **JRN-180**
  - steps: Open a completed demo visit.
  - expected: The drawer shows arrival/departure data and flags, the report, photo lightbox, documents, voice playback, transcript and history.
- **JRN-181**
  - steps: Schedule (week view): drag a Flexible meeting from Siddharth's row to Kavya's row at another time.
  - expected: It's reassigned and rescheduled, and both plans are recalculated. Dragging a Fixed meeting first asks "This is a fixed appointment. Move it anyway?"
- **JRN-182**
  - steps: Select 3 unassigned meetings and choose "Assign to… Aditi".
  - expected: "3 assigned, 0 skipped". All appear in Aditi's schedule.
- **JRN-183**
  - steps: Download the Meetings template. Fill 10 rows, 2 of them invalid (unknown customer, bad date). Upload.
  - expected: The preview lists "Row N: …" errors for the 2 rows and nothing is saved yet. On Confirm: "8 imported, 2 skipped", and the 8 meetings appear.
- **JRN-184**
  - steps: Upload a .csv or a file missing required columns.
  - expected: Rejected with a specific message. (interpreted)
- **JRN-185**
  - steps: Import 20 customers via the Customers template.
  - expected: Preview, then confirm, then the customers appear in the CRM with no duplicates on re-upload of the same file (rows flagged as duplicates). (interpreted)
- **JRN-186**
  - steps: Plans page: approve one submitted plan and request changes on another.
  - expected: The statuses update per Phase 4 rules and the employees are notified.

## Customers & follow-ups
- **JRN-187**
  - steps: Search customers, open one, and add a contact.
  - expected: The contact shows on the detail page. Visit history lists past visits newest first.
- **JRN-188**
  - steps: In the Follow-ups calendar, drag a follow-up to next Wednesday. Then try to drag one to yesterday.
  - expected: The first is rescheduled. The second is rejected with "Follow-up date must be in the future".

## Attendance & exceptions
- **JRN-189**
  - steps: Open Attendance for this week, filtered by department Sales.
  - expected: Rows show status, check-in/out time and place, hours and low-accuracy flags for Sales only.
- **JRN-190**
  - steps: Open Exceptions, filter Missed visit, and click "View on map".
  - expected: The list is filtered and the map focuses on that employee.

## Reports & exports
- **JRN-191**
  - steps: Reports → Visits by employee → This month. Export PDF and Excel.
  - expected: Both files download with company name, range, generated time and user. Totals equal the on-screen totals. Demo rows are labelled "Demo".
- **JRN-192**
  - steps: As Sneha, export the Travel report.
  - expected: Only her team's rows, with km from GPS, time on site and stops.
- **JRN-193**
  - steps: Attendance report for a Custom range, exported to Excel.
  - expected: Every day in the range is shown per employee, with "Not checked in" for missing days.

## Settings
- **JRN-194**
  - steps: As Super Admin, turn off "Fill with AI". Open a report on mobile and call the API.
  - expected: The button is hidden. The API says "This AI feature is turned off by your admin". Turning it back on restores it.
- **JRN-195**
  - steps: Set retention to 30 days. Run the purge (the tester may use the documented trigger) with points 40 days old present.
  - expected: Points older than 30 days are deleted. The audit log records the purge. The consent disclosure now states 30 days.
- **JRN-196**
  - steps: Change default optimisation mode to Fastest and default travel mode to Two-wheeler.
  - expected: New plans start with those defaults.
- **JRN-197**
  - steps: As Admin (permission off), open Settings.
  - expected: Permissions is not available. Other settings follow the Phase 1 permission rules.

## Audit
- **JRN-198**
  - steps: Audit log: filter by actor Sneha and action "AI plan applied". Open one. Export to Excel.
  - expected: Matching rows only, before/after shown, and the Excel file matches the filtered rows.

## Look
- **JRN-199**
  - steps: View Overview, Schedule, Visits and Reports at 1280, 1440 and 1920 widths in light and dark.
  - expected: Clean premium SaaS layout with no overlapping or cut-off elements.
