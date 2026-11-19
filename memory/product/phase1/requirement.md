# Phase 1: Foundation (Login, Companies, Hierarchy, Permissions, Role Dashboards)

Version: phase-1
Surface: **Expo mobile app** (`/app/mobile/`) + FastAPI backend + MongoDB. Must run in Expo Go and on the Expo web preview.
Product context: see `../overview.md` (roles table, integrations, seed data, UI rules).

## Goal
Any of the 5 roles can sign in (email/password or Google) and land on a home screen built for their role. That screen shows exactly the people their position in the hierarchy allows, with every access rule enforced by the backend. Admins can build and change the reporting structure. Super Admins can tune role permissions.

## Functional requirements

### Login & sessions
- REQ-1 [event] When a user submits a correct email and password, the system shall open the home screen for that user's role.
- REQ-2 [unwanted] If the email or password is wrong, then the system shall show "Incorrect email or password".
- REQ-3 [unwanted] If an account has 5 consecutive failed password attempts, then the system shall block password login for that account for 15 minutes with the message "Too many attempts. Try again in 15 minutes." (interpreted)
- REQ-4 [unwanted] If a deactivated user tries to sign in by any method, then the system shall show "Your account is deactivated. Contact your admin."
- REQ-5 [event] When a user taps "Continue with Google" and Google returns an email that belongs to an active user, the system shall sign that user in to their role's home screen.
- REQ-6 [unwanted] If Google returns an email that matches no user, then the system shall show "No account found for this Google email. Ask your admin to invite you." (interpreted)
- REQ-7 [event] When a user who was given a temporary password signs in for the first time, the system shall require them to set a new password before showing any other screen. (interpreted)
- REQ-8 [unwanted] If a new password is shorter than 8 characters, then the system shall show "Password must be at least 8 characters".
- REQ-9 [always] The system shall keep a user signed in across app restarts until they log out or the session expires.
- REQ-10 [event] When a user taps Log out, the system shall return to the login screen with the session invalidated on the server.
- REQ-11 [always] The system shall show one-tap "Try a demo role" buttons on the login screen for Super Admin, Admin, Regional Manager, Supervisor and Field Employee. (interpreted)

### Companies (multi-tenant)
- REQ-12 [event] When someone completes "Register your company" (company name, their name, email, password), the system shall create the company and make that person its Super Admin. (interpreted)
- REQ-13 [unwanted] If the registration email already belongs to a user, then the system shall show "A user with this email already exists".
- REQ-14 [always] The system shall scope every data read and write to the signed-in user's company.
- REQ-15 [unwanted] If a user requests any record from another company, then the system shall respond "not found" (HTTP 404).
- REQ-16 [event] When a Super Admin edits the company profile (name, timezone, currency), the system shall save and show the new values on the Super Admin home. Defaults: Asia/Kolkata, INR.

### Hierarchy & regions
- REQ-17 [always] The system shall support the roles Super Admin, Admin, Regional Manager, Supervisor and Field Employee.
- REQ-18 [always] The system shall allow a Supervisor to report directly to an Admin, so the Regional Manager level stays optional.
- REQ-19 [always] The system shall give each Field Employee exactly one primary supervisor and zero or more additional supervisors.
- REQ-20 [always] The system shall let Admins create regions and assign each Regional Manager one or more regions.
- REQ-21 [always] The system shall let each Supervisor belong to one region, or to no region when they report directly to an Admin.
- REQ-22 [event] When a manager-level user opens "Organization", the system shall show an expandable tree from Super Admin down to Field Employees with a team count on each manager.
- REQ-23 [unwanted] If a reporting change would make a person report to someone in their own reporting chain, then the system shall reject it with "This would create a reporting loop".

### Employee management
- REQ-24 [event] When an Admin or Super Admin adds a user (name, email, phone +91, employee code, role, region, manager/primary supervisor, optional additional supervisors), the system shall create the account with a temporary password shown once on screen.
- REQ-25 [unwanted] If the email already exists, then the system shall show "A user with this email already exists".
- REQ-26 [unwanted] If a Field Employee is added without a primary supervisor, then the system shall show "Choose a supervisor for this field employee".
- REQ-27 [event] When an Admin reassigns a Field Employee to a different primary supervisor, the system shall remove the employee from the old supervisor's team.
- REQ-28 [event] When an Admin reassigns a Field Employee to a different primary supervisor, the system shall add the employee to the new supervisor's team.
- REQ-29 [event] When a Regional Manager reassigns a Field Employee between two supervisors inside the RM's regions, the system shall apply the change.
- REQ-30 [unwanted] If a Regional Manager tries to reassign someone outside their regions, then the system shall reject it with HTTP 403.
- REQ-31 [event] When an Admin deactivates a user, the system shall end that user's active sessions.
- REQ-32 [unwanted] If an Admin deactivates a manager who still has active direct reports, then the system shall block it with "Reassign this person's N team members before deactivating".
- REQ-33 [event] When an Admin resets a user's password, the system shall show a new temporary password once and require a change at next login.
- REQ-34 [unwanted] If an Admin tries to change a Super Admin's role or deactivate the last Super Admin, then the system shall reject it with "A company needs at least one Super Admin". (interpreted)

