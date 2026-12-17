"""DFMS Online web server: JSON API + the single-page app in /static."""

from __future__ import annotations

import base64
import csv
import hashlib
import hmac
import io
import logging
import time
from contextlib import asynccontextmanager
from datetime import date, datetime

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from . import services as S
from .db import ROOT, SECRET_KEY, init_db

log = logging.getLogger("dfms")
COOKIE = "dfms_session"
SESSION_DAYS = 30


@asynccontextmanager
async def lifespan(_app):
    init_db()
    yield


app = FastAPI(title="DFMS Online", lifespan=lifespan, docs_url=None, redoc_url=None)
app.add_middleware(GZipMiddleware, minimum_size=800)  # member lists shrink ~10x


# ------------------------------------------------------------------ sessions
def _sign(text: str) -> str:
    return hmac.new(SECRET_KEY.encode(), text.encode(), hashlib.sha256).hexdigest()


def _make_token(user_id: int) -> str:
    body = f"{user_id}.{int(time.time()) + SESSION_DAYS * 86400}"
    return base64.urlsafe_b64encode(f"{body}.{_sign(body)}".encode()).decode()


def _read_token(token: str | None) -> int | None:
    try:
        user_id, expires, sig = base64.urlsafe_b64decode(token.encode()).decode().split(".")
    except Exception:
        return None
    if not hmac.compare_digest(sig, _sign(f"{user_id}.{expires}")) or int(expires) < time.time():
        return None
    return int(user_id)


def current_user(request: Request) -> S.User:
    user_id = _read_token(request.cookies.get(COOKIE))
    user = S.get_user(user_id) if user_id else None
    if not user:
        raise PermissionError
    return user


def _json(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json(v) for v in value]
    return value


def ok(data=None) -> JSONResponse:
    return JSONResponse(_json({"ok": True, "data": data}))


@app.exception_handler(S.Problem)
async def _problem(_req, exc):
    return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


@app.exception_handler(PermissionError)
async def _no_login(_req, _exc):
    return JSONResponse({"ok": False, "error": "Please sign in.", "login": True}, status_code=401)


@app.exception_handler(Exception)
async def _crash(_req, exc):
    log.exception("Unexpected error")
    return JSONResponse({"ok": False, "error": "Something went wrong. Please try again."}, status_code=500)


async def body(request: Request) -> dict:
    try:
        data = await request.json()
    except Exception:
        data = {}
    return data if isinstance(data, dict) else {}


def _user_json(u: S.User) -> dict:
    return {"id": u.id, "name": u.name, "username": u.username, "role": u.role, "is_admin": u.is_admin,
            "must_change": u.must_change, "areas": u.area_ids}


# ---------------------------------------------------------------------- auth
@app.get("/api/status")
def status():
    return ok({"setup_needed": S.setup_needed(), "org": S.get_settings()["org_name"]})


@app.post("/api/setup")
async def setup(request: Request):
    d = await body(request)
    S.first_admin(d.get("name"), d.get("username"), d.get("password"))
    return await login(request, d)


@app.post("/api/login")
async def login(request: Request, d: dict | None = None):
    d = d or await body(request)
    user = S.login(d.get("username", ""), d.get("password", ""))
    resp = ok(_user_json(user))
    resp.set_cookie(COOKIE, _make_token(user.id), max_age=SESSION_DAYS * 86400, httponly=True, samesite="lax",
                    secure="https" in (request.url.scheme, request.headers.get("x-forwarded-proto", "")))
    return resp


@app.post("/api/logout")
def logout():
    resp = ok()
    resp.delete_cookie(COOKIE)
    return resp


@app.get("/api/me")
def me(request: Request):
    user = current_user(request)
    data = _user_json(user)
    data["org"] = S.get_settings()["org_name"]
    data["area_names"] = [a["name"] for a in S.list_areas(user)] if not user.is_admin else []
    return ok(data)


@app.post("/api/password")
async def password(request: Request):
    d = await body(request)
    S.change_password(current_user(request), d.get("old", ""), d.get("new", ""))
    return ok()


# -------------------------------------------------------------------- data
@app.get("/api/summary")
def summary(request: Request):
    return ok(S.summary(current_user(request)))


