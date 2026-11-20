"""Reusable audit log service. Later phases log AI actions with actor_type="ai"."""
from typing import Optional

from core.db import db
from core.models import AuditLog

LOGIN_SUCCESS = "login.success"
LOGIN_FAILURE = "login.failure"
LOGOUT = "logout"
USER_CREATED = "user.created"
USER_EDITED = "user.edited"
USER_REASSIGNED = "user.reassigned"
USER_DEACTIVATED = "user.deactivated"
USER_REACTIVATED = "user.reactivated"
PASSWORD_RESET = "password.reset"
PASSWORD_CHANGED = "password.changed"
PERMISSION_CHANGED = "permission.changed"
COMPANY_REGISTERED = "company.registered"
COMPANY_UPDATED = "company.updated"
REGION_CREATED = "region.created"
REGION_UPDATED = "region.updated"
CONSENT_GIVEN = "consent.given"
CONSENT_WITHDRAWN = "consent.withdrawn"
CHECK_IN = "attendance.check_in"
CHECK_OUT = "attendance.check_out"
TRACKING_SETTINGS_UPDATED = "tracking.settings_updated"
GEOFENCE_CREATED = "geofence.created"
GEOFENCE_UPDATED = "geofence.updated"
GEOFENCE_DELETED = "geofence.deleted"
AI_PLAN_APPLIED = "plan.ai_applied"
STRUCTURE_UPDATED = "structure.updated"
LOCATION_PURGED = "location.purged"
IMPORT_CONFIRMED = "import.confirmed"
REPORT_EXPORTED = "report.exported"
AI_DISPATCH_ACCEPTED = "dispatch.ai_accepted"
AI_FOLLOW_UP_ACCEPTED = "follow_up.ai_accepted"
MEETING_ASSIGNED = "meeting.assigned"
MEETING_UPDATED = "meeting.updated"
CUSTOMER_CREATED = "customer.created"
CUSTOMER_UPDATED = "customer.updated"
CATEGORY_CREATED = "category.created"
CATEGORY_DELETED = "category.deleted"
DOCUMENT_UPLOADED = "document.uploaded"
MEETING_CANCELLED = "meeting.cancelled"
REPORT_EDITED = "report.edited"

ALERT_ACKNOWLEDGED = "alert.acknowledged"
ALERT_RESOLVED = "alert.resolved"
EMPLOYEE_REMINDED = "assistant.employee_reminded"
AI_CUSTOMER_ACTION = "ai.customer_action_applied"
ACTION_LABELS = {
    LOGIN_SUCCESS: "Login success",
    LOGIN_FAILURE: "Login failure",
    LOGOUT: "Logout",
    USER_CREATED: "User created",
    USER_EDITED: "User edited",
    USER_REASSIGNED: "User reassigned",
    USER_DEACTIVATED: "User deactivated",
    USER_REACTIVATED: "User reactivated",
    PASSWORD_RESET: "Password reset",
    PASSWORD_CHANGED: "Password changed",
    PERMISSION_CHANGED: "Permission changed",
    COMPANY_REGISTERED: "Company registered",
    COMPANY_UPDATED: "Company updated",
    REGION_CREATED: "Region created",
    REGION_UPDATED: "Region updated",
    CONSENT_GIVEN: "Consent given",
    CONSENT_WITHDRAWN: "Consent withdrawn",
    CHECK_IN: "Checked in",
    CHECK_OUT: "Checked out",
    TRACKING_SETTINGS_UPDATED: "Tracking settings updated",
    GEOFENCE_CREATED: "Geofence created",
    GEOFENCE_UPDATED: "Geofence updated",
    GEOFENCE_DELETED: "Geofence deleted",
    AI_PLAN_APPLIED: "AI plan applied",
    STRUCTURE_UPDATED: "Branch/department updated",
    LOCATION_PURGED: "Location data purged",
    IMPORT_CONFIRMED: "Excel import confirmed",
    REPORT_EXPORTED: "Report exported",
    AI_DISPATCH_ACCEPTED: "AI dispatch accepted",
    AI_FOLLOW_UP_ACCEPTED: "AI follow-up accepted",
    MEETING_ASSIGNED: "Meeting assigned",
    MEETING_UPDATED: "Meeting updated",
    CUSTOMER_CREATED: "Customer created",
    CUSTOMER_UPDATED: "Customer updated",
    CATEGORY_CREATED: "Category added",
    CATEGORY_DELETED: "Category removed",
    DOCUMENT_UPLOADED: "Document uploaded",
    MEETING_CANCELLED: "Meeting cancelled",
    REPORT_EDITED: "Report edited",
}


def user_ref(user) -> dict:
    return {"type": "user", "id": user.id, "name": user.name, "role": user.role}


async def record(
    company_id: Optional[str],
    action: str,
    actor: Optional[dict] = None,
    target: Optional[dict] = None,
    before: Optional[dict] = None,
    after: Optional[dict] = None,
    meta: Optional[dict] = None,
    actor_type: str = "user",
) -> None:
    entry = AuditLog(
        company_id=company_id,
        action=action,
        actor_type=actor_type,
        actor=actor,
        target=target,
        before=before,
        after=after,
        meta=meta or {},
    )
    await db.audit_logs.insert_one(entry.to_mongo())


ACTION_LABELS.update({ALERT_ACKNOWLEDGED: "Alert acknowledged", ALERT_RESOLVED: "Alert resolved",
                      EMPLOYEE_REMINDED: "Employee reminded", AI_CUSTOMER_ACTION: "AI customer action applied"})

LEAVE_DECIDED = "leave.decided"
EXPENSE_DECIDED = "expense.decided"
EXPENSE_PAID = "expense.paid"
AI_CHAT_ACTION = "ai.chat_action_confirmed"
AI_WORKLOAD = "ai.workload_applied"
SETTINGS_HR = "settings.hr_updated"
ACTION_LABELS.update({LEAVE_DECIDED: "Leave decided", EXPENSE_DECIDED: "Expense decided", EXPENSE_PAID: "Expense marked paid",
                      AI_CHAT_ACTION: "AI chat action confirmed", AI_WORKLOAD: "AI workload change applied", SETTINGS_HR: "HR settings updated"})
