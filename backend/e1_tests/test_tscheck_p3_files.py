from conftest import *
import re

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def test_file_upload_list_auth_and_scope():
    u, et = new_emp("p3file", SNEHA_ID)
    at = admin_tok()
    cu = p3_customer(at, "p3file", u["id"], SNEHA_ID)
    r = c().post("/files", files={"file": ("tscheck-doc.pdf", PDF, "application/pdf")},
                 data={"kind": "document", "owner_type": "customer", "owner_id": cu["id"]}, headers=h(et))
    assert r.status_code in (200, 201), r.text
    f = r.json(); print(f)
    docs = c().get(f"/customers/{cu['id']}", headers=h(et)).json()["documents"]
    d = [x for x in docs if x["id"] == f["id"]][0]
    s = str(d)
    assert "tscheck-doc.pdf" in s and ("size" in s) and ("uploaded" in s or "uploader" in s), d
    ok = c().get(f"/files/{f['id']}/content", headers=h(et))
    assert ok.status_code == 200 and ok.content.startswith(b"%PDF")
    assert c().get(f"/files/{f['id']}/content").status_code in (401, 403)
    # signed link works, tampered/expired fails
    url = d.get("url") or f.get("url")
    assert url and "sig=" in url, d
    path = url.split("/api", 1)[1]
    assert c().get(path).status_code == 200
    expired = re.sub(r"exp=\d+", "exp=1000", path)
    assert c().get(expired).status_code in (401, 403)
    # out-of-scope user (other team's supervisor and employee)
    for em in ["arjun.singh@acme-demo.in", "amit.kumar@acme-demo.in"]:
        r = c().get(f"/files/{f['id']}/content", headers=h(login(em)))
        assert r.status_code in (403, 404), (em, r.status_code)
