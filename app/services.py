"""All business rules. The web routes only call these functions."""

from __future__ import annotations

import re
import secrets
from dataclasses import dataclass
from datetime import date

from .db import now_ist, tx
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
        _failed.pop(key, None)
        c.execute("UPDATE users SET last_login = now() WHERE id = %s", (row["id"],))
    return get_user(row["id"])


def get_user(user_id: int) -> User | None:
    with tx() as c:
        row = c.execute("""SELECT u.*, ARRAY(SELECT area_id FROM user_areas WHERE user_id = u.id) AS areas
                           FROM users u WHERE u.id = %s AND u.active AND NOT u.deleted""", (user_id,)).fetchone()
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
MONTH_OF = "to_char(p.created_at AT TIME ZONE 'Asia/Kolkata', 'YYYY-MM')"


def list_sub_admins(admin: User) -> list[dict]:
    _admin(admin)
    with tx() as c:
        return c.execute(f"""
            SELECT u.id, u.name, u.mobile, u.username, u.active, u.last_login,
                   COALESCE((SELECT json_agg(json_build_object('id', a.id, 'name', a.name) ORDER BY a.name)
                             FROM user_areas ua JOIN areas a ON a.id = ua.area_id WHERE ua.user_id = u.id), '[]') AS areas,
                   (SELECT COALESCE(sum(p.amount), 0) FROM payments p WHERE p.collected_by = u.id AND {UNSETTLED}) AS to_settle,
                   (SELECT count(*) FROM payments p WHERE p.collected_by = u.id AND {UNSETTLED}) AS to_settle_count,
                   (SELECT max(settled_at) FROM settlements st WHERE st.user_id = u.id) AS last_settled,
                   COALESCE((SELECT json_agg(x ORDER BY x.month) FROM (
                       SELECT {MONTH_OF} AS month, sum(p.amount) AS amount, count(*) AS payments
                       FROM payments p WHERE p.collected_by = u.id AND {UNSETTLED} GROUP BY 1) x), '[]') AS months
            FROM users u WHERE u.role = 'AREA_ADMIN' AND NOT u.deleted
            ORDER BY to_settle DESC, u.name""").fetchall()


def _set_areas(c, user_id: int, area_ids) -> None:
    ids = sorted({_int(a, "Area", 1) for a in (area_ids or [])})
    c.execute("DELETE FROM user_areas WHERE user_id = %s", (user_id,))
    for area_id in ids:
        # An area has one sub admin: giving it to this one takes it from anyone else.
        c.execute("DELETE FROM user_areas WHERE area_id = %s", (area_id,))
        c.execute("INSERT INTO user_areas (user_id, area_id) VALUES (%s, %s)", (user_id, area_id))


def save_sub_admin(admin: User, data: dict, user_id: int | None = None) -> str | None:
    """Create or change a sub admin. Returns the first password for a new one."""
    _admin(admin)
    name = _need(data.get("name"), "Name")
    mobile = _mobile(data.get("mobile"))
    with tx() as c:
        if user_id:
            if not c.execute("SELECT 1 FROM users WHERE id = %s AND role = 'AREA_ADMIN' AND NOT deleted",
                             (user_id,)).fetchone():
                raise Problem("Sub admin not found.")
            c.execute("UPDATE users SET name = %s, mobile = %s WHERE id = %s", (name, mobile, user_id))
            _set_areas(c, user_id, data.get("area_ids"))
            log(c, admin, "SUBADMIN_EDITED", name)
            return None
        username = _username(data.get("username"))
        if c.execute("SELECT 1 FROM users WHERE lower(username) = %s", (username,)).fetchone():
            raise Problem(f"Username '{username}' is already taken.")
        password = _clean(data.get("password")) or "dfms" + secrets.token_hex(2)
        _check_password(password)
        user_id = c.execute("""INSERT INTO users (name, mobile, username, password_hash, role)
                               VALUES (%s, %s, %s, %s, 'AREA_ADMIN') RETURNING id""",
                            (name, mobile, username, hash_password(password))).fetchone()["id"]
        _set_areas(c, user_id, data.get("area_ids"))
        log(c, admin, "SUBADMIN_ADDED", username)
        return password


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
        used = c.execute("""SELECT 1 FROM payments WHERE collected_by = %s OR checked_by = %s
                            UNION SELECT 1 FROM settlements WHERE user_id = %s OR settled_by = %s LIMIT 1""",
                         (user_id, user_id, user_id, user_id)).fetchone()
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
                 include_inactive: bool = False) -> list[dict]:
    scope, params = user.scope_sql()
    where = scope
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
                   (SELECT max(pm.month) FROM payment_months pm WHERE pm.member_id = m.id) AS paid_through
            FROM members m JOIN areas a ON a.id = m.area_id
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
    months = _int(months, "Months", 1)
    mode = _clean(mode).upper() or "CASH"
    if mode not in MODES:
        raise Problem("Choose Cash or Online.")
    reference = _clean(reference)
    if mode == "ONLINE" and not reference:
        raise Problem("Enter the UPI / transaction number for an online payment.")
    with tx() as c:
        m = _member_for_payment(c, user, member_id, lock=True)
        engine, rows, fee = _engine(c, m)
        if not user.is_admin:
            # Area admins collect only what is due (once per month); advance is for the main admin.
            due = _due_count(m, rows)
            if not due:
                raise Problem("Already paid for this month. Only the main admin can take advance.")
            if months > due:
                raise Problem(f"Only {due} month{'s' if due > 1 else ''} due. Only the main admin can take advance.")
        amount = _amount_for(m, rows, fee, months)
        plan = _plan(engine, amount)
        now = now_ist()
        receipt_no = f"R{now:%y}-{_next_number(c, f'receipt-{now.year}'):05d}"
        text = months_text(_months_paid_for(plan, months))
        pid = c.execute("""INSERT INTO payments (receipt_no, member_id, amount, mode, reference, months_text,
                               month_count, collected_by, status)
                           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'PAID') RETURNING id""",
                        (receipt_no, member_id, amount, mode, reference, text, months, user.id)).fetchone()["id"]
        for item in plan.allocations:
            d = date(item.year, item.month, 1)
            if item.action == "CONVERT_ADVANCE_TO_ACTUAL":
                c.execute("""UPDATE payment_months SET status = 'ALLOCATED', converted_from = payment_id,
                                 payment_id = %s WHERE member_id = %s AND month = %s""", (pid, member_id, d))
            else:
                c.execute("""INSERT INTO payment_months (member_id, month, payment_id, status, fee)
                             VALUES (%s, %s, %s, %s, %s)""", (member_id, d, pid, item.status, item.monthly_fee))
        log(c, user, "PAYMENT", f"{receipt_no} {m['name']} {amount}")
    return receipt(user, pid)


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
            ORDER BY p.created_at DESC LIMIT {int(limit)}""", params).fetchall()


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
