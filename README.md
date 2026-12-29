# Meet & Match — Telegram Dating Mini App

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

Python + FastAPI + aiogram + SQLite application. The Mini App is opened from Telegram and validates Telegram's signed `initData` on the server. Only users who mutually liked each other can message.

## Included
- Telegram bot commands: `/start`, `/app`, `/profile`, `/matches`, `/premium`, `/payment`, `/help`
- Admin commands restricted to `ADMIN_ID`: `/admin`, `/users`, `/payments`, `/approve PAYMENT_ID`, `/reject PAYMENT_ID`, `/ban TELEGRAM_ID`, `/unban TELEGRAM_ID`
- 18+ profile registration, JPEG/PNG/WebP photo uploads, discover, like/pass, mutual matches
- Matched-only messaging, block and report
- Manual Telebirr and CBE Birr payment-reference submission and admin approval; approved premium lasts 30 days and unlocks seeing incoming likes
- Telegram Mini App admin dashboard for payment review, reports and user bans; Telegram admin commands for the same core operations
- The admin Telegram menu includes an Open App button; send `/start` to refresh an existing keyboard.
- Telegram signup pre-fills the Telegram display name and username; phone sharing requires the user to approve Telegram's contact prompt.
- SQLite database for beginner-friendly local testing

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
- `TELEBIRR_ACCOUNT` and `CBE_ACCOUNT`: replace the placeholders with your official receiving account details.
- `PREMIUM_PRICE_ETB`: set your price.
- `DATABASE_URL`: keep the supplied `sqlite:///./meet_match.db` value. The backend accepts SQLite only.

## 3. Run locally
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```
The local web page is at `http://127.0.0.1:8000`, but Telegram cannot load localhost from a user's phone. For Telegram testing, deploy to an HTTPS host or use a secure HTTPS tunnel. Set `WEBAPP_URL` to that exact URL, restart the app, and configure the bot's menu button in BotFather if desired. The Telegram Login Widget is available only on HTTPS and requires the site domain to be registered with BotFather; on localhost, use the Open Mini App in Telegram link instead.

The bot polling process and API run together in the same Python process when `BOT_TOKEN` is configured. Without a token, the HTTP app can start for frontend checks, but Telegram sign-in and bot features will not work. Do not run multiple copies with the same bot token.

The SQLite database is created automatically on first startup. Existing SQLite databases receive the `premium_until` column automatically. Uploaded photos are stored locally under `app/static/uploads`; back up that folder along with the database.

## 4. Bot setup
1. Open Telegram and message @BotFather.
2. Create a bot with `/newbot`.
3. Copy its token into `.env`.
4. Set the bot description and profile photo if desired.
5. Set the bot's Main Mini App URL to your deployed HTTPS `WEBAPP_URL` in BotFather. This lets `?startapp` links open the Mini App directly.
6. Use BotFather's `/setdomain` command to register the same HTTPS hostname for the Telegram Login Widget.
7. Start your bot with `/start`.

The administrator can open the Mini App with the configured Telegram account to access its Admin tab. Telegram commands include `/admin`, `/users`, `/payments`, `/reports`, `/approve PAYMENT_ID`, `/reject PAYMENT_ID`, `/resolve REPORT_ID`, `/ban TELEGRAM_ID` and `/unban TELEGRAM_ID`. Approve a payment only after confirming its transaction reference in the actual payment account.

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
- Configure automated SQLite and photo backups, HTTPS and secure hosting.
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
- `POST /api/block/{telegram_id}`
- `POST /api/report`
- `/api/admin/*` (configured admin Telegram ID only)

The frontend sends Telegram's `initData` in the `X-Telegram-Init-Data` header. Do not replace this with a user ID supplied by JavaScript.
