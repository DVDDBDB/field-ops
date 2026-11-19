from conftest import c, h, demo, register, create_user


def _find(nodes, name, path=()):
    for n in nodes:
        p = path + (n["name"],)
        if n["name"] == name:
            yield p
        yield from _find(n.get("children", []), name, p)


def test_demo_tree():
    t = demo("super_admin")["token"]
    roots = c().get("/org/tree", headers=h(t)).json()["roots"]
    meera = list(_find(roots, "Meera Nair"))
    assert meera and meera[0][-2] == "Priya Sharma", meera
    nik = [p[-2] for p in _find(roots, "Nikhil Pawar")]
    assert "Sneha Patil" in nik and "Karthik Reddy" in nik, nik


def test_reporting_loop_rejected():
    sa = register("loop")
    t = sa["token"]
    a = create_user(t, "loop", "admin")["user"]
    rm = create_user(t, "loop", "regional_manager", manager_id=a["id"])["user"]
    r = c().patch(f"/users/{a['id']}", json={"manager_id": rm["id"]}, headers=h(t))
    assert r.status_code >= 400 and "This would create a reporting loop" in r.text, r.text
