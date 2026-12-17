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

        # Areas, then a sub admin who gets one of them
        a1 = check(web.post("/api/areas", json={"name": "Park Circus"}))
        a2 = check(web.post("/api/areas", json={"name": "Topsia"}))
        assert "already" in check(web.post("/api/areas", json={"name": "park circus"}), ok=False)
        pw = check(web.post("/api/subadmins", json={"name": "Sabir Khan", "mobile": "9000000001", "username": "sabir",
                                                     "password": "pass1234", "area_ids": [a1]}))["password"]
        assert pw == "pass1234"
        assert "taken" in check(web.post("/api/subadmins", json={"name": "S", "username": "SABIR"}), ok=False)
        subs = check(web.get("/api/subadmins"))
        sabir_id = subs[0]["id"]
        assert [a["name"] for a in subs[0]["areas"]] == ["Park Circus"]
        assert next(a for a in check(web.get("/api/areas")) if a["id"] == a1)["admin_username"] == "sabir"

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

        # Admin takes 2 months: paid, and nothing to settle (the admin has the cash)
        q = check(web.get(f"/api/members/{m1}/quote?months=2"))
        assert q["amount"] == 600 and "2 months" in q["text"], q
        r = check(web.post("/api/payments", json={"member_id": m1, "months": 2, "mode": "CASH"}))
        assert r["status"] == "PAID" and r["amount"] == 600 and re.match(r"R\d\d-00001", r["receipt_no"])
        assert "UPI" in check(web.post("/api/payments", json={"member_id": m1, "months": 1, "mode": "ONLINE"}), ok=False)
        assert check(web.get(f"/api/members/{m1}"))["due_months"] == 2
        assert check(web.get("/api/summary"))["to_settle"] == 0

        # Sub admin: own area only, cannot add members/areas/sub admins; marks paid at once
        check(web.post("/api/logout"))
        sabir = check(web.post("/api/login", json={"username": "sabir", "password": "pass1234"}))
        assert sabir["must_change"] and not sabir["is_admin"]
        check(web.post("/api/password", json={"old": "pass1234", "new": "sabir999"}))
        assert [m["name"] for m in check(web.get("/api/members"))] == ["Rahim Uddin"]
        assert "not found" in check(web.get(f"/api/members/{m2}"), ok=False).lower()
        assert "main admin" in check(web.post("/api/members", json={"name": "Y", "area_id": a1, "monthly_fee": 5}), ok=False)
        assert "main admin" in check(web.post("/api/areas", json={"name": "Z"}), ok=False)
        assert "main admin" in check(web.get("/api/subadmins"), ok=False)
        p1 = check(web.post("/api/payments", json={"member_id": m1, "months": 1, "mode": "CASH"}))
        p2 = check(web.post("/api/payments", json={"member_id": m1, "months": 1, "mode": "ONLINE", "reference": "UTR1"}))
        assert p1["status"] == "PAID" and p2["amount"] == 300
        assert check(web.get(f"/api/members/{m1}"))["due_months"] == 0, "paid at once"
        assert "main admin can take advance" in check(web.post("/api/payments", json={"member_id": m1, "months": 1}), ok=False)
        assert "main admin" in check(web.put(f"/api/payments/{p1['id']}", json={"mode": "CASH"}), ok=False)
        s = check(web.get("/api/summary"))
        assert s["today"] == 600 and s["to_settle"] == 600, s
        assert "main admin" in check(web.post(f"/api/subadmins/{sabir_id}/settle", json={"amount": 600}), ok=False)

        # Main admin sees the same; cancels a wrong one; settles the cash
        check(web.post("/api/logout"))
        check(web.post("/api/login", json={"username": "admin", "password": "secret99"}))
        s = check(web.get("/api/summary"))
        assert s["to_settle"] == 600 and s["to_settle_count"] == 2 and s["month"] == 1200
        assert "newer payment" in check(web.post(f"/api/payments/{p1['id']}/reject", json={"reason": "x"}), ok=False)
        e = check(web.put(f"/api/payments/{p2['id']}", json={"mode": "ONLINE", "reference": "UTR9"}))
        assert e["reference"] == "UTR9"
        assert "future" in check(web.put(f"/api/payments/{p2['id']}", json={"mode": "CASH", "paid_on": "2999-01-01"}), ok=False)
        check(web.post(f"/api/payments/{p2['id']}/reject", json={"reason": "Wrong UTR"}))
        assert check(web.get(f"/api/members/{m1}"))["due_months"] == 1
        assert check(web.get("/api/subadmins"))[0]["to_settle"] == 300
        assert "still has" in check(web.delete(f"/api/users/{sabir_id}"), ok=False)
        assert "changed" in check(web.post(f"/api/subadmins/{sabir_id}/settle", json={"amount": 600}), ok=False)
        ym = __import__("datetime").datetime.now(__import__("app.db", fromlist=["IST"]).IST).strftime("%Y-%m")
        months = check(web.get("/api/subadmins"))[0]["months"]
        assert months == [{"month": ym, "amount": 300, "payments": 1}], months
        assert "Wrong month" in check(web.post(f"/api/subadmins/{sabir_id}/settle", json={"amount": 300, "month": "x"}), ok=False)
        assert "Nothing" in check(web.post(f"/api/subadmins/{sabir_id}/settle", json={"amount": 300, "month": "2001-01"}), ok=False)
        assert check(web.post(f"/api/subadmins/{sabir_id}/settle",
                              json={"amount": 300, "month": ym})) == {"amount": 300, "payments": 1}
        assert check(web.get("/api/subadmins"))[0]["to_settle"] == 0
        assert len(check(web.get(f"/api/subadmins/{sabir_id}/settlements"))) == 1
        assert "settled" in check(web.post(f"/api/payments/{p1['id']}/reject", json={"reason": "x"}), ok=False)
        assert "Nothing" in check(web.post(f"/api/subadmins/{sabir_id}/settle", json={"amount": 0}), ok=False)

        # Give Topsia too; fee change applies from this month only
        check(web.put(f"/api/subadmins/{sabir_id}", json={"name": "Sabir Khan", "mobile": "", "area_ids": [a1, a2]}))
        assert len(check(web.get("/api/subadmins"))[0]["areas"]) == 2
        check(web.put(f"/api/members/{m2}", json={"name": "Karim Ali", "mobile": "9876500000", "area_id": a2,
                                                  "monthly_fee": 700, "joined_on": joined.isoformat()}))
        assert check(web.get(f"/api/members/{m2}/quote?months=4"))["amount"] == 500 * 3 + 700

        # Exports, password reset, block, delete
        csv_text = web.get("/export/payments.csv").text
        assert "Rahim Uddin" in csv_text and "Cancelled" in csv_text
        assert "Karim Ali" in web.get("/export/members.csv").text
        temp = check(web.post(f"/api/users/{sabir_id}/reset"))["password"]
        check(web.post(f"/api/users/{sabir_id}/active", json={"active": False}))
        check(web.post("/api/logout"))
        assert "turned off" in check(web.post("/api/login", json={"username": "sabir", "password": temp}), ok=False)
        check(web.post("/api/login", json={"username": "admin", "password": "secret99"}))
        check(web.delete(f"/api/users/{sabir_id}"))
        assert check(web.get("/api/subadmins")) == []
        assert check(web.get("/api/payments"))[0]["collected_by"] == "Sabir Khan", "old receipts keep the name"
        pw2 = check(web.post("/api/subadmins", json={"name": "Temp", "username": "temp1", "area_ids": []}))["password"]
        tid = check(web.get("/api/subadmins"))[0]["id"]
        check(web.delete(f"/api/users/{tid}"))
        check(web.post("/api/subadmins", json={"name": "Again", "username": "temp1", "password": pw2}))
        assert "own login" in check(web.delete(f"/api/users/{check(web.get('/api/me'))['id']}"), ok=False)
        check(web.post("/api/logout"))
        assert "Wrong" in check(web.post("/api/login", json={"username": "sabir", "password": temp}), ok=False)
        assert web.get("/").status_code == 200 and "<html" in web.get("/members").text.lower()

        with tx() as c:
            c.execute("DROP SCHEMA dfms_test CASCADE")
    print("ALL WEB APP TESTS PASS")


if __name__ == "__main__":
    run()
