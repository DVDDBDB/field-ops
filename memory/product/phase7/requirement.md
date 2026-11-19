# Phase 7: Notifications, Analytics & Automation

Version: phase-7
Surfaces: backend + **Expo mobile app** (built by mobile_dev), then the **React web dashboard** parts (built by the web specialist).
- **Push:** Expo Push service (delivers via Firebase Cloud Messaging on Android and APNs on iOS). Needs installable builds plus the user's Firebase project for real Android delivery.
- **Email:** Resend (Emergent-managed).
- **AI:** Claude Sonnet 5.5 (Universal Key).
- **Routing:** Google Routes (key pending).

Product context: `../overview.md` (F-57 … F-65). Builds on the Phase 5 notification centre/events, Phases 2–4 data, and the Phase 6 reports and settings.

## Goal
Nothing slips through. People get push, email and in-app alerts for what matters. Problems escalate up the chain automatically until someone acts. Everyone gets a daily summary, and admins get an AI end-of-day briefing. Managers get an AI assistant that points at what needs attention now, predictive warnings before visits go late, analytics on productivity and travel efficiency, and AI insights per customer.

## Functional requirements

### Channels & preferences
- REQ-283 [event] When a user signs in on a device that supports push, the system shall ask for notification permission and register the device's push token against the user. On logout or deactivation, it shall remove the token.
- REQ-284 [always] The system shall send each notification event to in-app, push and/or email according to the user's preferences per category: Meetings & schedule changes, Urgent assignments, Follow-ups & reminders, Alerts & escalations, Daily summaries.
- REQ-285 [always] The system shall default categories to in-app + push, with email on for Daily summaries and Escalations only. (interpreted)
- REQ-286 [unwanted] If a push token is invalid or delivery fails, then the system shall keep the in-app notification and drop the dead token. Notifications are never lost.
- REQ-287 [always] The system shall send pushes for: meeting assigned / rescheduled / cancelled, plan approved / updated / changes requested, urgent visit assigned, follow-up reminders and overdue, and alerts addressed to the user.
- REQ-288 [event] When a push is tapped, the system shall open the related screen in the app.
- REQ-289 [always] The system shall send emails via Resend with the company name, a clear subject, and a link to the web dashboard or app, plus an "unsubscribe from this category" link that updates preferences.

### Alerts
- REQ-290 [event] When an employee hasn't checked in for the day by working-hours start + missed-check-in threshold (default 30 min) on a working day, the system shall raise "Missed check-in" for them and their supervisor.
- REQ-291 [event] When an employee marks arrival later than the meeting start + late tolerance (default 10 min), the system shall raise "Late arrival: <customer> by N min".
- REQ-292 [event] When a Fixed meeting passes start + late tolerance with no arrival, the system shall raise "Late arrival: <customer> by N min".
- REQ-293 [event] When a meeting stays in Report pending longer than the report threshold (default 2 h) after departure, the system shall raise "Incomplete meeting report: <customer>".
- REQ-294 [event] When the working day ends with a meeting still in Report pending, the system shall raise "Incomplete meeting report: <customer>".
- REQ-295 [event] When a follow-up becomes overdue, the system shall raise "Overdue follow-up: <customer>" in addition to the Phase 5 reminder.
- REQ-296 [always] The system shall show alerts in the Exceptions list (mobile and web) with status Open, Acknowledged or Resolved.
- REQ-297 [event] When the underlying problem is fixed (checked in, report submitted, follow-up done), the system shall resolve the alert automatically.
- REQ-298 [event] When a manager acknowledges or resolves an alert with a note, the system shall record it in the audit log.

### Escalation
- REQ-299 [event] When an alert stays Open past the employee window (default 2 h), the system shall escalate it to the employee's supervisor(s) with "Escalated: <alert> — <employee>".
- REQ-300 [event] When an escalated alert stays Open past the supervisor window (default 4 h), the system shall escalate it to the RM (if any) and Admins.
- REQ-301 [always] The system shall show each alert's escalation history (who, when, level) on the alert.
- REQ-302 [unwanted] If an alert is resolved or acknowledged, then the system shall stop escalating it.
- REQ-303 [unwanted] If an escalation step has already been sent, then the system shall not send it again.

### Daily & management summaries
- REQ-304 [event] When an employee's working day ends (+30 min), the system shall send their daily summary: visits completed / missed / pending reports, km travelled (GPS), hours worked, and follow-ups due tomorrow.
- REQ-305 [event] When the working day ends (+30 min), the system shall send each supervisor a team summary (per-employee rows plus totals).
- REQ-306 [event] When the working day ends (+45 min), the system shall send Admins/Super Admins an end-of-day AI briefing from Claude: highlights, problems, and recommended actions for tomorrow. Every number comes from computed stats.
- REQ-307 [event] When Monday 08:00 (company time) arrives, the system shall send Admins and RMs a weekly management summary: completion trend, top/bottom performers, travel efficiency, overdue follow-ups and an AI narrative.
- REQ-308 [always] The system shall keep summaries in a "Summaries" list (mobile and web), viewable in-app.
- REQ-309 [unwanted] If AI is unavailable or turned off, then the system shall send the summary with stats only and the line "AI briefing unavailable today".

