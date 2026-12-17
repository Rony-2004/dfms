"""Copy areas, members and the admin login from the old desktop app (DFMS_PRO_V2) into Neon.

Run once:  python tools/import_old.py
Safe to run again: skips anything already there. The old database is only read.
"""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.db import init_db, tx  # noqa: E402

OLD = Path.home() / "Desktop" / "DFMS_PRO_V2" / "data" / "dfms_pro.db"

init_db()
old = sqlite3.connect(f"file:{OLD}?mode=ro", uri=True)
old.row_factory = sqlite3.Row
with tx() as c:
    for u in old.execute("SELECT username, password_hash, active FROM users"):
        c.execute("""INSERT INTO users (name, username, password_hash, role, active, must_change)
                     VALUES ('Admin', %s, %s, 'ADMIN', %s, FALSE)
                     ON CONFLICT (lower(username)) DO NOTHING""", (u["username"], u["password_hash"], bool(u["active"])))
    area_ids = {}
    for a in old.execute("SELECT area_id, area_name, active FROM areas WHERE area_code <> 'HO'"):
        row = c.execute("SELECT id FROM areas WHERE lower(name) = lower(%s)", (a["area_name"],)).fetchone()
        area_ids[a["area_id"]] = row["id"] if row else c.execute(
            "INSERT INTO areas (name, active) VALUES (%s, %s) RETURNING id", (a["area_name"], bool(a["active"]))).fetchone()["id"]
    added = 0
    for m in old.execute("SELECT * FROM members WHERE member_type = 'MEMBER'"):
        if m["area_id"] not in area_ids or c.execute("SELECT 1 FROM members WHERE name = %s AND mobile = %s",
                                                     (m["member_name"], m["mobile"] or "")).fetchone():
            continue
        mid = c.execute("""INSERT INTO members (name, father_name, mobile, address, area_id, monthly_fee, joined_on, active, notes)
                           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                        (m["member_name"], m["father_name"] or "", m["mobile"] or "", m["address"] or "",
                         area_ids[m["area_id"]], m["monthly_fee"], m["joining_date"], m["status"] == "ACTIVE",
                         m["remarks"] or "")).fetchone()["id"]
        c.execute("UPDATE members SET member_no = %s WHERE id = %s", (f"M{mid:05d}", mid))
        c.execute("INSERT INTO fee_history (member_id, from_month, fee) VALUES (%s, date_trunc('month', %s::date), %s)",
                  (mid, m["joining_date"], m["monthly_fee"]))
        added += 1
    n_paid = old.execute("SELECT count(*) FROM collections").fetchone()[0]
print(f"Done: {len(area_ids)} area(s), {added} member(s) copied. Old payments: {n_paid} (none to copy)." if not n_paid
      else f"Done: {len(area_ids)} area(s), {added} member(s). NOTE: {n_paid} old payments were not copied.")
