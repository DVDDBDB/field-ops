import datetime as dt
import io
import openpyxl
from conftest import c, h, uid, login, register, create_user

WEB = {"X-Client": "web"}


def web_login(email, pw="Demo@1234"):
    return c().post("/auth/login", json={"email": email, "password": pw}, headers=WEB)


def fresh_company(slug):
    """Throwaway company + supervisor + field employee (logged in with permanent passwords)."""
    reg = register(slug)
    sa = reg["token"]
    sup = create_user(sa, slug, "supervisor")
    emp = create_user(sa, slug, "field_employee", manager_id=sup["user"]["id"])
    toks = {}
    for k, u in (("sup", sup), ("emp", emp)):
        t = login(u["user"]["email"], u["temporary_password"])
        assert c().post("/auth/change-password", json={"new_password": "LongPass123"}, headers=h(t)).status_code == 200
        toks[k] = login(u["user"]["email"], "LongPass123")
    return reg, sa, sup["user"], emp["user"], toks


def xlsx(header, rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(header)
    for r in rows:
        ws.append(r)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def ist_today():
    return (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=5, minutes=30)).date()
