/* DFMS Collector – the area admin's offline app.
   Opens the sheet the main admin sent, lets them mark Paid / Not paid, and makes the sheet to send back.
   Everything stays on this phone (localStorage); no internet and no sign-in needed. */
"use strict";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const FULL_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
                     "November", "December"];
const KEY = "dfms.collector.v1";
const root = document.getElementById("root");

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else if (k === "html") el.innerHTML = v; // only our own fixed icon strings
    else if (k === "value") el.value = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat(9)) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}
const money = n => "₹" + Number(n || 0).toLocaleString("en-IN");
const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
const initials = name => (name || "?").split(" ").filter(Boolean).slice(0, 2).map(w => w[0].toUpperCase()).join("");
const today = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
const monthLabel = ym => { const [y, m] = (ym || "").split("-"); return m ? `${FULL_MONTHS[+m - 1]} ${y}` : ""; };
const COLORS = [["#e0f2fe", "#0369a1"], ["#dcfce7", "#15803d"], ["#fef3c7", "#b45309"], ["#fce7f3", "#be185d"],
                ["#ede9fe", "#6d28d9"], ["#ffedd5", "#c2410c"], ["#ccfbf1", "#0f766e"], ["#e0e7ff", "#4338ca"]];
const avatar = name => {
  let n = 0; for (const ch of name || "") n = (n * 31 + ch.charCodeAt(0)) >>> 0;
  const [bg, fg] = COLORS[n % COLORS.length];
  return h("div", { class: "avatar", style: `background:${bg};color:${fg}` }, initials(name));
};
const ICON = {
  search: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/>',
  share: '<path d="M4 12v7a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-7M16 6l-4-4-4 4M12 2v13"/>',
  file: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
  down: '<path d="M12 4v12M6 11l6 6 6-6M4 20h16"/>',
};
const icon = (name, size = 20) =>
  h("span", { html: `<svg class="ico" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">${ICON[name]}</svg>` }).firstChild;

function toast(text, bad = false) {
  document.querySelectorAll(".toast").forEach(t => t.remove());
  const t = h("div", { class: "toast" + (bad ? " bad" : "") }, h("span", { class: "toast-ico" }, bad ? "!" : "✓"), h("span", null, text));
  document.body.append(t);
  setTimeout(() => { t.classList.add("out"); setTimeout(() => t.remove(), 250); }, bad ? 5000 : 2600);
}

function sheet(...content) {
  const close = () => shade.remove();
  const shade = h("div", { class: "shade", onclick: e => { if (e.target === shade) close(); } }, h("div", { class: "sheet" }, ...content));
  document.body.append(shade);
  shade.close = close;
  return shade;
}

function seg(options, value, onChange, full = false) {
  const box = h("div", { class: "seg" + (full ? " full" : "") });
  for (const [val, text] of options) {
    box.append(h("button", { type: "button", class: val === value ? "on" : "", "data-v": val, onclick: () => {
      box.querySelectorAll("button").forEach(b => b.classList.toggle("on", b.dataset.v === val));
      onChange(val);
    } }, text));
  }
  return box;
}

