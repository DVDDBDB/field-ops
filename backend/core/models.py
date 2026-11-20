"""Document models. All extend BaseDocument (Mongo `_id` <-> `id`)."""
from datetime import datetime, timezone
from enum import Enum
from typing import Annotated, Any, Optional

from bson import ObjectId
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field


def _coerce_oid(v: Any) -> Any:
    return str(v) if isinstance(v, ObjectId) else v


PyObjectId = Annotated[str, BeforeValidator(_coerce_oid)]


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class BaseDocument(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore", use_enum_values=True)

    id: Optional[PyObjectId] = Field(default=None, alias="_id")

    @classmethod
    def from_mongo(cls, doc: Optional[dict]):
        return cls.model_validate(doc) if doc else None

    def to_mongo(self) -> dict:
        data = self.model_dump(by_alias=True)
        _id = data.pop("_id", None)
        if _id:
            data["_id"] = ObjectId(_id)
        return data


class Role(str, Enum):
    SUPER_ADMIN = "super_admin"
    ADMIN = "admin"
    REGIONAL_MANAGER = "regional_manager"
    SUPERVISOR = "supervisor"
    FIELD_EMPLOYEE = "field_employee"


SA, ADMIN, RM, SUP, FE = (r.value for r in Role)

ROLE_RANK = {SA: 5, ADMIN: 4, RM: 3, SUP: 2, FE: 1}
ROLE_LABELS = {
    SA: "Super Admin",
    ADMIN: "Admin",
    RM: "Regional Manager",
    SUP: "Supervisor",
    FE: "Field Employee",
}
# Who each role may report to (primary manager).
ALLOWED_MANAGER_ROLES = {FE: [SUP], SUP: [RM, ADMIN, SA], RM: [ADMIN, SA], ADMIN: [SA], SA: []}
MANAGER_ROLES = {SA, ADMIN, RM, SUP}


class Company(BaseDocument):
    name: str
    timezone: str = "Asia/Kolkata"
    currency: str = "INR"
    country: str = "IN"
    phone_prefix: str = "+91"
    distance_unit: str = "km"
    is_demo: bool = False
    seed_key: Optional[str] = None
    permissions: dict[str, bool] = Field(default_factory=dict)
    tracking_settings: dict = Field(default_factory=dict)
    crm_categories: Optional[list[str]] = None
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class Region(BaseDocument):
    company_id: str
    name: str
    description: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class User(BaseDocument):
    company_id: str
    home_base: Optional[dict] = None
    travel_mode: Optional[str] = None  # Phase 8 travel allowance: two_wheeler (default) | car
    branch_id: Optional[str] = None
    department_id: Optional[str] = None
    theme: Optional[str] = None  # system | light | dark, shared by web + mobile (REQ-240)
    name: str
    email: str
    phone: Optional[str] = None
    employee_code: Optional[str] = None
    role: Role
    region_ids: list[str] = Field(default_factory=list)
    manager_id: Optional[str] = None  # primary reporting line
    additional_supervisor_ids: list[str] = Field(default_factory=list)  # field employees only
    status: str = "active"  # active | inactive
    password_hash: Optional[str] = None
    must_change_password: bool = False
    failed_login_count: int = 0
    locked_until: Optional[datetime] = None
    is_demo: bool = False
    last_login_at: Optional[datetime] = None
    created_by: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class Session(BaseDocument):
    sid: str
    user_id: str
    company_id: str
    method: str  # password | google | demo | register
    created_at: datetime = Field(default_factory=utcnow)
    expires_at: datetime


class AuditLog(BaseDocument):
    company_id: Optional[str] = None
    action: str
    actor_type: str = "user"  # user | system | ai (later phases)
    actor: Optional[dict] = None
    target: Optional[dict] = None
    before: Optional[dict] = None
    after: Optional[dict] = None
    meta: dict = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utcnow)
