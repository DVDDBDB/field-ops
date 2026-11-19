# Phase 4: AI Planning & Route Optimization

Version: phase-4
Surface: **Expo mobile app** + FastAPI + MongoDB.
- **Routing:** Google Routes API (`computeRouteMatrix` + `computeRoutes`, traffic-aware) via `GOOGLE_MAPS_API_KEY`. Google Route Optimization API is optional, used only when a service account is configured.
- **AI:** Claude Sonnet 5.5 via Emergent Universal Key.

Product context: `../overview.md` (F-30 … F-39). Builds on Phase 3 meetings, follow-ups and Phase 2 live location.

## Goal
Every employee starts the day with a plan in the best order for real roads and traffic, with times to leave and arrive. Fixed appointments are never moved. Supervisors approve or adjust plans. The plan re-optimises itself as the day changes. AI drafts tomorrow's plan and explains its choices. All distances and times come from the routing engine, never from AI.

## Functional requirements

### Day plans
- REQ-154 [always] The system shall keep one plan per employee per date. A plan has a start point (Office geofence, Home base, or Current location), start time (default working-hours start), travel mode (Car or Two-wheeler, interpreted), optimisation mode, and ordered stops.
- REQ-155 [event] When a user opens Plan for Today or Tomorrow, the system shall list that date's meetings (incl. recurring occurrences and carried-forward items) as stops in plan order.
- REQ-156 [always] The system shall let employees plan for themselves, supervisors for their team, and admins for anyone (Phase 1 scope rules).
- REQ-157 [unwanted] If a user opens a plan outside their scope via API, then the system shall respond HTTP 403.
- REQ-158 [event] When an employee sets their Home base on Profile (by address search or current location), the system shall offer it as a plan start point. (interpreted)

### Recurring meetings, pending tasks, carry-forward
- REQ-159 [event] When a user schedules a meeting with repeat Daily, Weekly (chosen weekdays) or Monthly (same date), with an end date or occurrence count, the system shall create the occurrences up to 60 days ahead and keep extending them. (interpreted window)
- REQ-160 [event] When a user edits one occurrence, the system shall ask "This meeting only" or "This and future meetings", and apply only that choice.
- REQ-161 [event] When the working day ends, the system shall copy each unfinished Flexible meeting (Planned or Missed, not Cancelled) into the employee's next working-day plan with the label "Carried forward from DD MMM".
- REQ-162 [event] When the working day ends with an unfinished Fixed meeting, the system shall list it under "Needs rescheduling" on the next day's plan instead of moving it.
- REQ-163 [optional] Where Admin turns off "Auto carry-forward" in Tracking settings, the system shall skip REQ-161. Default on. (interpreted)
- REQ-164 [always] The system shall show "Pending tasks" on the plan screen: open follow-ups due on or before the plan date for that employee, each with "Add as visit".

### Route optimisation engine (deterministic)
- REQ-165 [event] When a user taps Optimise, the system shall compute the stop order with a deterministic optimiser over a Google Routes distance/time matrix with traffic for the plan's departure time and travel mode.
- REQ-166 [always] The system shall offer the modes Shortest distance, Fastest time and Balanced. (Balanced weighs time and distance equally after normalisation, interpreted.)
- REQ-167 [always] The system shall keep every Fixed meeting at its scheduled start time.
- REQ-168 [always] The system shall place Urgent and High priority stops as early as feasible without breaking Fixed times.
- REQ-169 [always] The system shall finish all stops inside working hours when feasible.
- REQ-170 [unwanted] If no order fits all Fixed times and working hours, then the system shall still return the best order and list each conflict, e.g. "Can't reach <customer> by 11:00 (ETA 11:20)".
- REQ-171 [always] The system shall show, per stop, the ETA, the suggested leave-by time from the previous stop, travel km and travel minutes. It shall also show plan totals: km, drive time, time on site, and day end time.
- REQ-172 [always] The system shall show a suggested departure time from the start point so the first stop is reached on time, with a 10-minute buffer before Fixed meetings. (interpreted buffer)
- REQ-173 [event] When the user switches mode, the system shall re-optimise and show the new totals next to the previous ones.
- REQ-174 [unwanted] If the Google Maps key is missing or the Routes API fails, then the system shall show "Route data unavailable: Google Maps key not configured" (or "Route data unavailable — try again"). It shall show no distances or ETAs.
- REQ-175 [optional] Where a Google Route Optimization service account is configured, the system shall use the Route Optimization API for sequencing and show "Optimised by Google Route Optimization". Otherwise it shall show "Optimised by FieldPilot engine".
- REQ-176 [always] The system shall draw the planned route (Google road polyline) on the plan map with numbered stops coloured by priority.

