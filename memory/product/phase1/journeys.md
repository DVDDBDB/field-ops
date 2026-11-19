# Phase 1 Journeys: Foundation

Demo logins are listed in `/app/memory/test_credentials.md` (written by the builder). Seed facts are in `../overview.md` → Seed Data.

## Login & sessions
- **JRN-1**
  - steps: On the login screen, enter the demo Super Admin email and password, tap Sign in.
  - expected: Super Admin home opens showing "Acme Field Services Pvt Ltd (Demo)" with a visible "Demo" label, counts per role matching the seed, and shortcuts to Company settings, Permissions and Audit log.
- **JRN-2**
  - steps: Enter the demo Admin email with a wrong password, tap Sign in.
  - expected: "Incorrect email or password" is shown. The user stays on the login screen.
- **JRN-3**
  - steps: For a throwaway user, enter a wrong password 5 times in a row, then enter the correct password.
  - expected: The 6th attempt shows "Too many attempts. Try again in 15 minutes." and does not sign in. (interpreted)
- **JRN-4**
  - steps: On the login screen, tap each "Try a demo role" button in turn (Super Admin, Admin, Regional Manager, Supervisor, Field Employee), logging out between them.
  - expected: Each tap lands on that role's own home layout (REQ-44 to REQ-48), with the signed-in user's name and role shown. (interpreted)
- **JRN-5**
  - steps: Tap "Continue with Google" and complete Google sign-in with an email that exists as an active user.
  - expected: The user lands on their role's home. (Human-verified if the tester can't complete the Google flow.)
- **JRN-6**
  - steps: Complete Google sign-in with an email that belongs to no user.
  - expected: "No account found for this Google email. Ask your admin to invite you." and no session is created. (interpreted)
- **JRN-7**
  - steps: Sign in as any demo user, fully reload/restart the app.
  - expected: The user is still signed in and sees their home with no login prompt.
- **JRN-8**
  - steps: Tap Log out, then use browser back / reopen the app.
  - expected: The login screen shows, no user data is visible, and the old token returns 401 on any API call.

## Companies
- **JRN-9**
  - steps: Tap "Register your company", enter company "Test Co", name, a new email, and an 8+ character password. Submit.
  - expected: The user lands on the Super Admin home for "Test Co", showing "No team members yet" and an "Add your first employee" button. (interpreted)
- **JRN-10**
  - steps: Try to register a company with the demo Admin's email.
  - expected: "A user with this email already exists". No company is created.
- **JRN-11**
  - steps: As the Test Co Super Admin, call the user-detail API with a demo-company user's id. Also check the People list.
  - expected: The API returns 404. The People list shows only Test Co users, with zero demo users.
- **JRN-12**
  - steps: As demo Super Admin, open Company settings and change the timezone and company name, then save.
  - expected: The new values show on the Super Admin home after reload. The defaults before the change were Asia/Kolkata and INR.

## Hierarchy
- **JRN-13**
  - steps: As Admin, open Organization and expand every level.
  - expected: The tree shows Super Admin → Admin → Regional Managers → Supervisors → Field Employees, with team counts matching the seed. The supervisor who reports directly to the Admin appears under the Admin with no RM in between.
- **JRN-14**
  - steps: As Admin, edit a Regional Manager and set their manager to one of their own supervisors.
  - expected: "This would create a reporting loop" and nothing changes.
- **JRN-15**
  - steps: As Admin, open the seeded employee who has an additional supervisor. Sign in as each of the two supervisors.
  - expected: The employee appears in both supervisors' team lists. The profile shows one primary supervisor and one additional supervisor.

## Employee management
- **JRN-16**
  - steps: As Admin, tap Add person. Enter name, new email, +91 phone, employee code, role Field Employee, region West, primary supervisor = a West supervisor. Save.
  - expected: A temporary password is shown once. The new employee appears in that supervisor's team list and under them in the Organization tree.
- **JRN-17**
  - steps: Sign in as the employee from JRN-16 with the temporary password.
  - expected: A "Set a new password" screen appears first. A 6-character password shows "Password must be at least 8 characters". A valid one leads to the Employee home showing the primary supervisor's name and "Your visits will appear here".
