"""End-to-end test through the real web API, on a throwaway schema in the same Neon database.

Run:  python tests/test_app.py
Uses the direct (not pooled) Neon address so the private test schema works; drops it at the end.
"""

import os
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
    if line.startswith("DATABASE_URL="):
        os.environ["DATABASE_URL"] = line.split("=", 1)[1].strip().replace("-pooler.", ".")
os.environ["DFMS_SCHEMA"] = "dfms_test"

from fastapi.testclient import TestClient  # noqa: E402

from app.db import tx  # noqa: E402
from app.main import app  # noqa: E402


def check(resp, ok=True):
    data = resp.json()
    assert data["ok"] == ok, data
    return data.get("data") if ok else data["error"]


def run():
    with TestClient(app) as web:
        import app.db as dbmod
        with tx() as c:  # fresh start
            c.execute("DROP SCHEMA dfms_test CASCADE")
            c.execute("CREATE SCHEMA dfms_test")
        dbmod._ready = False
        dbmod.init_db()

        assert check(web.get("/api/status"))["setup_needed"]
        assert "sign in" in check(web.get("/api/summary"), ok=False).lower()
        check(web.post("/api/setup", json={"name": "Main Admin", "username": "admin", "password": "secret99"}))
        assert check(web.get("/api/me"))["is_admin"]
        assert not check(web.get("/api/status"))["setup_needed"]

        # Area with a new area admin, and another without
        a1 = check(web.post("/api/areas", json={"name": "Park Circus", "admin": {
            "kind": "new", "name": "Sabir Khan", "mobile": "9000000001", "username": "sabir", "password": "pass1234"}}))
        a2 = check(web.post("/api/areas", json={"name": "Topsia", "admin": {"kind": "none"}}))
        assert "already" in check(web.post("/api/areas", json={"name": "park circus"}), ok=False)
        areas = check(web.get("/api/areas"))
        assert next(a for a in areas if a["id"] == a1)["admin_username"] == "sabir"

        start = date.today().replace(day=1)
        k = start.year * 12 + start.month - 1 - 3
        joined = date(k // 12, k % 12 + 1, 1)  # joined 3 months ago -> 4 months due
        m1 = check(web.post("/api/members", json={"name": "Rahim Uddin", "mobile": "9876543210", "area_id": a1,
                                                  "monthly_fee": 300, "joined_on": joined.isoformat()}))
        m2 = check(web.post("/api/members", json={"name": "Karim Ali", "mobile": "9876500000", "area_id": a2,
                                                  "monthly_fee": 500, "joined_on": joined.isoformat()}))
        assert "already" in check(web.post("/api/members", json={"name": "X", "mobile": "9876543210", "area_id": a1,
                                                                 "monthly_fee": 1}), ok=False)
        mem = check(web.get(f"/api/members/{m1}"))
        assert mem["due_months"] == 4 and mem["due_amount"] == 1200 and mem["member_no"] == f"M{m1:05d}"

        # Admin takes 2 months: confirmed at once
        q = check(web.get(f"/api/members/{m1}/quote?months=2"))
        assert q["amount"] == 600 and "2 months" in q["text"], q
        r = check(web.post("/api/payments", json={"member_id": m1, "months": 2, "mode": "CASH"}))
        assert r["status"] == "CONFIRMED" and r["amount"] == 600 and re.match(r"R\d\d-00001", r["receipt_no"])
        assert "UPI" in check(web.post("/api/payments", json={"member_id": m1, "months": 1, "mode": "ONLINE"}), ok=False)
        assert check(web.get(f"/api/members/{m1}"))["due_months"] == 2

        # Area admin: sees only own area, cannot add members, payments wait for the admin
        check(web.post("/api/logout"))
        sabir = check(web.post("/api/login", json={"username": "sabir", "password": "pass1234"}))
        assert sabir["must_change"] and not sabir["is_admin"]
        check(web.post("/api/password", json={"old": "pass1234", "new": "sabir999"}))
        names = [m["name"] for m in check(web.get("/api/members"))]
        assert names == ["Rahim Uddin"], names
        assert "not found" in check(web.get(f"/api/members/{m2}"), ok=False).lower()
        assert "main admin" in check(web.post("/api/members", json={"name": "Y", "area_id": a1, "monthly_fee": 5}),
                                     ok=False)
        assert "main admin" in check(web.post("/api/areas", json={"name": "Z"}), ok=False)
        p_pending = check(web.post("/api/payments", json={"member_id": m1, "months": 3, "mode": "ONLINE",
                                                          "reference": "UTR1"}))
        assert p_pending["status"] == "PENDING" and p_pending["amount"] == 900
        assert check(web.get("/api/summary"))["today"] == 900, "area admin sees own collection today"
        assert check(web.get(f"/api/members/{m1}"))["due_months"] == 0
        assert "main admin" in check(web.post("/api/payments/confirm", json={"ids": [p_pending["id"]]}), ok=False)

        # Admin checks: reject needs newest first; reject frees months
        check(web.post("/api/logout"))
        check(web.post("/api/login", json={"username": "admin", "password": "secret99"}))
        s = check(web.get("/api/summary"))
        assert s["pending"] == 1 and s["pending_amount"] == 900 and s["month"] == 1500
        first = check(web.get("/api/payments?status=CONFIRMED"))[0]
        assert "newer payment" in check(web.post(f"/api/payments/{first['id']}/reject", json={"reason": "x"}), ok=False)
        check(web.post(f"/api/payments/{p_pending['id']}/reject", json={"reason": "Wrong UTR"}))
        assert check(web.get(f"/api/members/{m1}"))["due_months"] == 2
        again = check(web.post("/api/payments", json={"member_id": m1, "months": 2, "mode": "CASH"}))
        assert check(web.post("/api/payments/confirm", json={"ids": [again["id"]]})) == 0, "admin's own is confirmed"
        assert check(web.get(f"/api/members/{m1}"))["due_months"] == 0

        # Fee change applies from this month only
        check(web.put(f"/api/members/{m2}", json={"name": "Karim Ali", "mobile": "9876500000", "area_id": a2,
                                                  "monthly_fee": 700, "joined_on": joined.isoformat()}))
        q = check(web.get(f"/api/members/{m2}/quote?months=4"))
        assert q["amount"] == 500 * 3 + 700, q

        # Exports and admin tools
        csv_text = web.get("/export/payments.csv").text
        assert "Rahim Uddin" in csv_text and "Rejected" in csv_text
        assert "Karim Ali" in web.get("/export/members.csv").text
        temp = check(web.post(f"/api/users/{sabir['id']}/reset"))["password"]
        check(web.post("/api/logout"))
        assert check(web.post("/api/login", json={"username": "sabir", "password": temp}))["must_change"]
        assert web.get("/").status_code == 200 and "<html" in web.get("/members").text.lower()

        with tx() as c:
            c.execute("DROP SCHEMA dfms_test CASCADE")
    print("ALL WEB APP TESTS PASS")


if __name__ == "__main__":
    run()
