# Phase 3 Journeys: Customers & Site Visits

Phase 1–2 journeys stay valid. JRN-17's empty state still applies to employees with no meetings. Positions may be simulated by the tester harness.

## CRM
- **JRN-72**
  - steps: As Supervisor Sneha, add customer "Test Traders" (category Retail, status Lead, tags "pune, new") with one site (manual lat/lng in Pune), and a contact with a +91 phone.
  - expected: The customer saves and appears in the list. Detail shows site, contact (tap-to-call link), assigned employee and supervisor.
- **JRN-73**
  - steps: Try to save a site without a map location.
  - expected: "Add a map location for this site".
- **JRN-74**
  - steps: With the Google key configured, type "Phoenix Marketcity Kurla" in the site address field and pick a suggestion.
  - expected: Address and lat/lng are filled. Without a key, manual lat/lng and "Use my current location" still work.
- **JRN-75**
  - steps: Filter customers by status Active, then category, then tag, then assigned employee, then text.
  - expected: Each filter shows only matching customers, and the result count updates.
- **JRN-76**
  - steps: As field employee Siddharth, open Customers. Call the API for a customer assigned to Lakshmi (South).
  - expected: Only Siddharth's assigned customers are listed. The API returns 403. (interpreted)
- **JRN-77**
  - steps: As Siddharth, create a new customer.
  - expected: It is assigned to Siddharth and Sneha with status Lead. (interpreted)
- **JRN-78**
  - steps: Upload a PDF to a customer and open it.
  - expected: It is listed with name, size, uploader and date, and opens. The file URL doesn't work without auth or after the signed link expires.
- **JRN-79**
  - steps: As Admin, add a category "Education".
  - expected: It appears in the category picker. The defaults Retail, Distributor, Corporate, Government, Healthcare were present. (interpreted)

## Meetings
- **JRN-80**
  - steps: As Sneha, schedule a meeting for Siddharth with a demo customer site: today, Fixed, 11:00, 45 min, priority High, purpose "Product demo".
  - expected: It appears in Siddharth's list as Planned with High colour, address and GPS taken from the site.
- **JRN-81**
  - steps: Schedule another meeting for Siddharth at 11:15 overlapping the Fixed one.
  - expected: Warning "Overlaps with <customer> at 11:00". It saves only after confirmation.
- **JRN-82**
  - steps: As Siddharth, try to schedule a meeting for Kavya via the API.
  - expected: 403.
- **JRN-83**
  - steps: Switch between List, Calendar (day and week) and Map views.
  - expected: The same meetings appear in each. List is sorted by start time, with priority and status colours. Without the key, Map shows "Map unavailable: Google Maps key not configured".
- **JRN-84**
  - steps: Cancel a meeting with the reason "Customer rescheduled".
  - expected: Status is Cancelled and the reason shows in the meeting history.

## Arrival / departure
- **JRN-85**
  - steps: Siddharth is not checked in for the day and taps Arrived.
  - expected: "Check in for the day first".
- **JRN-86**
  - steps: Day check-in done. Simulated position 800 m from the site. Tap Arrived.
  - expected: "You are 800 m from the site. Move closer to check in." (N roughly matches). The status stays Planned.
- **JRN-87**
  - steps: Tap "Check in with reason" and enter "Site gate closed, waiting outside".
  - expected: The meeting is In progress. Sneha sees the arrival flagged "Outside site radius (800 m)" with the reason. (interpreted)
- **JRN-88**
  - steps: Move the simulated position within the radius on another meeting and tap Arrived.
  - expected: In progress, with arrival time and distance (under the radius) recorded and no flag.
- **JRN-89**
  - steps: Tap Depart without a report.
  - expected: Status Report pending, with departure time and time on site recorded.

## Report
- **JRN-90**
  - steps: Open the report, leave notes empty and tap Complete.
  - expected: "Add notes and an outcome to complete this visit".
- **JRN-91**
  - steps: Fill in notes, work completed, customer requirements and outcome "Order placed". Attach 2 photos (one portrait, one landscape), one PDF and a 20-second voice note. Submit.
  - expected: Status Completed. The photo thumbnails aren't stretched, the PDF is listed and the voice note plays back. The report is now read-only to Siddharth.
- **JRN-92**
  - steps: Attach an 11 MB photo.
  - expected: "File too large". (interpreted)
- **JRN-93**
  - steps: Submit a report via API for a Planned meeting with no arrival.
  - expected: Rejected with "Mark arrival before submitting a report". (interpreted)
- **JRN-94**
  - steps: As Sneha, edit Siddharth's submitted report notes.
  - expected: The edit saves and the audit log shows report edited with before/after. (interpreted)

## Follow-ups
- **JRN-95**
  - steps: Submit a report with outcome "Follow-up needed" and fill the follow-up (date 3 days ahead, 15:00, remarks, responsible = Siddharth).
  - expected: The follow-up is Open, linked to the customer and meeting, and shows in Siddharth's "My follow-ups" and Sneha's "Team follow-ups".
- **JRN-96**
  - steps: Create a follow-up with yesterday's date.
  - expected: "Follow-up date must be in the future".
- **JRN-97**
  - steps: Open "My follow-ups" with a seeded overdue follow-up.
  - expected: The overdue item is highlighted red and the overdue count shows at the top. Changing its status to Done removes it from the count.

## History
- **JRN-98**
  - steps: Open a demo customer with past visits.
  - expected: Visit history is newest first with date, employee and outcome, and opens the full report.
- **JRN-99**
  - steps: As Sneha, open Siddharth's visit history and filter to the last 7 days.
  - expected: Only visits in range are shown, each with customer, status and time on site.

## Offline
- **JRN-100**
  - steps: Go offline. Mark Arrived on a meeting, fill the report with a photo and a voice note, and submit. The screen shows "N items waiting to sync". Go online.
  - expected: Arrival, report and files appear server-side once, with no duplicates, labelled "Synced later". Status is Completed.

## Missed visits
- **JRN-101**
  - steps: A Planned meeting's start + duration + grace passes with no arrival (the tester may shorten the grace setting).
  - expected: Status Missed. Sneha's Exceptions list shows "Missed visit" for that employee.

## Employee home & look
- **JRN-102**
  - steps: As a demo employee with seeded meetings today, check in for the day and open home.
  - expected: Today's meetings are listed with one-tap Arrived/Depart and priority/status colours.
- **JRN-103**
  - steps: View the customer list, meeting detail and report in dark mode at phone size.
  - expected: Readable, with no overlapping text or stretched images.
