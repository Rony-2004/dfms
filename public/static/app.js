/* DFMS Online – the whole app (plain JavaScript, no build step). */
"use strict";

// ------------------------------------------------------------------ helpers
const $ = (sel, root = document) => root.querySelector(sel);
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else if (k === "html") el.innerHTML = v; // only used with our own fixed icon strings
    else if (k === "value") el.value = v;
    else if (k === "checked") el.checked = !!v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat(9)) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

const money = n => "₹" + Number(n || 0).toLocaleString("en-IN");
const AVATAR_COLORS = [["#e0f2fe", "#0369a1"], ["#dcfce7", "#15803d"], ["#fef3c7", "#b45309"], ["#fce7f3", "#be185d"],
                       ["#ede9fe", "#6d28d9"], ["#ffedd5", "#c2410c"], ["#ccfbf1", "#0f766e"], ["#e0e7ff", "#4338ca"]];
const avatar = name => {
  let n = 0; for (const ch of name || "") n = (n * 31 + ch.charCodeAt(0)) >>> 0;
  const [bg, fg] = AVATAR_COLORS[n % AVATAR_COLORS.length];
  return h("div", { class: "avatar", style: `background:${bg};color:${fg}` }, initials(name));
};
const initials = name => (name || "?").split(" ").filter(Boolean).slice(0, 2).map(w => w[0].toUpperCase()).join("");
const istDate = iso => new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Kolkata" });
const istTime = iso => new Date(iso).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit", timeZone: "Asia/Kolkata" });
const istDay = iso => new Date(iso).toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
const monthName = iso => { const [y, m] = iso.split("-"); return `${MONTHS[+m - 1]} ${y}`; };
const today = () => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
const firstOfMonth = () => today().slice(0, 8) + "01";

const ICON = {
  home: '<path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
  users: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.5-3.5 3.2-5.5 6.5-5.5s6 2 6.5 5.5"/><circle cx="17" cy="9" r="2.5"/><path d="M16 14.6c2.9.2 4.9 2 5.4 5.4"/>',
  map: '<path d="M12 21s-7-6.2-7-11.5A7 7 0 0 1 19 9.5C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>',
  cash: '<rect x="2.5" y="6" width="19" height="12" rx="2"/><circle cx="12" cy="12" r="2.6"/><path d="M6 9.5v5M18 9.5v5"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13"/><circle cx="3.5" cy="6" r="1"/><circle cx="3.5" cy="12" r="1"/><circle cx="3.5" cy="18" r="1"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  down: '<path d="M12 4v12M6 11l6 6 6-6M4 20h16"/>',
  share: '<path d="M4 12v7a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-7M16 6l-4-4-4 4M12 2v13"/>',
  person: '<circle cx="12" cy="8" r="4"/><path d="M4 21c.8-4 4-6 8-6s7.2 2 8 6"/>',
};
const icon = (name, size = 22) =>
  h("span", { html: `<svg class="ico" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">${ICON[name]}</svg>` }).firstChild;

// Recently loaded data is reused for a short time, so switching tabs is instant.
// Any change (save, settle, delete…) clears it, so screens never show stale results after an action.
const cache = new Map();
const CACHE_MS = 20000;

async function api(method, url, data) {
  if (method === "GET") {
    const hit = cache.get(url);
    if (hit && Date.now() - hit.at < CACHE_MS) return hit.data;
  } else {
    cache.clear();
  }
  let resp;
  try {
    resp = await fetch(url, {
      method, credentials: "same-origin",
      headers: data ? { "Content-Type": "application/json" } : {},
      body: data ? JSON.stringify(data) : undefined,
    });
  } catch {
    throw new Error("No internet. Check the connection and try again.");
  }
  let out;
  try { out = await resp.json(); } catch { throw new Error("Server problem. Try again in a minute."); }
  if (out.login) {
    if (me) { me = null; document.querySelectorAll(".shade").forEach(s => s.remove()); showLogin(); } // session ended mid-use
    throw new Error(out.error);
  }
  if (!out.ok) throw new Error(out.error || "Something went wrong.");
  if (method === "GET") cache.set(url, { at: Date.now(), data: out.data });
  return out.data;
}
const GET = url => api("GET", url);
const POST = (url, d) => api("POST", url, d || {});
const PUT = (url, d) => api("PUT", url, d || {});

function toast(text, bad = false) {
  document.querySelectorAll(".toast").forEach(t => t.remove());
  const t = h("div", { class: "toast" + (bad ? " bad" : "") }, h("span", { class: "toast-ico" }, bad ? "!" : "✓"), h("span", null, text));
  document.body.append(t);
  setTimeout(() => { t.classList.add("out"); setTimeout(() => t.remove(), 250); }, bad ? 4500 : 2800);
}

function sheet(title, subtitle, ...content) {
  const close = () => shade.remove();
  const shade = h("div", { class: "shade", onclick: e => { if (e.target === shade) close(); } },
    h("div", { class: "sheet" },
      h("div", { class: "head" },
        h("div", { class: "grow" }, h("h2", { style: "margin:0" }, title), subtitle ? h("div", { class: "muted small" }, subtitle) : null),
        h("button", { class: "x", onclick: close, "aria-label": "Close" }, "×")),
      ...content));
  document.body.append(shade);
  shade.close = close;
  return shade;
}
document.addEventListener("keydown", e => {
  if (e.key === "Escape") { const all = document.querySelectorAll(".shade"); all.length && all[all.length - 1].remove(); }
});

/** Wrap a button action: disables it, shows errors in `errBox` (or a toast). */
function busy(btn, errBox, fn) {
  return async (...args) => {
    if (btn.disabled) return;
    const label = btn.textContent;
    btn.disabled = true;
    if (/^(Save|Yes|Sign in|Add|Cancel payment|Confirm|Assign)/.test(label)) btn.textContent = "Please wait…";
    if (errBox) errBox.classList.add("hidden");
    try { await fn(...args); }
    catch (e) {
      if (errBox) { errBox.textContent = e.message; errBox.classList.remove("hidden"); }
      else toast(e.message, true);
    } finally { btn.disabled = false; btn.textContent = label; }
  };
}

/** Replace an element's content, skipping empty (null/false) parts. */
const fill = (el, ...kids) => el.replaceChildren(...h("div", null, ...kids).childNodes);
const field = (label, input) => h("label", { class: "f" }, h("span", null, label), input);
const input = (attrs) => h("input", { class: "input", ...attrs });
const errorBox = () => h("div", { class: "error hidden" });
const spinner = () => h("div", { class: "spin" });

function seg(options, value, onChange, full = false) {
  const box = h("div", { class: "seg" + (full ? " full" : "") });
  for (const [val, text] of options) {
    box.append(h("button", { type: "button", class: val === value ? "on" : "", onclick: () => {
      box.querySelectorAll("button").forEach(b => b.classList.remove("on"));
      box.querySelector(`[data-v="${val}"]`).classList.add("on");
      onChange(val);
    }, "data-v": val }, text));
  }
  return box;
}

function duePill(m) {
  if (!m.active) return h("span", { class: "pill off" }, "Off");
  if (m.due_months > 0) return h("span", { class: "pill due" }, `${m.due_months} mo due · ${money(m.due_amount)}`);
  if (m.paid_through) return h("span", { class: "pill ok" }, "Paid till " + monthName(m.paid_through));
  return h("span", { class: "pill ok" }, "Up to date");
}
/** Paid by an area admin stays "Not settled" until the main admin marks the cash as received. */
const isSettled = p => !!p.settlement_id || p.collector_role === "ADMIN";
const payState = p => p.status === "REJECTED" ? ["bad", "Cancelled"] : isSettled(p) ? ["ok", "Settled"] : ["wait", "Not settled"];
const payPill = p => { const [c, t] = payState(p); return h("span", { class: "pill " + c }, t); };

// ------------------------------------------------------------------ app shell
let me = null;
const root = $("#root");

const ADMIN_NAV = [["home", "Home", "home"], ["members", "Members", "users"], ["areas", "Areas", "map"],
                   ["subadmins", "Area admins", "person"], ["settle", "Settle", "cash"]];


