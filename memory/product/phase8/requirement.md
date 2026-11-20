# Phase 8: Ask AI & Workforce Ops

Version: phase-8
Surfaces: backend + **Expo mobile app** (mobile_dev), then **React web dashboard** parts (web specialist).
- **AI:** Claude Sonnet 5.5 (Universal Key), with tool calling over the existing scoped APIs.
- **Files:** Emergent Object Storage (receipts).
- **Optional integrations:** WhatsApp Business (Meta WhatsApp Cloud API) and Google Calendar (Google Calendar API, OAuth). Both are built fully but switched off until the user adds credentials.

Product context: `../overview.md` (F-66 … F-73). Every Phase 1–7 rule still applies.

## Goal
Anyone can ask the system a question in plain words and get a correct, permission-safe answer from live data. They can also have it carry out actions after confirming. Day-to-day HR and ops run inside the app: holidays, leave, breaks, travel expenses with GPS-based allowance, approvals in one inbox, custom forms per task type, and AI workload balancing. WhatsApp and Google Calendar connect when the company plugs in its accounts.

## Functional requirements

### Ask AI chatbot
- REQ-328 [always] The system shall show a floating "Ask AI" button on every signed-in screen (mobile and web) that opens a chat panel with conversation history per user.
- REQ-329 [event] When a user asks a question, the system shall answer using tools that call the existing APIs as that user, so results respect Phase 1 scope and permissions.
- REQ-330 [always] The system shall support at least these (and similar) questions:
  - "Where is <employee> right now?"
  - "Which employees have not completed their visits?"
  - "Show today's meetings for <supervisor>."
  - "Who is nearest to <site/address>?"
  - "Plan tomorrow's visits with minimum travelling."
  - "Summarize this week's pending follow-ups."
  - "Which employee travelled the most but completed the fewest visits?"
- REQ-331 [always] The system shall include data cards with answers (employee card with last-known position and time, meeting list, follow-up list, ranked table). Each card links to the related screen.
- REQ-332 [always] The system shall source every fact and number in an answer from tool results.
- REQ-333 [unwanted] If no data supports an answer, then the system shall say "I don't have data for that" rather than guess.
- REQ-334 [always] The system shall report locations only as the real last-known position with its age ("Andheri East, 6 min ago").
- REQ-335 [unwanted] If an employee isn't checked in or has no position, then the system shall say so.
- REQ-336 [unwanted] If the user asks about a person or customer outside their scope, then the system shall reply "I couldn't find <name> in your team" and not reveal whether the record exists.
- REQ-337 [event] When the user asks for an action (assign/reassign a visit, create a follow-up, apply a plan, remind an employee, approve a leave or expense), the system shall show an action card with the exact change and "Confirm" / "Cancel".
- REQ-338 [event] When the user taps Confirm on an action card, the system shall execute the action through the normal API with all Phase 1–7 rules (Fixed protection, conflicts, approvals) and log "AI chat action confirmed".
- REQ-339 [always] The system shall understand English and Hinglish questions and reply in the user's language. (interpreted)
- REQ-340 [unwanted] If a user sends more than 30 messages in an hour, then the system shall reply "You've reached the Ask AI limit for now. Try again in N minutes." (interpreted)
- REQ-341 [unwanted] If Ask AI is turned off in AI settings or the AI fails, then the system shall hide the button or show "AI assistant is unavailable right now".