// ------------------------------------------------------------------ CSV
function parseCSV(text) {
  const rows = [];
  let row = [], cell = "", quoted = false;
  text = text.replace(/^﻿/, "");
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (quoted) {
      if (ch === '"' && text[i + 1] === '"') { cell += '"'; i++; }
      else if (ch === '"') quoted = false;
      else cell += ch;
    } else if (ch === '"') quoted = true;
    else if (ch === ",") { row.push(cell); cell = ""; }
    else if (ch === "\n" || ch === "\r") {
      if (ch === "\r" && text[i + 1] === "\n") i++;
      row.push(cell); rows.push(row); row = []; cell = "";
    } else cell += ch;
  }
  if (cell || row.length) { row.push(cell); rows.push(row); }
  return rows;
}
const csvCell = v => { const s = String(v ?? ""); return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
const csvLine = cells => cells.map(csvCell).join(",");

/** Read a DFMS sheet file into { info, head, rows } (or throw a message for the person). */
function readSheet(text) {
  const lines = parseCSV(text);
  if (!lines.length || (lines[0][0] || "").trim() !== "DFMS SHEET") {
    throw new Error("This is not a DFMS sheet. Open the file the main admin sent you.");
  }
  const info = {};
  let at = -1;
  for (let i = 1; i < lines.length; i++) {
    if ((lines[i][0] || "").trim() === "Member no") { at = i; break; }
    if (lines[i].length >= 2) info[lines[i][0].trim()] = (lines[i][1] || "").trim();
  }
  if (at < 0 || !info["Sheet ID"]) throw new Error("This sheet is damaged. Ask the main admin to send it again.");
  const head = lines[at].map(x => x.trim());
  const col = name => head.indexOf(name);
  const get = (r, name) => (col(name) >= 0 ? (r[col(name)] || "").trim() : "");
  const rows = lines.slice(at + 1).filter(r => r.some(x => x.trim())).map(r => {
    const status = get(r, "Status").toUpperCase();
    return {
      no: get(r, "Member no"), name: get(r, "Name"), father: get(r, "Father / husband"), mobile: get(r, "Mobile"),
      area: get(r, "Area"), fee: +get(r, "Monthly fee") || 0, due: +get(r, "Months due") || 0,
      dueAmount: +get(r, "Amount due") || 0, paidTill: get(r, "Paid till"),
      status: status === "PAID" ? "PAID" : status === "UNPAID" ? "UNPAID" : "",
      months: +get(r, "Months paid") || 0, mode: get(r, "Mode").toUpperCase() === "ONLINE" ? "ONLINE" : "CASH",
      ref: get(r, "Reference"), date: get(r, "Date"),
    };
  });
  return { info: { id: info["Sheet ID"], admin: info["Area admin"] || "", month: info["Month"] || "", made: info["Made on"] || "" },
           head: lines.slice(0, at + 1), rows };
}

function buildSheet(st) {
  const out = st.head.map(csvLine);
  const cols = st.head[st.head.length - 1].map(x => x.trim());
  for (const r of st.rows) {
    const paid = r.status === "PAID";
    const vals = {
      "Member no": r.no, "Name": r.name, "Father / husband": r.father, "Mobile": r.mobile, "Area": r.area,
      "Monthly fee": r.fee, "Months due": r.due, "Amount due": r.dueAmount, "Paid till": r.paidTill,
      "Status": r.status, "Months paid": paid ? r.months : "", "Amount paid": paid ? r.months * r.fee : "",
      "Mode": paid ? r.mode : "", "Reference": paid ? r.ref : "", "Date": r.status ? r.date : "",
    };
    out.push(csvLine(cols.map(c => vals[c] ?? "")));
  }
  return "﻿" + out.join("\r\n") + "\r\n";
}

// ------------------------------------------------------------------ saved state
let st = null;
try { st = JSON.parse(localStorage.getItem(KEY) || "null"); } catch { st = null; }
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(st)); } catch { toast("Phone storage is full", true); } };
const marked = () => st.rows.filter(r => r.status).length;
const collected = () => st.rows.filter(r => r.status === "PAID").reduce((a, r) => a + r.months * r.fee, 0);

function loadText(text) {
  let fresh;
  try { fresh = readSheet(text); } catch (e) { return toast(e.message, true); }
  const apply = () => {
    if (st && st.info.id === fresh.info.id) {
      // Same sheet opened again: keep what was already marked on this phone.
      const old = new Map(st.rows.map(r => [r.no, r]));
      fresh.rows = fresh.rows.map(r => (old.get(r.no)?.status ? { ...r, ...pick(old.get(r.no)) } : r));
    }
    st = { ...fresh, openedAt: Date.now(), sentAt: null };
    save();
    filter = "todo";
    render();
    toast(`Opened ${st.info.admin}'s sheet · ${plural(st.rows.length, "member")}`);
  };
  if (st && st.info.id !== fresh.info.id && marked() && !st.sentAt) {
    confirmBox("Open the new sheet?", `The current sheet (${monthLabel(st.info.month)}) has ${plural(marked(), "mark")} not sent yet. They will be removed.`,
      "Open new sheet", apply);
  } else apply();
}
const pick = r => ({ status: r.status, months: r.months, mode: r.mode, ref: r.ref, date: r.date });

