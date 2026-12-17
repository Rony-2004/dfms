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

        # Areas and members
        a1 = check(web.post("/api/areas", json={"name": "Park Circus"}))
        a2 = check(web.post("/api/areas", json={"name": "Topsia"}))
        assert "already" in check(web.post("/api/areas", json={"name": "park circus"}), ok=False)
        start = date.today().replace(day=1)
        k = start.year * 12 + start.month - 1 - 3
        joined = date(k // 12, k % 12 + 1, 1)  # joined 3 months ago -> 4 months due
        m1 = check(web.post("/api/members", json={"name": "Rahim Uddin", "mobile": "9876543210", "area_id": a1,
                                                  "monthly_fee": 300, "joined_on": joined.isoformat()}))
        m2 = check(web.post("/api/members", json={"name": "Karim Ali", "mobile": "9876500000", "area_id": a2,
                                                  "monthly_fee": 500, "joined_on": joined.isoformat()}))
        m3 = check(web.post("/api/members", json={"name": "Salma Begum", "area_id": a2, "monthly_fee": 200,
                                                  "joined_on": joined.isoformat()}))
        assert "already" in check(web.post("/api/members", json={"name": "X", "mobile": "9876543210", "area_id": a1,
                                                                 "monthly_fee": 1}), ok=False)
        mem = check(web.get(f"/api/members/{m1}"))
        assert mem["due_months"] == 4 and mem["due_amount"] == 1200 and mem["member_no"] == f"M{m1:05d}"

        # Admin takes 2 months himself: paid, nothing to settle
        q = check(web.get(f"/api/members/{m1}/quote?months=2"))
        assert q["amount"] == 600 and "2 months" in q["text"], q
        r = check(web.post("/api/payments", json={"member_id": m1, "months": 2, "mode": "CASH"}))
        assert r["status"] == "PAID" and r["amount"] == 600 and re.match(r"R\d\d-00001", r["receipt_no"])
        assert "UPI" in check(web.post("/api/payments", json={"member_id": m1, "months": 1, "mode": "ONLINE"}), ok=False)
        assert check(web.get(f"/api/members/{m1}"))["due_months"] == 2

        # Area admin: name + mobile only, no login
        sabir_id = check(web.post("/api/subadmins", json={"name": "Sabir Khan", "mobile": "9000000001"}))["id"]
        assert "already" in check(web.post("/api/subadmins", json={"name": "sabir khan"}), ok=False)
        assert "No members" in check(web.post(f"/api/subadmins/{sabir_id}/sheet"), ok=False)
        assert check(web.post("/api/members/assign", json={"member_ids": [m1, m2], "user_id": sabir_id}))["count"] == 2
        assert "Tick" in check(web.post("/api/members/assign", json={"member_ids": [], "user_id": sabir_id}), ok=False)
        by = {m["id"]: m for m in check(web.get("/api/members?all=1"))}
        assert by[m1]["collector_name"] == "Sabir Khan" and by[m3]["collector_id"] is None
        assert check(web.get("/api/subadmins"))[0]["members"] == 2
        with tx() as c:
            uname = c.execute("SELECT username FROM users WHERE id = %s", (sabir_id,)).fetchone()["username"]
        check(web.post("/api/logout"))
        assert "Wrong" in check(web.post("/api/login", json={"username": uname, "password": "x"}), ok=False)
        check(web.post("/api/login", json={"username": "admin", "password": "secret99"}))

        # Export his sheet, he marks it in the Collector app, admin uploads it
        resp = web.post(f"/api/subadmins/{sabir_id}/sheet")
        assert resp.status_code == 200 and "Sabir" in resp.headers["x-filename"]
        sheet = resp.text
        assert sheet.lstrip("\ufeff").startswith("DFMS SHEET") and "Rahim Uddin" in sheet and "Salma" not in sheet
        sheet_id = re.search(r"Sheet ID,(\w+)", sheet).group(1)
        lines = sheet.lstrip("\ufeff").splitlines()
        head = lines.index(next(x for x in lines if x.startswith("Member no")))
        cols = lines[head].split(",")

        def filled(marks):
            out = lines[:head + 1]
            for line in lines[head + 1:]:
                cells = line.split(",")
                no = cells[0]
                if no in marks:
                    status, months, mode, ref = marks[no]
                    for name, value in (("Status", status), ("Months paid", months), ("Mode", mode),
                                        ("Reference", ref), ("Date", date.today().isoformat())):
                        cells[cols.index(name)] = str(value)
                out.append(",".join(cells))
            return "\r\n".join(out)

        no1, no2 = f"M{m1:05d}", f"M{m2:05d}"
        bad = filled({no1: ("PAID", 9, "CASH", ""), no2: ("MAYBE", "", "", "")})
        pv = check(web.post("/api/sheets/preview", json={"csv": bad}))
        assert pv["errors"] == 2 and pv["paid"] == 0, pv
        assert "not a DFMS" in check(web.post("/api/sheets/preview", json={"csv": "a,b\n1,2"}), ok=False)
        good = filled({no1: ("PAID", 2, "CASH", ""), no2: ("UNPAID", "", "", "")})
        pv = check(web.post("/api/sheets/preview", json={"csv": good}))
        assert pv["paid"] == 1 and pv["amount"] == 600 and pv["unpaid"] == 1 and pv["sheet"]["collector"] == "Sabir Khan", pv
        assert check(web.get(f"/api/members/{m1}"))["due_months"] == 2, "preview saves nothing"
        done = check(web.post("/api/sheets/import", json={"csv": good}))
        assert done["paid"] == 1 and done["amount"] == 600
        assert check(web.get(f"/api/members/{m1}"))["due_months"] == 0
        assert "already uploaded" in check(web.post("/api/sheets/import", json={"csv": good}), ok=False)
        pay = check(web.get("/api/payments"))[0]
        assert pay["collected_by"] == "Sabir Khan" and pay["settlement_id"] is None
        assert check(web.get("/api/sheets"))[0]["paid_amount"] == 600

        # A second sheet: Rahim is paid up now, so marking him paid is skipped
        s2 = web.post(f"/api/subadmins/{sabir_id}/sheet").text
        lines = s2.lstrip("\ufeff").splitlines()
        pv = check(web.post("/api/sheets/preview", json={"csv": filled({no1: ("PAID", 1, "CASH", ""),
                                                                           no2: ("PAID", 1, "ONLINE", "UTR5")})}))
        assert pv["skipped"] == 1 and pv["paid"] == 1 and pv["amount"] == 500, pv
        check(web.post("/api/sheets/import", json={"csv": filled({no2: ("PAID", 1, "ONLINE", "UTR5")})}))

        # Settle his cash month by month; admin can edit and cancel
        s = check(web.get("/api/summary"))
        assert s["to_settle"] == 1100, s
        last = check(web.get("/api/payments"))[0]
        assert last["mode"] == "ONLINE" and last["reference"] == "UTR5"
        e = check(web.put(f"/api/payments/{last['id']}", json={"mode": "ONLINE", "reference": "UTR9"}))
        assert e["reference"] == "UTR9"
        assert "future" in check(web.put(f"/api/payments/{last['id']}", json={"mode": "CASH", "paid_on": "2999-01-01"}), ok=False)
        check(web.post(f"/api/payments/{last['id']}/reject", json={"reason": "Wrong"}))
        assert check(web.get("/api/subadmins"))[0]["to_settle"] == 600
        assert "still has" in check(web.delete(f"/api/users/{sabir_id}"), ok=False)
        ym = __import__("datetime").datetime.now(__import__("app.db", fromlist=["IST"]).IST).strftime("%Y-%m")
        months = check(web.get("/api/subadmins"))[0]["months"]
        assert months == [{"month": ym, "amount": 600, "payments": 1}], months
        assert "Wrong month" in check(web.post(f"/api/subadmins/{sabir_id}/settle", json={"amount": 600, "month": "x"}), ok=False)
        assert "changed" in check(web.post(f"/api/subadmins/{sabir_id}/settle", json={"amount": 5, "month": ym}), ok=False)
        assert check(web.post(f"/api/subadmins/{sabir_id}/settle",
                              json={"amount": 600, "month": ym})) == {"amount": 600, "payments": 1}
        assert check(web.get("/api/subadmins"))[0]["to_settle"] == 0
        assert len(check(web.get(f"/api/subadmins/{sabir_id}/settlements"))) == 1

        # Fee change applies from this month only
        check(web.put(f"/api/members/{m3}", json={"name": "Salma Begum", "area_id": a2, "monthly_fee": 700,
                                                  "joined_on": joined.isoformat()}))
        assert check(web.get(f"/api/members/{m3}/quote?months=4"))["amount"] == 200 * 3 + 700

        # Exports, block, delete
        csv_text = web.get("/export/payments.csv").text
        assert "Rahim Uddin" in csv_text and "Cancelled" in csv_text
        assert "Karim Ali" in web.get("/export/members.csv").text
        check(web.post(f"/api/users/{sabir_id}/active", json={"active": False}))
        assert "blocked" in check(web.post(f"/api/subadmins/{sabir_id}/sheet"), ok=False)
        check(web.delete(f"/api/users/{sabir_id}"))
        assert check(web.get("/api/subadmins")) == []
        assert check(web.get("/api/payments"))[0]["collected_by"] == "Sabir Khan", "old receipts keep the name"
        assert check(web.get(f"/api/members/{m1}"))["active"]
        tid = check(web.post("/api/subadmins", json={"name": "Temp"}))["id"]
        check(web.delete(f"/api/users/{tid}"))
        check(web.post("/api/subadmins", json={"name": "Temp"}))
        assert "own login" in check(web.delete(f"/api/users/{check(web.get('/api/me'))['id']}"), ok=False)
        check(web.post("/api/logout"))
        assert web.get("/").status_code == 200 and "<html" in web.get("/members").text.lower()
        assert "Collector" in web.get("/collector/").text

        with tx() as c:
            c.execute("DROP SCHEMA dfms_test CASCADE")
    print("ALL WEB APP TESTS PASS")


if __name__ == "__main__":
    run()