function nav() { return ADMIN_NAV; }
function page() {
  const name = location.hash.replace(/^#\/?/, "").split("?")[0];
  return nav().some(n => n[0] === name) || name === "settings" ? name : nav()[0][0];
}
function go(name) { location.hash = "#/" + name; }
window.addEventListener("hashchange", () => me && render());

function shell(content) {
  const current = page();
  const link = ([key, text, ic], cls) => h("a", { href: "#/" + key, class: key === current ? "on" : "" }, icon(ic), h("span", null, text));
  root.replaceChildren(h("div", { class: "app" },
    h("nav", { class: "side" },
      h("div", { class: "logo" }, h("div", null, me.org || "DFMS", h("small", null, me.is_admin ? "Main admin" : "Area admin"))),
      nav().map(n => link(n)),
      me.is_admin ? h("div", { style: "margin-top:auto" }, link(["settings", "Settings", "gear"])) : null,
      h("div", { class: "who", style: me.is_admin ? "margin-top:0" : "" }, me.name)),
    h("main", { class: "main" },
      h("header", { class: "appbar" }, h("div", { class: "badge" }, "₹"),
        h("div", { class: "grow" }, h("b", null, me.org || "DFMS"),
          h("div", { class: "small muted", style: "line-height:1.1" }, me.is_admin ? "Main admin" : "Area admin")),
        h("a", { class: "me", href: "#/settings", title: "Settings" }, initials(me.name))),
      content),
    h("nav", { class: "bottom" }, nav().map(n => link(n)))));
}

async function render() {
  const current = page();
  const box = h("div");
  shell(box);
  const slow = setTimeout(() => { if (!box.firstChild) box.append(spinner()); }, 150);
  const pages = { home: Home, members: Members, areas: Areas, subadmins: SubAdmins, settle: Settle, settings: Settings,
};
  try { box.replaceChildren(await pages[current]()); }
  catch (e) { box.replaceChildren(h("div", { class: "error" }, e.message)); }
  finally { clearTimeout(slow); }
}
const refresh = () => render();

// ------------------------------------------------------------------ sign in
async function start() {
  root.replaceChildren(h("div", { class: "auth" }, h("div", { class: "spin" })));
  try {
    me = await GET("/api/me");
  } catch {
    me = null;
  }
  if (!me) return showLogin();
  if (me.must_change) return showChangePassword(true);
  render();
  // Warm up the other screens in the background.
  const warm = ["/api/summary", "/api/members?all=1", "/api/areas", "/api/subadmins", "/api/sheets"];
  setTimeout(() => warm.forEach(u => GET(u).catch(() => {})), 400);
}

/** The big two-part sign-in layout: a colourful story panel + the form. */
function authLayout(card, org) {
  const feature = (ic, title, text) => h("div", { class: "feat" }, h("div", { class: "feat-ico" }, icon(ic, 20)),
    h("div", null, h("b", null, title), h("div", null, text)));
  return h("div", { class: "auth" },
    h("div", { class: "auth-art" },
      h("div", { class: "blob b1" }), h("div", { class: "blob b2" }), h("div", { class: "blob b3" }), h("div", { class: "grid-bg" }),
      h("div", { class: "art-inner" },
        h("div", { class: "logo-row" }, h("div", { class: "brand" }, "₹"), h("span", null, org || "DFMS")),
        h("h1", { class: "headline" }, "Collect fees.", h("br"), h("span", null, "Not headaches.")),
        h("p", { class: "lead" }, "Every member, every month, every rupee — live on every phone."),
        h("div", { class: "feats" },
          feature("users", "Area admins", "Tap a name, pick months, done."),
          feature("cash", "You stay in control", "Settle cash month by month."),
          feature("share", "WhatsApp receipts", "Sent in one tap.")),
        h("div", { class: "float-card fc1" }, h("div", { class: "fc-tick" }, "✓"),
          h("div", null, h("b", null, "₹1,500 received"), h("div", null, "Rahim · Sep – Nov"))),
        h("div", { class: "float-card fc2" }, h("div", { class: "fc-bars" }, h("i"), h("i"), h("i"), h("i"), h("i")),
          h("div", null, h("b", null, "This month"), h("div", null, "+24% vs last"))))),
    h("div", { class: "auth-panel" }, h("div", { class: "auth-card" }, card),
      h("div", { class: "auth-foot" }, "🔒 Secure sign-in · Works on any phone")));
}

/** Password box with a show / hide eye. */
function passwordInput(attrs) {
  const box = input({ type: "password", ...attrs });
  const eye = h("button", { type: "button", class: "eye", "aria-label": "Show password", onclick: () => {
    const show = box.type === "password";
    box.type = show ? "text" : "password";
    eye.textContent = show ? "Hide" : "Show";
  } }, "Show");
  const wrap = h("div", { class: "pw" }, box, eye);
  wrap.input = box;
  return wrap;
}

async function showLogin() {
  let status = { setup_needed: false, org: "DFMS" };
  try { status = await GET("/api/status"); } catch (e) { /* offline: still show the form */ }
  const err = errorBox();
  const card = h("div");
  if (status.setup_needed) {
    const name = input({ placeholder: "Your name" }), user = input({ placeholder: "e.g. admin", autocapitalize: "off" }),
      pass = input({ type: "password", placeholder: "At least 6 characters" });
    const btn = h("button", { class: "btn primary big" }, "Create main admin");
    btn.onclick = busy(btn, err, async () => {
      await POST("/api/setup", { name: name.value, username: user.value, password: pass.value });
      start();
    });
    card.append(h("div", { class: "hello" }, "👋 Welcome"), h("h2", { class: "auth-title" }, "Set up your account"),
      h("p", { class: "muted" }, "First time here. Create the main admin login."),
      err, field("Your name", name), field("Username", user), field("Password", pass), btn);
  } else {
    const user = input({ placeholder: "Your username", autocapitalize: "off", autocomplete: "username" }),
      pw = passwordInput({ placeholder: "Your password", autocomplete: "current-password" });
    const btn = h("button", { class: "btn primary big glow", type: "submit" }, "Sign in  →");
    const signIn = busy(btn, err, async () => {
      await POST("/api/login", { username: user.value, password: pw.input.value });
      start();
    });
    const form = h("form", { onsubmit: e => { e.preventDefault(); signIn(); } },
      err, field("Username", user), field("Password", pw), btn);
    card.append(h("div", { class: "hello" }, "👋 Welcome back"), h("h2", { class: "auth-title" }, "Sign in to " + status.org),
      h("p", { class: "muted" }, "For the main admin. Area admins use the ", h("a", { href: "/collector/" }, "Collector app"), "."), form,
      h("p", { class: "small muted center", style: "margin:16px 0 0" }, "Forgot password? Ask your main admin to reset it."));
    setTimeout(() => user.focus(), 50);
  }
  root.replaceChildren(authLayout(card, status.org));
}

function passwordForm(onDone, forced) {
  const err = errorBox();
  const old = input({ type: "password", autocomplete: "current-password" }),
    nw = input({ type: "password", autocomplete: "new-password", placeholder: "At least 6 characters" }),
    again = input({ type: "password", autocomplete: "new-password" });
  const btn = h("button", { class: "btn primary " + (forced ? "big" : "") }, "Save new password");
  btn.onclick = busy(btn, err, async () => {
    if (nw.value !== again.value) throw new Error("The two new passwords are not the same.");
    await POST("/api/password", { old: old.value, new: nw.value });
    toast("Password changed");
    onDone();
  });
  return h("div", null, err, field(forced ? "Password you were given" : "Current password", old),
    field("New password", nw), field("New password again", again), btn);
}

function showChangePassword(forced) {
  root.replaceChildren(authLayout(h("div", null,
    h("div", { class: "hello" }, "🔑 One last step"), h("h2", { class: "auth-title" }, "Choose your password"),
    h("p", { class: "muted" }, "For safety, set your own password before you start."),
    passwordForm(start, true),
    h("p", { class: "center small" }, h("a", { href: "#", onclick: async e => { e.preventDefault(); await POST("/api/logout"); start(); } }, "Sign out"))), me?.org));
}

// ------------------------------------------------------------------ payment flow (both roles)
/** The months a new payment would cover, oldest first (first `count` not yet covered). */
function openMonths(m, count) {
  const covered = new Set(m.months.map(x => String(x.month).slice(0, 7)));
  const cur = today().slice(0, 7);
  let [y, mo] = m.joined_on.slice(0, 7).split("-").map(Number);
  const out = [];
  while (out.length < count && y < 2200) {
    const ym = `${y}-${String(mo).padStart(2, "0")}`;
    if (!covered.has(ym)) out.push({ ym, y, mo, due: ym <= cur });
    if (++mo > 12) { mo = 1; y++; }
  }
  return out;
}

function personHead(m, s, sub) {
  return h("div", { class: "head" }, avatar(m.name),
    h("div", { class: "grow" }, h("h2", { style: "margin:0" }, m.name), h("div", { class: "muted small" }, sub)),
    h("button", { class: "x", onclick: s.close, "aria-label": "Close" }, "×"));
}

async function paySheet(memberId, after) {
  const s = sheet("Take payment", null, spinner());
  const body = s.querySelector(".sheet");
  let m;
  try { m = await GET("/api/members/" + memberId); }
  catch (e) { s.close(); return toast(e.message, true); }
  const head = personHead(m, s, `${m.member_no} · ${m.area} · ${money(m.monthly_fee)}/month`);
  const tiles = openMonths(m, me.is_admin ? m.due_months + 12 : m.due_months);

  if (!tiles.length) {
    return fill(body, head, h("div", { class: "all-paid" },
      h("div", { class: "tick" }, "✓"), h("h2", null, "All paid"),
      h("p", { class: "muted" }, m.paid_through ? `Paid till ${monthName(m.paid_through)}. Nothing to collect now.` : "Nothing to collect now."),
      h("p", { class: "small muted" }, "Advance payments are taken by the main admin.")),
      h("button", { class: "btn ghost big", onclick: s.close }, "Close"));
  }

  let count = Math.min(tiles.length, Math.max(1, m.due_months)), mode = "CASH", timer = null;
  const amount = h("div", { class: "pay-amount money" }), covers = h("div", { class: "small muted" });
  const picked = h("span", { class: "muted small" });
  const ref = input({ placeholder: "UPI / transaction number" });
  const refBox = h("div", { class: "hidden" }, field("Transaction number", ref));
  const err = errorBox();
  const save = h("button", { class: "btn primary big" });
  const grid = h("div", { class: "mgrid" }, tiles.map((t, i) => h("button", { type: "button", class: "mtile " + (t.due ? "due" : "adv"),
      onclick: () => setCount(i + 1 === count && i > 0 ? i : i + 1) },
    h("b", null, MONTHS[t.mo - 1]), h("span", null, t.y), h("i", null, t.due ? "Due" : "Advance"))));

  const setCount = n => {
    count = n;
    grid.querySelectorAll(".mtile").forEach((b, i) => b.classList.toggle("on", i < count));
    picked.textContent = plural(count, "month");
    const first = tiles[0], last = tiles[count - 1];
    const label = t => `${MONTHS[t.mo - 1]} ${t.y}`;
    covers.textContent = count === 1 ? label(first) : `${label(first)} – ${label(last)}`;
    const guess = count * m.monthly_fee;
    amount.textContent = money(guess);
    save.textContent = `Save ${money(guess)}`;
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const want = count;
      try {
        const q = await GET(`/api/members/${memberId}/quote?months=${want}`);
        if (want !== count) return;
        amount.textContent = money(q.amount); covers.textContent = q.text; save.textContent = `Save ${money(q.amount)}`;
      } catch (e) { if (want === count) { err.textContent = e.message; err.classList.remove("hidden"); } }
    }, 150);
  };

  save.onclick = busy(save, err, async () => {
    const r = await POST("/api/payments", { member_id: memberId, months: count, mode, reference: ref.value });
    s.close();
    receiptSheet(r);
    after && after();
  });

  const dueCount = tiles.filter(t => t.due).length;
  fill(body, head,
    h("div", { class: "pay-status " + (m.due_months ? "due" : "ok") },
      m.due_months ? `${plural(m.due_months, "month")} due · ${money(m.due_amount)}`
                   : `Paid till ${monthName(m.paid_through)} · taking advance`),
    h("div", { class: "row", style: "margin:16px 0 8px" }, h("b", { class: "grow" }, "Which months?"), picked,
      dueCount > 1 ? h("button", { class: "link", onclick: () => setCount(dueCount) }, "All due") : null),
    grid,
    h("div", { class: "pay-sum" }, h("div", null, h("div", { class: "small muted" }, "Total"), amount), covers),
    h("div", { style: "margin:14px 0 12px" }, seg([["CASH", "Cash"], ["ONLINE", "Online / UPI"]], mode, v => {
      mode = v; refBox.classList.toggle("hidden", v !== "ONLINE");
    }, true)),
    refBox, err, save,
    me.is_admin ? null : h("p", { class: "small muted center", style: "margin:10px 0 0" }, "Saved as paid at once. Hand the cash to the main admin."));
  setCount(count);
}

