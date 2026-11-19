"""MongoDB client + index registry.

Every tenant-owned collection carries `company_id`; indexes lead with it so
scoped queries stay fast as companies grow. Later phases add their collections
here (e.g. `location_pings` with a 2dsphere index on `point`, `sites` with a
2dsphere index on `location`).
"""
import logging
import os

from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ASCENDING, DESCENDING, IndexModel

client = AsyncIOMotorClient(os.environ["MONGO_URL"], tz_aware=True)
db = client[os.environ["DB_NAME"]]

INDEXES: dict[str, list[IndexModel]] = {
    "companies": [
        IndexModel(
            [("seed_key", ASCENDING)],
            name="seed_key",
            unique=True,
            partialFilterExpression={"seed_key": {"$type": "string"}},
        ),
    ],
    "users": [
        IndexModel([("email", ASCENDING)], name="email_unique", unique=True),
        IndexModel([("company_id", ASCENDING), ("role", ASCENDING)], name="company_role"),
        IndexModel([("company_id", ASCENDING), ("manager_id", ASCENDING)], name="company_manager"),
        IndexModel(
            [("company_id", ASCENDING), ("additional_supervisor_ids", ASCENDING)], name="company_additional"
        ),
        IndexModel([("company_id", ASCENDING), ("region_ids", ASCENDING)], name="company_regions"),
        IndexModel([("company_id", ASCENDING), ("name", ASCENDING)], name="company_name"),
    ],
    "regions": [
        IndexModel([("company_id", ASCENDING), ("name", ASCENDING)], name="company_region_name", unique=True),
    ],
    "sessions": [
        IndexModel([("sid", ASCENDING)], name="sid_unique", unique=True),
        IndexModel([("user_id", ASCENDING)], name="user_id"),
        IndexModel([("expires_at", ASCENDING)], name="expires_ttl", expireAfterSeconds=0),
    ],
    # ---- Phase 2: attendance & GPS ----
    "consents": [IndexModel([("company_id", ASCENDING), ("user_id", ASCENDING), ("agreed_at", DESCENDING)], name="user_consent")],
    "attendance": [
        IndexModel([("user_id", ASCENDING), ("date", ASCENDING)], name="user_date_unique", unique=True),
        IndexModel([("company_id", ASCENDING), ("date", ASCENDING)], name="company_date"),
    ],
    "location_points": [
        IndexModel([("user_id", ASCENDING), ("client_point_id", ASCENDING)], name="user_client_point", unique=True),
        IndexModel([("company_id", ASCENDING), ("user_id", ASCENDING), ("recorded_at", ASCENDING)], name="user_time"),
        IndexModel([("point", "2dsphere")], name="point_2dsphere"),
        # retention promised in the consent disclosure: raw positions are deleted after 180 days
        IndexModel([("received_at", ASCENDING)], name="retention_180d", expireAfterSeconds=180 * 86400),
    ],
    "tracking_state": [IndexModel([("user_id", ASCENDING)], name="user_unique", unique=True)],
    "timeline_events": [IndexModel([("company_id", ASCENDING), ("user_id", ASCENDING), ("at", ASCENDING)], name="user_at")],
    "geofences": [
        IndexModel([("company_id", ASCENDING), ("type", ASCENDING)], name="company_type"),
        IndexModel([("center", "2dsphere")], name="center_2dsphere"),
    ],
    "exceptions": [
        IndexModel([("company_id", ASCENDING), ("created_at", DESCENDING)], name="company_created"),
        IndexModel([("user_id", ASCENDING), ("type", ASCENDING), ("status", ASCENDING)], name="user_type_status"),
        IndexModel([("alert_key", ASCENDING)], name="alert_key_unique", unique=True,
                   partialFilterExpression={"alert_key": {"$type": "string"}}),
    ],
    # ---- Phase 3: customers & visits ----
    "customers": [
        IndexModel([("company_id", ASCENDING), ("name_lower", ASCENDING)], name="company_name"),
        IndexModel([("company_id", ASCENDING), ("assigned_employee_id", ASCENDING)], name="company_employee"),
        IndexModel([("company_id", ASCENDING), ("assigned_supervisor_id", ASCENDING)], name="company_supervisor"),
        IndexModel([("company_id", ASCENDING), ("region_id", ASCENDING)], name="company_region"),
        IndexModel([("company_id", ASCENDING), ("tags", ASCENDING)], name="company_tags"),
    ],
    "meetings": [
        IndexModel([("company_id", ASCENDING), ("employee_id", ASCENDING), ("start_at", ASCENDING)], name="employee_start"),
        IndexModel([("company_id", ASCENDING), ("date", ASCENDING)], name="company_date"),
        IndexModel([("company_id", ASCENDING), ("customer_id", ASCENDING), ("start_at", DESCENDING)], name="customer_start"),
        IndexModel([("company_id", ASCENDING), ("status", ASCENDING), ("end_at", ASCENDING)], name="status_end"),
    ],
    "follow_ups": [
        IndexModel([("company_id", ASCENDING), ("responsible_id", ASCENDING), ("due_at", ASCENDING)], name="responsible_due"),
        IndexModel([("company_id", ASCENDING), ("customer_id", ASCENDING)], name="company_customer"),
    ],
    "files": [
        IndexModel([("owner_type", ASCENDING), ("owner_id", ASCENDING)], name="owner"),
        IndexModel([("company_id", ASCENDING), ("uploader.id", ASCENDING), ("client_id", ASCENDING)], name="client_unique",
                   unique=True, partialFilterExpression={"client_id": {"$type": "string"}}),
    ],
    "push_tokens": [IndexModel([("token", ASCENDING)], name="token_unique", unique=True),
                    IndexModel([("user_id", ASCENDING)], name="user")],
    "deliveries": [IndexModel([("notification_id", ASCENDING), ("channel", ASCENDING)], name="notif_channel_unique", unique=True)],
    "summaries": [IndexModel([("user_id", ASCENDING), ("kind", ASCENDING), ("period", ASCENDING)], name="user_kind_period_unique", unique=True),
                  IndexModel([("company_id", ASCENDING), ("created_at", DESCENDING)], name="company_created")],
    "notifications": [
        IndexModel([("user_id", ASCENDING), ("created_at", DESCENDING)], name="user_created"),
        IndexModel([("dedupe_key", ASCENDING)], name="dedupe_unique", unique=True,
                   partialFilterExpression={"dedupe_key": {"$type": "string"}}),
    ],
    "dispatches": [IndexModel([("company_id", ASCENDING), ("meeting_id", ASCENDING)], name="company_meeting")],
    "plans": [IndexModel([("company_id", ASCENDING), ("employee_id", ASCENDING), ("date", ASCENDING)], name="plan_unique", unique=True)],
    "meeting_series": [IndexModel([("company_id", ASCENDING), ("active", ASCENDING)], name="company_active")],
    "seed_markers": [IndexModel([("key", ASCENDING)], name="key_unique", unique=True)],
    "audit_logs": [
        IndexModel([("company_id", ASCENDING), ("created_at", DESCENDING)], name="company_created"),
        IndexModel(
            [("company_id", ASCENDING), ("action", ASCENDING), ("created_at", DESCENDING)],
            name="company_action_created",
        ),
    ],
}


async def ensure_indexes() -> None:
    for collection, models in INDEXES.items():
        for model in models:
            try:
                await db[collection].create_indexes([model])
            except Exception as exc:  # never block boot on an index
                logging.getLogger(__name__).error(
                    "ensure_indexes(%s.%s): %s", collection, model.document["name"], exc
                )
