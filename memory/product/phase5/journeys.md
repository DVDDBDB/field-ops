# Phase 5 Journeys: Emergencies & AI Field Assistants

Phase 1–4 journeys stay valid. Live positions may be simulated by the tester harness. Journeys showing ETAs need the Google key. Without it, the straight-line path (REQ-209) applies.

## Notifications
- **JRN-140**
  - steps: Assign an urgent visit to Siddharth while he's signed in on another session.
  - expected: Within 5 s his bell count rises and "Urgent visit assigned: <customer>" appears without a reload. Tapping it opens the meeting and marks it read.

## Urgent insertion
- **JRN-141**
  - steps: Siddharth is checked in with a plan of 5 remaining stops (1 Fixed). Sneha creates an Urgent visit at a Mumbai site and uses "Assign to… Siddharth".
  - expected: The urgent stop is inserted as early as feasible from his latest position. Later Flexible stops are re-sequenced and the Fixed start is unchanged.
- **JRN-142**
  - steps: View "Previous vs revised".
  - expected: Both columns show km, drive time, day end and per-stop ETA, with changed ETAs highlighted (key required for numbers; without the key, the unavailable message shows in place of numbers).
- **JRN-143**
  - steps: Siddharth taps Accept.
  - expected: The stop is marked accepted. Sneha gets a notification.
- **JRN-144**
  - steps: Another urgent visit; Siddharth taps "Can't take it" with "Vehicle breakdown".
  - expected: The meeting returns to unassigned. Sneha gets "Siddharth Joshi declined: Vehicle breakdown". (interpreted)
- **JRN-145**
  - steps: The employee's last position is 40 min old. Assign an urgent visit.
  - expected: "Using last known stop — live location 40 min old" shows, and the insertion starts from the last completed stop.

## Dispatcher
- **JRN-146**
  - steps: Simulate 4 West employees checked in at different Mumbai/Pune positions. Sneha taps "Find best employee" for an urgent Andheri site.
  - expected: Top 3 candidates appear with ETA (key) or "km away (straight line) — road ETA unavailable" (no key), location age, status, conflicts and a one-line AI reason. The nearest available employee ranks first unless a conflict penalty applies.
- **JRN-147**
  - steps: Compare the AI reason numbers with the displayed candidate numbers.
  - expected: Every number in the reason appears in the candidate data.
- **JRN-148**
  - steps: As Arjun (North), run "Find best employee" for a Mumbai site.
  - expected: Only North-team employees can be candidates. Dispatching to Siddharth via API returns 403.
- **JRN-149**
  - steps: Nobody in scope is checked in. Tap "Find best employee".
  - expected: "No checked-in employees available nearby".
- **JRN-150**
  - steps: Tap Assign on candidate 2.
  - expected: The meeting is assigned to that person and inserted into their route. The audit log shows "AI dispatch accepted" with the 3 candidates and the chosen one. Nothing was assigned before the tap.
- **JRN-151**
  - steps: Reassign an existing meeting from Siddharth to Kavya.
  - expected: It's gone from Siddharth's plan with his route recalculated, and it's inserted into Kavya's plan.

## Conflicts
- **JRN-152**
  - steps: Assign an urgent visit that would make Siddharth late for his 12:00 Fixed meeting (backend with injected matrix, or UI with key).
  - expected: Before assignment it shows "Conflict: Siddharth Joshi would be late for <customer> by N min" with Assign anyway / Choose another employee / Cancel.
- **JRN-153**
  - steps: Choose "Assign anyway".
  - expected: Sneha (and Ananya, the RM) receive "Fixed meeting at risk: <customer> 12:00". The Fixed start stays 12:00.

## AI Meeting Assistant
- **JRN-154**
  - steps: In a report, record or upload a 30–60 s English voice note describing the visit (customer wants 20 units, quotation by Friday). Tap "Fill with AI".
  - expected: Notes, work completed, customer requirements and suggested outcome fill in, each marked "AI draft". The transcript shows under "Transcript". Nothing is submitted.
- **JRN-155**
  - steps: Repeat with a Hindi/Hinglish voice note.
  - expected: The transcript is in the spoken language and the report fields are in English. (interpreted)
- **JRN-156**
  - steps: Type rough notes only ("met purchase head, wants demo next tue, price concern") and tap "Fill with AI".
  - expected: Structured fields are filled from the text, with no facts that aren't in the notes.
- **JRN-157**
  - steps: Open a report with no voice and no text.
  - expected: "Fill with AI" is disabled, with "Record or type something first".
- **JRN-158**
  - steps: Simulate STT/AI failure.
  - expected: "Couldn't process the recording. You can still type the report." The voice note is kept.
- **JRN-159**
  - steps: Edit an "AI draft" field, then submit.
  - expected: The badge clears on the edited field. The report submits normally per Phase 3 rules.

## AI Follow-ups
- **JRN-160**
  - steps: After JRN-154, review the suggested follow-ups.
  - expected: "Send quotation" appears with Friday's date (relative to the meeting date), a time, remarks and responsible = Siddharth. No suggested date is in the past.
- **JRN-161**
  - steps: Tap Add on one and Dismiss on another.
  - expected: Only the added one exists in My follow-ups. The audit log shows "AI follow-up accepted".

## Reminders
- **JRN-162**
  - steps: Create a follow-up due in 35 min, with the lead time at the 30-min default (the tester may shorten it).
  - expected: The reminder "Follow-up due at HH:MM: <customer>" arrives once at the lead time.
- **JRN-163**
  - steps: Leave it Open past its due time.
  - expected: "Follow-up overdue: <customer>" arrives once.
- **JRN-164**
  - steps: A meeting starts in 30 min.
  - expected: "Next visit at HH:MM: <customer>" arrives once. (interpreted)
- **JRN-165**
  - steps: Create a weekly repeating follow-up and mark it Done.
  - expected: The next occurrence is created one week later and is Open.

## Look
- **JRN-166**
  - steps: View the dispatcher sheet, the comparison view and an AI-filled report in light and dark mode at phone size.
  - expected: Readable, with no overlap, and the "AI draft" badges are clearly visible.
