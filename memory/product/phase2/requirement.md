# Phase 2: Attendance & Live GPS Tracking

Version: phase-2
Surface: **Expo mobile app** (`/app/mobile/`) + FastAPI backend + MongoDB (2dsphere indexes). Must work on the Expo web preview and in Expo Go (foreground tracking). Native background tracking must be implemented and configured for the installable build.
Product context: `../overview.md` (F-12 … F-20, Integrations, Edge Cases). Builds on Phase 1 (`../phase1/`). Its visibility service decides who sees whose location.

## Goal
A field employee gives consent and checks in for the day with one tap. From then on, their real GPS position flows to their managers in real time, and keeps flowing through offline gaps, until they check out. Supervisors see only their own team on a live map and admins see everyone. Every manager can replay any day's route with distance and stops, and is warned about inactivity, leaving the work area, and suspicious GPS.

## Functional requirements

### Consent & working hours
- REQ-57 [event] When a field employee opens tracking for the first time, the system shall show a location disclosure screen explaining what is collected, when (only between day check-in and check-out within working hours), who can see it, and how long it is kept, with "I agree" and "Not now" buttons.
- REQ-58 [event] When the employee taps "I agree", the system shall record consent with the timestamp and disclosure version.
- REQ-59 [unwanted] If the employee has not consented, then the system shall disable "Check in" and show "Location consent is needed to start your day".
- REQ-60 [event] When an employee withdraws consent in Profile → Privacy, the system shall stop tracking immediately and log the withdrawal in the audit log.
- REQ-61 [always] The system shall collect location only while the employee is checked in for the day and the current time is inside the company's working hours.
- REQ-62 [state] While the time is outside working hours, the system shall pause collection and show "Tracking paused: outside working hours" to the employee.
- REQ-63 [event] When a Super Admin or Admin opens Tracking settings, the system shall let them set working days and hours, tracking interval (seconds), minimum movement distance (metres), geofence default radius (metres), inactivity threshold (minutes), and low-accuracy threshold (metres). Defaults: Mon–Sat 09:00–19:00 Asia/Kolkata, 60 s, 25 m, 150 m, 30 min, 100 m. (interpreted)

### Day attendance (check-in / check-out)
- REQ-64 [event] When a consented employee taps "Check in", the system shall capture their current GPS position, accuracy and time, and mark them "Checked in at HH:MM".
- REQ-65 [unwanted] If device location permission is denied or location services are off, then the system shall show "Location is off. Turn it on to check in." and not check in.
- REQ-66 [unwanted] If the captured position's accuracy is worse than the low-accuracy threshold, then the system shall still check in but flag the record "Low accuracy (±N m)".
- REQ-67 [unwanted] If the employee is already checked in, then the system shall not create a second check-in for the same day.
- REQ-68 [event] When the employee taps "Check out", the system shall capture GPS, stop tracking, and show total working hours for the day.
- REQ-69 [always] The system shall show managers a Today's attendance list for their scope with each person's status (Not checked in, Checked in, Checked out), check-in/out time and place, and working hours.

### Live tracking & offline sync
- REQ-70 [state] While an employee is checked in within working hours with the app open, the system shall send their real device position at the configured interval and movement distance.
- REQ-71 [optional] Where the app runs as an installable build with "Allow all the time" / "Always" permission, the system shall keep tracking with the app in the background or the screen locked, using a visible Android foreground-service notification "FieldPilot is tracking your work route".
- REQ-72 [state] While the device is stationary, the system shall reduce update frequency to save battery. (interpreted)
- REQ-73 [state] While the device is offline, the system shall store positions on the device in time order.
- REQ-74 [event] When connectivity returns, the system shall upload stored positions in time order with no duplicates, using a client-generated point id.
- REQ-75 [always] The system shall never create, interpolate or display a position the device did not report.

### Live team map
- REQ-76 [event] When a manager opens Live map, the system shall show a Google Map with one marker per in-scope checked-in employee at their last-known position, coloured by status: Moving, Idle, No signal, Checked out.
- REQ-77 [event] When the server receives a new position for an employee, the system shall move that employee's marker on every open in-scope Live map within 5 seconds via WebSocket.
- REQ-78 [event] When a manager taps a marker, the system shall show name, status, last update time ("2 min ago"), accuracy, battery level if available, distance covered today, and a "View route" button.
- REQ-79 [always] The system shall show a list view beside or below the map with the same employees, searchable by name, usable even when the map can't load.
- REQ-80 [always] The system shall limit Live map, attendance and route history to the viewer's visibility scope: supervisors see their team, RMs their regions, admins the company, employees only themselves.
- REQ-81 [unwanted] If a user requests another out-of-scope employee's locations via API or WebSocket, then the system shall respond HTTP 403, or refuse the WebSocket subscription.
- REQ-82 [unwanted] If the Google Maps key is not configured or fails, then the system shall show "Map unavailable: Google Maps key not configured" in the map area while the list view keeps working.