### Visibility (enforced on backend)
- REQ-35 [always] The system shall let a Field Employee see only their own profile and their supervisors' names.
- REQ-36 [always] The system shall let a Supervisor see only Field Employees for whom they are primary or additional supervisor.
- REQ-37 [always] The system shall let a Regional Manager see only the supervisors in their regions and those supervisors' employees.
- REQ-38 [always] The system shall let Admins and Super Admins see every user in their company.
- REQ-39 [unwanted] If a user calls an API for a person outside their visibility, then the system shall respond HTTP 403 for same-company out-of-scope records.

### Configurable permissions
- REQ-40 [event] When a Super Admin turns a permission on or off for a role on the Permissions screen, the system shall apply it to that role's next API request.
- REQ-41 [always] The system shall provide at least these toggles: "Supervisors can edit team member profiles", "Supervisors can add field employees", "Regional Managers can add users", "Admins can manage permissions" (default off). (interpreted)
- REQ-42 [unwanted] If a user's role lacks a permission, then the system shall hide the related control.
- REQ-43 [unwanted] If a user's role lacks a permission, then the API shall reject the action with HTTP 403.

### Role-based home dashboards (mobile)
- REQ-44 [event] When a Field Employee opens the app, the system shall show their profile card, primary supervisor name, and a "Today" section with the empty state "Your visits will appear here".
- REQ-45 [event] When a Supervisor opens the app, the system shall show their team count and a searchable list of their team.
- REQ-46 [event] When a Regional Manager opens the app, the system shall show their regions, supervisor count and employee count per region.
- REQ-47 [event] When an Admin opens the app, the system shall show company-wide counts per role, a region breakdown, and shortcuts to Organization and People.
- REQ-48 [event] When a Super Admin opens the app, the system shall show the Admin home plus shortcuts to Company settings, Permissions and Audit log.
- REQ-49 [state] While the company has no users except the Super Admin, the system shall show "No team members yet" with an "Add your first employee" button.
- REQ-50 [always] The system shall show a team switcher on manager homes that searches the people in the user's scope and opens the selected person's profile in one tap. (interpreted)

### Audit log
- REQ-51 [always] The system shall record login success, login failure, user created, user edited, user reassigned, user deactivated, password reset and permission changed, each with actor, target, time and before/after values.
- REQ-52 [event] When an Admin or Super Admin opens Audit log, the system shall list entries newest first, filterable by action type.
- REQ-53 [unwanted] If a Supervisor, Regional Manager or Field Employee requests the audit log, then the system shall respond HTTP 403.

### Appearance
- REQ-54 [event] When a user picks System, Light or Dark in Profile → Appearance, the system shall apply it immediately and remember it after restart.

### Demo data
- REQ-55 [always] The system shall seed the demo company "Acme Field Services Pvt Ltd (Demo)" with the users and regions listed in overview.md Seed Data, shown with a visible "Demo" label.
- REQ-56 [always] The system shall expose its API contract at `/api/openapi.json`.

## Quality requirements
```
Q-1  Tag: Security.ScopeIsolation   (breaks: exposure)
     Scale: out-of-scope or cross-company records returned
     Meter: tester probes every list/detail endpoint as each of the 5 demo roles + a second company's Super Admin
     Must: 0
     Plan: 0
Q-2  Tag: Security.PasswordStorage   (breaks: exposure)
     Scale: plaintext or reversible passwords stored / returned in any API response
     Meter: DB inspection + API response scan
     Must: 0
     Plan: 0
Q-3  Tag: Performance.LoginToHome   (breaks: trust)
     Scale: seconds from tapping Sign in to home rendered (web preview)
     Meter: tester, 5 trials per role
     Must: 3 s
     Plan: 1.5 s
Q-4  Tag: Performance.OrgTree
     Scale: seconds to render the full demo Organization tree
     Meter: tester, 3 trials
     Must: 2 s
     Plan: 1 s
Q-5  Tag: Usability.AddEmployee   (breaks: trust)
     Scale: minutes for a first-time Admin to add a field employee under a supervisor, unaided
     Meter: human
     Must: 3 min
     Plan: 1 min (estimate)
Q-6  Tag: Compatibility.Devices   (breaks: lockout)
     Scale: core journeys (JRN-1, 4, 8, 22, 27) passing on Expo web preview + Expo Go Android + Expo Go iOS
     Meter: tester on web; human on devices
     Must: 3/3 surfaces
     Plan: 3/3
Q-7  Tag: Look.ThemeContrast   (breaks: cosmetic)
     Scale: screens with unreadable text or invisible controls in dark or light mode
     Meter: tester screenshots of every Phase 1 screen in both themes
     Must: 0
     Plan: 0
Q-8  Tag: Reliability.SessionPersistence   (breaks: lockout)
     Scale: forced re-logins after app reload within session lifetime
     Meter: tester, 5 reloads
     Must: 0
     Plan: 0
```