function openFile() {
  const input = h("input", { type: "file", accept: ".csv,text/csv,text/comma-separated-values,text/plain,application/vnd.ms-excel", style: "display:none" });
  input.onchange = async () => { const f = input.files[0]; input.remove(); if (f) loadText(await f.text()); };
  document.body.append(input);
  input.click();
}

function confirmBox(title, text, yes, fn) {
  const s = sheet(h("h2", null, title), h("p", { class: "muted" }, text),
    h("button", { class: "btn primary big", onclick: () => { s.close(); fn(); } }, yes),
    h("button", { class: "btn ghost big", style: "margin-top:8px", onclick: () => s.close() }, "Back"));
}

// ------------------------------------------------------------------ screens
let filter = "todo", q = "";

function render() { root.replaceChildren(st ? sheetScreen() : homeScreen()); }

function bar(extra) {
  return h("header", { class: "c-bar" }, h("div", { class: "badge" }, "₹"),
    h("div", { class: "grow" }, h("b", null, "DFMS Collector"), h("div", { class: "small muted" }, "Works without internet")), extra);
}

function homeScreen() {
  const step = (n, t, d) => h("div", { class: "step" }, h("span", null, n), h("div", null, h("b", null, t), h("div", { class: "small muted" }, d)));
  return h("div", { class: "c-wrap" }, bar(),
    h("div", { class: "c-welcome" },
      h("div", { class: "c-logo" }, "₹"),
      h("h1", null, "Collect fees, offline."),
      h("p", { class: "muted" }, "Open the sheet your main admin sent, mark who paid, and send it back.")),
    h("button", { class: "btn primary big", onclick: openFile }, icon("file", 20), "Open sheet"),
    h("div", { class: "steps one" },
      step(1, "Save the sheet", "Download the file the main admin sent on WhatsApp"),
      step(2, "Open it here", "Tap “Open sheet” and choose the file"),
      step(3, "Mark each member", "Paid or Not paid, when you visit them"),
      step(4, "Send it back", "Tap “Send back” and share it to the main admin")),
    installCard());
}

function sheetScreen() {
  const total = st.rows.length, done = marked();
  const paidRows = st.rows.filter(r => r.status === "PAID");
  const list = h("div", { class: "list" });
  const counts = { todo: total - done, paid: paidRows.length, unpaid: st.rows.filter(r => r.status === "UNPAID").length, all: total };
  const draw = () => {
    const words = q.toLowerCase();
    const rows = st.rows.filter(r =>
      (filter === "all" || (filter === "todo" ? !r.status : r.status === filter.toUpperCase())) &&
      (!words || r.name.toLowerCase().includes(words) || r.mobile.includes(words) || r.no.toLowerCase().includes(words)));
    list.replaceChildren(...(rows.length ? rows.map(rowView) :
      [h("div", { class: "empty" }, filter === "todo" && !q ? "All members are marked. Tap “Send back”. 🎉" : "No one here.")]));
  };
  draw();
  const menu = h("button", { class: "btn ghost small", onclick: () => {
    const s = sheet(h("h2", null, "Sheet"),
      h("p", { class: "muted small" }, `Sheet ${st.info.id} · made ${st.info.made}`),
      h("button", { class: "btn ghost big", style: "margin-bottom:8px", onclick: () => { s.close(); openFile(); } }, icon("file", 18), "Open another sheet"),
      h("button", { class: "btn danger big", onclick: () => { s.close(); confirmBox("Close this sheet?",
        st.sentAt ? "It was sent already. It is removed from this phone." : "It was not sent yet. Your marks on this phone will be lost.",
        "Close sheet", () => { st = null; localStorage.removeItem(KEY); render(); }); } }, "Close this sheet"));
  } }, "Sheet ⋯");
  return h("div", { class: "c-wrap with-foot" }, bar(menu),
    h("div", { class: "stat hero c-hero" },
      h("div", { class: "row" }, h("div", { class: "grow" },
          h("div", { class: "label" }, `${st.info.admin} · ${monthLabel(st.info.month)}`),
          h("div", { class: "value" }, money(collected())),
          h("div", { class: "sub" }, `collected from ${plural(paidRows.length, "member")}`)),
        h("div", { class: "ring", style: `--p:${total ? Math.round(done / total * 100) : 0}` }, h("b", null, `${done}/${total}`), h("span", null, "marked"))),
      st.sentAt ? h("div", { class: "sent-note" }, "✓ Sent back on " + new Date(st.sentAt).toLocaleDateString("en-IN", { day: "numeric", month: "short" })) : null),
    h("div", { class: "search", style: "margin-bottom:10px" }, icon("search", 18),
      h("input", { class: "input", type: "search", placeholder: "Search name, mobile or number", value: q,
        oninput: e => { q = e.target.value; draw(); } })),
    h("div", { style: "margin-bottom:12px" }, seg([["todo", `To do ${counts.todo}`], ["paid", `Paid ${counts.paid}`],
      ["unpaid", `Unpaid ${counts.unpaid}`], ["all", "All"]], filter, v => { filter = v; draw(); }, true)),
    list,
    h("div", { class: "c-foot" }, h("button", { class: "btn primary big", onclick: sendBack }, icon("share", 19),
      done ? `Send back to admin · ${money(collected())}` : "Send back to admin")));
}