### AI Route Planner & Scheduling Assistant
- REQ-177 [event] When the optimiser returns a plan, the system shall show a short "Why this order" explanation from Claude. It may only use numbers that the engine returned.
- REQ-178 [event] When a user taps "Plan tomorrow with AI" for an employee, the system shall have Claude propose tomorrow's plan from existing meetings, recurring occurrences, carried-forward items, open follow-ups, Fixed appointments and working hours. The proposal lists which items to include, suggests new visits for due follow-ups, and gives reasons. The deterministic engine then sequences it.
- REQ-179 [always] The system shall show AI proposals as a draft with "Apply", "Edit" and "Discard". Nothing is created or changed until the user taps Apply.
- REQ-180 [event] When an AI proposal is applied, the system shall log an audit entry "AI plan applied" with the user, the employee and the proposal.
- REQ-181 [unwanted] If the AI proposes moving a Fixed meeting or an item outside the user's scope, then the system shall drop that change and show "AI suggestion skipped: <reason>".
- REQ-182 [unwanted] If the AI service fails, then the system shall show "AI assistant is unavailable right now" while manual planning and Optimise keep working.

### Manual changes, approval, recalculation
- REQ-183 [event] When the user drags a stop to a new position, the system shall save the order and recompute ETAs and totals for that order without re-optimising.
- REQ-184 [unwanted] If a manual order breaks a Fixed time or working hours, then the system shall flag the affected stops with a conflict message (REQ-170 format).
- REQ-185 [event] When an employee taps "Submit for approval", the system shall set the plan status to Submitted and show it in the supervisor's "Plans awaiting approval".
- REQ-186 [event] When a supervisor approves a plan, the system shall set it to Approved with approver and time.
- REQ-187 [event] When a supervisor modifies a submitted plan (reorder, add, remove stops), the system shall save it as Approved with changes and show the employee "Plan updated by <supervisor>".
- REQ-188 [event] When a supervisor requests changes with a comment, the system shall set the plan to Changes requested and show the comment to the employee.
- REQ-189 [event] When an employee changes an Approved plan, the system shall set it back to Submitted. (interpreted)
- REQ-190 [optional] Where "Plans require supervisor approval" is off (Tracking settings, default on), the system shall let employees use plans without submitting. (interpreted)
- REQ-191 [event] When a meeting in today's plan is added, cancelled, completed or marked "Running late" (minutes entered), the system shall recompute the remaining stops from the employee's latest real position and refresh ETAs within 10 seconds.
- REQ-192 [event] When recalculation pushes a Fixed meeting's ETA past its start time, the system shall flag "Late for <customer> by N min" on the plan.

### Navigation
- REQ-193 [event] When the employee taps Navigate on a stop, the system shall open Google Maps turn-by-turn directions to that stop's coordinates in the chosen travel mode (app if installed, otherwise browser).
- REQ-194 [event] When the employee taps "Navigate full route", the system shall open Google Maps with the remaining stops as waypoints in plan order.

### Views
- REQ-195 [always] The system shall show the plan as List (drag-and-drop), Map (route + numbered stops) and Timeline (time bars per stop and drive segment).

## Quality requirements
```
Q-25  Tag: Correctness.FixedTimes   (breaks: trust)
      Scale: optimised plans that move a Fixed meeting's start time
      Meter: backend tests over 20 synthetic plans with injected matrices
      Must: 0   Plan: 0
Q-26  Tag: Quality.Optimality   (breaks: trust)
      Scale: % extra distance vs brute-force optimum (Shortest mode, ≤8 stops, no time windows)
      Meter: backend test, 20 random instances with injected matrices
      Must: 5%   Plan: 1%
Q-27  Tag: Integrity.NoFabricatedRouteData   (breaks: trust)
      Scale: distances/ETAs shown without a successful Routes API response
      Meter: tester with key removed/invalid; AI explanation numbers vs engine numbers
      Must: 0   Plan: 0
Q-28  Tag: Performance.Optimise
      Scale: seconds from tap Optimise to reordered list (12 stops)
      Meter: tester 5 trials
      Must: 8 s   Plan: 3 s
Q-29  Tag: Performance.Recalc
      Scale: seconds from meeting change to refreshed ETAs
      Meter: tester 5 trials
      Must: 10 s   Plan: 4 s
Q-30  Tag: AI.ProposalQuality   (breaks: trust)
      Scale: AI next-day proposals that omit a Fixed meeting, include an out-of-scope item, or duplicate a stop
      Meter: backend test 10 runs on seed data + human review of 3 explanations for clarity
      Must: 0   Plan: 0
Q-31  Tag: Cost.RoutesCalls   (breaks: money)
      Scale: Routes API matrix calls per Optimise tap for an unchanged plan
      Meter: backend log count, repeated tap within 5 min
      Must: 1   Plan: 0 (cached)
Q-32  Tag: Usability.DragReorder   (breaks: it broke on my device)
      Scale: failed drag attempts per 10 on phone-size web + human on device
      Meter: tester + human
      Must: 1   Plan: 0
```
