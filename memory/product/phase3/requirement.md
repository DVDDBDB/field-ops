# Phase 3: Customers & Site Visits

Version: phase-3
Surface: **Expo mobile app** + FastAPI + MongoDB. Files go to **Emergent Object Storage** (never base64 in Mongo). Must work on the Expo web preview and in Expo Go.
Product context: `../overview.md` (F-21 … F-29). Builds on Phase 1 visibility and Phase 2 GPS/attendance/geofences.

## Goal
Every customer site lives in one searchable place. Field employees can see their visits for the day in a list, calendar or map, check in and out at the site with GPS proof in one tap, and must file a complete report (notes, photos, documents, voice) before a visit counts as done, even when offline. Managers see full visit history per customer and per employee, plus missed visits.

## Functional requirements

### Customer/site CRM
- REQ-102 [event] When a permitted user saves a customer (company name, category, status, tags, notes), the system shall create it in their company.
- REQ-103 [always] The system shall let a customer have one or more sites, each with name, address, map location (lat/lng) and site radius (default = company GPS radius).
- REQ-104 [event] When a user types an address in the site form, the system shall offer Google Places suggestions, and selecting one fills the address and lat/lng.
- REQ-105 [unwanted] If Places is unavailable, then the system shall let the user enter lat/lng manually or tap "Use my current location".
- REQ-106 [unwanted] If a site is saved without a map location, then the system shall show "Add a map location for this site".
- REQ-107 [always] The system shall store contacts per customer (name, designation, phone +91, email) and let the user tap to call or email.
- REQ-108 [always] The system shall give each customer one assigned employee and one assigned supervisor.
- REQ-109 [always] The system shall offer customer statuses Lead, Active, On hold, Inactive.
- REQ-110 [always] The system shall let Admins manage the category list. Defaults: Retail, Distributor, Corporate, Government, Healthcare. (interpreted)
- REQ-111 [event] When a user searches or filters the customer list by text, status, category, tag, assigned employee or region, the system shall show only matching customers with a result count.
- REQ-112 [event] When a user uploads a document to a customer, the system shall store it and list it on the customer with name, size, uploader and date.
- REQ-113 [always] The system shall show a customer detail screen with sites, contacts, assigned people, upcoming meetings, open follow-ups, documents and visit history.
- REQ-114 [always] The system shall scope customers: field employees see customers assigned to them, supervisors those assigned to them or their team, RMs those in their regions, admins all. (interpreted)
- REQ-115 [unwanted] If a user opens an out-of-scope customer via API, then the system shall respond HTTP 403.
- REQ-116 [event] When a field employee creates a customer, the system shall assign it to that employee and their primary supervisor with status Lead. (interpreted)

### Meetings (visits)
- REQ-117 [event] When a user schedules a meeting (customer, site, contact, purpose, priority, date, start time, duration, Fixed/Flexible, assigned employee), the system shall save it as Planned. The address and GPS location come from the site.
- REQ-118 [always] The system shall offer priorities Urgent, High, Medium, Low, each with its own colour.
- REQ-119 [always] The system shall use the statuses Planned, In progress, Report pending, Completed, Missed, Cancelled, each with its own colour.
- REQ-120 [always] The system shall let field employees schedule meetings only for themselves, supervisors for their team, and admins for anyone.
- REQ-121 [unwanted] If a new meeting overlaps a Fixed meeting of the same employee, then the system shall warn "Overlaps with <customer> at HH:MM" and save only after the user confirms.
- REQ-122 [event] When a meeting is cancelled with a reason, the system shall set it to Cancelled and keep the reason in history.
- REQ-123 [always] The system shall show the employee's meetings in List, Calendar (day/week) and Map views, sorted by start time in List.
- REQ-124 [unwanted] If the Google Maps key is missing, then the Map view shall show "Map unavailable: Google Maps key not configured" while List and Calendar keep working.

### GPS-verified arrival & departure
- REQ-125 [event] When an employee taps "Arrived" on a Planned meeting, the system shall capture GPS, set status In progress, and record arrival time and distance from the site.
- REQ-126 [unwanted] If the employee is not checked in for the day, then the system shall show "Check in for the day first".
- REQ-127 [unwanted] If the employee is farther than the site radius, then the system shall show "You are N m from the site. Move closer to check in."
- REQ-128 [optional] Where the employee taps "Check in with reason" and gives a reason, the system shall record the arrival flagged "Outside site radius (N m)" for the supervisor. (interpreted)
- REQ-129 [event] When the employee taps "Depart", the system shall capture GPS and record departure time and time spent on site.
- REQ-130 [event] When departure is recorded without a submitted report, the system shall set the meeting to Report pending.
- REQ-131 [always] The system shall show arrival/departure times, distances and any flags on the meeting detail for managers.

