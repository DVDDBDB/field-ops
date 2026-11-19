"""Idempotent demo seed: 'Acme Field Services Pvt Ltd (Demo)'.

Runs on every boot but only creates the demo company if it doesn't exist; it
never overwrites data changed in the live app.
"""
import logging
import os

from core.db import db
from core.models import ADMIN, FE, RM, SA, SUP, Company, Region, User
from core.security import hash_password
from services import permissions as perms

SEED_KEY = "acme-demo"
COMPANY_NAME = "Acme Field Services Pvt Ltd (Demo)"
REGIONS = [("North", "Delhi NCR"), ("West", "Mumbai & Pune"), ("South", "Bengaluru & Chennai")]

# (key, name, email, phone, code, role, regions, manager_key, additional_keys)
PEOPLE = [
    ("sa", "Vikram Mehta", "superadmin@acme-demo.in", "+919810000001", "ACM-001", SA, [], None, []),
    ("admin", "Priya Sharma", "admin@acme-demo.in", "+919810000002", "ACM-002", ADMIN, [], "sa", []),
    ("rm_n", "Rohan Kapoor", "rm.north@acme-demo.in", "+919810000003", "ACM-003", RM, ["North"], "admin", []),
    ("rm_ws", "Ananya Iyer", "rm.westsouth@acme-demo.in", "+919820000004", "ACM-004", RM, ["West", "South"], "admin", []),
    ("sup_n", "Arjun Singh", "arjun.singh@acme-demo.in", "+919810000005", "ACM-101", SUP, ["North"], "rm_n", []),
    ("sup_w", "Sneha Patil", "sneha.patil@acme-demo.in", "+919820000006", "ACM-102", SUP, ["West"], "rm_ws", []),
    ("sup_s", "Karthik Reddy", "karthik.reddy@acme-demo.in", "+919845000007", "ACM-103", SUP, ["South"], "rm_ws", []),
    ("sup_d", "Meera Nair", "meera.nair@acme-demo.in", "+919845000008", "ACM-104", SUP, [], "admin", []),
    ("fe1", "Amit Kumar", "amit.kumar@acme-demo.in", "+919811000011", "ACM-201", FE, ["North"], "sup_n", []),
    ("fe2", "Pooja Verma", "pooja.verma@acme-demo.in", "+919811000012", "ACM-202", FE, ["North"], "sup_n", []),
    ("fe3", "Rahul Yadav", "rahul.yadav@acme-demo.in", "+919811000013", "ACM-203", FE, ["North"], "sup_n", []),
    ("fe4", "Siddharth Joshi", "siddharth.joshi@acme-demo.in", "+919821000014", "ACM-204", FE, ["West"], "sup_w", []),
    ("fe5", "Kavya Deshmukh", "kavya.deshmukh@acme-demo.in", "+919821000015", "ACM-205", FE, ["West"], "sup_w", []),
    ("fe6", "Nikhil Pawar", "nikhil.pawar@acme-demo.in", "+919821000016", "ACM-206", FE, ["West"], "sup_w", ["sup_s"]),
    ("fe7", "Aditi Kulkarni", "aditi.kulkarni@acme-demo.in", "+919821000017", "ACM-207", FE, ["West"], "sup_w", []),
    ("fe8", "Lakshmi Subramanian", "lakshmi.s@acme-demo.in", "+919841000018", "ACM-208", FE, ["South"], "sup_s", []),
    ("fe9", "Vignesh Rao", "vignesh.rao@acme-demo.in", "+919841000019", "ACM-209", FE, ["South"], "sup_s", []),
    ("fe10", "Divya Menon", "divya.menon@acme-demo.in", "+919841000020", "ACM-210", FE, ["South"], "sup_s", []),
    ("fe11", "Farhan Shaikh", "farhan.shaikh@acme-demo.in", "+919821000021", "ACM-211", FE, [], "sup_d", []),
    ("fe12", "Ishita Banerjee", "ishita.banerjee@acme-demo.in", "+919831000022", "ACM-212", FE, [], "sup_d", []),
]


async def seed_demo() -> None:
    if await db.companies.find_one({"seed_key": SEED_KEY}):
        return
    if await db.users.count_documents({"email": {"$in": [p[2] for p in PEOPLE]}}):
        logging.getLogger(__name__).warning("Demo emails already in use; skipping demo seed")
        return
    company = Company(name=COMPANY_NAME, is_demo=True, seed_key=SEED_KEY, permissions=perms.defaults())
    res = await db.companies.insert_one(company.to_mongo())
    cid = str(res.inserted_id)

    region_ids = {}
    for name, desc in REGIONS:
        r = await db.regions.insert_one(Region(company_id=cid, name=name, description=desc).to_mongo())
        region_ids[name] = str(r.inserted_id)

    password_hash = hash_password(os.environ["DEMO_PASSWORD"])
    ids: dict[str, str] = {}
    for key, name, email, phone, code, role, regions, manager_key, additional in PEOPLE:
        user = User(
            company_id=cid,
            name=name,
            email=email,
            phone=phone,
            employee_code=code,
            role=role,
            region_ids=[region_ids[r] for r in regions],
            manager_id=ids.get(manager_key) if manager_key else None,
            additional_supervisor_ids=[ids[a] for a in additional if a in ids],
            password_hash=password_hash,
            is_demo=True,
        )
        u = await db.users.insert_one(user.to_mongo())
        ids[key] = str(u.inserted_id)
    logging.getLogger(__name__).info("Seeded demo company %s with %d users", COMPANY_NAME, len(PEOPLE))
