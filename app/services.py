"""All business rules. The web routes only call these functions."""

from __future__ import annotations

import csv
import io
import re
import secrets
from dataclasses import dataclass
from datetime import date, datetime, time as dtime, timedelta

from .db import IST, now_ist, tx
from .engine import ExistingAllocation, PaymentEngine, PaymentEngineError, Period
from .security import hash_password, verify_password

MODES = ("CASH", "ONLINE")
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


class Problem(Exception):
    """A message the user should see (wrong input, not allowed, ...)."""


@dataclass
class User:
    id: int
    name: str
    username: str
    role: str
    must_change: bool
    area_ids: list[int]

    @property
    def is_admin(self) -> bool:
        return self.role == "ADMIN"

    def scope_sql(self, column: str = "m.area_id") -> tuple[str, list]:
        if self.is_admin:
            return "", []
        return f" AND {column} = ANY(%s)", [self.area_ids or [0]]


# ------------------------------------------------------------------ helpers
def _clean(value) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _need(value, what: str) -> str:
    value = _clean(value)
    if not value:
        raise Problem(f"{what} is required.")
    return value


def _mobile(value, required: bool = False) -> str:
    digits = re.sub(r"\D", "", str(value or ""))
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if not digits and not required:
        return ""
    if len(digits) != 10:
        raise Problem("Mobile number must have 10 digits.")
    return digits


def _int(value, what: str, minimum: int = 0) -> int:
    try:
        number = int(str(value).replace(",", "").replace("₹", "").strip())
    except (TypeError, ValueError):
        raise Problem(f"{what} must be a number.") from None
    if number < minimum:
        raise Problem(f"{what} must be at least {minimum}.")
    return number


def _date(value) -> date:
    text = _clean(value)
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            from datetime import datetime
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise Problem("Enter a valid date.")


def money(n) -> str:
    return f"₹{int(n or 0):,}"


def this_month() -> date:
    return now_ist().date().replace(day=1)


def month_key(d: date) -> int:
    return d.year * 12 + d.month - 1