@app.get("/api/members")
def members(request: Request, q: str = "", area: int = 0, due: int = 0, all: int = 0):
    return ok(S.list_members(current_user(request), q, area or None, bool(due), bool(all)))


@app.get("/api/members/{member_id}")
def member(request: Request, member_id: int):
    return ok(S.get_member(current_user(request), member_id))


@app.post("/api/members")
async def add_member(request: Request):
    return ok(S.save_member(current_user(request), await body(request)))


@app.put("/api/members/{member_id}")
async def edit_member(request: Request, member_id: int):
    return ok(S.save_member(current_user(request), await body(request), member_id))


@app.post("/api/members/{member_id}/active")
async def member_active(request: Request, member_id: int):
    S.set_member_active(current_user(request), member_id, bool((await body(request)).get("active")))
    return ok()


@app.get("/api/members/{member_id}/quote")
def quote(request: Request, member_id: int, months: int = 1):
    return ok(S.quote(current_user(request), member_id, months))


@app.post("/api/payments")
async def pay(request: Request):
    d = await body(request)
    return ok(S.take_payment(current_user(request), S._int(d.get("member_id"), "Member", 1), d.get("months", 1),
                             d.get("mode", "CASH"), d.get("reference", "")))


@app.get("/api/payments")
def payments(request: Request, status: str = "", day_from: str = "", day_to: str = "", area: int = 0, q: str = "",
             mine: int = 0, by: int = 0, unsettled: int = 0):
    user = current_user(request)
    who = user.id if mine else (by if user.is_admin and by else None)
    return ok(S.list_payments(user, status, day_from, day_to, area or None, q, who, unsettled=bool(unsettled)))


@app.get("/api/payments/{payment_id}")
def payment(request: Request, payment_id: int):
    return ok(S.receipt(current_user(request), payment_id))


@app.put("/api/payments/{payment_id}")
async def edit_payment(request: Request, payment_id: int):
    return ok(S.edit_payment(current_user(request), payment_id, await body(request)))


@app.post("/api/payments/{payment_id}/reject")
async def reject(request: Request, payment_id: int):
    S.reject_payment(current_user(request), payment_id, (await body(request)).get("reason", ""))
    return ok()


@app.get("/api/areas")
def areas(request: Request):
    return ok(S.list_areas(current_user(request)))


@app.post("/api/areas")
async def add_area(request: Request):
    return ok(S.save_area(current_user(request), await body(request)))


@app.put("/api/areas/{area_id}")
async def edit_area(request: Request, area_id: int):
    return ok(S.save_area(current_user(request), await body(request), area_id))


@app.get("/api/subadmins")
def sub_admins(request: Request):
    return ok(S.list_sub_admins(current_user(request)))


@app.post("/api/subadmins")
async def add_sub_admin(request: Request):
    return ok({"id": S.save_sub_admin(current_user(request), await body(request))})


@app.post("/api/members/assign")
async def assign(request: Request):
    d = await body(request)
    return ok({"count": S.assign_members(current_user(request), d.get("member_ids"), d.get("user_id"))})


@app.post("/api/subadmins/{user_id}/sheet")
def make_sheet(request: Request, user_id: int):
    from urllib.parse import quote as urlquote
    name, text = S.make_sheet(current_user(request), user_id)
    return Response(text.encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{urlquote(name)}",
                             "X-Filename": urlquote(name)})


@app.get("/api/sheets")
def sheets(request: Request):
    return ok(S.list_sheets(current_user(request)))


@app.post("/api/sheets/preview")
async def sheet_preview(request: Request):
    return ok(S.preview_sheet(current_user(request), (await body(request)).get("csv", "")))


@app.post("/api/sheets/import")
async def sheet_import(request: Request):
    return ok(S.import_sheet(current_user(request), (await body(request)).get("csv", "")))


@app.put("/api/subadmins/{user_id}")
async def edit_sub_admin(request: Request, user_id: int):
    S.save_sub_admin(current_user(request), await body(request), user_id)
    return ok()


@app.post("/api/subadmins/{user_id}/settle")
async def settle(request: Request, user_id: int):
    d = await body(request)
    return ok(S.settle(current_user(request), user_id, d.get("amount", 0), d.get("month", "")))


@app.get("/api/subadmins/{user_id}/settlements")
def settlements(request: Request, user_id: int):
    return ok(S.settlements(current_user(request), user_id))


