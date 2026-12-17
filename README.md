# DFMS Online

Simple monthly fee collection. One website that works on laptops and phones, with data on your Neon (PostgreSQL) database.

## Who does what
**Main admin** (online, signs in): Home, Members, Areas, Area admins, Settle.
- Add areas and members, change fees, take payments (also advance), edit or cancel payments.
- **Members**: tick members (or "All") → **Assign** to an area admin.
- **Area admins**: add a person (name + mobile, no password). Tap **Send sheet** → this month's sheet
  (a .csv file) for that person → share it on WhatsApp.
- When the sheet comes back: **Upload sheet** → a check screen shows paid / not paid / problems →
  **Confirm**. Payments are saved for that month under the area admin's name. A sheet can be uploaded once.
- **Settle**: when the area admin hands over the cash, mark that month settled.

**Area admin** (offline, no sign-in): the **Collector app** at `/collector/`.
- Open it once with internet and tap Install. After that it works without internet.
- Open the sheet from WhatsApp → mark each member **Paid** (how many due months) or **Not paid** →
  **Send back to admin** (shares the finished sheet).
- Area admins collect only months that are due; advance is taken by the main admin.

Payment rule (same as before): the first new month is "paid", any extra months are "advance".
Only whole months can be paid. A fee change applies from the current month only.

## Run on this laptop
Double-click **Start DFMS (this laptop).bat**. It opens http://localhost:8000.
Sign in with your old admin username and password (they were copied over).

## Put it online — fully free (GitHub + Vercel + Neon)
Database: **Neon** free plan (already set up). Website: **Vercel** free "Hobby" plan. Code: **GitHub** (account `Rony-2004`).
1. GitHub: create a **private** repository (e.g. `dfms`) under `Rony-2004` and upload this folder.
   `.env` is never uploaded (it holds the database password).
2. Vercel: sign up with the GitHub account → **Add New → Project** → import the `dfms` repository.
3. Before clicking Deploy, open **Environment Variables** and add:
   - `DATABASE_URL` = your Neon connection string
   - `SECRET_KEY` = any long random text (copy it from `.env`)
4. Click **Deploy**. In about a minute you get a link like `https://dfms-xxxx.vercel.app`.
5. Every time new code is pushed to GitHub, Vercel updates the site by itself.

Free limits are far above what DFMS needs (2,000 members, 50 area admins).
The server region is set to Cleveland (`cle1`), next to the Neon database in us-east-2, so pages open fast.

## Install as an app on phones (APK)
- **Android**: open the link in Chrome → menu ⋮ → **Install app** (or "Add to Home screen").
  It gets its own icon and opens full screen like a normal app.
- **iPhone**: open in Safari → Share → **Add to Home Screen**.
- Want a real `.apk` file? Once the site is online, go to https://www.pwabuilder.com, paste the link,
  and choose **Android → Download**. It builds the APK from this site.

## Files
- `app/` server (FastAPI). `app/services.py` holds all the rules. `app/schema.sql` the tables.
- `public/` the screens (`app.js`, `style.css`), app icon and install files.
- `.env` private settings: `DATABASE_URL`, `SECRET_KEY`. Never share it.
- `tools/import_old.py` copied data from the old desktop app (already done).
- `tests/test_app.py` full test on a throwaway copy inside Neon: `python tests/test_app.py`.

## Safety
- Change the Neon password (Neon dashboard → Roles → Reset password), then update `DATABASE_URL`
  in `.env` and on Vercel. The old one was shared in a chat.
- Neon keeps backups (point-in-time restore). Payments → Excel downloads a copy any time.