### Route history & playback
- REQ-83 [event] When a manager picks an employee and a date in Route history, the system shall draw the travelled route from that day's recorded points.
- REQ-84 [always] The system shall show total distance covered (km, from recorded points, ignoring points worse than the low-accuracy threshold and GPS jitter), first and last point times, and number of stops.
- REQ-85 [always] The system shall detect a stop when the employee stays within 100 m for 5 minutes or more, and list each stop with arrival time, departure time and duration. (interpreted)
- REQ-86 [event] When the manager taps Play, the system shall animate a marker along the route in time order with a time slider and 1×/4×/16× speed.
- REQ-87 [state] While a day has no recorded points, the system shall show "No location data for this day".
- REQ-88 [always] The system shall let a field employee view their own route history only.

### Geofences
- REQ-89 [event] When an Admin creates a geofence (name, type Office/Site/Work area, centre picked by map tap, address search or lat/lng, radius), the system shall save it and draw it on the Live map.
- REQ-90 [unwanted] If the radius is under 50 m or over 50,000 m, then the system shall show "Radius must be between 50 m and 50 km". (interpreted)
- REQ-91 [event] When an employee's recorded position crosses into or out of a geofence, the system shall log an "Entered <name>" or "Left <name>" event with time on that employee's timeline.
- REQ-92 [event] When a Work area geofence is assigned to an employee or region, the system shall use it as that employee's expected work area. (interpreted)

### Exceptions (inactivity, deviation, GPS risk)
- REQ-93 [event] When a checked-in employee moves less than 100 m for longer than the inactivity threshold outside any Site/Office geofence, the system shall raise an "Inactive for N min" exception for their managers.
- REQ-94 [event] When no position arrives from a checked-in employee for longer than 3× the interval plus 5 minutes during working hours, the system shall mark them "No signal since HH:MM". (interpreted)
- REQ-95 [event] When an employee with an assigned Work area is recorded outside it for more than 10 minutes, the system shall raise an "Outside work area" exception. (interpreted: route-based deviation arrives in Phase 4)
- REQ-96 [event] When a position is reported as mock/simulated by the device, the system shall flag the employee "GPS risk: High — mock location".
- REQ-97 [event] When consecutive positions imply a speed above 200 km/h, the system shall flag "GPS risk: Medium — impossible jump".
- REQ-98 [event] When accuracy stays worse than the low-accuracy threshold for 10 minutes, the system shall flag "GPS risk: Low — poor accuracy".
- REQ-99 [always] The system shall show managers an Exceptions list for their scope, newest first, filterable by type, each entry showing employee, type, time and a "View on map" action.
- REQ-100 [always] The system shall show each point's accuracy and risk flags in route history.

### Sample data
- REQ-101 [always] The system shall show seeded sample route history (previous working day, 3 demo field employees, real Indian roads) with a visible "Sample data" label on the route and its summary. It shall never appear as live positions. (interpreted)

## Quality requirements
```
Q-9   Tag: Security.LocationScope   (breaks: exposure)
      Scale: out-of-scope location points/markers returned via REST or WebSocket
      Meter: tester as each role, REST + WS subscribe attempts
      Must: 0   Plan: 0
Q-10  Tag: Performance.LiveLatency   (breaks: trust)
      Scale: seconds from position POST to marker update on an open Live map
      Meter: tester, 10 trials
      Must: 5 s   Plan: 2 s
Q-11  Tag: Reliability.OfflineSync   (breaks: lost my stuff)
      Scale: % of offline-queued points stored server-side after reconnect, and duplicates created
      Meter: tester (offline toggle in browser) 3 runs of 20 points; human on device
      Must: 100% / 0 dup   Plan: 100% / 0 dup
Q-12  Tag: Accuracy.Distance   (breaks: trust)
      Scale: % difference between reported distance and the sum of haversine segments over accepted points
      Meter: backend test on a known point set incl. jitter
      Must: 2%   Plan: 0.5%
Q-13  Tag: Integrity.NoFabrication   (breaks: trust)
      Scale: positions shown that the device never reported (excluding "Sample data")
      Meter: tester inspects live map/history vs stored points
      Must: 0   Plan: 0
Q-14  Tag: Usability.CheckIn
      Scale: taps from employee home to checked-in (after consent)
      Meter: tester
      Must: 2   Plan: 1
Q-15  Tag: Battery.Drain   (breaks: it broke on my device)
      Scale: % battery per hour of tracking on a mid-range Android, installable build
      Meter: human
      Must: 8%/h   Plan: 4%/h (estimate)
Q-16  Tag: Performance.Playback
      Scale: seconds to load and draw a full day route (~600 points)
      Meter: tester 3 trials
      Must: 3 s   Plan: 1.5 s
Q-17  Tag: Look.Map   (breaks: cosmetic)
      Scale: overlapping markers/labels hiding status, unreadable markers in dark mode
      Meter: tester screenshots light/dark
      Must: 0   Plan: 0
```
