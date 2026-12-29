# KONJJOO — Telegram Dating Mini App

The app uses FastAPI and SQLite for local development. Production can run on Vercel with PostgreSQL, Vercel Blob, and Telegram webhooks, or on Render with its persistent disk and bot polling.

## Deploy on Vercel

Vercel runs the FastAPI app from `app/main.py`. Do not use SQLite, local photo storage, or Telegram long polling on Vercel: its filesystem and background processes are not persistent.

1. Create a Neon PostgreSQL project and a **public** Vercel Blob store. Use Neon's pooled connection URL for `DATABASE_URL` to limit connections from serverless functions; Neon keeps the database online and supports backups/exports. Keep the database URL and Blob credentials private.
2. Set these Production environment variables in the Vercel project:
   - `DATABASE_URL`: Neon's pooled PostgreSQL connection URL.
   - `BOT_TOKEN`: the token from @BotFather.
   - `BOT_MODE=webhook`.
   - `TELEGRAM_WEBHOOK_SECRET`: a private 1–256 character value using letters, numbers, `_` or `-`.
   - `ADMIN_ID`: your administrator's numeric Telegram ID.
   - `WEBAPP_URL`: the deployed HTTPS Vercel URL, including its trailing slash.
   - `COOKIE_SECURE=1`, `TELEBIRR_ACCOUNT`, `CBE_ACCOUNT`, and `PREMIUM_PRICE_ETB`.
   - Connect the Blob store to the Vercel project so it provides `BLOB_STORE_ID` (OIDC), or set its `BLOB_READ_WRITE_TOKEN`.
3. **If migrating existing data, do that before the first app startup against this database.** Follow “Preserve and migrate existing data” below. `DATABASE_URL` must initially point to an empty Neon database; the app correctly refuses to overwrite a populated target during migration.
4. Deploy the app, then register `https://<your-vercel-domain>/api/telegram/webhook` with Telegram using `setWebhook` and the same `TELEGRAM_WEBHOOK_SECRET`. From a trusted terminal where `BOT_TOKEN`, `WEBAPP_URL`, and `TELEGRAM_WEBHOOK_SECRET` are set:

   ```bash
   curl --fail-with-body "https://api.telegram.org/bot${BOT_TOKEN}/setWebhook" \
     --data-urlencode "url=${WEBAPP_URL%/}/api/telegram/webhook" \
     --data-urlencode "secret_token=${TELEGRAM_WEBHOOK_SECRET}"
   ```

   Verify it with Telegram's `getWebhookInfo`. Do not enable long polling on Vercel.
5. In @BotFather, set the Mini App URL to `WEBAPP_URL` and register the same hostname for the Telegram Login Widget.

Telegram updates are handled by `/api/telegram/webhook`; requests with a missing or incorrect Telegram secret are rejected. Profile photos are saved as public Blob URLs, matching the app's existing public profile-photo behavior.

### Preserve and migrate existing data

The migration script copies every supported SQLite table and row, preserves IDs, advances PostgreSQL sequences, and migrates `/uploads/...` profile photos to Blob. It stops rather than proceeding if the target database is not empty, a source table/column cannot be mapped, or a referenced photo is missing. **Do not remove the original database or photo backup until the deployed app is verified.**

