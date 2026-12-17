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
S.save_sub_admin(admin, {"name": "Sabir Khan", "mobile": "9000000001", "username": "sabir", "password": "sabir123", "area_ids": [a1]})
S.save_sub_admin(admin, {"name": "Nadia Begum", "mobile": "9000000002", "username": "nadia", "password": "nadia123", "area_ids": [a2]})
from datetime import date
ids = []
for i, n in enumerate(names):
    ids.append(S.save_member(admin, {"name": n, "mobile": f"98300{i:05d}", "area_id": a1 if i % 3 else a2,
                                     "monthly_fee": random.choice([300, 500]), "joined_on": "2026-09-01",
                                     "father_name": random.choice(["Abdul", "Md. Yusuf", "Kalam", ""])}))
for mid in ids[:6]:
    S.take_payment(admin, mid, random.choice([1, 2, 3]), "CASH")
with tx() as c:  # area admin must not need a password change for the check
    c.execute("UPDATE users SET must_change = FALSE")
sabir = S.login("sabir", "sabir123")
mine = [m["id"] for m in S.list_members(sabir) if m["due_months"]]
S.take_payment(sabir, mine[0], 2, "CASH"); S.take_payment(sabir, mine[1], 1, "ONLINE", "UPI4471")
nadia = S.login("nadia", "nadia123")
S.take_payment(nadia, [m["id"] for m in S.list_members(nadia) if m["due_months"]][0], 1, "CASH")
with tx() as c:  # one older payment so the month-by-month settle shows two months
    c.execute("""UPDATE payments SET created_at = created_at - interval '25 days'
                 WHERE id = (SELECT min(id) FROM payments WHERE collected_by = %s)""", (sabir.id,))
print("demo ready")
import uvicorn
uvicorn.run("app.main:app", host="127.0.0.1", port=8765, log_level="warning")
