# Phase 5: Emergencies & AI Field Assistants

Version: phase-5
Surface: **Expo mobile app** + FastAPI + MongoDB.
- **AI:** Claude Sonnet 5.5 (text) and OpenAI Whisper (speech-to-text), both via Emergent Universal Key.
- **Routing:** Phase 4 engine + Google Routes.
- **Files:** Emergent Object Storage.

Product context: `../overview.md` (F-40 … F-46, F-67). Builds on Phase 2 live positions, Phase 3 meetings/reports/follow-ups and the Phase 4 plans/engine.

## Goal
When an urgent job comes in, a manager finds the right person in seconds. The system ranks nearby available employees from their real live locations, a human confirms, and the urgent stop drops into that person's remaining route. Fixed appointments are protected, with a clear before/after comparison. In the field, employees speak or jot rough notes and get a structured report and suggested follow-ups to review, and reminders make sure nothing slips.

## Functional requirements

### In-app notifications (foundation, interpreted)
- REQ-196 [always] The system shall provide an in-app notification centre (bell with unread count) delivering real-time notifications over WebSocket. Push and email come in Phase 7. (interpreted)
- REQ-197 [event] When a user opens a notification, the system shall mark it read and open the related meeting, plan or follow-up.

### Urgent meetings & insertion
- REQ-198 [event] When a manager or employee creates a meeting with priority Urgent for today, the system shall offer "Assign to…" (pick a person) and "Find best employee".
- REQ-199 [event] When an urgent meeting is assigned to an employee who is checked in, the system shall insert it into their remaining route from their latest real position at the position that keeps Fixed times, placing it as early as feasible.
- REQ-200 [event] When the urgent stop is inserted, the system shall re-sequence the employee's later Flexible stops with the plan's optimisation mode.
- REQ-201 [always] The system shall show a "Previous vs revised" comparison listing, for both routes, total km, drive time, day end time and each stop's ETA, with changed ETAs highlighted. A map shows both routes when the key is available.
- REQ-202 [event] When an urgent visit is assigned, the system shall notify the employee "Urgent visit assigned: <customer>" with Accept and "Can't take it" buttons.
- REQ-203 [event] When the employee taps "Can't take it" with a reason, the system shall return the meeting to unassigned and notify the assigning manager "<employee> declined: <reason>". (interpreted)
- REQ-204 [event] When the employee accepts, the system shall mark the urgent stop accepted on the plan and notify the manager. (interpreted)
- REQ-205 [unwanted] If the employee has no position in the last 15 minutes, then the system shall insert from their last completed stop and show "Using last known stop — live location N min old".

### AI Emergency Dispatcher
- REQ-206 [event] When a manager taps "Find best employee", the system shall rank in-scope employees who are active, checked in, and consented.
- REQ-207 [always] The ranking shall consider real travel time from each candidate's latest real position (Google Routes), their current activity (In progress meeting and its expected end), remaining workload today, and Fixed-meeting conflicts the insertion would cause. Being the customer's assigned employee counts as a bonus.
- REQ-208 [always] The system shall show the top 3 candidates with ETA to site, straight-line distance, location age, current status, conflicts caused, and a one-line AI reason from Claude that only uses engine-provided numbers.
- REQ-209 [state] While the Google Maps key is unavailable, the system shall rank by straight-line distance from real positions, labelled "km away (straight line) — road ETA unavailable", and show no ETAs. (interpreted)
- REQ-210 [unwanted] If no candidate is eligible, then the system shall show "No checked-in employees available nearby".
- REQ-211 [event] When the manager taps Assign on a candidate, the system shall assign the meeting and run REQ-199 … REQ-202.
- REQ-212 [always] The system shall never auto-assign without a human tap.
- REQ-213 [event] When an AI-recommended assignment is confirmed, the system shall log "AI dispatch accepted", including the candidates shown and the one chosen.
- REQ-214 [unwanted] If a user tries to dispatch to an employee outside their scope via API, then the system shall respond HTTP 403.
- REQ-215 [event] When a manager reassigns an existing meeting from employee A to B, the system shall remove it from A's plan, recalculate A's remaining route, and insert it into B's route per REQ-199.

### Fixed-appointment conflicts
- REQ-216 [unwanted] If an insertion would make any Fixed meeting late, then the system shall show, before assignment, "Conflict: <employee> would be late for <customer> by N min" with "Assign anyway", "Choose another employee" and "Cancel".
- REQ-217 [event] When "Assign anyway" is chosen, the system shall notify the employee's supervisor (and the RM where one exists) "Fixed meeting at risk: <customer> HH:MM".
- REQ-218 [always] The system shall never shift a Fixed meeting's scheduled start time automatically.