function receiptText(r) {
  return [`*${r.org_name}*`, `Receipt: ${r.receipt_no}`, `Member: ${r.member} (${r.member_no})`,
    `Paid: ${money(r.amount)} (${r.mode === "CASH" ? "Cash" : "Online"})`, `For: ${r.months_text}`,
    `Date: ${istDate(r.created_at)} ${istTime(r.created_at)}`, r.receipt_note || ""].filter(Boolean).join("\n");
}

function receiptSheet(r, after) {
  const wa = r.mobile ? `https://wa.me/91${r.mobile}?text=${encodeURIComponent(receiptText(r))}`
                      : `https://wa.me/?text=${encodeURIComponent(receiptText(r))}`;
  const line = (a, b) => h("div", { class: "line" }, h("span", { class: "muted" }, a), h("b", null, b));
  const cancelled = r.status === "REJECTED";
  const done = () => { s.close(); after ? after() : refresh(); };
  const s = sheet(cancelled ? "Cancelled payment" : "Receipt", r.receipt_no,
    h("div", { class: "rc-top" + (cancelled ? " bad" : "") },
      h("div", { class: "tick" + (cancelled ? " bad" : "") }, cancelled ? "×" : "✓"),
      h("div", { class: "rc-amount money" }, money(r.amount)),
      h("div", { class: "muted" }, cancelled ? "Cancelled: " + r.reject_reason : `Paid for ${r.months_text}`)),
    h("div", { class: "receipt" },
      line("Member", `${r.member} (${r.member_no})`), line("Area", r.area),
      line("Paid by", r.mode === "CASH" ? "Cash" : "Online · " + (r.reference || "")),
      line("Date", `${istDate(r.created_at)}, ${istTime(r.created_at)}`),
      line("Collected by", (r.collected_by_name || "—") + (r.collector_role === "ADMIN" ? " (main admin)" : "")),
      line("Status", payState(r)[1])),
    cancelled ? null : h("div", { class: "row", style: "margin-top:14px" },
      h("a", { class: "btn wa grow", href: wa, target: "_blank", rel: "noopener" }, icon("share", 18), "Send on WhatsApp"),
      h("button", { class: "btn ghost", onclick: () => window.print() }, "Print")),
    me.is_admin && !cancelled ? h("div", { class: "row", style: "margin-top:10px" },
      h("button", { class: "btn ghost grow", onclick: () => editPaymentSheet(r, done) }, "Edit"),
      !r.settlement_id ? h("button", { class: "btn danger grow", onclick: () => rejectSheet(r, done) }, "Cancel payment") : null) : null);
  return s;
}