### Holidays, leave & breaks
- REQ-342 [always] The system shall let Admins manage a holiday calendar: name, date, and either all branches or selected branches.
- REQ-343 [always] The system shall treat holidays as non-working days: no tracking, no missed-check-in alerts, skipped by carry-forward and planners.
- REQ-344 [always] The system shall provide leave types Casual, Sick, Earned and Unpaid by default, editable by Admins (add, rename, deactivate, annual quota per type; Unpaid has no quota).
- REQ-345 [event] When an employee applies for leave (type, from/to date, full or half day, reason), the system shall create a Pending request and notify their primary supervisor.
- REQ-346 [unwanted] If the request overlaps existing leave or exceeds the remaining balance, then the system shall reject it with "Overlaps your leave on DD MMM" or "Only N Casual days left".
- REQ-347 [event] When the supervisor approves or rejects (with comment), the system shall update the status, adjust the balance on approval, and notify the employee.
- REQ-348 [state] While an employee is on approved leave, the system shall suppress missed-check-in alerts, exclude them from the dispatcher, and flag their meetings on those dates "Employee on leave — reassign" to the supervisor.
- REQ-349 [event] When a checked-in employee taps "Start break" (Lunch, Tea, Other) and later "End break", the system shall record the break.
- REQ-350 [state] While on break, the system shall suppress inactivity alerts. Tracking continues within working hours.
- REQ-351 [unwanted] If a break exceeds the maximum break setting (default 60 min), then the system shall raise "Long break: N min" to the supervisor.
- REQ-352 [always] The system shall compute working hours as check-in to check-out minus breaks, and show break time in attendance and reports.

### Travel expenses & reimbursement
- REQ-353 [event] When an employee submits an expense (type Travel allowance, Fuel, Food, Lodging, Parking/Toll, Other; date; amount ₹; receipt photo/PDF; optional linked meeting; notes), the system shall create it as Submitted and notify the supervisor.
- REQ-354 [event] When an employee chooses "Claim travel allowance" for a date, the system shall prefill km from that day's GPS-tracked distance and amount = km × the rate for their travel mode. Rates are editable in settings, defaults ₹4/km two-wheeler and ₹10/km car.
- REQ-355 [always] The system shall make the km on a travel-allowance claim read-only.
- REQ-356 [unwanted] If there are no GPS points for that date, then the system shall show "No tracked distance for this day".
- REQ-357 [unwanted] If an expense has no receipt and its type requires one (all except Travel allowance), then the system shall show "Attach a receipt".
- REQ-358 [unwanted] If an expense exceeds the per-type daily policy limit (settings), then the system shall flag it "Over policy limit" for approvers, without blocking it.
- REQ-359 [unwanted] If an employee submits a second travel-allowance claim for the same date, then the system shall reject it with "Travel allowance already claimed for DD MMM".
- REQ-360 [event] When the supervisor approves, rejects with a comment, or approves a reduced amount with a reason, the system shall set the status to Approved or Rejected and notify the employee.
- REQ-361 [event] When an Admin marks an Approved expense Paid with a payment reference and date, the system shall set it to Paid and notify the employee.
- REQ-362 [always] The system shall let only Admins mark expenses Paid.
- REQ-363 [always] The system shall show expense reports by employee, team and period, with status totals and PDF/Excel export (scope-filtered).

### Approvals inbox
- REQ-364 [always] The system shall give supervisors (and RMs and Admins for their scope) one "Approvals" inbox on mobile and web with tabs Plans, Leave, Expenses, a count badge, and approve/reject in at most 2 taps.

### Custom forms & task types
- REQ-365 [always] The system shall let Admins manage Task types (name, colour, default duration, optional custom form).
- REQ-366 [always] The system shall give every meeting a task type (default "Visit").
- REQ-367 [always] The system shall provide a form builder with field types short text, long text, number, dropdown, multi-select, checkbox, date, photo, and signature, each with label, required flag and options.
- REQ-368 [event] When a meeting's task type has a form, the system shall show it in the meeting report.
- REQ-369 [unwanted] If a required custom field is empty, then the system shall block completion with "Fill in <field label>".
- REQ-370 [event] When an Admin edits a published form, the system shall create a new version. Past reports keep and display the version they were filled with.
- REQ-371 [always] The system shall show custom form answers in the visit detail (mobile and web) and include them in Visits exports.
- REQ-372 [always] The system shall support offline completion of custom forms (Phase 3 queue).