### AI Meeting Assistant (voice/text → structured report)
- REQ-219 [event] When the employee taps "Fill with AI" in a report that has voice notes, typed rough notes, or both, the system shall transcribe voice with Whisper and have Claude fill notes, work completed, customer requirements and a suggested outcome.
- REQ-220 [always] The system shall mark AI-filled fields "AI draft" until the employee edits or confirms them.
- REQ-221 [always] The system shall submit nothing automatically.
- REQ-222 [always] The system shall store the transcript with the report and show it under "Transcript".
- REQ-223 [always] The system shall accept speech in English, Hindi and mixed Hindi-English, and write report fields in English. (interpreted)
- REQ-224 [unwanted] If transcription or AI fails, then the system shall show "Couldn't process the recording. You can still type the report." with the voice note kept.
- REQ-225 [unwanted] If no voice note or text is present, then the system shall disable "Fill with AI" and show "Record or type something first".

### AI Follow-up Assistant
- REQ-226 [event] When the AI fills a report, the system shall list commitments it found (e.g. "Send revised quotation by Friday") as suggested follow-ups with date, time, remarks and responsible employee.
- REQ-227 [event] When the employee taps Add on a suggestion, the system shall create the follow-up per Phase 3 rules.
- REQ-228 [event] When the employee taps Dismiss on a suggestion, the system shall discard it without creating anything.
- REQ-229 [always] The system shall resolve relative dates ("next Tuesday", "kal") against the meeting date in company timezone and never suggest a past date. (interpreted)
- REQ-230 [event] When an AI-suggested follow-up is added, the system shall log "AI follow-up accepted".

### Reminders & recurring follow-ups
- REQ-231 [event] When a follow-up's due time minus the reminder lead time (setting, default 30 min) arrives, the system shall send its responsible employee an in-app reminder "Follow-up due at HH:MM: <customer>".
- REQ-232 [event] When a follow-up passes its due time still Open, the system shall send "Follow-up overdue: <customer>" to the responsible employee.
- REQ-233 [event] When a meeting is 30 minutes from its start, the system shall remind the assigned employee "Next visit at HH:MM: <customer>". (interpreted)
- REQ-234 [event] When a user sets a follow-up to repeat (Weekly or Monthly, optional end date), the system shall create the next occurrence when the current one is marked Done.
- REQ-235 [unwanted] If a reminder has already been sent for the same follow-up and trigger, then the system shall not send it again.

## Quality requirements
```
Q-33  Tag: Correctness.FixedProtected   (breaks: trust)
      Scale: urgent insertions that shift a Fixed meeting start or hide a resulting lateness
      Meter: backend tests with injected matrices, 20 scenarios
      Must: 0   Plan: 0
Q-34  Tag: Performance.Dispatch
      Scale: seconds from "Find best employee" to top-3 shown (12 checked-in candidates)
      Meter: tester 5 trials (with key), injected-matrix backend timing
      Must: 8 s   Plan: 4 s
Q-35  Tag: Integrity.DispatchData   (breaks: trust)
      Scale: candidates shown with a fabricated position, an ETA without a Routes response, or AI reason numbers not from engine
      Meter: tester + backend validation test
      Must: 0   Plan: 0
Q-36  Tag: Security.DispatchScope   (breaks: exposure)
      Scale: out-of-scope employees appearing as candidates or receivable via API
      Meter: tester per manager role
      Must: 0   Plan: 0
Q-37  Tag: AI.ReportQuality   (breaks: trust)
      Scale: AI-filled reports with an invented fact not present in transcript/notes, out of 10 sample recordings (English, Hindi, Hinglish)
      Meter: human review + tester spot check
      Must: 1   Plan: 0
Q-38  Tag: Performance.FillWithAI
      Scale: seconds from tap "Fill with AI" (1-min voice note) to fields filled
      Meter: tester 3 trials
      Must: 30 s   Plan: 12 s
Q-39  Tag: Reliability.Reminders   (breaks: lost my stuff)
      Scale: reminders missed or duplicated across 20 scheduled follow-ups
      Meter: backend test with shortened lead time
      Must: 0   Plan: 0
Q-40  Tag: Usability.UrgentFlow
      Scale: taps from "New urgent visit" to assigned (using Find best employee)
      Meter: tester
      Must: 6   Plan: 4
```
