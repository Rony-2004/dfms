# DFMS Online

Simple monthly fee collection. One website that works on laptops and phones, with data on your Neon (PostgreSQL) database.

## Who does what
**Main admin** (5 pages): Home, Members, Areas, Payments, Settings.
- Add areas. When you add an area you can create its **area admin** login there, then send it on WhatsApp.
- Add members, take payments, download Excel lists.
- **Payments → To check**: payments taken by area admins wait here. Confirm them (or reject with a reason).

**Area admin** (on the phone): opens the site and sees only their own area.
- Tap a member, choose months, tap **Save**, send the receipt on WhatsApp. That's all.
- "My collections" shows what they took and whether it is confirmed.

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
- `static/` the screens (`app.js`, `style.css`), app icon and install files.
- `.env` private settings: `DATABASE_URL`, `SECRET_KEY`. Never share it.
- `tools/import_old.py` copied data from the old desktop app (already done).
- `tests/test_app.py` full test on a throwaway copy inside Neon: `python tests/test_app.py`.

## Safety
- Change the Neon password (Neon dashboard → Roles → Reset password), then update `DATABASE_URL`
  in `.env` and on Vercel. The old one was shared in a chat.
- Neon keeps backups (point-in-time restore). Payments → Excel downloads a copy any time.