function rowView(r) {
  const nothingDue = !r.due;
  return h("div", { class: "item", onclick: () => markSheet(r) },
    avatar(r.name),
    h("div", { class: "grow" }, h("div", { class: "t" }, r.name),
      h("div", { class: "s" }, [r.father, r.mobile, r.area].filter(Boolean).join(" · ")),
      h("div", { style: "margin-top:4px" }, nothingDue
        ? h("span", { class: "pill ok" }, r.paidTill ? "Paid till " + r.paidTill : "Up to date")
        : h("span", { class: "pill due" }, `${plural(r.due, "month")} due · ${money(r.dueAmount)}`))),
    r.status === "PAID" ? h("div", { class: "st paid" }, h("b", null, money(r.months * r.fee)), h("span", null, "Paid"))
      : r.status === "UNPAID" ? h("div", { class: "st unpaid" }, h("b", null, "✕"), h("span", null, "Not paid"))
      : nothingDue ? null : h("button", { class: "btn primary small row-act", onclick: e => { e.stopPropagation(); markSheet(r); } }, "Mark"));
}

function markSheet(r) {
  const head = h("div", { class: "head" }, avatar(r.name),
    h("div", { class: "grow" }, h("h2", { style: "margin:0" }, r.name),
      h("div", { class: "muted small" }, [r.no, r.area, money(r.fee) + "/month"].join(" · "))),
    h("button", { class: "x", onclick: () => s.close(), "aria-label": "Close" }, "×"));
  let s;
  if (!r.due) {
    s = sheet(head, h("div", { class: "all-paid" }, h("div", { class: "tick" }, "✓"), h("h2", null, "Already paid"),
      h("p", { class: "muted" }, (r.paidTill ? `Paid till ${r.paidTill}. ` : "") + "Nothing to collect this month.")),
      h("button", { class: "btn ghost big", onclick: () => s.close() }, "Close"));
    return;
  }
  let months = r.status === "PAID" ? r.months : r.due, mode = r.mode || "CASH";
  const amount = h("div", { class: "pay-amount money" });
  const chips = h("div", { class: "chips" });
  const ref = h("input", { class: "input", placeholder: "UPI / transaction number (optional)", value: r.ref || "" });
  const refBox = h("div", { class: mode === "ONLINE" ? "" : "hidden", style: "margin-bottom:12px" }, ref);
  const paidBtn = h("button", { class: "btn paid big" });
  const setMonths = n => {
    months = n;
    chips.querySelectorAll("button").forEach(b => b.classList.toggle("on", +b.dataset.v === n));
    amount.textContent = money(n * r.fee);
    paidBtn.textContent = `✓  Paid ${money(n * r.fee)}`;
  };
  for (let n = 1; n <= r.due; n++) chips.append(h("button", { "data-v": n, onclick: () => setMonths(n) }, plural(n, "month")));
  paidBtn.onclick = () => {
    Object.assign(r, { status: "PAID", months, mode, ref: mode === "ONLINE" ? ref.value.trim() : "", date: today() });
    st.sentAt = null; save(); s.close(); render(); toast(`${r.name}: paid ${money(months * r.fee)}`);
  };
  s = sheet(head,
    h("div", { class: "pay-status due" }, `${plural(r.due, "month")} due · ${money(r.dueAmount)}`),
    h("div", { class: "small muted", style: "margin:14px 0 2px" }, "How many months did they pay?"),
    chips,
    h("div", { class: "pay-sum", style: "margin-top:0" }, h("div", null, h("div", { class: "small muted" }, "Amount"), amount),
      h("div", { class: "small muted" }, "Only due months. Advance is taken by the main admin.")),
    h("div", { style: "margin:14px 0 12px" }, seg([["CASH", "Cash"], ["ONLINE", "Online / UPI"]], mode, v => {
      mode = v; refBox.classList.toggle("hidden", v !== "ONLINE");
    }, true)),
    refBox, paidBtn,
    h("div", { class: "row", style: "margin-top:8px" },
      h("button", { class: "btn unpaid grow", onclick: () => {
        Object.assign(r, { status: "UNPAID", months: 0, ref: "", date: today() });
        st.sentAt = null; save(); s.close(); render(); toast(`${r.name}: not paid`);
      } }, "✕  Not paid"),
      r.status ? h("button", { class: "btn ghost", onclick: () => {
        Object.assign(r, { status: "", months: 0, ref: "", date: "" });
        st.sentAt = null; save(); s.close(); render();
      } }, "Clear") : null));
  setMonths(months);
}