def key_month(k: int) -> date:
    return date(k // 12, k % 12 + 1, 1)


def months_text(months: list[date]) -> str:
    """[Jun, Jul, Aug 2026] -> 'Jun – Aug 2026 (3 months)'."""
    if not months:
        return ""
    months = sorted(months)
    first, last = months[0], months[-1]
    if first == last:
        return f"{MONTHS[first.month - 1]} {first.year}"
    left = f"{MONTHS[first.month - 1]}" + (f" {first.year}" if first.year != last.year else "")
    return f"{left} – {MONTHS[last.month - 1]} {last.year} ({len(months)} months)"


def log(c, user: User | None, action: str, detail: str = "") -> None:
    c.execute("INSERT INTO activity (user_id, action, detail) VALUES (%s, %s, %s)",
              (user.id if user else None, action, detail))


def _next_number(c, name: str) -> int:
    row = c.execute("""INSERT INTO counters (name, value) VALUES (%s, 1)
                       ON CONFLICT (name) DO UPDATE SET value = counters.value + 1 RETURNING value""",
                    (name,)).fetchone()
    return row["value"]


# --------------------------------------------------------------------- users
MAX_TRIES, LOCK_SECONDS = 5, 60
_failed: dict[str, list[float]] = {}


def setup_needed() -> bool:
    with tx() as c:
        return not c.execute("SELECT 1 FROM users LIMIT 1").fetchone()


def first_admin(name: str, username: str, password: str) -> None:
    """Create the very first main admin (only when there are no users yet)."""
    with tx() as c:
        if c.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            raise Problem("Setup is already done.")
        _check_password(password)
        c.execute("""INSERT INTO users (name, username, password_hash, role, must_change)
                     VALUES (%s, %s, %s, 'ADMIN', FALSE)""",
                  (_need(name, "Name"), _username(username), hash_password(password)))


def _username(value) -> str:
    name = _need(value, "Username").lower()
    if not re.fullmatch(r"[a-z0-9._-]{3,30}", name):
        raise Problem("Username: 3 to 30 letters or numbers, no spaces.")
    return name


def _check_password(password: str) -> None:
    if len(password or "") < 6:
        raise Problem("Password must be at least 6 characters.")


def login(username: str, password: str) -> User:
    import time
    key = _clean(username).lower()
    recent = [t for t in _failed.get(key, []) if time.time() - t < LOCK_SECONDS]
    if len(recent) >= MAX_TRIES:
        raise Problem("Too many wrong tries. Wait one minute and try again.")
    with tx() as c:
        row = c.execute("SELECT * FROM users WHERE lower(username) = %s AND NOT deleted", (key,)).fetchone()
        if not row or not verify_password(password, row["password_hash"]):
            _failed[key] = recent + [time.time()]
            raise Problem("Wrong username or password.")
        if not row["active"]:
            raise Problem("This login is turned off. Ask the main admin.")
        if row["role"] != "ADMIN":
            raise Problem("Area admins don't sign in here. Use the DFMS Collector app with the sheet from the main admin.")
        _failed.pop(key, None)
        c.execute("UPDATE users SET last_login = now() WHERE id = %s", (row["id"],))
    return get_user(row["id"])


def get_user(user_id: int) -> User | None:
    with tx() as c:
        row = c.execute("""SELECT u.*, ARRAY(SELECT area_id FROM user_areas WHERE user_id = u.id) AS areas
                           FROM users u WHERE u.id = %s AND u.active AND NOT u.deleted AND u.role = 'ADMIN'""",
                          (user_id,)).fetchone()
    if not row:
        return None
    return User(row["id"], row["name"], row["username"], row["role"], row["must_change"], list(row["areas"]))


def change_password(user: User, old: str, new: str) -> None:
    _check_password(new)
    with tx() as c:
        row = c.execute("SELECT password_hash FROM users WHERE id = %s", (user.id,)).fetchone()
        if not verify_password(old, row["password_hash"]):
            raise Problem("Your current password is wrong.")
        if old == new:
            raise Problem("Choose a different new password.")
        c.execute("UPDATE users SET password_hash = %s, must_change = FALSE WHERE id = %s",
                  (hash_password(new), user.id))
        log(c, user, "PASSWORD_CHANGED")


def reset_password(admin: User, user_id: int) -> str:
    _admin(admin)
    temp = "dfms" + secrets.token_hex(2)
    with tx() as c:
        c.execute("UPDATE users SET password_hash = %s, must_change = TRUE WHERE id = %s",
                  (hash_password(temp), user_id))
        log(c, admin, "PASSWORD_RESET", str(user_id))
    return temp


def _admin(user: User) -> None:
    if not user.is_admin:
        raise Problem("Only the main admin can do this.")


def list_admins(admin: User) -> list[dict]:
    _admin(admin)
    with tx() as c:
        return c.execute("""SELECT id, name, username, mobile, active, last_login FROM users
                            WHERE role = 'ADMIN' AND NOT deleted ORDER BY name""").fetchall()


def add_admin(admin: User, data: dict) -> str:
    _admin(admin)
    temp = _clean(data.get("password")) or "dfms" + secrets.token_hex(2)
    _check_password(temp)
    with tx() as c:
        username = _username(data.get("username"))
        if c.execute("SELECT 1 FROM users WHERE lower(username) = %s", (username,)).fetchone():
            raise Problem(f"Username '{username}' is already taken.")
        c.execute("""INSERT INTO users (name, mobile, username, password_hash, role)
                     VALUES (%s, %s, %s, %s, 'ADMIN')""",
                  (_need(data.get("name"), "Name"), _mobile(data.get("mobile")), username, hash_password(temp)))
        log(c, admin, "ADMIN_ADDED", username)
    return temp


def set_user_active(admin: User, user_id: int, active: bool) -> None:
    _admin(admin)
    if user_id == admin.id and not active:
        raise Problem("You cannot turn off your own login.")
    with tx() as c:
        c.execute("UPDATE users SET active = %s WHERE id = %s", (active, user_id))
        log(c, admin, "USER_ON" if active else "USER_OFF", str(user_id))


# --------------------------------------------------------------------- areas
def list_areas(user: User) -> list[dict]:
    scope, params = user.scope_sql("a.id")
    with tx() as c:
        return c.execute(f"""
            SELECT a.id, a.name, a.active,
                   (SELECT count(*) FROM members m WHERE m.area_id = a.id AND m.active) AS members,
                   u.id AS admin_id, u.name AS admin_name, u.username AS admin_username, u.mobile AS admin_mobile,
                   u.active AS admin_active,
                   (SELECT COALESCE(sum(p.amount), 0) FROM payments p JOIN members m ON m.id = p.member_id
                     WHERE m.area_id = a.id AND p.status <> 'REJECTED'
                       AND p.created_at >= date_trunc('month', now() AT TIME ZONE 'Asia/Kolkata')
                                           AT TIME ZONE 'Asia/Kolkata') AS this_month
            FROM areas a
            LEFT JOIN user_areas ua ON ua.area_id = a.id
            LEFT JOIN users u ON u.id = ua.user_id
            WHERE TRUE {scope}
            ORDER BY a.active DESC, a.name""", params).fetchall()


def save_area(admin: User, data: dict, area_id: int | None = None) -> int:
    _admin(admin)
    name = _need(data.get("name"), "Area name")
    with tx() as c:
        clash = c.execute("SELECT id FROM areas WHERE lower(name) = lower(%s) AND id <> %s",
                          (name, area_id or 0)).fetchone()
        if clash:
            raise Problem(f"An area called '{name}' already exists.")
        if area_id:
            c.execute("UPDATE areas SET name = %s, active = %s WHERE id = %s",
                      (name, bool(data.get("active", True)), area_id))
        else:
            area_id = c.execute("INSERT INTO areas (name) VALUES (%s) RETURNING id", (name,)).fetchone()["id"]
        log(c, admin, "AREA_SAVED", name)
    return area_id


# ---------------------------------------------------------------- sub admins
UNSETTLED = "p.status = 'PAID' AND p.settlement_id IS NULL"
COLLECTOR = "COALESCE(m.assigned_to, (SELECT ua.user_id FROM user_areas ua WHERE ua.area_id = m.area_id))"
MONTH_OF = "to_char(p.created_at AT TIME ZONE 'Asia/Kolkata', 'YYYY-MM')"


def list_sub_admins(admin: User) -> list[dict]:
    _admin(admin)
    with tx() as c:
        return c.execute(f"""
            SELECT u.id, u.name, u.mobile, u.active,
                   (SELECT count(*) FROM members m WHERE m.active AND {COLLECTOR} = u.id) AS members,
                   (SELECT COALESCE(sum(p.amount), 0) FROM payments p WHERE p.collected_by = u.id AND {UNSETTLED}) AS to_settle,
                   (SELECT count(*) FROM payments p WHERE p.collected_by = u.id AND {UNSETTLED}) AS to_settle_count,
                   (SELECT max(settled_at) FROM settlements st WHERE st.user_id = u.id) AS last_settled,
                   COALESCE((SELECT json_agg(x ORDER BY x.month) FROM (
                       SELECT {MONTH_OF} AS month, sum(p.amount) AS amount, count(*) AS payments
                       FROM payments p WHERE p.collected_by = u.id AND {UNSETTLED} GROUP BY 1) x), '[]') AS months,
                   (SELECT row_to_json(x) FROM (SELECT s.id, s.month, s.made_at, s.imported_at, s.paid_count, s.paid_amount,
                           cardinality(s.member_ids) AS rows FROM sheets s WHERE s.collector_id = u.id
                           ORDER BY s.made_at DESC LIMIT 1) x) AS last_sheet
            FROM users u WHERE u.role = 'AREA_ADMIN' AND NOT u.deleted
            ORDER BY u.name""").fetchall()


def save_sub_admin(admin: User, data: dict, user_id: int | None = None) -> int:
    """Create or change an area admin. They have no login: they work offline with sheets."""
    _admin(admin)
    name = _need(data.get("name"), "Name")
    mobile = _mobile(data.get("mobile"))
    with tx() as c:
        if c.execute("""SELECT 1 FROM users WHERE role = 'AREA_ADMIN' AND NOT deleted AND lower(name) = lower(%s)
                        AND id <> %s""", (name, user_id or 0)).fetchone():
            raise Problem(f"There is already an area admin called {name}.")
        if user_id:
            if not c.execute("SELECT 1 FROM users WHERE id = %s AND role = 'AREA_ADMIN' AND NOT deleted",
                             (user_id,)).fetchone():
                raise Problem("Area admin not found.")
            c.execute("UPDATE users SET name = %s, mobile = %s WHERE id = %s", (name, mobile, user_id))
            log(c, admin, "SUBADMIN_EDITED", name)
            return user_id
        user_id = c.execute("""INSERT INTO users (name, mobile, username, password_hash, role, must_change)
                               VALUES (%s, %s, %s, %s, 'AREA_ADMIN', FALSE) RETURNING id""",
                            (name, mobile, "area-" + secrets.token_hex(4),
                             hash_password(secrets.token_urlsafe(18)))).fetchone()["id"]
        log(c, admin, "SUBADMIN_ADDED", name)
        return user_id


def assign_members(admin: User, member_ids, user_id) -> int:
    """Put the ticked members under an area admin (or back to their area's default when user_id is empty)."""
    _admin(admin)
    ids = sorted({_int(m, "Member", 1) for m in (member_ids or [])})
    if not ids:
        raise Problem("Tick at least one member.")
    target = _int(user_id, "Area admin") or None
    with tx() as c:
        if target and not c.execute("""SELECT 1 FROM users WHERE id = %s AND role = 'AREA_ADMIN' AND active
                                       AND NOT deleted""", (target,)).fetchone():
            raise Problem("Choose an area admin.")
        n = c.execute("UPDATE members SET assigned_to = %s, updated_at = now() WHERE id = ANY(%s)", (target, ids)).rowcount
        log(c, admin, "ASSIGNED", f"{n} members -> {target}")
    return n


def delete_user(admin: User, user_id: int) -> str:
    """Remove a login. One that never collected money is erased; otherwise it is hidden but kept on old receipts."""
    _admin(admin)
    if user_id == admin.id:
        raise Problem("You cannot delete your own login.")
    with tx() as c:
        u = c.execute("SELECT * FROM users WHERE id = %s AND NOT deleted", (user_id,)).fetchone()
        if not u:
            raise Problem("Login not found.")
        if u["role"] == "ADMIN" and c.execute(
                "SELECT count(*) AS n FROM users WHERE role = 'ADMIN' AND active AND NOT deleted").fetchone()["n"] <= 1:
            raise Problem("Keep at least one main admin.")
        unsettled = c.execute(f"SELECT COALESCE(sum(p.amount), 0) AS t FROM payments p WHERE p.collected_by = %s AND {UNSETTLED}",
                              (user_id,)).fetchone()["t"]
        if unsettled:
            raise Problem(f"{u['name']} still has {money(unsettled)} not settled. Mark it settled first.")
        c.execute("DELETE FROM user_areas WHERE user_id = %s", (user_id,))
        c.execute("UPDATE members SET assigned_to = NULL WHERE assigned_to = %s", (user_id,))
        used = c.execute("""SELECT 1 FROM payments WHERE collected_by = %s OR checked_by = %s
                            UNION SELECT 1 FROM settlements WHERE user_id = %s OR settled_by = %s
                            UNION SELECT 1 FROM sheets WHERE collector_id = %s OR made_by = %s OR imported_by = %s LIMIT 1""",
                         (user_id,) * 7).fetchone()
        if used:
            c.execute("""UPDATE users SET deleted = TRUE, active = FALSE,
                             username = username || '#deleted' || id WHERE id = %s""", (user_id,))
        else:
            c.execute("DELETE FROM activity WHERE user_id = %s", (user_id,))
            c.execute("DELETE FROM users WHERE id = %s", (user_id,))
        log(c, admin, "USER_DELETED", u["username"])
        return u["name"]


def settle(admin: User, user_id: int, amount: int, month: str = "") -> dict:
    """Main admin got the cash from an area admin: mark their unsettled payments as settled.

    `month` ("YYYY-MM") settles only what was collected in that month; empty settles everything."""
    _admin(admin)
    month = _clean(month)
    if month and not re.fullmatch(r"\d{4}-\d{2}", month):
        raise Problem("Wrong month.")
    with tx() as c:
        c.execute("SELECT id FROM users WHERE id = %s FOR UPDATE", (user_id,))
        rows = c.execute(f"""SELECT p.id, p.amount FROM payments p WHERE p.collected_by = %s AND {UNSETTLED}
                             {f"AND {MONTH_OF} = %s" if month else ""} FOR UPDATE""",
                         (user_id, month) if month else (user_id,)).fetchall()
        total = sum(r["amount"] for r in rows)
        if not rows:
            raise Problem("Nothing to settle.")
        if total != _int(amount, "Amount"):
            raise Problem(f"The amount changed to {money(total)} (a new payment came in). Check and try again.")
        sid = c.execute("""INSERT INTO settlements (user_id, amount, payments, settled_by)
                           VALUES (%s, %s, %s, %s) RETURNING id""", (user_id, total, len(rows), admin.id)).fetchone()["id"]
        c.execute("UPDATE payments SET settlement_id = %s WHERE id = ANY(%s)", (sid, [r["id"] for r in rows]))
        log(c, admin, "SETTLED", f"user {user_id} {month or 'all'}: {total}")
    return {"amount": total, "payments": len(rows)}


def settlements(user: User, user_id: int) -> list[dict]:
    if not user.is_admin and user.id != user_id:
        raise Problem("Not allowed.")
    with tx() as c:
        return c.execute("""SELECT st.id, st.amount, st.payments, st.settled_at, u.name AS settled_by
                            FROM settlements st JOIN users u ON u.id = st.settled_by
                            WHERE st.user_id = %s ORDER BY st.settled_at DESC LIMIT 50""", (user_id,)).fetchall()


# ------------------------------------------------------------------- members
def _fee_lookup(c, member: dict):
    history = c.execute("SELECT from_month, fee FROM fee_history WHERE member_id = %s ORDER BY from_month",
                        (member["id"],)).fetchall()

    def fee(period: Period) -> int:
        d = date(period.year, period.month, 1)
        value = None
        for h in history:
            if h["from_month"] <= d:
                value = h["fee"]
        return value or member["monthly_fee"]
    return fee


def list_members(user: User, q: str = "", area_id: int | None = None, only_due: bool = False,
                 include_inactive: bool = False, collector_id: int | None = None) -> list[dict]:
    scope, params = user.scope_sql()
    where = scope
    if collector_id:
        where += f" AND {COLLECTOR} = %s"
        params.append(collector_id)
    if q:
        like = f"%{_clean(q)}%"
        where += " AND (m.name ILIKE %s OR m.mobile LIKE %s OR m.member_no ILIKE %s)"
        params += [like, like, like]
    if area_id:
        where += " AND m.area_id = %s"
        params.append(area_id)
    if not include_inactive:
        where += " AND m.active"
    current = this_month()
    with tx() as c:
        rows = c.execute(f"""
            SELECT m.id, m.member_no, m.name, m.father_name, m.mobile, m.address, m.area_id, a.name AS area,
                   m.monthly_fee, m.joined_on, m.active, m.notes,
                   (SELECT count(*) FROM payment_months pm WHERE pm.member_id = m.id
                       AND pm.month >= date_trunc('month', m.joined_on) AND pm.month <= %s) AS covered,
                   (SELECT max(pm.month) FROM payment_months pm WHERE pm.member_id = m.id) AS paid_through,
                   col.id AS collector_id, col.name AS collector_name
            FROM members m JOIN areas a ON a.id = m.area_id
            LEFT JOIN users col ON col.id = {COLLECTOR} AND NOT col.deleted
            WHERE TRUE {where}
            ORDER BY a.name, m.name""", [current, *params]).fetchall()
    out = []
    for r in rows:
        start = r["joined_on"].replace(day=1)
        total = max(0, month_key(current) - month_key(start) + 1)
        r["due_months"] = max(0, total - r["covered"]) if r["active"] else 0
        r["due_amount"] = r["due_months"] * r["monthly_fee"]
        if only_due and not r["due_months"]:
            continue
        out.append(r)
    return out


def get_member(user: User, member_id: int) -> dict:
    scope, params = user.scope_sql()
    with tx() as c:
        m = c.execute(f"""SELECT m.*, a.name AS area FROM members m JOIN areas a ON a.id = m.area_id
                          WHERE m.id = %s {scope}""", [member_id, *params]).fetchone()
        if not m:
            raise Problem("Member not found.")
        months = c.execute("""SELECT pm.month, pm.status, p.receipt_no, p.status AS payment_status
                              FROM payment_months pm JOIN payments p ON p.id = pm.payment_id
                              WHERE pm.member_id = %s ORDER BY pm.month""", (member_id,)).fetchall()
        payments = c.execute("""SELECT p.id, p.receipt_no, p.amount, p.mode, p.reference, p.months_text, p.status,
                                       p.created_at, p.reject_reason, p.settlement_id, u.name AS collected_by, u.role AS collector_role
                                FROM payments p LEFT JOIN users u ON u.id = p.collected_by
                                WHERE p.member_id = %s ORDER BY p.id DESC LIMIT 24""", (member_id,)).fetchall()
    current = this_month()
    start = m["joined_on"].replace(day=1)
    covered = {r["month"] for r in months}
    due = [key_month(k) for k in range(month_key(start), month_key(current) + 1) if key_month(k) not in covered]
    m["due_months"] = len(due) if m["active"] else 0
    m["due_amount"] = sum(_quote_fee(m, d) for d in due) if m["active"] else 0
    m["paid_through"] = max(covered) if covered else None
    m["months"] = months
    m["payments"] = payments
    return m


def _quote_fee(member: dict, d: date) -> int:
    return member["monthly_fee"]


def save_member(admin: User, data: dict, member_id: int | None = None) -> int:
    _admin(admin)
    name = _need(data.get("name"), "Name")
    mobile = _mobile(data.get("mobile"))
    area_id = _int(data.get("area_id"), "Area", 1)
    fee = _int(data.get("monthly_fee"), "Monthly fee", 1)
    joined = _date(data.get("joined_on") or now_ist().date().isoformat())
    fields = (name, _clean(data.get("father_name")), mobile, _clean(data.get("address")), area_id, fee, joined,
              _clean(data.get("notes")))
    with tx() as c:
        if not c.execute("SELECT 1 FROM areas WHERE id = %s", (area_id,)).fetchone():
            raise Problem("Choose an area.")
        if mobile and c.execute("SELECT 1 FROM members WHERE mobile = %s AND id <> %s",
                                (mobile, member_id or 0)).fetchone():
            raise Problem("Another member already has this mobile number.")
        if member_id:
            old = c.execute("SELECT * FROM members WHERE id = %s FOR UPDATE", (member_id,)).fetchone()
            if not old:
                raise Problem("Member not found.")
            c.execute("""UPDATE members SET name = %s, father_name = %s, mobile = %s, address = %s, area_id = %s,
                             monthly_fee = %s, joined_on = %s, notes = %s, updated_at = now() WHERE id = %s""",
                      (*fields, member_id))
            if old["monthly_fee"] != fee:
                # Past months keep the old fee; the new fee starts this month.
                c.execute("""INSERT INTO fee_history (member_id, from_month, fee) VALUES (%s, %s, %s)
                             ON CONFLICT DO NOTHING""", (member_id, old["joined_on"].replace(day=1), old["monthly_fee"]))
                c.execute("""INSERT INTO fee_history (member_id, from_month, fee) VALUES (%s, %s, %s)
                             ON CONFLICT (member_id, from_month) DO UPDATE SET fee = EXCLUDED.fee""",
                          (member_id, this_month(), fee))
            log(c, admin, "MEMBER_EDITED", name)
            return member_id
        member_id = c.execute("""INSERT INTO members (name, father_name, mobile, address, area_id, monthly_fee,
                                     joined_on, notes) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                              fields).fetchone()["id"]
        c.execute("UPDATE members SET member_no = %s WHERE id = %s", (f"M{member_id:05d}", member_id))
        c.execute("INSERT INTO fee_history (member_id, from_month, fee) VALUES (%s, %s, %s)",
                  (member_id, joined.replace(day=1), fee))
        log(c, admin, "MEMBER_ADDED", name)
        return member_id


def set_member_active(admin: User, member_id: int, active: bool) -> None:
    _admin(admin)
    with tx() as c:
        c.execute("UPDATE members SET active = %s, updated_at = now() WHERE id = %s", (active, member_id))
        log(c, admin, "MEMBER_ON" if active else "MEMBER_OFF", str(member_id))


# ------------------------------------------------------------------ payments
def _engine(c, member: dict) -> tuple[PaymentEngine, list[dict], callable]:
    rows = c.execute("SELECT month, status, fee, payment_id FROM payment_months WHERE member_id = %s",
                     (member["id"],)).fetchall()
    existing = [ExistingAllocation(r["month"].year, r["month"].month, r["fee"], r["status"], r["payment_id"])
                for r in rows]
    start = member["joined_on"].replace(day=1)
    fee = _fee_lookup(c, member)
    return PaymentEngine(member["id"], Period(start.year, start.month), fee, existing), rows, fee


def _amount_for(member: dict, rows: list[dict], fee, months: int) -> int:
    """Price of the next `months` uncovered months, oldest first."""
    paid = {r["month"] for r in rows if r["status"] == "ALLOCATED"}
    k, total, count = month_key(member["joined_on"].replace(day=1)), 0, 0
    while count < months:
        d = key_month(k)
        if d not in paid:
            total += fee(Period(d.year, d.month))
            count += 1
        k += 1
    return total


def _member_for_payment(c, user: User, member_id: int, lock: bool = False) -> dict:
    scope, params = user.scope_sql()
    m = c.execute(f"""SELECT m.*, a.name AS area FROM members m JOIN areas a ON a.id = m.area_id
                      WHERE m.id = %s {scope} {'FOR UPDATE OF m' if lock else ''}""",
                  [member_id, *params]).fetchone()
    if not m:
        raise Problem("Member not found in your areas.")
    if not m["active"]:
        raise Problem("This member is turned off. Ask the main admin.")
    return m


def quote(user: User, member_id: int, months: int) -> dict:
    months = _int(months, "Months", 1)
    if months > 60:
        raise Problem("At most 60 months at a time.")
    with tx() as c:
        m = _member_for_payment(c, user, member_id)
        engine, rows, fee = _engine(c, m)
        amount = _amount_for(m, rows, fee, months)
        plan = _plan(engine, amount)
    return {"months": months, "amount": amount, "text": months_text(_months_paid_for(plan, months))}


def _due_count(member: dict, rows: list[dict]) -> int:
    """Months from joining up to this month that no payment covers yet."""
    covered = {r["month"] for r in rows}
    start, current = member["joined_on"].replace(day=1), this_month()
    return sum(1 for k in range(month_key(start), month_key(current) + 1) if key_month(k) not in covered)


def edit_payment(admin: User, payment_id: int, data: dict) -> dict:
    """Main admin fixes a payment's details: cash/online, transaction number, or the date it was received."""
    _admin(admin)
    mode = _clean(data.get("mode")).upper() or "CASH"
    if mode not in MODES:
        raise Problem("Choose Cash or Online.")
    reference = _clean(data.get("reference"))
    if mode == "ONLINE" and not reference:
        raise Problem("Enter the UPI / transaction number for an online payment.")
    paid_on = _date(data["paid_on"]) if data.get("paid_on") else None
    if paid_on and paid_on > now_ist().date():
        raise Problem("The date cannot be in the future.")
    with tx() as c:
        p = c.execute("""SELECT *, (created_at AT TIME ZONE 'Asia/Kolkata')::date AS day
                         FROM payments WHERE id = %s FOR UPDATE""", (payment_id,)).fetchone()
        if not p or p["status"] == "REJECTED":
            raise Problem("Payment not found or cancelled.")
        if paid_on and paid_on != p["day"]:
            if p["settlement_id"]:
                raise Problem("This payment is already settled, so its date cannot change.")
            c.execute("""UPDATE payments SET created_at = ((%s::date + (created_at AT TIME ZONE 'Asia/Kolkata')::time)
                             AT TIME ZONE 'Asia/Kolkata') WHERE id = %s""", (paid_on, payment_id))
        c.execute("UPDATE payments SET mode = %s, reference = %s WHERE id = %s",
                  (mode, reference if mode == "ONLINE" else "", payment_id))
        log(c, admin, "PAYMENT_EDITED", f"{p['receipt_no']}: {mode} {reference} {paid_on or ''}".strip())
    return receipt(admin, payment_id)


def _plan(engine: PaymentEngine, amount: int):
    try:
        return engine.build_plan(amount)
    except PaymentEngineError as exc:
        raise Problem(str(exc)) from None


def _months_paid_for(plan, count: int) -> list[date]:
    """The months this payment newly covers, as a person sees it.

    (An earlier advance month that gets paid "for real" is not new; the advance moves forward instead.)"""
    return sorted(date(i.year, i.month, 1) for i in plan.allocations if i.action != "CONVERT_ADVANCE_TO_ACTUAL")


def take_payment(user: User, member_id: int, months: int, mode: str, reference: str = "") -> dict:
    """The main admin takes a payment directly (also advance)."""
    _admin(user)
    months = _int(months, "Months", 1)
    mode = _clean(mode).upper() or "CASH"
    if mode not in MODES:
        raise Problem("Choose Cash or Online.")
    reference = _clean(reference)
    if mode == "ONLINE" and not reference:
        raise Problem("Enter the UPI / transaction number for an online payment.")
    with tx() as c:
        m = _member_for_payment(c, user, member_id, lock=True)
        pid = _record_payment(c, user, m, user.id, months, mode, reference)
    return receipt(user, pid)


def _record_payment(c, actor: User, m: dict, collector_id: int, months: int, mode: str, reference: str,
                    when: datetime | None = None, sheet_id: str | None = None) -> int:
    engine, rows, fee = _engine(c, m)
    amount = _amount_for(m, rows, fee, months)
    plan = _plan(engine, amount)
    now = now_ist()
    receipt_no = f"R{now:%y}-{_next_number(c, f'receipt-{now.year}'):05d}"
    text = months_text(_months_paid_for(plan, months))
    pid = c.execute("""INSERT INTO payments (receipt_no, member_id, amount, mode, reference, months_text,
                           month_count, collected_by, status, created_at, sheet_id)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'PAID', %s, %s) RETURNING id""",
                    (receipt_no, m["id"], amount, mode, reference, text, months, collector_id,
                     when or now, sheet_id)).fetchone()["id"]
    for item in plan.allocations:
        d = date(item.year, item.month, 1)
        if item.action == "CONVERT_ADVANCE_TO_ACTUAL":
            c.execute("""UPDATE payment_months SET status = 'ALLOCATED', converted_from = payment_id,
                             payment_id = %s WHERE member_id = %s AND month = %s""", (pid, m["id"], d))
        else:
            c.execute("""INSERT INTO payment_months (member_id, month, payment_id, status, fee)
                         VALUES (%s, %s, %s, %s, %s)""", (m["id"], d, pid, item.status, item.monthly_fee))
    log(c, actor, "PAYMENT", f"{receipt_no} {m['name']} {amount}" + (f" sheet {sheet_id}" if sheet_id else ""))
    return pid


# -------------------------------------------------------------------- sheets
SHEET_MARK = "DFMS SHEET"
SHEET_COLS = ["Member no", "Name", "Father / husband", "Mobile", "Area", "Monthly fee", "Months due", "Amount due",
              "Paid till", "Status", "Months paid", "Amount paid", "Mode", "Reference", "Date"]


def make_sheet(admin: User, user_id: int) -> tuple[str, str]:
    """This month's sheet for one area admin, as CSV (opens in Excel and in the Collector app)."""
    _admin(admin)
    with tx() as c:
        u = c.execute("SELECT * FROM users WHERE id = %s AND role = 'AREA_ADMIN' AND NOT deleted", (user_id,)).fetchone()
    if not u:
        raise Problem("Area admin not found.")
    if not u["active"]:
        raise Problem(f"{u['name']} is blocked.")
    members = list_members(admin, collector_id=user_id)
    if not members:
        raise Problem(f"No members are given to {u['name']} yet. Tick members on the Members page and assign them.")
    month = this_month()
    sheet_id = secrets.token_hex(4).upper()
    with tx() as c:
        c.execute("INSERT INTO sheets (id, collector_id, month, member_ids, made_by) VALUES (%s, %s, %s, %s, %s)",
                  (sheet_id, user_id, month, [m["id"] for m in members], admin.id))
        log(c, admin, "SHEET_MADE", f"{sheet_id} {u['name']} {len(members)} members")
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\r\n")
    w.writerow([SHEET_MARK, "1"])
    w.writerow(["Sheet ID", sheet_id])
    w.writerow(["Area admin", u["name"]])
    w.writerow(["Month", month.strftime("%Y-%m")])
    w.writerow(["Made on", now_ist().strftime("%d %b %Y %I:%M %p")])
    w.writerow([])
    w.writerow(SHEET_COLS)
    for m in members:
        w.writerow([m["member_no"], m["name"], m["father_name"], m["mobile"], m["area"], m["monthly_fee"],
                    m["due_months"], m["due_amount"],
                    m["paid_through"].strftime("%b %Y") if m["paid_through"] else "", "", "", "", "", "", ""])
    filename = f"{u['name']} - {month:%b %Y} - sheet {sheet_id}.csv"
    return filename, "\ufeff" + out.getvalue()


def _read_sheet(text: str) -> tuple[str, list[dict]]:
    rows = list(csv.reader(io.StringIO((text or "").lstrip("\ufeff"))))
    if not rows or not rows[0] or rows[0][0].strip() != SHEET_MARK:
        raise Problem("This is not a DFMS sheet. Upload the file the area admin sent back.")
    info, head_at = {}, None
    for i, r in enumerate(rows[1:], 1):
        if r and r[0].strip() == "Member no":
            head_at = i
            break
        if len(r) >= 2:
            info[r[0].strip()] = r[1].strip()
    if head_at is None or not info.get("Sheet ID"):
        raise Problem("The sheet is damaged (its top part was changed).")
    head = [h.strip() for h in rows[head_at]]
    out = []
    for r in rows[head_at + 1:]:
        if not any(x.strip() for x in r):
            continue
        out.append({k: (r[i].strip() if i < len(r) else "") for i, k in enumerate(head)})
    return info["Sheet ID"].upper(), out


def _check_sheet(c, text: str, lock: bool = False) -> tuple[dict, list[dict]]:
    sheet_id, rows = _read_sheet(text)
    sheet = c.execute(f"""SELECT s.*, u.name AS collector, u.active AS collector_active, u.deleted AS collector_deleted
                          FROM sheets s JOIN users u ON u.id = s.collector_id WHERE s.id = %s
                          {'FOR UPDATE OF s' if lock else ''}""", (sheet_id,)).fetchone()
    if not sheet:
        raise Problem(f"Sheet {sheet_id} was not made by this app.")
    if sheet["imported_at"]:
        raise Problem(f"This sheet was already uploaded on {sheet['imported_at'].astimezone(IST):%d %b %Y}. "
                      "Nothing was changed.")
    if sheet["collector_deleted"]:
        raise Problem(f"{sheet['collector']} was deleted.")
    month_start = datetime.combine(sheet["month"], dtime(10, 0), IST)
    now = now_ist()
    allowed, seen, out = set(sheet["member_ids"]), set(), []
    for r in rows:
        item = {"member_no": r.get("Member no", ""), "name": r.get("Name", ""), "action": "", "note": "",
                "months": 0, "amount": 0}
        out.append(item)
        status = (r.get("Status") or "").upper().replace(" ", "")
        m = c.execute(f"""SELECT m.*, a.name AS area FROM members m JOIN areas a ON a.id = m.area_id
                          WHERE m.member_no = %s {'FOR UPDATE OF m' if lock else ''}""", (item["member_no"],)).fetchone()
        if not m or m["id"] not in allowed:
            item.update(action="ERROR", note="Not in this sheet")
            continue
        item["name"], item["member_id"] = m["name"], m["id"]
        if m["id"] in seen:
            item.update(action="ERROR", note="Same member twice")
            continue
        seen.add(m["id"])
        if status in ("", "-"):
            item.update(action="NOT_MARKED")
            continue
        if status in ("UNPAID", "NOTPAID", "NO", "N"):
            item.update(action="UNPAID")
            continue
        if status not in ("PAID", "YES", "Y"):
            item.update(action="ERROR", note=f"Status '{r.get('Status')}' should be Paid or Unpaid")
            continue
        if not m["active"]:
            item.update(action="SKIP", note="Member is turned off")
            continue
        try:
            months = int(r.get("Months paid") or 1)
        except ValueError:
            item.update(action="ERROR", note="Months paid is not a number")
            continue
        engine, pm_rows, fee = _engine(c, m)
        due = _due_count(m, pm_rows)
        if not due:
            item.update(action="SKIP", note="Already paid (maybe to the main admin)")
            continue
        if months < 1 or months > due:
            item.update(action="ERROR", note=f"Months paid must be 1 to {due}")
            continue
        mode = "ONLINE" if (r.get("Mode") or "").upper().startswith(("ONLINE", "UPI")) else "CASH"
        when = now
        try:
            if r.get("Date"):
                d = date.fromisoformat(r["Date"][:10])
                when = datetime.combine(d, now.timetz())
        except ValueError:
            pass
        when = min(max(when, month_start), now)
        amount = _amount_for(m, pm_rows, fee, months)
        item.update(action="PAY", months=months, amount=amount, mode=mode, reference=(r.get("Reference") or "")[:80],
                    when=when, member=m)
    return sheet, out


def _sheet_summary(sheet: dict, rows: list[dict]) -> dict:
    count = lambda a: sum(1 for r in rows if r["action"] == a)
    pay = [r for r in rows if r["action"] == "PAY"]
    return {"sheet": {"id": sheet["id"], "collector": sheet["collector"], "collector_id": sheet["collector_id"],
                      "month": sheet["month"], "made_at": sheet["made_at"], "rows": len(sheet["member_ids"])},
            "paid": len(pay), "amount": sum(r["amount"] for r in pay), "unpaid": count("UNPAID"),
            "not_marked": count("NOT_MARKED"), "skipped": count("SKIP"), "errors": count("ERROR"),
            "rows": [{k: v for k, v in r.items() if k not in ("member", "when")} for r in rows]}


def preview_sheet(admin: User, text: str) -> dict:
    """What an upload would do. Nothing is saved."""
    _admin(admin)
    with tx() as c:
        sheet, rows = _check_sheet(c, text)
    return _sheet_summary(sheet, rows)


def import_sheet(admin: User, text: str) -> dict:
    """Save every Paid row of the sheet under the area admin's name. Each sheet can be uploaded once."""
    _admin(admin)
    with tx() as c:
        sheet, rows = _check_sheet(c, text, lock=True)
        pay = [r for r in rows if r["action"] == "PAY"]
        for r in pay:
            _record_payment(c, admin, r["member"], sheet["collector_id"], r["months"], r["mode"], r["reference"],
                            r["when"], sheet["id"])
        result = _sheet_summary(sheet, rows)
        c.execute("""UPDATE sheets SET imported_at = now(), imported_by = %s, paid_count = %s, paid_amount = %s
                     WHERE id = %s""", (admin.id, result["paid"], result["amount"], sheet["id"]))
        log(c, admin, "SHEET_UPLOADED", f"{sheet['id']} {sheet['collector']}: {result['paid']} paid {result['amount']}")
    return result


def list_sheets(admin: User) -> list[dict]:
    _admin(admin)
    with tx() as c:
        return c.execute("""SELECT s.id, s.month, s.made_at, s.imported_at, s.paid_count, s.paid_amount,
                                   cardinality(s.member_ids) AS rows, u.name AS collector, s.collector_id
                            FROM sheets s JOIN users u ON u.id = s.collector_id
                            ORDER BY s.made_at DESC LIMIT 40""").fetchall()


def receipt(user: User, payment_id: int) -> dict:
    scope, params = user.scope_sql()
    with tx() as c:
        r = c.execute(f"""SELECT p.*, m.name AS member, m.member_no, m.mobile, a.name AS area,
                                 u.name AS collected_by_name, u.role AS collector_role, s.org_name, s.receipt_note
                          FROM payments p JOIN members m ON m.id = p.member_id JOIN areas a ON a.id = m.area_id
                          LEFT JOIN users u ON u.id = p.collected_by CROSS JOIN settings s
                          WHERE p.id = %s {scope}""", [payment_id, *params]).fetchone()
    if not r:
        raise Problem("Receipt not found.")
    return r


def list_payments(user: User, status: str = "", day_from: str = "", day_to: str = "", area_id: int | None = None,
                  q: str = "", collected_by: int | None = None, limit: int = 500,
                  unsettled: bool = False) -> list[dict]:
    scope, params = user.scope_sql()
    where = scope
    if status:
        where += " AND p.status = %s"
        params.append(status)
    if day_from:
        where += " AND (p.created_at AT TIME ZONE 'Asia/Kolkata')::date >= %s"
        params.append(_date(day_from))
    if day_to:
        where += " AND (p.created_at AT TIME ZONE 'Asia/Kolkata')::date <= %s"
        params.append(_date(day_to))
    if area_id:
        where += " AND m.area_id = %s"
        params.append(area_id)
    if collected_by:
        where += " AND p.collected_by = %s"
        params.append(collected_by)
    if unsettled:
        where += f" AND {UNSETTLED}"
    if q:
        like = f"%{_clean(q)}%"
        where += " AND (m.name ILIKE %s OR p.receipt_no ILIKE %s OR m.mobile LIKE %s)"
        params += [like, like, like]
    with tx() as c:
        return c.execute(f"""
            SELECT p.id, p.receipt_no, p.amount, p.mode, p.reference, p.months_text, p.month_count, p.status,
                   p.created_at, p.reject_reason, p.settlement_id, m.id AS member_id, m.name AS member, m.member_no,
                   a.name AS area, u.name AS collected_by, u.role AS collector_role, p.collected_by AS collector_id
            FROM payments p JOIN members m ON m.id = p.member_id JOIN areas a ON a.id = m.area_id
            LEFT JOIN users u ON u.id = p.collected_by
            WHERE TRUE {where}
            ORDER BY p.created_at DESC, p.id DESC LIMIT {int(limit)}""", params).fetchall()


def reject_payment(admin: User, payment_id: int, reason: str) -> None:
    """Cancel a wrong payment and free its months. Only the member's newest, not-yet-settled payment."""
    _admin(admin)
    reason = _need(reason, "Reason")
    with tx() as c:
        p = c.execute("SELECT * FROM payments WHERE id = %s FOR UPDATE", (payment_id,)).fetchone()
        if not p or p["status"] == "REJECTED":
            raise Problem("Payment not found or already cancelled.")
        if p["settlement_id"]:
            raise Problem("This payment is already settled, so it cannot be cancelled.")
        c.execute("SELECT id FROM members WHERE id = %s FOR UPDATE", (p["member_id"],))
        newer = c.execute("""SELECT receipt_no FROM payments WHERE member_id = %s AND id > %s AND status <> 'REJECTED'
                             ORDER BY id DESC LIMIT 1""", (p["member_id"], payment_id)).fetchone()
        if newer:
            raise Problem(f"This member has a newer payment ({newer['receipt_no']}). Cancel that one first.")
        c.execute("DELETE FROM payment_months WHERE payment_id = %s AND converted_from IS NULL", (payment_id,))
        c.execute("""UPDATE payment_months SET status = 'ADVANCE', payment_id = converted_from, converted_from = NULL
                     WHERE payment_id = %s""", (payment_id,))
        c.execute("""UPDATE payments SET status = 'REJECTED', reject_reason = %s, checked_by = %s, checked_at = now()
                     WHERE id = %s""", (reason, admin.id, payment_id))
        log(c, admin, "REJECTED", f"{p['receipt_no']}: {reason}")


# ------------------------------------------------------------------- summary
def summary(user: User) -> dict:
    scope, params = user.scope_sql()
    mine = "" if user.is_admin else f" AND p.collected_by = {int(user.id)}"
    today_ist = "(now() AT TIME ZONE 'Asia/Kolkata')::date"
    month_start = "date_trunc('month', now() AT TIME ZONE 'Asia/Kolkata') AT TIME ZONE 'Asia/Kolkata'"
    with tx() as c:
        rows = c.execute(f"""
            WITH p AS (SELECT p.*, u.role AS collector_role FROM payments p JOIN members m ON m.id = p.member_id
                       LEFT JOIN users u ON u.id = p.collected_by WHERE TRUE {scope})
            SELECT 'k' AS kind, NULL AS ym,
                   COALESCE(sum(amount) FILTER (WHERE status <> 'REJECTED'
                       AND (created_at AT TIME ZONE 'Asia/Kolkata')::date = {today_ist} {mine}), 0) AS a,
                   count(DISTINCT member_id) FILTER (WHERE status <> 'REJECTED'
                       AND (created_at AT TIME ZONE 'Asia/Kolkata')::date = {today_ist} {mine}) AS b,
                   COALESCE(sum(amount) FILTER (WHERE status <> 'REJECTED' AND created_at >= {month_start}), 0) AS c,
                   count(*) FILTER (WHERE status <> 'REJECTED' AND created_at >= {month_start}) AS d,
                   count(*) FILTER (WHERE status = 'PAID' AND settlement_id IS NULL
                       AND collector_role = 'AREA_ADMIN' {mine}) AS e,
                   COALESCE(sum(amount) FILTER (WHERE status = 'PAID' AND settlement_id IS NULL
                       AND collector_role = 'AREA_ADMIN' {mine}), 0) AS f
            FROM p
            UNION ALL
            SELECT 's', to_char(date_trunc('month', created_at AT TIME ZONE 'Asia/Kolkata'), 'YYYY-MM'), sum(amount),
                   0, 0, 0, 0, 0
            FROM p WHERE status <> 'REJECTED' AND created_at > now() - interval '7 months' GROUP BY 2""",
                         params).fetchall()
        org = c.execute("SELECT org_name FROM settings").fetchone()["org_name"]
    k = next(r for r in rows if r["kind"] == "k")
    series = {r["ym"]: r["a"] for r in rows if r["kind"] == "s"}
    members = list_members(user)
    due = [m for m in members if m["due_months"]]
    current = this_month()
    chart = []
    for n in range(month_key(current) - 5, month_key(current) + 1):
        d = key_month(n)
        chart.append({"label": MONTHS[d.month - 1], "total": series.get(f"{d.year}-{d.month:02d}", 0)})
    return {
        "org": org, "today": k["a"], "today_people": k["b"], "month": k["c"], "month_receipts": k["d"],
        "members": len(members), "due_members": len(due), "due_amount": sum(m["due_amount"] for m in due),
        "expected": sum(m["monthly_fee"] for m in members),
        "to_settle_count": k["e"], "to_settle": k["f"], "chart": chart,
        "top_due": sorted(due, key=lambda m: -m["due_amount"])[:6],
    }


# ------------------------------------------------------------------ settings
def get_settings() -> dict:
    with tx() as c:
        return c.execute("SELECT org_name, receipt_note FROM settings").fetchone()


def save_settings(admin: User, data: dict) -> None:
    _admin(admin)
    with tx() as c:
        c.execute("UPDATE settings SET org_name = %s, receipt_note = %s",
                  (_need(data.get("org_name"), "Organisation name"), _clean(data.get("receipt_note"))))
        log(c, admin, "SETTINGS")