### AI Supervisor Assistant
- REQ-310 [always] The system shall show an "Needs attention" panel on supervisor, RM and admin homes (mobile) and on Overview (web). It lists delayed visits, incomplete reports, unproductive schedules, missed deadlines and open escalations in scope.
- REQ-311 [always] The system shall rank the panel by urgency, with a one-line AI explanation and an action button (Open, Reassign, Remind employee) for each item.
- REQ-312 [always] The system shall detect items with deterministic rules. The AI only ranks and words them, and may use only numbers the system computed.
- REQ-313 [always] The system shall flag an unproductive schedule when a plan has fewer than 3 visits, OR drive time exceeds on-site time, OR there are more than 90 minutes of idle gaps. Thresholds are in settings. (interpreted)
- REQ-314 [event] When "Remind employee" is tapped, the system shall send the employee an in-app + push nudge and log it.

### AI Predictive Alerts
- REQ-315 [state] While an employee is checked in with a plan, the system shall recompute ETAs from their latest real position with live traffic every 10 minutes (and on position changes over 500 m).
- REQ-316 [event] When a predicted arrival is later than a Fixed meeting's start + tolerance, the system shall raise "Likely late for <customer> by ~N min" to the employee and supervisor, before the meeting time.
- REQ-317 [event] When the remaining stops can't fit before working-hours end, the system shall raise "Likely to miss N visits today" with the visits listed.
- REQ-318 [state] While the Google key or live position is unavailable, the system shall show "Prediction unavailable" and raise no predictive alert.
- REQ-319 [unwanted] If a prediction for a meeting is already active and the ETA hasn't worsened by more than 10 min, then the system shall not repeat it.

### AI Performance Analytics (web primary, summary on mobile)
- REQ-320 [always] The system shall show an Analytics page for the chosen range and scope (filters: region, branch, department, supervisor) with:
  - visit completion trend
  - planned vs completed vs missed per employee
  - travel efficiency (km per completed visit; drive time vs on-site time)
  - workload distribution (visits per employee)
  - location-wise (city/region/branch) performance
  - supervisor-wise team productivity
  - route efficiency (planned route km vs actual GPS km, when routes exist)
  - average time at sites
- REQ-321 [always] The system shall show "AI insights" on Analytics: 3–5 plain-language findings (e.g. "Rahul travelled the most (142 km) but completed the fewest visits (4)"), each linking to the underlying data. Numbers only come from computed stats.
- REQ-322 [event] When Analytics is exported, the system shall produce PDF and Excel files whose totals match the screen.
- REQ-323 [always] The system shall show a compact "My performance" card on mobile for field employees (own stats only) and "Team performance" for managers.

### AI Customer Insights
- REQ-324 [event] When a customer detail page opens (mobile or web), the system shall show an AI summary: relationship status, last visits, requirements and open follow-ups. It is cached and has a "Refresh" button.
- REQ-325 [always] The system shall show up to 3 recommended next actions, each with "Create follow-up" or "Schedule visit" that only acts on tap. Applying one is audit-logged ("AI customer action applied").
- REQ-326 [unwanted] If a customer has no visit history, then the system shall show "Not enough history for insights yet".

### Settings
- REQ-327 [always] The system shall add alert thresholds (missed check-in, late tolerance, report threshold), escalation windows, unproductive-schedule thresholds, summary send times, and "Email summaries on/off" to Settings (web and mobile tracking settings). AI toggles also cover Supervisor Assistant, Predictive Alerts, Customer Insights, AI summaries and Analytics insights.

## Quality requirements
```
Q-49  Tag: Reliability.Delivery   (breaks: lost my stuff)
      Scale: notification events with no in-app record, or duplicate deliveries per channel
      Meter: backend test 50 events across channels with a failing push token
      Must: 0   Plan: 0
Q-50  Tag: Reliability.Escalation   (breaks: trust)
      Scale: escalations skipped, sent twice, or sent after resolution
      Meter: backend test with shortened windows, 20 alerts
      Must: 0   Plan: 0
Q-51  Tag: Integrity.AINumbers   (breaks: trust)
      Scale: numbers in AI summaries/insights/assistant text not present in computed stats
      Meter: backend validation test on 10 generations + tester spot check
      Must: 0   Plan: 0
Q-52  Tag: Security.SummaryScope   (breaks: exposure)
      Scale: out-of-scope people/customers in summaries, emails, analytics, assistant items
      Meter: tester per role
      Must: 0   Plan: 0
Q-53  Tag: Performance.Analytics
      Scale: seconds to load Analytics (month, company scope, demo data)
      Meter: tester 3 trials
      Must: 6 s   Plan: 3 s
Q-54  Tag: Cost.Predictive   (breaks: money)
      Scale: Routes API calls per checked-in employee per hour from predictive alerts
      Meter: backend log
      Must: 12   Plan: 6
Q-55  Tag: Look.Emails   (breaks: cosmetic)
      Scale: broken layout in summary emails in Gmail web + mobile
      Meter: human
      Must: 0   Plan: 0
```