- **JRN-18**
  - steps: As Admin, add a person using an existing email.
  - expected: "A user with this email already exists".
- **JRN-19**
  - steps: As Admin, add a Field Employee and leave primary supervisor empty.
  - expected: "Choose a supervisor for this field employee" and nothing is saved.
- **JRN-20**
  - steps: As Admin, reassign a field employee from Supervisor A to Supervisor B. Sign in as A, then as B.
  - expected: The employee is gone from A's team (A's count drops by 1) and appears in B's team (B's count rises by 1). The Audit log shows a "user reassigned" entry with before/after supervisors.
- **JRN-21**
  - steps: As a Regional Manager, reassign an employee between two supervisors in their region. Then call the reassign API for an employee in another RM's region.
  - expected: The first change succeeds. The second returns 403.
- **JRN-22**
  - steps: As Admin, deactivate a field employee, then try to sign in as that employee by password.
  - expected: "Your account is deactivated. Contact your admin." Any token that employee already had now returns 401.
- **JRN-23**
  - steps: As Admin, try to deactivate a supervisor who still has team members.
  - expected: "Reassign this person's N team members before deactivating", where N is the correct count. The supervisor stays active.
- **JRN-24**
  - steps: As Admin, reset a field employee's password. Sign in as that employee with the new temporary password.
  - expected: The new temporary password works once and the forced password change appears. The old password no longer works.
- **JRN-25**
  - steps: As Admin, try to change the only Super Admin's role or deactivate them.
  - expected: "A company needs at least one Super Admin" and nothing changes. (interpreted)

## Visibility
- **JRN-26**
  - steps: Sign in as a Field Employee. Look for People/Organization. Call the user list and another user's detail via API.
  - expected: No People or Organization entry is shown. The list API returns only themselves (or 403). Another user's detail returns 403.
- **JRN-27**
  - steps: Sign in as a seeded Supervisor.
  - expected: Home shows a team count equal to the seed and lists only their primary and additional reports. Opening another supervisor's employee via API returns 403.
- **JRN-28**
  - steps: Sign in as the North Regional Manager.
  - expected: Home lists North with its supervisor and employee counts. West/South supervisors and employees are absent from lists, and their detail APIs return 403.
- **JRN-29**
  - steps: As a Supervisor, use the team switcher: type part of a team member's name and tap the result.
  - expected: Only people in scope appear in results. One tap opens that person's profile. (interpreted)

## Permissions
- **JRN-30**
  - steps: As Super Admin, open Permissions and turn ON "Supervisors can edit team member profiles". Sign in as a Supervisor and edit a team member's phone.
  - expected: Edit is visible and the change saves.
- **JRN-31**
  - steps: As Super Admin, turn that permission OFF. As the Supervisor, reopen the team member and call the edit API directly.
  - expected: The edit control is hidden and the API returns 403. The audit log shows "permission changed" with before/after.
- **JRN-32**
  - steps: Sign in as Admin (with "Admins can manage permissions" at its default OFF) and try to open Permissions, or call its API.
  - expected: No Permissions shortcut is shown and the API returns 403. (interpreted)

## Audit log
- **JRN-33**
  - steps: As Super Admin, open Audit log after the steps above. Filter by "user created".
  - expected: Entries are newest first, each with actor, target, time and before/after where relevant. The filter shows only "user created" entries, including the JRN-16 employee. Failed logins from JRN-2 are recorded.
- **JRN-34**
  - steps: As a Supervisor, call the audit log API.
  - expected: 403.

## Appearance & look
- **JRN-35**
  - steps: Profile → Appearance → Dark, then reload the app. Then switch to Light.
  - expected: Dark applies instantly, persists after reload, and every Phase 1 screen stays readable. Light applies instantly.
- **JRN-36**
  - steps: Open the login screen and each role's home on a phone-size viewport.
  - expected: A clean, premium layout with no overlapping or cut-off text, and the "Demo" label visible on demo company screens.

## Platform
- **JRN-37**
  - steps: Fetch `/api/openapi.json`.
  - expected: 200 with the Phase 1 endpoints listed.