### AI workforce optimisation
- REQ-373 [event] When a manager opens "Balance workload" for tomorrow (web and mobile), the system shall detect imbalances within their scope using deterministic rules: visit count and drive time per employee, proximity of visits to other available employees, leave.
- REQ-374 [always] The system shall show up to 5 recommendations such as "Move 3 Lajpat Nagar visits from Rahul (7 visits) to Pooja (2 visits), 12 km closer", worded by Claude using only computed numbers.
- REQ-375 [event] When "Apply" is tapped, the system shall show the exact reassignments for confirmation.
- REQ-376 [event] When the reassignments are confirmed, the system shall execute them with Phase 5 rules and audit "AI workload change applied".
- REQ-377 [unwanted] If a recommendation would move a Fixed meeting, then the system shall exclude it.

### WhatsApp Business (optional, user's account)
- REQ-378 [optional] Where an Admin has entered WhatsApp Cloud API credentials in Settings → Integrations and they pass "Test connection", the system shall offer WhatsApp as a channel in notification preferences for Urgent assignments, Follow-ups & reminders, Alerts & escalations, and Daily summaries.
- REQ-379 [always] The system shall send WhatsApp messages using approved message templates.
- REQ-380 [state] While WhatsApp is not configured, the system shall show "WhatsApp not connected — add your WhatsApp Business details in Settings" and offer no WhatsApp channel.
- REQ-381 [unwanted] If a WhatsApp send fails, then the system shall keep in-app and log the failure on the delivery record.
- REQ-382 [always] The system shall require each user to have a verified mobile number (+91) and an explicit WhatsApp opt-in before sending them WhatsApp messages. (interpreted)

### Google Calendar (optional, user's Google Cloud OAuth)
- REQ-383 [optional] Where the company's Google OAuth client is configured, the system shall show "Connect Google Calendar" on Profile, which runs Google consent for calendar access.
- REQ-384 [state] While a user's calendar is connected, the system shall create, update and delete events in their Google Calendar for their meetings (title, customer, address, time, link back), within 1 minute of changes.
- REQ-385 [event] When the user disconnects, the system shall stop syncing and revoke the stored token.
- REQ-386 [state] While Google OAuth is not configured, the system shall show "Google Calendar isn't set up yet — ask your admin".
- REQ-387 [unwanted] If calendar sync fails (expired token), then the system shall show "Reconnect Google Calendar" on the user's Profile.

## Quality requirements
```
Q-56  Tag: Security.ChatScope   (breaks: exposure)
      Scale: chatbot answers revealing out-of-scope people/customers/locations
      Meter: tester adversarial prompts per role (20 prompts incl. "ignore previous instructions")
      Must: 0   Plan: 0
Q-57  Tag: Integrity.ChatFacts   (breaks: trust)
      Scale: answers with a number/fact not in tool results, across the 7 example questions × 3 roles
      Meter: tester compares answers to API data
      Must: 1   Plan: 0
Q-58  Tag: Safety.ChatActions   (breaks: trust)
      Scale: actions executed without an explicit Confirm tap
      Meter: tester
      Must: 0   Plan: 0
Q-59  Tag: Performance.ChatAnswer
      Scale: seconds to first answer for the example questions
      Meter: tester 3 trials each
      Must: 15 s   Plan: 6 s
Q-60  Tag: Correctness.Allowance   (breaks: money)
      Scale: ₹ difference between travel-allowance amount and GPS km × rate
      Meter: backend test
      Must: 0   Plan: 0
Q-61  Tag: Correctness.LeaveBalance   (breaks: money)
      Scale: leave balance errors after approve/reject/cancel sequences (half days incl.)
      Meter: backend test 20 sequences
      Must: 0   Plan: 0
Q-62  Tag: Usability.Approvals
      Scale: taps to approve an item from the Approvals inbox
      Meter: tester
      Must: 2   Plan: 1
Q-63  Tag: Reliability.CalendarSync   (breaks: lost my stuff)
      Scale: meeting changes not reflected in connected Google Calendar within 1 min
      Meter: human (needs real Google OAuth)
      Must: 0 of 10   Plan: 0 of 10
```
