# Phase 2 Journeys: Attendance & Live GPS

Phase 1 journeys (JRN-1 … JRN-37) stay valid. Testers may simulate device position with browser geolocation overrides. That is a test harness, not app behaviour. The app itself must never invent positions.

## Consent
- **JRN-38**
  - steps: Sign in as a field employee who has never consented and tap Check in.
  - expected: The disclosure screen appears, explaining what/when/who/retention, with "I agree" and "Not now". Tapping "Not now" leaves Check in disabled with "Location consent is needed to start your day".
- **JRN-39**
  - steps: Tap "I agree".
  - expected: Check in becomes enabled. The consent record (time, version) exists via API.
- **JRN-40**
  - steps: While checked in, go to Profile → Privacy and withdraw consent.
  - expected: Tracking stops (no new points accepted or sent). The audit log shows "consent withdrawn". Check in is disabled again.

## Attendance
- **JRN-41**
  - steps: With location allowed (simulated Mumbai position, accuracy 15 m), tap Check in during working hours.
  - expected: Home shows "Checked in at HH:MM" in at most 1 tap after consent. The employee's supervisor sees them as "Checked in" in Today's attendance with time and place.
- **JRN-42**
  - steps: Deny location permission and tap Check in.
  - expected: "Location is off. Turn it on to check in." No attendance record.
- **JRN-43**
  - steps: Check in with simulated accuracy 250 m.
  - expected: Check-in succeeds, and the record shows "Low accuracy (±250 m)".
- **JRN-44**
  - steps: Call check-in again while already checked in.
  - expected: No second record for today. The UI still shows the original time.
- **JRN-45**
  - steps: Tap Check out.
  - expected: Tracking stops and the total working hours are shown. The supervisor's attendance shows "Checked out" with times and hours.
- **JRN-46**
  - steps: As Admin, open Tracking settings, change the interval to 30 s and the working hours to end at 18:00, then save. Set the working hours so the current time is outside them, then try to send a position.
  - expected: Settings persist after reload. The defaults shown before the change matched REQ-63. Outside hours the employee sees "Tracking paused: outside working hours" and the server rejects or ignores the point.

## Live tracking & map
- **JRN-47**
  - steps: Employee checked in. Change the simulated position 3 times, about 200 m apart, over a few minutes.
  - expected: Each real position is stored with its time and accuracy. No extra interpolated points are stored.
- **JRN-48**
  - steps: Supervisor Sneha Patil has Live map open while her team member Siddharth sends a new position.
  - expected: Siddharth's marker moves within 5 s without a reload. Status shows Moving.
- **JRN-49**
  - steps: Tap Siddharth's marker.
  - expected: Name, status, "N min ago", accuracy, distance today and "View route" are shown.
- **JRN-50**
  - steps: Sign in as Arjun Singh (North supervisor) and open Live map while West employees are checked in.
  - expected: Only North team markers and list entries appear. The REST locations API for Siddharth returns 403. A WebSocket subscription for Siddharth or the West region is refused.
- **JRN-51**
  - steps: Admin opens Live map.
  - expected: All checked-in employees from every region appear.
- **JRN-52**
  - steps: Field employee calls the team locations API, or opens another employee's history.
  - expected: 403. They can view only their own route.
- **JRN-53**
  - steps: With the Google Maps key missing or invalid, open Live map.
  - expected: The map area shows "Map unavailable: Google Maps key not configured". The list view still shows employees, status and last-update time.
- **JRN-54**
  - steps: Search the list view for part of a name.
  - expected: The list filters to matching in-scope employees.

## Offline
- **JRN-55**
  - steps: Employee checked in. Go offline, produce 20 position changes, then go back online.
  - expected: All 20 points arrive server-side in time order with no duplicates. Retrying the same batch creates no duplicates.

## Route history
- **JRN-56**
  - steps: As Admin, open Route history for a seeded sample employee on the previous working day.
  - expected: The route is drawn. Distance (km), first/last times and stop count are shown with a visible "Sample data" label. None of these points appear on the Live map. (interpreted)
- **JRN-57**
  - steps: Tap Play and switch speed to 16×.
  - expected: The marker moves along the route in time order. The time slider and clock update, and the speed changes.
- **JRN-58**
  - steps: Check the stops list for that day.
  - expected: Each stay of 5 min or more within 100 m is listed with arrival, departure and duration. Passing through without stopping isn't listed. (interpreted)
- **JRN-59**
  - steps: Backend: submit a known point set including jitter and one ±300 m point, then fetch the day summary.
  - expected: Distance is within 2% of the expected value. The low-accuracy point is excluded.
- **JRN-60**
  - steps: Pick a date with no points.
  - expected: "No location data for this day".

## Geofences
- **JRN-61**
  - steps: As Admin, create a Site geofence "Andheri Office" by lat/lng with radius 200 m.
  - expected: It saves and is drawn on Live map. A radius of 20 shows "Radius must be between 50 m and 50 km". (interpreted)
- **JRN-62**
  - steps: The employee's simulated position moves from outside to inside the geofence, then back out.
  - expected: The employee timeline shows "Entered Andheri Office" and "Left Andheri Office" with times.

## Exceptions
- **JRN-63**
  - steps: Checked-in employee stays put outside any geofence longer than the inactivity threshold (the tester may lower the threshold in settings).
  - expected: The supervisor's Exceptions list shows "Inactive for N min" with time and "View on map".
- **JRN-64**
  - steps: Stop sending positions for longer than the no-signal window.
  - expected: The marker and list status show "No signal since HH:MM". (interpreted)
- **JRN-65**
  - steps: Assign a Work area geofence to an employee, then keep them outside it for more than 10 min (threshold may be shortened for testing).
  - expected: An "Outside work area" exception is raised. (interpreted)
- **JRN-66**
  - steps: Submit a point flagged as mock location.
  - expected: The employee shows "GPS risk: High — mock location" on the map card, in route history and in Exceptions.
- **JRN-67**
  - steps: Submit two points 50 km apart, 1 minute apart.
  - expected: "GPS risk: Medium — impossible jump".
- **JRN-68**
  - steps: Submit points with accuracy 300 m for 10+ min.
  - expected: "GPS risk: Low — poor accuracy".
- **JRN-69**
  - steps: As Arjun (North), open Exceptions.
  - expected: Only North team exceptions are listed. The filter by type works.

## Background & device (human)
- **JRN-70**
  - steps: On an installable Android build, check in, grant "Allow all the time", lock the phone, and drive for 15 min.
  - expected: The notification "FieldPilot is tracking your work route" is visible, and the route for those 15 min appears in history. (Human-verified)
- **JRN-71**
  - steps: Open Live map and Route history in dark mode at phone size.
  - expected: Markers, status colours and labels are readable, with no overlapping text.