async function sendBack() {
  const left = st.rows.length - marked();
  const go = async () => {
    const name = `${st.info.admin} - ${monthLabel(st.info.month)} - DONE ${st.info.id}.csv`;
    const file = new File([buildSheet(st)], name, { type: "text/csv" });
    const text = `${st.info.admin}: ${monthLabel(st.info.month)} sheet done. Collected ${money(collected())} from ${plural(st.rows.filter(r => r.status === "PAID").length, "member")}.`;
    let shared = false;
    if (navigator.canShare && navigator.canShare({ files: [file] })) {
      try { await navigator.share({ files: [file], text }); shared = true; }
      catch (e) { if (e.name === "AbortError") return; }
    }
    if (!shared) {
      const a = h("a", { href: URL.createObjectURL(file), download: name });
      document.body.append(a); a.click(); a.remove();
      toast("Sheet saved to Downloads. Send it to the main admin on WhatsApp.");
    }
    st.sentAt = Date.now(); save(); render();
  };
  if (left) confirmBox(`${plural(left, "member")} not marked`, "They go to the main admin as “not marked”. Send anyway?", "Send anyway", go);
  else go();
}

// ------------------------------------------------------------------ install + shared files
let installPrompt = null;
function installCard() {
  const standalone = matchMedia("(display-mode: standalone)").matches || navigator.standalone;
  if (standalone) return null;
  return h("div", { class: "card row install-hint" }, h("div", { class: "grow" }, h("b", null, "Install on this phone"),
      h("div", { class: "small muted" }, "Then it opens like an app, even without internet.")),
    h("button", { class: "btn ghost", onclick: async () => {
      if (installPrompt) { installPrompt.prompt(); installPrompt = null; }
      else toast("In Chrome: tap ⋮ then “Add to Home screen” / “Install app”.");
    } }, "Install"));
}
window.addEventListener("beforeinstallprompt", e => { e.preventDefault(); installPrompt = e; });

async function takeSharedFile() {
  const params = new URLSearchParams(location.search);
  if (!params.has("shared")) return;
  history.replaceState(null, "", "/collector/");
  try {
    const box = await caches.open("dfms-shared");
    const resp = await box.match("/collector/shared-sheet");
    if (resp) { await box.delete("/collector/shared-sheet"); loadText(await resp.text()); }
    else toast("No file came through. Tap “Open sheet” instead.", true);
  } catch { toast("Could not read the shared file. Tap “Open sheet” instead.", true); }
}
if ("launchQueue" in window) {
  window.launchQueue.setConsumer(async params => {
    const handle = params.files && params.files[0];
    if (handle) loadText(await (await handle.getFile()).text());
  });
}

if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
render();
takeSharedFile();