1. Deploy this version to the existing Render service, then set `DATA_MIGRATION_FREEZE=1` in its environment and redeploy. This temporarily makes `/api` read-only and pauses bot polling while keeping the service and disk available. Confirm that `DATABASE_URL` still points to the existing SQLite file (the repository's Render configuration uses `/var/data/meet_match.db`) and `UPLOAD_DIR` points to `/var/data/uploads`.
2. Open the Render service's **Shell** page and create a consistent backup and photo archive on its persistent disk:

   ```bash
   python3 - <<'PY'
   import sqlite3
   source = sqlite3.connect("/var/data/meet_match.db")
   backup = sqlite3.connect("/var/data/meet_match.backup.db")
   source.backup(backup)
   backup.close()
   source.close()
   PY
   tar -czf /var/data/uploads-backup.tar.gz -C /var/data uploads
   ```

   Render's Dashboard Shell or SSH access is required. To download these files, use Render's SSH command from the service's **Connect** menu and its documented SFTP-compatible `scp -s` form:

   ```bash
   scp -s YOUR_SERVICE@ssh.YOUR_REGION.render.com:/var/data/meet_match.backup.db .
   scp -s YOUR_SERVICE@ssh.YOUR_REGION.render.com:/var/data/uploads-backup.tar.gz .
   mkdir -p existing-data
   tar -xzf uploads-backup.tar.gz -C existing-data
   ```

   Keep both downloaded files private. Keep `DATA_MIGRATION_FREEZE=1` set so no writes happen after this snapshot.
3. Set `DATABASE_URL` to Neon's **empty** database (preferably its pooled connection URL) and `BLOB_READ_WRITE_TOKEN` to the store's read/write token for this one-time migration. On a machine with this repository and dependencies installed (`pip install -r requirements.txt`), run:

   ```bash
   python scripts/migrate_sqlite_to_postgres.py /path/to/meet_match.backup.db \
     --uploads-dir /path/to/existing-data/uploads
   ```

   Do not start the Vercel app before this command: startup creates tables, and migration intentionally refuses a non-empty target.
4. Compare the printed row counts with the old database, deploy with the same PostgreSQL/Blob settings, and verify profiles, messages, matches, payments, and photos before retiring the old service. Keep the backup for rollback.

If you roll back to Render, remove `DATA_MIGRATION_FREEZE` and redeploy only after confirming Render is the sole active service.

For a brand-new deployment, skip the migration and let the app create its tables at first startup.

## Deploy on Render

The repository includes `render.yaml` for a single-instance Render Web Service. The FastAPI app serves the Mini App and runs Telegram bot polling in the same process.
The `.python-version` file selects Python 3.13 so pinned dependencies install prebuilt wheels instead of attempting a Rust build under Python 3.14.

1. Push this repository to GitHub and create a Render Blueprint from it, or create a Web Service using the repository.
2. Set the required environment variables in Render:
   - `BOT_TOKEN`: Telegram bot token from @BotFather.
   - `ADMIN_ID`: administrator Telegram numeric ID.
   - `WEBAPP_URL`: `https://<your-render-service>.onrender.com/`.
   - `TELEBIRR_ACCOUNT`, `CBE_ACCOUNT`, and `PREMIUM_PRICE_ETB`.
   - `COOKIE_SECURE=1`.
3. Keep the configured persistent disk mounted at `/var/data`; SQLite and uploaded profile photos are stored there.
4. After the first deploy, set the Mini App URL for the bot to the same HTTPS Render address in BotFather.

Do not run multiple web instances with the same bot token: each instance starts a Telegram polling process. Render's persistent disk requires a plan that supports disks. Do not use an ephemeral filesystem for production SQLite data or uploaded photos.

Python + FastAPI + aiogram application. The Mini App is opened from Telegram and validates Telegram's signed `initData` on the server. Only users who mutually liked each other can message.

## Included
- Telegram bot commands: `/start`, `/app`, `/profile`, `/matches`, `/premium`, `/payment`, `/help`
- Admin commands restricted to `ADMIN_ID`: `/admin`, `/users`, `/payments`, `/approve PAYMENT_ID`, `/reject PAYMENT_ID`, `/ban TELEGRAM_ID`, `/unban TELEGRAM_ID`
- 18+ profile registration, JPEG/PNG/WebP photo uploads, discover, like/pass, mutual matches
- Matched-only messaging, block and report
- Manual Telebirr and CBE Birr payment-reference submission and admin approval; approved premium lasts 30 days and unlocks seeing incoming likes
- Telegram Mini App admin dashboard for payment review, reports and user bans; Telegram admin commands for the same core operations
- The admin Telegram menu includes an **Admin** button that opens the secure browser sign-in page, plus an **Open App** button; send `/start` to refresh an existing keyboard.
- Telegram signup pre-fills the Telegram display name and username; phone sharing requires the user to approve Telegram's contact prompt.
- SQLite database for local development; PostgreSQL for Vercel production

## Requirements
- Python 3.10+ (Python 3.13 recommended with the pinned dependencies)
- A Telegram bot token from **@BotFather**
- A public HTTPS URL for the Mini App in production (Telegram Web Apps require HTTPS)
- Windows, macOS or Linux

## 1. Install
Unzip the project, open a terminal in the `meet_match_telegram` folder:

### Windows PowerShell
```powershell
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
notepad .env
```

### macOS/Linux
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
nano .env
```

## 2. Configure `.env`
- `BOT_TOKEN`: paste your token from @BotFather. Never share it. This is required for Telegram sign-in and bot commands.
- `ADMIN_ID=7902432584`: configured as requested. The admin must start the bot once before the bot can message them.
- `WEBAPP_URL`: your public HTTPS Mini App URL.
- `BOT_MODE`: `polling` for local/Render, `webhook` for Vercel. Vercel refuses to start in polling mode.
- `TELEGRAM_WEBHOOK_SECRET`: required by the production Telegram webhook.
- `TELEBIRR_ACCOUNT` and `CBE_ACCOUNT`: replace the placeholders with your official receiving account details.
- `PREMIUM_PRICE_ETB`: set your price.
- `DATABASE_URL`: SQLite locally (`sqlite:///./meet_match.db`); PostgreSQL on Vercel.

## 3. Run locally
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```
The local web page is at `http://127.0.0.1:8000`, but Telegram cannot load localhost from a user's phone. For Telegram testing, deploy to an HTTPS host or use a secure HTTPS tunnel. Set `WEBAPP_URL` to that exact URL, restart the app, and configure the bot's menu button in BotFather if desired. The Telegram Login Widget is available only on HTTPS and requires the site domain to be registered with BotFather; on localhost, use the Open Mini App in Telegram link instead.

Locally, the bot polling process and API run together when `BOT_TOKEN` is configured and `BOT_MODE=polling`. Without a token, the HTTP app can start for frontend checks, but Telegram sign-in and bot features will not work. Do not run multiple copies with the same bot token.

The local SQLite database is created automatically on first startup. Existing SQLite databases receive missing columns automatically. PostgreSQL startup widens Telegram ID columns to 64-bit integers in place, preserving existing rows. Local photos are stored under `app/static/uploads`; back up that folder along with the database. Vercel uses PostgreSQL and Blob instead.

## 4. Bot setup
1. Open Telegram and message @BotFather.
2. Create a bot with `/newbot`.
3. Copy its token into `.env`.
4. Set the bot description and profile photo if desired.
5. Set the bot's Main Mini App URL to your deployed HTTPS `WEBAPP_URL` in BotFather. This lets `?startapp` links open the Mini App directly.
6. Use BotFather's `/setdomain` command to register the same HTTPS hostname for the Telegram Login Widget.
7. Start your bot with `/start`.

Telegram's command menu lists regular user commands for everyone and adds admin commands only in the configured administrator's chat. This is configured for both polling and webhook startup, so the admin can discover `/admin` without publishing it to all users. Admin-only handlers still verify the sender's Telegram ID. Admin commands include `/admin`, `/users`, `/payments`, `/reports`, `/approve PAYMENT_ID`, `/reject PAYMENT_ID`, `/resolve REPORT_ID`, `/ban TELEGRAM_ID` and `/unban TELEGRAM_ID`. Approve a payment only after confirming its transaction reference in the actual payment account.

For admin access in Telegram, tap **Admin** in the bot menu to open `/ladmin` in a browser, or send `/admin` for a text summary and sign-in link. Both are restricted to the Telegram ID configured as `ADMIN_ID`. The browser page uses Telegram's Login Widget and requires HTTPS and the same domain configured with BotFather. Telegram controls when and whether it sends a login code; KONJJOO cannot override Telegram's delivery. There is no shared admin password.

## 5. Payment verification
This application uses **manual transfer verification**, not an automatic bank API:
1. User opens Premium and sees your configured payment account instructions.
2. User transfers the displayed amount using Telebirr or CBE Birr.
3. User enters the transaction reference in the Mini App.
4. Admin runs `/payments` and checks the reference against the actual bank/Telebirr transaction record.
5. Admin runs `/approve PAYMENT_ID` or `/reject PAYMENT_ID`.
6. Approval activates premium and notifies the user.

Never approve based only on a screenshot. Check the actual transaction in the merchant/bank account. Do not ask users to provide PINs, OTPs or passwords.

## Important production work before launch
This is a starter implementation, not a fully audited production service. Before public launch:
- Add admin audit logs and review the Telegram-based admin access model for your deployment.
- Configure automated database and photo backups, HTTPS and secure hosting.
- Add rate limits, spam prevention, moderation queue, account deletion/export and privacy policy.
- Add image moderation and durable private photo storage. The current uploader limits files to 5 MB and checks JPEG/PNG/WebP signatures; do not accept arbitrary user-supplied image URLs.
- Add real payment-provider integration only through authorized merchant APIs and verified callbacks. Never treat a client-side success message as proof of payment.
- Add pagination and consider WebSockets if usage outgrows the current short-interval chat polling.
- Consider requiring users to verify their age through a lawful, privacy-preserving process; a typed age alone is not proof of age.
- Have local legal/privacy requirements reviewed before operating a dating service.

## API overview
All user and admin endpoints require valid Telegram Mini App `initData`; profile creation validates it directly. `/api/config` is public and contains only payment display configuration.
- `POST /api/profile`
- `POST /api/profile/photo`
- `GET /api/me`
- `GET /api/discover`
- `POST /api/like`
- `POST /api/pass`
- `GET /api/matches`
- `GET /api/premium/likes` (active premium members only)
- `GET /api/messages/{telegram_id}`
- `POST /api/messages`
- `POST /api/payments`
- `POST /api/telegram/webhook` (Telegram only; requires its configured secret header)
- `POST /api/block/{telegram_id}`
- `POST /api/report`
- `/api/admin/*` (configured admin Telegram ID only)

The frontend sends Telegram's `initData` in the `X-Telegram-Init-Data` header. Do not replace this with a user ID supplied by JavaScript.
