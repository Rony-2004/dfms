"""Start a throwaway copy (schema dfms_demo) with sample data, for checking the screens. Not your real data."""
import os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
    if line.startswith("DATABASE_URL="):
        os.environ["DATABASE_URL"] = line.split("=", 1)[1].strip().replace("-pooler.", ".")
os.environ["DFMS_SCHEMA"] = "dfms_demo"
from app.db import init_db, tx
from app import services as S
init_db()
with tx() as c:
    c.execute("DROP SCHEMA dfms_demo CASCADE"); c.execute("CREATE SCHEMA dfms_demo")
import app.db as _db
_db._ready = False
init_db()
S.first_admin("Imran Ahmed", "admin", "admin123")
admin = S.login("admin", "admin123")
import random
random.seed(4)
names = ["Rahim Uddin", "Karim Ali", "Salma Begum", "Farhan Sheikh", "Nasreen Khatun", "Asif Iqbal", "Rubina Parvin",
         "Javed Akhtar", "Shabnam Ara", "Irfan Mondal", "Ayesha Siddiqui", "Tariq Hussain"]
a1 = S.save_area(admin, {"name": "Park Circus"})
a2 = S.save_area(admin, {"name": "Konnagar"})
sabir_id = S.save_sub_admin(admin, {"name": "Sabir Khan", "mobile": "9000000001"})
nadia_id = S.save_sub_admin(admin, {"name": "Nadia Begum", "mobile": "9000000002"})
from datetime import date
ids = []
for i, n in enumerate(names):
    ids.append(S.save_member(admin, {"name": n, "mobile": f"98300{i:05d}", "area_id": a1 if i % 3 else a2,
                                     "monthly_fee": random.choice([300, 500]), "joined_on": "2026-09-01",
                                     "father_name": random.choice(["Abdul", "Md. Yusuf", "Kalam", ""])}))
for mid in ids[:4]:
    S.take_payment(admin, mid, random.choice([1, 2, 3]), "CASH")
S.assign_members(admin, [m["id"] for m in S.list_members(admin, area_id=a1)], sabir_id)
S.assign_members(admin, [m["id"] for m in S.list_members(admin, area_id=a2)][:3], nadia_id)
# Nadia's sheet came back: two paid, one not paid
import csv, io
name, text = S.make_sheet(admin, nadia_id)
rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
head = next(i for i, r in enumerate(rows) if r and r[0] == "Member no")
cols = rows[head]
marks = 0
for r in rows[head + 1:]:
    if int(r[cols.index("Months due")]) and marks < 2:
        r[cols.index("Status")], r[cols.index("Months paid")], r[cols.index("Mode")] = "PAID", "1", "CASH"
        r[cols.index("Date")] = date.today().isoformat()
        marks += 1
    elif int(r[cols.index("Months due")]):
        r[cols.index("Status")] = "UNPAID"
out = io.StringIO(); csv.writer(out).writerows(rows)
S.import_sheet(admin, out.getvalue())
open(ROOT / "tools" / "_demo_sabir_sheet.csv", "w", encoding="utf-8").write(S.make_sheet(admin, sabir_id)[1])
print("demo ready")
import uvicorn
uvicorn.run("app.main:app", host="127.0.0.1", port=8765, log_level="warning")
