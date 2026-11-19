# Phase 7 Journeys: Notifications, Analytics & Automation

Phase 1–6 journeys stay valid. Thresholds and schedules may be shortened, and jobs triggered via the documented test endpoints. Real push delivery to devices is human-verified on installable builds.

## Channels
- **JRN-200**
  - steps: Sign in on mobile (web preview or device), allow notifications, and check the registered token via API. Log out.
  - expected: A token is registered on sign-in and removed on logout.
- **JRN-201**
  - steps: Assign a meeting to Siddharth, who has a registered (test) token.
  - expected: An in-app notification is created and a push request is sent with the title and deep link. With an invalid token, in-app still exists and the token is removed.
- **JRN-202**
  - steps: Siddharth turns off push for "Follow-ups & reminders" and turns on email.
  - expected: The next follow-up reminder arrives in-app + email, not push.
- **JRN-203**
  - steps: Open a summary email and click "unsubscribe from this category".
  - expected: Email for that category is off in preferences.
- **JRN-204**
  - steps: On a device build, tap a push for an urgent visit.
  - expected: The urgent visit screen opens. (Human-verified)

## Alerts
- **JRN-205**
  - steps: A working day where Kavya hasn't checked in 30 min after start (or a shortened threshold).
  - expected: "Missed check-in" for Kavya, visible to Kavya and Sneha.
- **JRN-206**
  - steps: Siddharth arrives 25 min after a meeting start (tolerance 10).
  - expected: "Late arrival: <customer> by 25 min".
- **JRN-207**
  - steps: A Fixed meeting passes start + 10 min with no arrival.
  - expected: "Late arrival: <customer> by N min" is raised.
- **JRN-208**
  - steps: Depart without a report and wait past the report threshold (shortened).
  - expected: "Incomplete meeting report: <customer>". Submitting the report resolves the alert automatically.
- **JRN-209**
  - steps: A follow-up becomes overdue.
  - expected: "Overdue follow-up: <customer>" is in Exceptions, status Open.
- **JRN-210**
  - steps: Sneha acknowledges an alert with a note.
  - expected: Status Acknowledged, and the audit log records it.

## Escalation
- **JRN-211**
  - steps: Leave a Missed check-in Open past the employee window (shortened).
  - expected: Sneha gets "Escalated: Missed check-in — Kavya Deshmukh" (name per seed). The escalation history shows level 1.
- **JRN-212**
  - steps: Leave it Open past the supervisor window.
  - expected: Ananya (RM) and the Admins get the escalation. The history shows level 2, with no duplicates on repeated job runs.
- **JRN-213**
  - steps: Resolve the alert, then run the escalation job again.
  - expected: No further escalation.

## Summaries
- **JRN-214**
  - steps: Trigger end-of-day for the demo date set (or a fixture company).
  - expected: Each employee with activity gets a daily summary (visits completed/missed/pending reports, GPS km, hours, follow-ups tomorrow). Sneha gets a team summary with per-employee rows. Both are in "Summaries" and sent by email where enabled.
- **JRN-215**
  - steps: Admin opens the end-of-day AI briefing.
  - expected: Highlights, problems and recommendations in plain language. Every number matches the stats.
- **JRN-216**
  - steps: With the AI failure toggle on, trigger end-of-day.
  - expected: Stats-only summary with "AI briefing unavailable today".
- **JRN-217**
  - steps: Trigger the weekly summary.
  - expected: Admins and RMs get the completion trend, top/bottom performers, travel efficiency, overdue follow-ups and an AI narrative. The RM's version covers only their regions.

## Supervisor Assistant
- **JRN-218**
  - steps: Sneha opens Home (mobile) and the web Overview.
  - expected: "Needs attention" lists in-scope items (e.g. incomplete report, overdue follow-up, unproductive plan) ranked by urgency, each with an AI line and an action.
- **JRN-219**
  - steps: Tap "Remind employee" on an item.
  - expected: The employee gets an in-app + push nudge. The audit log records it.
- **JRN-220**
  - steps: Arjun (North) opens Needs attention.
  - expected: Only North items.

## Predictive alerts
- **JRN-221**
  - steps: With the key: Siddharth checked in at a simulated position 30 km from his 12:00 Fixed meeting at 11:45.
  - expected: "Likely late for <customer> by ~N min" for Siddharth and Sneha before 12:00. No repeat unless the ETA worsens by more than 10 min.
- **JRN-222**
  - steps: Without the key.
  - expected: The plan shows "Prediction unavailable" and no predictive alerts are raised.

## Analytics
- **JRN-223**
  - steps: Web Analytics, This month, company scope.
  - expected: All REQ-320 charts render with demo data, and filters by region/branch/supervisor change them.
- **JRN-224**
  - steps: Read the AI insights.
  - expected: 3–5 findings whose numbers match the charts/tables. Each links to its data.
- **JRN-225**
  - steps: Export Analytics as PDF and Excel.
  - expected: The totals match the screen.
- **JRN-226**
  - steps: Siddharth opens "My performance" on mobile. Sneha opens "Team performance".
  - expected: Own stats only, and team stats only, respectively.

## Customer insights
- **JRN-227**
  - steps: Open a demo customer with history (mobile and web).
  - expected: The AI summary and up to 3 next actions show. "Refresh" regenerates the summary.
- **JRN-228**
  - steps: Tap "Create follow-up" on a recommendation.
  - expected: A follow-up is created and the audit log shows "AI customer action applied".
- **JRN-229**
  - steps: Open a new customer with no visits.
  - expected: "Not enough history for insights yet".

## Settings
- **JRN-230**
  - steps: Change the late tolerance to 20 min and turn off Predictive Alerts.
  - expected: Late arrivals use 20 min. No predictive alerts appear and the feature is hidden.