@app.delete("/api/users/{user_id}")
def delete_user(request: Request, user_id: int):
    return ok({"name": S.delete_user(current_user(request), user_id)})


@app.get("/api/admins")
def admins(request: Request):
    return ok(S.list_admins(current_user(request)))


@app.post("/api/admins")
async def add_admin(request: Request):
    return ok({"password": S.add_admin(current_user(request), await body(request))})


@app.post("/api/users/{user_id}/reset")
def reset(request: Request, user_id: int):
    return ok({"password": S.reset_password(current_user(request), user_id)})


@app.post("/api/users/{user_id}/active")
async def user_active(request: Request, user_id: int):
    S.set_user_active(current_user(request), user_id, bool((await body(request)).get("active")))
    return ok()


@app.get("/api/settings")
def settings(request: Request):
    current_user(request)
    return ok(S.get_settings())


@app.put("/api/settings")
async def save_settings(request: Request):
    S.save_settings(current_user(request), await body(request))
    return ok()


# -------------------------------------------------------------- CSV exports
def _csv(name: str, header: list[str], rows: list[list]) -> Response:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(header)
    writer.writerows(rows)
    return Response("﻿" + out.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/export/payments.csv")
def export_payments(request: Request, day_from: str = "", day_to: str = "", area: int = 0, status: str = ""):
    rows = S.list_payments(current_user(request), status, day_from, day_to, area or None, limit=100000)
    return _csv(f"payments_{date.today()}.csv",
                ["Receipt", "Date", "Member", "Member no", "Area", "Amount", "Months", "Mode", "Reference",
                 "Collected by", "Status", "Settled"],
                [[r["receipt_no"], r["created_at"].astimezone(S.now_ist().tzinfo).strftime("%d-%m-%Y %I:%M %p"),
                  r["member"], r["member_no"], r["area"], r["amount"], r["months_text"], r["mode"], r["reference"],
                  r["collected_by"] or "", "Cancelled" if r["status"] == "REJECTED" else "Paid",
                  "Yes" if r["settlement_id"] or r["collector_role"] == "ADMIN" else "No"] for r in rows])


@app.get("/export/members.csv")
def export_members(request: Request, area: int = 0):
    rows = S.list_members(current_user(request), "", area or None, include_inactive=True)
    return _csv(f"members_{date.today()}.csv",
                ["Member no", "Name", "Father / husband", "Mobile", "Area", "Monthly fee", "Joined", "Paid through",
                 "Months due", "Amount due", "Active"],
                [[r["member_no"], r["name"], r["father_name"], r["mobile"], r["area"], r["monthly_fee"],
                  r["joined_on"].strftime("%d-%m-%Y"),
                  r["paid_through"].strftime("%b %Y") if r["paid_through"] else "", r["due_months"], r["due_amount"],
                  "Yes" if r["active"] else "No"] for r in rows])


# ---------------------------------------------------------------- the app
# On Vercel the files in public/ are served by its fast file network (CDN) before reaching Python;
# these routes only matter when running on a laptop.
PUBLIC = ROOT / "public"


@app.get("/sw.js")
def service_worker():
    return FileResponse(PUBLIC / "sw.js", media_type="application/javascript", headers={"Cache-Control": "no-cache"})


@app.get("/manifest.webmanifest")
def manifest():
    return FileResponse(PUBLIC / "manifest.webmanifest", media_type="application/manifest+json")


app.mount("/static", StaticFiles(directory=PUBLIC / "static", check_dir=False), name="static")


@app.get("/collector")
def collector_redirect():
    return RedirectResponse("/collector/")


@app.get("/collector/")
def collector_page():
    return FileResponse(PUBLIC / "collector" / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/collector/manifest.webmanifest")
def collector_manifest():
    return FileResponse(PUBLIC / "collector" / "manifest.webmanifest", media_type="application/manifest+json")


@app.post("/collector/receive")
def collector_receive():
    # Normally the installed app's service worker catches shared files; this is only a fallback.
    return RedirectResponse("/collector/?shared=0", status_code=303)


@app.get("/{path:path}")
def spa(path: str):
    page = PUBLIC / "index.html"
    if page.exists():
        return FileResponse(page, headers={"Cache-Control": "no-cache"})
    return RedirectResponse("/")
