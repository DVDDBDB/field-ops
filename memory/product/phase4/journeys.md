# Phase 4 Journeys: AI Planning & Route Optimization

Phase 1–3 journeys stay valid. Journeys that need real road data require the Google Maps key. Without it, only JRN-121 applies to routing. Optimiser correctness is also proven by backend tests with injected matrices.

## Plans
- **JRN-104**
  - steps: As Siddharth, open Plan → Tomorrow.
  - expected: Tomorrow's meetings show as stops, with start point, start time, travel mode and mode selector visible.
- **JRN-105**
  - steps: As Sneha, open Siddharth's plan. As Arjun, call Siddharth's plan API.
  - expected: Sneha sees and can edit it. Arjun gets 403.
- **JRN-106**
  - steps: As Siddharth, set Home base via "Use current location", then pick Home base as the start point.
  - expected: The plan starts from Home base. (interpreted)

## Recurring & carry-forward
- **JRN-107**
  - steps: Schedule a Weekly meeting (Mon, Thu) ending in 4 weeks.
  - expected: The occurrences appear on the right Mondays and Thursdays only, up to the end date.
- **JRN-108**
  - steps: Edit one occurrence's time and choose "This meeting only".
  - expected: Only that occurrence changes. The others keep the original time.
- **JRN-109**
  - steps: Edit an occurrence and choose "This and future meetings".
  - expected: That and every later occurrence change. Earlier ones don't.
- **JRN-110**
  - steps: Leave one Flexible meeting and one Fixed meeting unfinished today, then trigger end of day (the tester may use the documented trigger).
  - expected: The Flexible one appears in the next working day's plan labelled "Carried forward from DD MMM". The Fixed one appears under "Needs rescheduling", not as a stop.
- **JRN-111**
  - steps: Turn off "Auto carry-forward" and repeat.
  - expected: Nothing is carried forward. (interpreted)
- **JRN-112**
  - steps: Siddharth has an overdue follow-up. Open today's plan.
  - expected: The follow-up shows under "Pending tasks". "Add as visit" adds it as a stop.

## Optimisation (key required)
- **JRN-113**
  - steps: Plan with 6 Flexible stops in Mumbai in scrambled order. Tap Optimise in Shortest distance.
  - expected: The order changes. Each stop shows ETA, leave-by, km and minutes. Totals are shown with the label "Optimised by FieldPilot engine".
- **JRN-114**
  - steps: Switch to Fastest time, then Balanced.
  - expected: Each mode re-optimises and shows its totals next to the previous ones.
- **JRN-115**
  - steps: Make one stop Fixed at 12:00 and another Urgent. Optimise.
  - expected: The Fixed stop's ETA is ≤ 12:00 and its start stays 12:00. The Urgent stop is placed as early as feasible. The suggested departure time is shown.
- **JRN-116**
  - steps: Add two Fixed meetings 40 km apart, 15 minutes apart. Optimise.
  - expected: A plan is returned with "Can't reach <customer> by HH:MM (ETA HH:MM)".
- **JRN-117**
  - steps: Read the "Why this order" text.
  - expected: A short, plain explanation. Every number in it matches a number shown by the engine.
- **JRN-118**
  - steps: Open the plan Map view.
  - expected: Road-following route with numbered stops coloured by priority.
- **JRN-119**
  - steps: Switch travel mode to Two-wheeler and optimise.
  - expected: ETAs and route are recomputed for two-wheeler. (interpreted)
- **JRN-120**
  - steps: Tap Optimise twice within 5 minutes without changes.
  - expected: The same result, with no second Routes matrix call (backend log or cache hit).
- **JRN-121**
  - steps: With the key missing or invalid, open a plan and tap Optimise.
  - expected: "Route data unavailable: Google Maps key not configured", and no km, minutes or ETAs anywhere.

## AI planning
- **JRN-122**
  - steps: As Sneha, tap "Plan tomorrow with AI" for Siddharth.
  - expected: A draft appears listing the included meetings, suggested follow-up visits and reasons. Fixed meetings are included unchanged. Nothing changes until Apply.
- **JRN-123**
  - steps: Tap Apply.
  - expected: The plan updates and is sequenced by the engine. The audit log shows "AI plan applied" with Sneha, Siddharth and the proposal.
- **JRN-124**
  - steps: Tap Discard on a new draft.
  - expected: The plan is unchanged and nothing is created.
- **JRN-125**
  - steps: Simulate the AI service failing.
  - expected: "AI assistant is unavailable right now". Manual edit and Optimise still work.
- **JRN-126**
  - steps: Backend: feed an AI proposal that moves a Fixed meeting and includes a West customer for a North employee.
  - expected: Both changes are dropped, with "AI suggestion skipped: <reason>".

## Manual changes & approval
- **JRN-127**
  - steps: Drag stop 4 to position 1.
  - expected: The order saves and ETAs and totals refresh for the new order without re-optimising. If that breaks a Fixed time, the stop shows a conflict flag.
- **JRN-128**
  - steps: Siddharth taps "Submit for approval".
  - expected: Status Submitted. The plan appears in Sneha's "Plans awaiting approval".
- **JRN-129**
  - steps: Sneha approves.
  - expected: Status Approved, with Sneha's name and the time.
- **JRN-130**
  - steps: Sneha instead removes a stop and saves.
  - expected: Status Approved with changes. Siddharth sees "Plan updated by Sneha Patil".
- **JRN-131**
  - steps: Sneha requests changes with the comment "Visit Kurla first".
  - expected: Status Changes requested. Siddharth sees the comment.
- **JRN-132**
  - steps: Siddharth reorders an Approved plan.
  - expected: Status goes back to Submitted. (interpreted)
- **JRN-133**
  - steps: Turn off "Plans require supervisor approval".
  - expected: There's no Submit step and the plan is usable directly. (interpreted)

## Live recalculation
- **JRN-134**
  - steps: During the day (checked in, real or simulated position), cancel the next stop.
  - expected: Remaining ETAs refresh from the latest position within 10 s.
- **JRN-135**
  - steps: Mark "Running late" by 30 min before a Fixed meeting.
  - expected: ETAs shift. If the Fixed one becomes late, it shows "Late for <customer> by N min".
- **JRN-136**
  - steps: Complete a stop, then add a new meeting for today.
  - expected: The new meeting is inserted into the remaining route and ETAs refresh.

## Navigation & views
- **JRN-137**
  - steps: Tap Navigate on a stop.
  - expected: Opens Google Maps directions to that stop's lat/lng with the chosen travel mode.
- **JRN-138**
  - steps: Tap "Navigate full route".
  - expected: Google Maps opens with the remaining stops as waypoints in order.
- **JRN-139**
  - steps: Switch between List, Map and Timeline in light and dark mode at phone size.
  - expected: All three show the same stops in the same order, with readable times and no overlap.