function editPaymentSheet(r, after) {
  let mode = r.mode;
  const err = errorBox();
  const ref = input({ value: r.reference || "", placeholder: "UPI / transaction number" });
  const refBox = h("div", { class: mode === "ONLINE" ? "" : "hidden" }, field("Transaction number", ref));
  const day = input({ type: "date", value: istDay(r.created_at), max: today(), disabled: !!r.settlement_id });
  const btn = h("button", { class: "btn primary big" }, "Save changes");
  const s = sheet("Edit payment", `${r.member} · ${money(r.amount)} · ${r.months_text}`,
    h("div", { style: "margin-bottom:14px" }, seg([["CASH", "Cash"], ["ONLINE", "Online / UPI"]], mode, v => {
      mode = v; refBox.classList.toggle("hidden", v !== "ONLINE");
    }, true)),
    refBox, field("Date received", day),
    r.settlement_id ? h("p", { class: "small muted", style: "margin-top:-6px" }, "Already settled, so the date stays the same.") : null,
    h("p", { class: "small muted" }, "To change the months or amount, cancel this payment and take it again."),
    err, btn);
  btn.onclick = busy(btn, err, async () => {
    await PUT(`/api/payments/${r.id}`, { mode, reference: ref.value, paid_on: day.value });
    toast("Payment updated"); s.close(); after && after();
  });
}

function rejectSheet(p, after) {
  const err = errorBox();
  const reason = h("textarea", { class: "input", rows: 2, placeholder: "e.g. Wrong member chosen" });
  const btn = h("button", { class: "btn danger big" }, "Cancel payment");
  const s = sheet("Cancel this payment?", `${p.member} · ${money(p.amount)} · ${p.receipt_no}`,
    h("p", { class: "muted" }, "The months of this payment will become unpaid again."),
    err, field("Reason", reason), btn);
  btn.onclick = busy(btn, err, async () => {
    await POST(`/api/payments/${p.id}/reject`, { reason: reason.value });
    toast("Payment cancelled");
    s.close();
    after && after();
  });
}

async function openReceipt(id, after) {
  try { receiptSheet(await GET("/api/payments/" + id), after); } catch (e) { toast(e.message, true); }
}

function paymentItem(p, withArea = true, checkbox = null) {
  return h("div", { class: "item", onclick: e => { if (e.target.tagName !== "INPUT") openReceipt(p.id, refresh); } },
    checkbox,
    h("div", { class: "grow" },
      h("div", { class: "t" }, p.member),
      h("div", { class: "s" }, [p.months_text, withArea ? p.area : null,
        p.collected_by ? "by " + (p.collector_role === "ADMIN" && !me.is_admin ? "main admin" : p.collected_by) : null,
        istTime(p.created_at)].filter(Boolean).join(" · ")),
      p.status === "REJECTED" && p.reject_reason ? h("div", { class: "s", style: "color:var(--bad)" }, p.reject_reason) : null),
    h("div", { style: "text-align:right" }, h("div", { class: "money" }, money(p.amount)),
      !me.is_admin && p.collector_role === "ADMIN" && p.status !== "REJECTED" ? h("span", { class: "pill admin" }, "Main admin") : payPill(p)));
}