### Meeting report (mandatory)
- REQ-132 [always] The system shall provide a report form with meeting notes, work completed, customer requirements, outcome, photos, documents/attachments and voice recordings.
- REQ-133 [always] The system shall offer outcomes Interested, Order placed, Follow-up needed, Issue resolved, Not interested, Other.
- REQ-134 [event] When the employee attaches photos from camera or gallery, the system shall upload them to object storage and show thumbnails.
- REQ-135 [event] When the employee records a voice note in the report, the system shall save it and offer playback.
- REQ-136 [unwanted] If a photo is over 10 MB, a document over 20 MB, or a voice note longer than 10 minutes, then the system shall reject it with "File too large" or "Recording limit is 10 minutes". (interpreted)
- REQ-137 [unwanted] If the employee tries to complete a meeting without notes and an outcome, then the system shall block it with "Add notes and an outcome to complete this visit".
- REQ-138 [event] When a valid report is submitted after arrival, the system shall mark the meeting Completed (auto-recording departure if not yet recorded).
- REQ-139 [unwanted] If a report is submitted for a meeting with no arrival, then the system shall reject it with "Mark arrival before submitting a report". (interpreted)
- REQ-140 [always] The system shall make submitted reports read-only to the employee, with any later edits by managers audit-logged. (interpreted)

### Follow-ups
- REQ-141 [event] When the report outcome is "Follow-up needed" or the user taps "Add follow-up", the system shall create a follow-up with date, time, remarks, responsible employee and status Open, linked to the customer and meeting.
- REQ-142 [always] The system shall offer follow-up statuses Open, In progress, Done, Cancelled.
- REQ-143 [always] The system shall show "My follow-ups" (employees) and "Team follow-ups" (managers) with overdue items highlighted red and counted at the top.
- REQ-144 [unwanted] If a follow-up date is in the past when created, then the system shall show "Follow-up date must be in the future".

### History
- REQ-145 [always] The system shall show customer-wise visit history (newest first) with date, employee, outcome and report access.
- REQ-146 [always] The system shall show employee-wise visit history with date, customer, status and time on site, filterable by date range.

### Offline
- REQ-147 [state] While offline, the system shall let employees mark arrival and departure (with device GPS and time), fill the report, and attach photos and voice. Everything is saved on the device.
- REQ-148 [event] When connectivity returns, the system shall upload queued actions and files in order without duplicates, and label those records "Synced later".
- REQ-149 [unwanted] If an upload fails, then the system shall keep the item queued and show "N items waiting to sync".

### Missed visits
- REQ-150 [event] When a Planned meeting's start time plus duration plus the grace period (setting, default 60 min) passes with no arrival, the system shall set it to Missed.
- REQ-151 [event] When a meeting is marked Missed, the system shall add a "Missed visit" exception for the employee's managers.

### Employee home
- REQ-152 [event] When a field employee opens home after day check-in, the system shall replace "Your visits will appear here" with today's meetings, each with a one-tap Arrived/Depart button and priority/status colours. (supersedes the empty state when meetings exist)

### Sample data
- REQ-153 [always] The system shall seed about 15 demo customers at real Indian business addresses with sites, contacts, categories and tags, assigned across demo employees. It shall also seed today's and tomorrow's meetings and the past week's completed visits with reports, all labelled "Demo".

## Quality requirements
```
Q-18  Tag: Security.CustomerScope   (breaks: exposure)
      Scale: out-of-scope customers/meetings/files returned (incl. direct file URLs)
      Meter: tester per role via API; file URLs require auth or signed short-lived links
      Must: 0   Plan: 0
Q-19  Tag: Reliability.OfflineReport   (breaks: lost my stuff)
      Scale: reports/photos/voice lost or duplicated after offline → online
      Meter: tester (browser offline) 3 runs; human on device
      Must: 0   Plan: 0
Q-20  Tag: Integrity.GPSVerification   (breaks: trust)
      Scale: arrivals accepted outside radius without a flag
      Meter: tester with simulated positions
      Must: 0   Plan: 0
Q-21  Tag: Performance.CustomerSearch
      Scale: ms from typing to filtered list (100 customers)
      Meter: tester 5 trials
      Must: 1500 ms   Plan: 500 ms
Q-22  Tag: Usability.VisitFlow
      Scale: taps from home to Completed visit (arrive → report notes+outcome → submit)
      Meter: tester
      Must: 8   Plan: 5
Q-23  Tag: Look.Attachments   (breaks: cosmetic)
      Scale: stretched/cropped-wrong photo thumbnails or previews
      Meter: tester screenshots portrait + landscape photos
      Must: 0   Plan: 0
Q-24  Tag: Performance.Upload
      Scale: seconds to upload a 5 MB photo on good connection
      Meter: tester 3 trials
      Must: 10 s   Plan: 4 s
```