// ------------------------------------------------------------------ main admin pages
async function Home() {
  const s = await GET("/api/summary");
  const max = Math.max(1, ...s.chart.map(c => c.total));
  return h("div", null,
    h("div", { class: "top" }, h("div", { class: "grow" }, h("h1", null, "Hello, " + me.name.split(" ")[0]),
      h("div", { class: "muted" }, new Date().toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long", timeZone: "Asia/Kolkata" }))),
      h("a", { class: "btn ghost small", href: "#/settings" }, icon("gear", 16), "Settings")),
    h("div", { class: "stats" },
      h("div", { class: "stat hero" }, h("div", { class: "label" }, h("span", { class: "s-ico" }, icon("cash")), "Today"), h("div", { class: "value" }, money(s.today)),
        h("div", { class: "sub" }, `${s.today_people} people paid`)),
      h("div", { class: "stat" }, h("div", { class: "label" }, h("span", { class: "s-ico" }, icon("list")), "This month"), h("div", { class: "value" }, money(s.month)),
        h("div", { class: "sub" }, `${s.month_receipts} payments · expected ${money(s.expected)}`)),
      h("div", { class: "stat click" + (s.to_settle ? " alert" : ""), onclick: () => go("settle") },
        h("div", { class: "label" }, h("span", { class: "s-ico" }, icon("person")), "With area admins"), h("div", { class: "value" }, money(s.to_settle)),
        h("div", { class: "sub" }, s.to_settle ? `${s.to_settle_count} payments · tap to settle` : "All settled ✓")),
      h("div", { class: "stat click", onclick: () => { sessionStorage.memberFilter = "due"; go("members"); } },
        h("div", { class: "label" }, h("span", { class: "s-ico" }, icon("users")), "Not paid yet"), h("div", { class: "value" }, s.due_members),
        h("div", { class: "sub" }, `of ${s.members} members · ${money(s.due_amount)} due`))),
    h("div", { class: "card" }, h("h2", null, "Last 6 months"),
      h("div", { class: "bars" }, s.chart.map((c, i) => h("div", { class: "b" + (i === s.chart.length - 1 ? " now" : "") },
        h("span", { class: "v" }, c.total ? money(c.total) : ""),
        h("i", { style: `height:${Math.round(c.total / max * 100)}%` }), c.label)))),
    s.top_due.length ? h("div", null, h("div", { class: "group-title" }, "Most due"),
      h("div", { class: "list" }, s.top_due.map(m => h("div", { class: "item", onclick: () => memberSheet(m.id) },
        avatar(m.name),
        h("div", { class: "grow" }, h("div", { class: "t" }, m.name), h("div", { class: "s" }, m.area)),
        duePill(m))))) : null);
}

const whoTag = m => m.collector_name ? h("span", { class: "who-tag" }, "→ " + m.collector_name)
                                     : h("span", { class: "who-tag none" }, "Not given");

async function Members() {
  const [members, areas, subs] = await Promise.all([GET("/api/members?all=1"), GET("/api/areas"), GET("/api/subadmins")]);
  let filter = sessionStorage.memberFilter || "active", q = "", area = "", who = "", rows = [];
  delete sessionStorage.memberFilter;
  const picked = new Set();
  const list = h("div", { class: "list" });
  const count = h("span", { class: "muted small" });
  const allBox = h("input", { type: "checkbox", class: "cb", title: "Select all shown", onchange: e => {
    rows.forEach(m => e.target.checked ? picked.add(m.id) : picked.delete(m.id)); draw();
  } });
  const target = h("select", { class: "input" }, h("option", { value: "" }, "Give to…"),
    subs.filter(u => u.active).map(u => h("option", { value: u.id }, u.name)),
    h("option", { value: "0" }, "Nobody (remove)"));
  const assignBtn = h("button", { class: "btn primary" }, "Assign");
  const selCount = h("b");
  const bar = h("div", { class: "selbar hidden" }, selCount, target, assignBtn,
    h("button", { class: "link", onclick: () => { picked.clear(); draw(); } }, "Clear"));
  assignBtn.onclick = busy(assignBtn, null, async () => {
    if (!target.value) throw new Error(subs.length ? "Choose an area admin first." : "Add an area admin first (Area admins page).");
    const r = await POST("/api/members/assign", { member_ids: [...picked], user_id: +target.value });
    toast(+target.value ? `${plural(r.count, "member")} given to ${target.selectedOptions[0].text}` : "Removed");
    refresh();
  });
  const draw = () => {
    const words = q.toLowerCase();
    rows = members.filter(m =>
      (filter === "off" ? !m.active : m.active) && (filter !== "due" || m.due_months > 0) &&
      (!area || m.area_id === +area) &&
      (!who || (who === "none" ? !m.collector_id : m.collector_id === +who)) &&
      (!words || m.name.toLowerCase().includes(words) || (m.mobile || "").includes(words) || (m.member_no || "").toLowerCase().includes(words)));
    count.textContent = `${rows.length} shown`;
    allBox.checked = rows.length > 0 && rows.every(m => picked.has(m.id));
    selCount.textContent = `${picked.size} selected`;
    bar.classList.toggle("hidden", !picked.size);
    list.replaceChildren(...(rows.length ? rows.map(m => h("div", { class: "item" + (picked.has(m.id) ? " picked" : ""), onclick: () => memberSheet(m.id) },
      h("label", { class: "cb-hit", onclick: e => e.stopPropagation() },
        h("input", { type: "checkbox", class: "cb", checked: picked.has(m.id), "aria-label": "Select " + m.name,
          onchange: e => { e.target.checked ? picked.add(m.id) : picked.delete(m.id); draw(); } })),
      avatar(m.name),
      h("div", { class: "grow" }, h("div", { class: "t" }, m.name),
        h("div", { class: "s" }, [m.area, money(m.monthly_fee) + "/mo"].join(" · "),
          h("span", { class: "wide-inline" }, " · ", whoTag(m))),
        h("div", { class: "narrow-only", style: "margin-top:4px" }, duePill(m), " ", whoTag(m))),
      h("span", { class: "wide-only" }, duePill(m)), tickBtn(m))) : [h("div", { class: "empty" }, members.length ? "No one found." : "No members yet. Tap “Add member”.")]));
  };
  draw();
  return h("div", null,
    h("div", { class: "top" }, h("h1", { class: "grow" }, "Members"),
      h("a", { class: "btn ghost small", href: "/export/members.csv" }, icon("down", 16), "Excel"),
      h("button", { class: "btn primary", onclick: () => memberForm(null, areas) }, icon("plus", 18), "Add member")),
    h("div", { class: "row wrap", style: "margin-bottom:10px" },
      h("div", { class: "search", style: "min-width:200px" }, icon("search", 18),
        input({ type: "search", placeholder: "Search name, mobile or number", oninput: e => { q = e.target.value; draw(); } })),
      h("select", { class: "input", style: "width:auto", onchange: e => { area = e.target.value; draw(); } },
        h("option", { value: "" }, "All areas"), areas.map(a => h("option", { value: a.id }, a.name))),
      h("select", { class: "input", style: "width:auto", onchange: e => { who = e.target.value; draw(); } },
        h("option", { value: "" }, "All area admins"), subs.map(u => h("option", { value: u.id }, u.name)),
        h("option", { value: "none" }, "Not given"))),
    h("div", { class: "row wrap", style: "margin-bottom:12px" },
      h("label", { class: "check sel-all" }, allBox, "All"),
      seg([["active", "Active"], ["due", "Not paid"], ["off", "Turned off"]], filter, v => { filter = v; draw(); }), count),
    list, bar);
}

async function memberSheet(id) {
  const s = sheet("Member", null, spinner());
  const body = s.querySelector(".sheet");
  let m;
  try { m = await GET("/api/members/" + id); } catch (e) { s.close(); return toast(e.message, true); }
  const line = (a, b) => b ? h("div", { class: "row", style: "padding:6px 0;border-bottom:1px solid #f2f4f7" },
    h("span", { class: "muted", style: "width:120px" }, a), h("span", { class: "grow" }, b)) : null;
  fill(body, 
    h("div", { class: "head" }, avatar(m.name),
      h("div", { class: "grow" }, h("h2", { style: "margin:0" }, m.name), h("div", { class: "muted small" }, `${m.member_no} · ${m.area}`)),
      h("button", { class: "x", onclick: s.close }, "×")),
    h("div", { style: "margin-bottom:12px" }, duePill(m)),
    m.active && (m.due_months || me.is_admin) ? h("button", { class: "btn primary big", style: "margin-bottom:14px",
      onclick: () => { s.close(); paySheet(m.id, refresh); } }, m.due_months ? `Collect ${money(m.due_amount)}` : "Take advance") : null,
    line("Father / husband", m.father_name), line("Mobile", m.mobile), line("Monthly fee", money(m.monthly_fee)),
    line("Joined", istDate(m.joined_on)), line("Address", m.address), line("Notes", m.notes),
    h("div", { class: "group-title" }, "Payments"),
    m.payments.length ? h("div", { class: "list", style: "box-shadow:none;border:1px solid var(--line)" },
      m.payments.map(p => h("div", { class: "item", onclick: () => openReceipt(p.id, () => { s.close(); refresh(); }) },
        h("div", { class: "grow" }, h("div", { class: "t" }, p.months_text),
          h("div", { class: "s" }, `${istDate(p.created_at)} · by ${p.collected_by || "—"}${p.collector_role === "ADMIN" ? " (main admin)" : ""}`)),
        h("div", { style: "text-align:right" }, h("div", { class: "money" }, money(p.amount)), payPill(p)))))
      : h("p", { class: "muted" }, "No payments yet."),
    !me.is_admin ? null : h("div", { class: "row", style: "margin-top:14px" },
      h("button", { class: "btn grow", onclick: async () => { s.close(); memberForm(m, await GET("/api/areas")); } }, "Edit"),
      h("button", { class: "btn ghost grow", onclick: async () => {
        await POST(`/api/members/${m.id}/active`, { active: !m.active });
        toast(m.active ? "Member turned off" : "Member turned on"); s.close(); refresh();
      } }, m.active ? "Turn off" : "Turn on")));
}

function memberForm(m, areas) {
  const err = errorBox();
  const f = {
    name: input({ value: m?.name || "" }), father_name: input({ value: m?.father_name || "" }),
    mobile: input({ value: m?.mobile || "", inputmode: "numeric", placeholder: "10 digits" }),
    area_id: h("select", { class: "input" }, h("option", { value: "" }, "Choose area"),
      areas.filter(a => a.active || a.id === m?.area_id).map(a => h("option", { value: a.id }, a.name))),
    monthly_fee: input({ value: m?.monthly_fee || "", inputmode: "numeric", placeholder: "e.g. 300" }),
    joined_on: input({ type: "date", value: m ? m.joined_on : today() }),
    address: input({ value: m?.address || "" }), notes: input({ value: m?.notes || "" }),
  };
  if (m) f.area_id.value = m.area_id;
  else if (areas.length === 1) f.area_id.value = areas[0].id;
  const btn = h("button", { class: "btn primary big" }, m ? "Save changes" : "Add member");
  const s = sheet(m ? "Edit member" : "Add member", m ? m.member_no : null, err,
    field("Full name", f.name), field("Father / husband name", f.father_name),
    h("div", { class: "grid2" }, field("Mobile", f.mobile), field("Area", f.area_id)),
    h("div", { class: "grid2" }, field("Monthly fee (₹)", f.monthly_fee), field("Joined on", f.joined_on)),
    m ? h("p", { class: "small muted", style: "margin-top:-6px" }, "If you change the fee, it applies from this month. Old months keep the old fee.") : null,
    field("Address", f.address), field("Notes", f.notes), btn);
  btn.onclick = busy(btn, err, async () => {
    const data = Object.fromEntries(Object.entries(f).map(([k, el]) => [k, el.value]));
    if (m) await PUT("/api/members/" + m.id, data); else await POST("/api/members", data);
    toast(m ? "Saved" : "Member added");
    s.close(); refresh();
  });
  if (!areas.length) err.textContent = "Add an area first (Areas page).", err.classList.remove("hidden");
}

async function Areas() {
  const areas = await GET("/api/areas");
  return h("div", null,
    h("div", { class: "top" }, h("h1", { class: "grow" }, "Areas"),
      h("button", { class: "btn primary", onclick: () => areaForm(null) }, icon("plus", 18), "Add area")),
    h("p", { class: "muted small", style: "margin-top:-8px" }, "To give members to an area admin, tick them on the Members page."),
    h("div", { class: "list" }, areas.length ? areas.map(a => h("div", { class: "item", onclick: () => areaForm(a) },
      h("div", { class: "avatar" }, icon("map", 20)),
      h("div", { class: "grow" },
        h("div", { class: "t" }, a.name, a.active ? "" : " (off)"),
        h("div", { class: "s" }, plural(a.members, "member"))),
      h("div", { style: "text-align:right" }, h("div", { class: "money" }, money(a.this_month)),
        h("div", { class: "small muted" }, "this month"))))
      : [h("div", { class: "empty" }, "No areas yet. Tap “Add area”.")]));
}

function areaForm(a) {
  const err = errorBox();
  const name = input({ value: a?.name || "", placeholder: "e.g. Park Circus" });
  let active = a ? a.active : true;
  const btn = h("button", { class: "btn primary big" }, a ? "Save" : "Add area");
  const s = sheet(a ? "Edit area" : "Add area", null, err, field("Area name", name),
    a ? h("label", { class: "check", style: "margin-bottom:14px" }, h("input", { type: "checkbox", checked: !active, onchange: e => active = !e.target.checked }), "Turn this area off") : null,
    btn);
  btn.onclick = busy(btn, err, async () => {
    const data = { name: name.value, active };
    if (a) await PUT("/api/areas/" + a.id, data); else await POST("/api/areas", data);
    toast(a ? "Saved" : "Area added"); s.close(); refresh();
  });
  setTimeout(() => name.focus(), 50);
}

function loginShare(name, username, password, mobile) {
  const text = `Hello ${name}, your DFMS login:\nWebsite: ${location.origin}\nUsername: ${username}\nPassword: ${password}\nOpen the website, sign in and choose your own password. Tip: use "Add to Home screen" to install the app.`;
  const digits = (mobile || "").replace(/\D/g, "").slice(-10);
  sheet("Login ready", "Send these details to " + name,
    h("div", { class: "receipt", style: "white-space:pre-wrap" }, text),
    h("div", { class: "row", style: "margin-top:14px" },
      h("a", { class: "btn primary grow", target: "_blank", rel: "noopener",
        href: `https://wa.me/${digits.length === 10 ? "91" + digits : ""}?text=${encodeURIComponent(text)}` }, icon("share", 18), "Send on WhatsApp"),
      h("button", { class: "btn ghost", onclick: () => navigator.clipboard?.writeText(text).then(() => toast("Copied")) }, "Copy")));
}

// ---- sub admins
const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
/** Right side of a member row: Collect when due; once paid only the main admin can take advance. */
const tickBtn = m => {
  if (!m.active) return null;
  const open = e => { e.stopPropagation(); paySheet(m.id, refresh); };
  if (m.due_months) return h("button", { class: "btn primary small row-act", onclick: open }, "Collect");
  if (me.is_admin) return h("button", { class: "btn ghost small row-act", onclick: open, title: "Take advance" }, "+ Advance");
  return h("span", { class: "paid-mark", title: "Paid for this month" }, "✓");
};

const areaChips = u => plural(u.members ?? 0, "member");

const collectorLink = () => location.origin + "/collector/";

async function SubAdmins() {
  const [subs, sheets] = await Promise.all([GET("/api/subadmins"), GET("/api/sheets")]);
  const step = (n, t, d) => h("div", { class: "step" }, h("span", null, n), h("div", null, h("b", null, t), h("div", { class: "small muted" }, d)));
  const linkText = `DFMS Collector app (works without internet): ${collectorLink()}\nOpen it once with internet, then tap "Install".`;
  return h("div", null,
    h("div", { class: "top" }, h("h1", { class: "grow" }, "Area admins"),
      h("button", { class: "btn ghost", onclick: uploadSheet }, icon("down", 18), "Upload sheet"),
      h("button", { class: "btn primary", onclick: () => subAdminForm(null) }, icon("plus", 18), "Add")),
    h("div", { class: "steps" },
      step(1, "Give members", "Tick members on Members → Assign"),
      step(2, "Send sheet", "Tap “Send sheet”, share on WhatsApp"),
      step(3, "They mark it", "Paid / Unpaid in the Collector app"),
      step(4, "Upload", "Upload their sheet → Confirm")),
    subs.length ? h("div", { class: "cards" }, subs.map(u => {
      const ls = u.last_sheet;
      const sheetLine = !ls ? "No sheet sent yet" : ls.imported_at
        ? `${ymLabel(ls.month.slice(0, 7))} sheet uploaded · ${ls.paid_count} paid · ${money(ls.paid_amount)}`
        : `${ymLabel(ls.month.slice(0, 7))} sheet sent ${istDate(ls.made_at)} · waiting`;
      const send = h("button", { class: "btn primary grow" }, icon("share", 17), "Send sheet");
      send.onclick = busy(send, null, () => sendSheet(u));
      return h("div", { class: "card admin-card" + (u.active ? "" : " off") },
        h("div", { class: "row" }, avatar(u.name),
          h("div", { class: "grow" }, h("b", null, u.name, u.active ? "" : " (blocked)"),
            h("div", { class: "small muted" }, [u.mobile, plural(u.members, "member")].filter(Boolean).join(" · "))),
          u.to_settle ? h("span", { class: "pill wait" }, money(u.to_settle) + " to settle") : null),
        h("div", { class: "sheet-line" + (ls && !ls.imported_at ? " waiting" : "") }, sheetLine),
        h("div", { class: "row", style: "margin-top:12px" }, send,
          h("button", { class: "btn ghost", onclick: () => subAdminForm(u) }, "Edit")));
    })) : h("div", { class: "list" }, h("div", { class: "empty" }, "No area admins yet. Tap “Add”.")),
    h("div", { class: "card row wrap" }, h("div", { class: "grow", style: "min-width:220px" }, h("b", null, "Collector app for area admins"),
        h("div", { class: "small muted" }, collectorLink() + " · works without internet")),
      h("a", { class: "btn ghost", target: "_blank", rel: "noopener", href: "https://wa.me/?text=" + encodeURIComponent(linkText) }, icon("share", 17), "Send link"),
      h("a", { class: "btn ghost", href: "/collector/", target: "_blank" }, "Open")),
    sheets.length ? h("div", null, h("div", { class: "group-title" }, "Recent sheets"),
      h("div", { class: "list" }, sheets.map(sh => h("div", { class: "item", style: "cursor:default" },
        h("div", { class: "grow" }, h("div", { class: "t" }, `${sh.collector} · ${ymLabel(sh.month.slice(0, 7))}`),
          h("div", { class: "s" }, `Sheet ${sh.id} · ${plural(sh.rows, "member")} · sent ${istDate(sh.made_at)}`)),
        sh.imported_at ? h("div", { style: "text-align:right" }, h("div", { class: "money" }, money(sh.paid_amount)),
            h("span", { class: "pill ok" }, `Uploaded · ${sh.paid_count} paid`))
          : h("span", { class: "pill due" }, "Waiting"))))) : null);
}

/** Make this month's sheet for an area admin and hand it to WhatsApp (or download it). */
async function sendSheet(u) {
  const resp = await fetch(`/api/subadmins/${u.id}/sheet`, { method: "POST", credentials: "same-origin" });
  if (!resp.ok) {
    let msg = "Could not make the sheet.";
    try { msg = (await resp.json()).error || msg; } catch { /* keep default */ }
    throw new Error(msg);
  }
  cache.clear();
  const name = decodeURIComponent(resp.headers.get("X-Filename") || "DFMS sheet.csv");
  const file = new File([await resp.blob()], name, { type: "text/csv" });
  const url = URL.createObjectURL(file);
  const msg = `Hello ${u.name}, here is your DFMS sheet. Open it in the Collector app (${collectorLink()}), mark Paid / Unpaid, then send it back to me.`;
  const canShare = !!(navigator.canShare && navigator.canShare({ files: [file] }));
  const digits = (u.mobile || "").replace(/\D/g, "").slice(-10);
  const s = sheet("Sheet ready", name,
    h("div", { class: "rc-top" }, h("div", { class: "tick" }, "✓"),
      h("p", { class: "muted", style: "margin:0" }, `Send this file to ${u.name} on WhatsApp. They open it in the Collector app.`)),
    canShare ? h("button", { class: "btn wa big", style: "margin-bottom:8px", onclick: () => navigator.share({ files: [file], text: msg }).catch(() => {}) },
      icon("share", 18), "Share file (WhatsApp)") : null,
    h("a", { class: "btn " + (canShare ? "ghost" : "primary") + " big", href: url, download: name, style: "margin-bottom:8px" }, icon("down", 18), "Download file"),
    canShare ? null : h("a", { class: "btn wa big", target: "_blank", rel: "noopener",
      href: `https://wa.me/${digits.length === 10 ? "91" + digits : ""}?text=${encodeURIComponent(msg)}` }, icon("share", 18), "Open WhatsApp chat"),
    canShare ? null : h("p", { class: "small muted center" }, "Download the file, then attach it in the WhatsApp chat."));
  s.addEventListener("click", e => { if (e.target === s) refresh(); });
  s.querySelector(".x").addEventListener("click", () => refresh());
}

function uploadSheet() {
  const pick = h("input", { type: "file", accept: ".csv,text/csv,text/comma-separated-values,text/plain", style: "display:none" });
  pick.onchange = async () => {
    const f = pick.files[0];
    pick.remove();
    if (f) previewSheet(await f.text());
  };
  document.body.append(pick);
  pick.click();
}

async function previewSheet(text) {
  const s = sheet("Checking the sheet…", null, spinner());
  const body = s.querySelector(".sheet");
  let r;
  try { r = await POST("/api/sheets/preview", { csv: text }); }
  catch (e) { s.close(); return toast(e.message, true); }
  const groups = [["PAY", "Will be saved as paid", "ok"], ["UNPAID", "Not paid", "due"], ["NOT_MARKED", "Not marked", "off"],
                  ["SKIP", "Skipped", "off"], ["ERROR", "Problem (not saved)", "bad"]];
  const tile = (n, label, cls) => h("div", { class: "sum-tile " + cls }, h("b", null, n), h("span", null, label));
  const err = errorBox();
  const btn = h("button", { class: "btn primary big" }, r.paid ? `Confirm · save ${plural(r.paid, "payment")} · ${money(r.amount)}` : "Nothing to save");
  btn.disabled = !r.paid;
  btn.onclick = busy(btn, err, async () => {
    const done = await POST("/api/sheets/import", { csv: text });
    toast(`Saved ${plural(done.paid, "payment")} (${money(done.amount)}) for ${r.sheet.collector}`);
    s.close(); refresh();
  });
  fill(body,
    h("div", { class: "head" }, avatar(r.sheet.collector),
      h("div", { class: "grow" }, h("h2", { style: "margin:0" }, `${r.sheet.collector} · ${ymLabel(String(r.sheet.month).slice(0, 7))}`),
        h("div", { class: "muted small" }, `Sheet ${r.sheet.id} · sent ${istDate(r.sheet.made_at)}`)),
      h("button", { class: "x", onclick: s.close }, "×")),
    h("div", { class: "sum-tiles" }, tile(money(r.amount), `${r.paid} paid`, "ok"), tile(r.unpaid, "not paid", "due"),
      tile(r.not_marked, "not marked", "off"), r.errors ? tile(r.errors, "problems", "bad") : tile(r.skipped, "skipped", "off")),
    r.errors ? h("div", { class: "error" }, `${plural(r.errors, "row")} can't be saved (see below). Confirming saves the rest and closes this sheet.`) : null,
    h("div", { class: "pv-list" }, groups.map(([key, title, cls]) => {
      const items = r.rows.filter(x => x.action === key);
      return items.length ? h("div", null, h("div", { class: "group-title" }, `${title} (${items.length})`),
        h("div", { class: "list" }, items.map(x => h("div", { class: "item", style: "cursor:default" },
          h("div", { class: "grow" }, h("div", { class: "t" }, x.name || x.member_no),
            h("div", { class: "s" }, [x.member_no, x.months ? plural(x.months, "month") : "", x.note].filter(Boolean).join(" · "))),
          key === "PAY" ? h("div", { class: "money" }, money(x.amount)) : h("span", { class: "pill " + cls }, key === "ERROR" ? "Problem" : title))))) : null;
    })),
    h("div", { class: "sticky-foot" }, err, btn, h("button", { class: "btn ghost big", style: "margin-top:8px", onclick: s.close }, "Cancel")));
}

function subAdminForm(u) {
  const err = errorBox();
  const f = { name: input({ value: u?.name || "", placeholder: "Full name" }),
    mobile: input({ value: u?.mobile || "", inputmode: "numeric", placeholder: "10 digits (for WhatsApp)" }) };
  const btn = h("button", { class: "btn primary big" }, u ? "Save" : "Add area admin");
  const s = sheet(u ? u.name : "Add area admin", u ? plural(u.members, "member") + " given" : "No password needed: they use the offline Collector app", err,
    h("div", { class: "grid2" }, field("Name", f.name), field("Mobile", f.mobile)),
    u ? null : h("p", { class: "small muted", style: "margin-top:-4px" }, "Next: tick members on the Members page and assign them to this person."),
    btn,
    u ? h("div", { class: "row wrap", style: "margin-top:12px" },
      h("button", { class: "btn ghost grow", onclick: async () => {
        await POST(`/api/users/${u.id}/active`, { active: !u.active });
        toast(u.active ? "Blocked: no new sheets for them" : "Unblocked"); s.close(); refresh();
      } }, u.active ? "Block" : "Unblock"),
      h("button", { class: "btn danger grow", onclick: () => confirmSheet(`Delete ${u.name}?`,
        "Their members become “Not given”. Payments they collected stay in the records.", "Delete", async () => {
          await api("DELETE", `/api/users/${u.id}`); toast(u.name + " deleted"); s.close(); refresh();
        }) }, "Delete")) : null);
  btn.onclick = busy(btn, err, async () => {
    const data = { name: f.name.value, mobile: f.mobile.value };
    if (u) await PUT("/api/subadmins/" + u.id, data); else await POST("/api/subadmins", data);
    toast(u ? "Saved" : data.name + " added"); s.close(); refresh();
  });
  setTimeout(() => f.name.focus(), 50);
}

function confirmSheet(title, text, yes, fn) {
  const err = errorBox();
  const btn = h("button", { class: "btn danger big" }, yes);
  const s = sheet(title, null, h("p", { class: "muted" }, text), err, btn,
    h("button", { class: "btn ghost big", style: "margin-top:8px", onclick: () => s.close() }, "Back"));
  btn.onclick = busy(btn, err, async () => { await fn(); s.close(); });
}

// ---- settle
async function Settle() {
  let tab = sessionStorage.settleTab || "settle";
  const box = h("div");
  const [subs, areas] = await Promise.all([GET("/api/subadmins"), GET("/api/areas")]);
  const owed = subs.filter(u => u.to_settle);
  const total = owed.reduce((a, b) => a + b.to_settle, 0);
  const draw = () => box.replaceChildren(tab === "settle" ? settleTab(subs, total) : allTab(areas));
  draw();
  return h("div", null, h("div", { class: "top" }, h("h1", { class: "grow" }, "Settle")),
    h("div", { style: "margin-bottom:14px" }, seg([["settle", `Cash to settle (${money(total)})`], ["all", "All payments"]], tab, v => {
      tab = sessionStorage.settleTab = v; draw();
    })), box);
}

const ymLabel = ym => { const [y, m] = ym.split("-"); return `${MONTHS[+m - 1]} ${y}`; };
const isThisMonth = ym => ym === today().slice(0, 7);

function settleTab(subs, total) {
  if (!subs.length) return h("div", { class: "list" }, h("div", { class: "empty" }, "No area admins yet."));
  return h("div", null,
    h("p", { class: "muted small", style: "margin-top:0" },
      "Cash area admins collected and still have, month by month. On the 1st–3rd, when they give you last month's cash, tap “Mark settled”."),
    subs.map(u => h("div", { class: "card" },
      h("div", { class: "row" },
        avatar(u.name),
        h("div", { class: "grow" }, h("b", null, u.name), h("div", { class: "small muted" }, areaChips(u))),
        h("div", { style: "text-align:right" },
          h("div", { class: "money", style: "font-size:20px" + (u.to_settle ? "" : ";color:var(--good)") }, money(u.to_settle)),
          h("div", { class: "small muted" }, u.to_settle ? "with them" :
            u.last_settled ? "Settled " + istDate(u.last_settled) : "Nothing collected"))),
      u.months.length ? h("div", { class: "months-list" }, u.months.map(m => h("div", { class: "month-row" },
        h("div", { class: "grow" },
          h("b", null, ymLabel(m.month), isThisMonth(m.month) ? h("span", { class: "muted small" }, " (so far)") : null),
          h("div", { class: "small muted" }, plural(m.payments, "payment"))),
        h("div", { class: "money" }, money(m.amount)),
        h("button", { class: "btn small " + (isThisMonth(m.month) ? "ghost" : "primary"), onclick: () => confirmSettle(u, m) }, "Mark settled"))))
        : null,
      h("button", { class: "btn ghost", style: "width:100%;margin-top:10px", onclick: () => subAdminMoney(u) }, "See details"))));
}

function confirmSettle(u, m) {
  const err = errorBox();
  const btn = h("button", { class: "btn primary big" }, `Yes, I got ${money(m.amount)}`);
  const s = sheet("Mark as settled?", `${u.name} · ${ymLabel(m.month)}`,
    h("div", { class: "total" }, h("div", { class: "money" }, money(m.amount)),
      h("div", { class: "small muted" }, `${ymLabel(m.month)} · ${plural(m.payments, "payment")} · ${areaChips(u)}`)),
    h("p", { class: "muted" }, `Did ${u.name.split(" ")[0]} give you the ${ymLabel(m.month)} cash? After this, these payments show as Settled.`),
    err, btn, h("button", { class: "btn ghost big", style: "margin-top:8px", onclick: () => s.close() }, "Not yet"));
  btn.onclick = busy(btn, err, async () => {
    const r = await POST(`/api/subadmins/${u.id}/settle`, { amount: m.amount, month: m.month });
    toast(`Settled ${money(r.amount)} from ${u.name} (${ymLabel(m.month)})`); s.close(); refresh();
  });
}

async function subAdminMoney(u) {
  const s = sheet(u.name, areaChips(u), spinner());
  const body = s.querySelector(".sheet");
  const [open, done] = await Promise.all([GET(`/api/payments?by=${u.id}&unsettled=1`), GET(`/api/subadmins/${u.id}/settlements`)]);
  body.lastChild.replaceWith(h("div", null,
    h("div", { class: "group-title row" }, h("span", null, "Not settled yet"), h("span", { class: "right" }, money(u.to_settle))),
    open.length ? h("div", { class: "list", style: "box-shadow:none;border:1px solid var(--line)" }, open.map(p => paymentItem(p)))
                : h("p", { class: "muted" }, "Nothing. All settled ✓"),
    h("div", { class: "group-title" }, "Settled before"),
    done.length ? h("div", { class: "list", style: "box-shadow:none;border:1px solid var(--line)" }, done.map(st => h("div", { class: "item", style: "cursor:default" },
      h("div", { class: "grow" }, h("div", { class: "t" }, istDate(st.settled_at) + ", " + istTime(st.settled_at)),
        h("div", { class: "s" }, `${plural(st.payments, "payment")} · by ${st.settled_by}`)),
      h("div", { class: "money" }, money(st.amount)))))
      : h("p", { class: "muted" }, "No settlements yet.")));
}

function allTab(areas) {
  const from = input({ type: "date", value: firstOfMonth(), style: "width:auto" });
  const to = input({ type: "date", value: today(), style: "width:auto" });
  const area = h("select", { class: "input", style: "width:auto" }, h("option", { value: "" }, "All areas"), areas.map(a => h("option", { value: a.id }, a.name)));
  const q = input({ type: "search", placeholder: "Name or receipt no", style: "width:auto;min-width:160px" });
  const list = h("div"), sum = h("div", { class: "muted" });
  const excel = h("a", { class: "btn ghost small" }, icon("down", 16), "Excel");
  const load = async () => {
    const params = new URLSearchParams({ day_from: from.value, day_to: to.value, area: area.value || 0, q: q.value });
    excel.href = "/export/payments.csv?" + params;
    list.replaceChildren(spinner());
    try {
      const rows = await GET("/api/payments?" + params);
      const ok = rows.filter(r => r.status !== "REJECTED");
      sum.replaceChildren(h("b", { class: "money", style: "color:var(--text)" }, money(ok.reduce((a, b) => a + b.amount, 0))), ` from ${ok.length} payments`);
      list.replaceChildren(h("div", { class: "list" }, rows.length ? rows.map(p => paymentItem(p)) : h("div", { class: "empty" }, "No payments in these dates.")));
    } catch (e) { list.replaceChildren(h("div", { class: "error" }, e.message)); }
  };
  let t; q.oninput = () => { clearTimeout(t); t = setTimeout(load, 300); };
  [from, to, area].forEach(el => el.onchange = load);
  load();
  return h("div", null,
    h("div", { class: "row wrap", style: "margin-bottom:12px" }, h("span", { class: "small muted" }, "From"), from, h("span", { class: "small muted" }, "to"), to, area, q),
    h("div", { class: "row", style: "margin-bottom:10px" }, sum, h("span", { class: "right" }, excel)), list);
}

async function Settings() {
  const out = h("div", null, h("div", { class: "top" }, h("h1", null, "Settings")));
  {
    const st = await GET("/api/settings");
    const err = errorBox();
    const org = input({ value: st.org_name }), note = input({ value: st.receipt_note });
    const btn = h("button", { class: "btn primary" }, "Save");
    btn.onclick = busy(btn, err, async () => { await PUT("/api/settings", { org_name: org.value, receipt_note: note.value }); me.org = org.value; toast("Saved"); render(); });
    out.append(h("div", { class: "card" }, h("h2", null, "Organisation"), err, field("Name (shown on receipts)", org), field("Line at the end of receipts", note), btn));
  }
  out.append(h("div", { class: "card" }, h("h2", null, "My password"), passwordForm(() => render(), false)));

  if (me.is_admin) {
    const admins = await GET("/api/admins");
    const list = h("div", { class: "list", style: "box-shadow:none;border:1px solid var(--line);margin-bottom:12px" },
      admins.map(u => h("div", { class: "item", style: "cursor:default" },
        avatar(u.name),
        h("div", { class: "grow" }, h("div", { class: "t" }, u.name + (u.id === me.id ? " (you)" : "")), h("div", { class: "s" }, u.username)),
        u.id === me.id ? null : h("button", { class: "btn small ghost", onclick: async () => {
          await POST(`/api/users/${u.id}/active`, { active: !u.active }); refresh();
        } }, u.active ? "Block" : "Unblock"),
        u.id === me.id ? null : h("button", { class: "btn small danger", onclick: () => confirmSheet(`Delete ${u.name}?`,
          "Their login is removed.", "Delete", async () => { await api("DELETE", `/api/users/${u.id}`); toast("Deleted"); refresh(); }) }, "Delete"))));
    out.append(h("div", { class: "card" }, h("h2", null, "Main admins"),
      h("p", { class: "small muted", style: "margin-top:-4px" }, "People who can do everything. Area admins are added on the Area admins page."),
      list, h("button", { class: "btn", onclick: addAdminForm }, icon("plus", 18), "Add main admin")));
  }
  out.append(h("div", { class: "card install", id: "installCard" }, h("div", { class: "grow" }, h("b", null, "Install the app"),
    h("div", { class: "small muted" }, "Puts DFMS on your home screen like a normal app.")),
    h("button", { class: "btn primary", onclick: installApp }, "Install")));
  out.append(h("button", { class: "btn danger big", onclick: async () => { await POST("/api/logout"); me = null; location.hash = ""; start(); } }, "Sign out"));
  setTimeout(showInstall, 0);
  return out;
}

function addAdminForm() {
  const err = errorBox();
  const f = { name: input(), mobile: input({ inputmode: "numeric" }), username: input({ autocapitalize: "off" }),
    password: input({ value: "dfms" + Math.floor(1000 + Math.random() * 9000) }) };
  const btn = h("button", { class: "btn primary big" }, "Add main admin");
  const s = sheet("Add main admin", "Can see and change everything", err,
    h("div", { class: "grid2" }, field("Name", f.name), field("Mobile", f.mobile)),
    h("div", { class: "grid2" }, field("Username", f.username), field("First password", f.password)), btn);
  btn.onclick = busy(btn, err, async () => {
    const data = Object.fromEntries(Object.entries(f).map(([k, el]) => [k, el.value]));
    const r = await POST("/api/admins", data);
    s.close(); refresh();
    loginShare(data.name, data.username.trim().toLowerCase(), r.password, data.mobile);
  });
}

// ------------------------------------------------------------------ install as app
let installPrompt = null;
window.addEventListener("beforeinstallprompt", e => { e.preventDefault(); installPrompt = e; showInstall(); });
function showInstall() { const c = $("#installCard"); if (c && installPrompt) c.classList.add("show"); }
async function installApp() {
  if (!installPrompt) return;
  installPrompt.prompt();
  await installPrompt.userChoice;
  installPrompt = null;
  $("#installCard")?.classList.remove("show");
}
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});

start();
