import asyncio
import logging
import os
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandObject
from aiogram.types import (
    BotCommand,
    BotCommandScopeChat,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message as TgMessage,
    ReplyKeyboardMarkup,
    Update,
    WebAppInfo,
)
from app.database import SessionLocal
from app.models import User, Payment, Match, Report, Like, Pass, Message, AppSetting
from app.subscriptions import activate_premium, premium_is_active
from sqlalchemy import or_

logger = logging.getLogger(__name__)
POLLING_RETRY_DELAY_SECONDS = 5
ADMIN_ID=int(os.getenv("ADMIN_ID","7902432584"))
configured_webapp_url=os.getenv("WEBAPP_URL","").strip()
WEBAPP_URL=configured_webapp_url if configured_webapp_url.lower().startswith("https://") else "https://konjjo.onrender.com/"
ADMIN_LOGIN_URL=f"{WEBAPP_URL.rstrip('/')}/ladmin"

def get_payment_accounts():
    keys = (
        "TELEBIRR_ACCOUNT", "CBE_ACCOUNT",
        "TELEBIRR_ACCOUNT_HOLDER", "CBE_ACCOUNT_HOLDER",
    )
    with SessionLocal() as db:
        settings = {
            setting.key: setting.value
            for setting in db.query(AppSetting).filter(AppSetting.key.in_(keys)).all()
        }
    return (
        settings.get("TELEBIRR_ACCOUNT") or os.getenv("TELEBIRR_ACCOUNT", "Not configured"),
        settings.get("CBE_ACCOUNT") or os.getenv("CBE_ACCOUNT", "Not configured"),
        settings.get("TELEBIRR_ACCOUNT_HOLDER") or os.getenv("TELEBIRR_ACCOUNT_HOLDER", ""),
        settings.get("CBE_ACCOUNT_HOLDER") or os.getenv("CBE_ACCOUNT_HOLDER", ""),
    )

def is_admin(m): return m.from_user and m.from_user.id == ADMIN_ID

def save_payment_account(key: str, value: str):
    with SessionLocal.begin() as db:
        setting = db.get(AppSetting, key)
        if setting is None:
            db.add(AppSetting(key=key, value=value))
        else:
            setting.value = value

def bot_commands():
    user_commands=[
        BotCommand(command="start",description="Open or start KONJJOO"),
        BotCommand(command="register",description="Register from Telegram"),
        BotCommand(command="profile",description="View profile"),
        BotCommand(command="matches",description="View matches"),
        BotCommand(command="likes",description="View incoming likes"),
        BotCommand(command="activity",description="View account activity"),
        BotCommand(command="premium",description="Premium payment methods"),
        BotCommand(command="deposit",description="Submit a deposit"),
        BotCommand(command="payment",description="View latest payment"),
        BotCommand(command="help",description="Show all commands"),
    ]
    admin_commands=user_commands+[BotCommand(command="admin",description="Admin dashboard"),BotCommand(command="payments",description="Pending payments"),BotCommand(command="approve_deposit",description="Approve a deposit"),BotCommand(command="reject_deposit",description="Reject a deposit"),BotCommand(command="setpayment",description="Set payment account")]
    return user_commands, admin_commands


def bot_help_text(admin: bool) -> str:
    text = (
        "/start - open app\n/register - register from Telegram\n"
        "/profile - profile status\n/matches - matches\n"
        "/likes - incoming likes (premium)\n/activity - account activity\n"
        "/like USER_ID - like a user\n/pass USER_ID - pass a user\n"
        "/chat USER_ID MESSAGE - send matched chat\n/premium - payment methods\n"
        "/deposit METHOD REFERENCE - submit a deposit\n/payment - payment status"
    )
    if admin:
        text += (
            "\n/admin - admin dashboard\n/setpayment METHOD ACCOUNT - admin payment setup"
            "\n/approve_deposit ID - admin approve\n/reject_deposit ID - admin reject"
        )
    return text


async def configure_bot_commands(bot: Bot):
    user_commands, admin_commands = bot_commands()
    await bot.set_my_commands(user_commands)
    await bot.set_my_commands(
        admin_commands,
        scope=BotCommandScopeChat(chat_id=ADMIN_ID),
    )


async def configure_webhook_bot_commands():
    token = os.getenv("BOT_TOKEN", "")
    if not token:
        raise RuntimeError("Set BOT_TOKEN before configuring Telegram bot commands.")
    bot = Bot(token)
    try:
        await configure_bot_commands(bot)
    finally:
        await bot.session.close()


def admin_menu():
    return ReplyKeyboardMarkup(keyboard=[
        [
            KeyboardButton(text="Open App", web_app=WebAppInfo(url=WEBAPP_URL)),
            KeyboardButton(text="Admin"),
            KeyboardButton(text="Users"),
        ],
        [KeyboardButton(text="Payments")],
        [KeyboardButton(text="Approve Deposit"), KeyboardButton(text="Reject Deposit"), KeyboardButton(text="Set Payment")],
        [KeyboardButton(text="Ban"), KeyboardButton(text="Reports"), KeyboardButton(text="Help")],
    ], resize_keyboard=True)


def admin_login_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Open Admin Sign In", url=ADMIN_LOGIN_URL)],
    ])


def build_dispatcher() -> Dispatcher:
    dp=Dispatcher()

    def user_menu():
        open_app=KeyboardButton(text="Open App",web_app=WebAppInfo(url=WEBAPP_URL))
        return ReplyKeyboardMarkup(keyboard=[
            [open_app,KeyboardButton(text="Register"),KeyboardButton(text="Profile")],
            [KeyboardButton(text="Matches"),KeyboardButton(text="Likes"),KeyboardButton(text="Activity")],
            [KeyboardButton(text="Premium"),KeyboardButton(text="Deposit"),KeyboardButton(text="Help")],
        ],resize_keyboard=True)

    @dp.message(Command("start","app"))
    async def start(m:TgMessage):
        welcome="Welcome to Meet & Match! This service is for adults aged 18+. Create your profile and discover people. Be respectful and never send money to other users."
        kb=admin_menu() if is_admin(m) else user_menu()
        await m.answer(welcome,reply_markup=kb)

    @dp.message(Command("profile"))
    async def profile(m:TgMessage):
        db=SessionLocal()
        try:
            u=db.query(User).filter_by(tg_id=m.from_user.id).first()
            await m.answer("No profile yet. Use /app." if not u else f"Your profile: {u.name}, {u.age}, {u.city or 'city not set'}")
        finally: db.close()

    @dp.message(Command("register"))
    async def register(m:TgMessage):
        db=SessionLocal()
        try:
            user=db.query(User).filter_by(tg_id=m.from_user.id).first()
            if user:
                return await m.answer("You are already registered.")
            name=(m.from_user.full_name or "Telegram User").strip()[:80]
            user=User(tg_id=m.from_user.id,name=name,age=18,gender="",interested_in="Everyone",
                      is_adult_verified=True)
            db.add(user); db.commit()
            await m.answer("Registration complete. Use /profile, /matches, /likes, /activity or /deposit.")
        finally:
            db.close()

    @dp.message(Command("matches"))
    async def matches(m:TgMessage):
        db=SessionLocal()
        try:
            ms=db.query(Match).filter((Match.user_a==m.from_user.id)|(Match.user_b==m.from_user.id)).all()
            ids=[x.user_b if x.user_a==m.from_user.id else x.user_a for x in ms]
            people=db.query(User).filter(User.tg_id.in_(ids)).all() if ids else []
            await m.answer("Your matches:\n"+"\n".join(f"• {p.name} ({p.age})" for p in people) if people else "You have no matches yet. Open /app to discover people.")
        finally: db.close()

    @dp.message(Command("likes"))
    async def likes(m:TgMessage):
        db=SessionLocal()
        try:
            user=db.query(User).filter_by(tg_id=m.from_user.id).first()
            if not user:
                return await m.answer("Register first with /register.")
            if not premium_is_active(user):
                return await m.answer("Premium is required to view incoming likes.")
            incoming=db.query(Like).filter_by(to_tg=m.from_user.id).all()
            ids=[like.from_tg for like in incoming]
            people=db.query(User).filter(User.tg_id.in_(ids)).all() if ids else []
            await m.answer("People who liked you:\n"+"\n".join(f"• {p.name} ({p.age})" for p in people) if people else "No incoming likes yet.")
        finally:
            db.close()

    @dp.message(Command("activity"))
    async def activity(m:TgMessage):
        db=SessionLocal()
        try:
            if not db.query(User).filter_by(tg_id=m.from_user.id).first():
                return await m.answer("Register first with /register.")
            match_count=db.query(Match).filter(or_(Match.user_a==m.from_user.id,Match.user_b==m.from_user.id)).count()
            like_count=db.query(Like).filter_by(to_tg=m.from_user.id).count()
            message_count=db.query(Message).filter(or_(Message.sender_tg==m.from_user.id,Message.receiver_tg==m.from_user.id)).count()
            await m.answer(f"Your activity\nMatches: {match_count}\nIncoming likes: {like_count}\nMessages: {message_count}")
        finally:
            db.close()

    @dp.message(Command("like"))
    async def like_profile(m:TgMessage,c:CommandObject):
        try:
            target_id=int(c.args)
        except (TypeError,ValueError):
            return await m.answer("Usage: /like TELEGRAM_USER_ID")
        db=SessionLocal()
        try:
            user=db.query(User).filter_by(tg_id=m.from_user.id).first()
            target=db.query(User).filter_by(tg_id=target_id,is_banned=False).first()
            if not user or not target or target.tg_id==user.tg_id:
                return await m.answer("Register first and provide a valid target user ID.")
            if not db.query(Like).filter_by(from_tg=user.tg_id,to_tg=target.tg_id).first():
                db.add(Like(from_tg=user.tg_id,to_tg=target.tg_id))
            mutual=db.query(Like).filter_by(from_tg=target.tg_id,to_tg=user.tg_id).first()
            if mutual:
                a,b=sorted([user.tg_id,target.tg_id])
                if not db.query(Match).filter_by(user_a=a,user_b=b).first():
                    db.add(Match(user_a=a,user_b=b))
                result=f"Mutual match created with {target.name}. It is visible in /matches and the Mini App."
            else:
                result=f"Like sent to {target.name}. It is visible in the Mini App."
            db.commit()
            await m.answer(result)
        finally:
            db.close()

    @dp.message(Command("pass"))
    async def pass_profile(m:TgMessage,c:CommandObject):
        try:
            target_id=int(c.args)
        except (TypeError,ValueError):
            return await m.answer("Usage: /pass TELEGRAM_USER_ID")
        db=SessionLocal()
        try:
            user=db.query(User).filter_by(tg_id=m.from_user.id).first()
            target=db.query(User).filter_by(tg_id=target_id).first()
            if not user or not target or target.tg_id==user.tg_id:
                return await m.answer("Register first and provide a valid target user ID.")
            if not db.query(Pass).filter_by(from_tg=user.tg_id,to_tg=target.tg_id).first():
                db.add(Pass(from_tg=user.tg_id,to_tg=target.tg_id))
                db.commit()
            await m.answer("Pass saved. It is reflected in the Mini App discovery list.")
        finally:
            db.close()

    @dp.message(Command("chat"))
    async def chat(m:TgMessage,c:CommandObject):
        parts=(c.args or "").split(maxsplit=1)
        if len(parts)!=2:
            return await m.answer("Usage: /chat TELEGRAM_USER_ID MESSAGE")
        try:
            target_id=int(parts[0])
        except ValueError:
            return await m.answer("Usage: /chat TELEGRAM_USER_ID MESSAGE")
        body=parts[1].strip()
        db=SessionLocal()
        try:
            a,b=sorted([m.from_user.id,target_id])
            if not db.query(Match).filter_by(user_a=a,user_b=b).first():
                return await m.answer("Chat is available only after a mutual match.")
            if not body:
                return await m.answer("Message cannot be empty.")
            db.add(Message(sender_tg=m.from_user.id,receiver_tg=target_id,body=body))
            db.commit()
            await m.answer("Message sent. It is visible in the Mini App chat.")
        finally:
            db.close()

    @dp.message(Command("premium"))
    async def premium(m:TgMessage):
        telebirr,cbe,telebirr_holder,cbe_holder=get_payment_accounts()
        telebirr_details=f"{telebirr_holder}\n{telebirr}" if telebirr_holder else telebirr
        cbe_details=f"{cbe_holder}\n{cbe}" if cbe_holder else cbe
        await m.answer(f"Premium payment methods:\nTelebirr:\n{telebirr_details}\nCBE Birr:\n{cbe_details}\nSend a request with /deposit METHOD REFERENCE.")

    @dp.message(Command("payment"))
    async def payment(m:TgMessage):
        db=SessionLocal()
        try:
            p=db.query(Payment).filter_by(tg_id=m.from_user.id).order_by(Payment.id.desc()).first()
            await m.answer("No payment request found." if not p else f"Latest payment #{p.id}: {p.status.upper()} ({p.method}, {p.amount} ETB).")
        finally: db.close()

    @dp.message(Command("deposit"))
    async def deposit(m:TgMessage,c:CommandObject):
        try:
            parts=(c.args or "").split(maxsplit=1)
            if len(parts)!=2:
                return await m.answer("Usage: /deposit Telebirr REFERENCE")
            method,reference=parts
            if method.lower() not in ("telebirr","cbe","cbebirr"):
                return await m.answer("Method must be Telebirr or CBE Birr.")
            if method.lower()=="cbe" or method.lower()=="cbebirr": method="CBE Birr"
            elif method.lower()=="telebirr": method="Telebirr"
            if not reference.strip():
                return await m.answer("Provide the transaction reference.")
        except (TypeError,ValueError):
            return await m.answer("Usage: /deposit Telebirr REFERENCE")
        db=SessionLocal()
        try:
            user=db.query(User).filter_by(tg_id=m.from_user.id).first()
            if not user:
                return await m.answer("Register first with /register.")
            amount=int(os.getenv("PREMIUM_PRICE_ETB","100"))
            payment=Payment(tg_id=m.from_user.id,method=method,reference=reference.strip()[:120],amount=amount)
            db.add(payment); db.commit()
            await m.answer(f"Deposit #{payment.id} submitted for admin verification.")
        finally:
            db.close()

    @dp.message(Command("help"))
    async def help_cmd(m:TgMessage):
        await m.answer(bot_help_text(is_admin(m)))

    @dp.message(Command("admin"))
    async def admin(m:TgMessage):
        if not is_admin(m): return await m.answer("Not authorized.")
        db=SessionLocal()
        try:
            users=db.query(User).count(); pending=db.query(Payment).filter_by(status="pending").count()
            reports=db.query(Report).filter_by(status="open").count()
            await m.answer(
                f"ADMIN DASHBOARD\nUsers: {users}\nPending payments: {pending}\nOpen reports: {reports}\nUse /payments, /reports, /users, /approve ID, /reject ID, /resolve ID, /ban ID, /unban ID.",
                reply_markup=admin_login_keyboard(),
            )
        finally: db.close()

    @dp.message(Command("users"))
    async def users(m:TgMessage):
        if not is_admin(m): return await m.answer("Not authorized.")
        db=SessionLocal()
        try:
            rows=db.query(User).order_by(User.created_at.desc()).limit(100).all()
            if not rows:
                return await m.answer("Registered users: 0")
            lines=[f"{u.name or 'Unnamed'} — ID: {u.tg_id}" for u in rows]
            await m.answer(f"Registered users ({len(rows)}):\n"+"\n".join(lines))
        finally:
            db.close()

    @dp.message(Command("reports"))
    async def reports(m:TgMessage):
        if not is_admin(m): return await m.answer("Not authorized.")
        db=SessionLocal()
        try:
            rows=db.query(Report).filter_by(status="open").order_by(Report.id.asc()).limit(30).all()
            await m.answer("Open reports:\n"+("\n".join(f"#{r.id} user {r.reporter_tg} reported {r.reported_tg}: {r.reason}" for r in rows) if rows else "None"))
        finally: db.close()

    @dp.message(Command("resolve"))
    async def resolve(m:TgMessage,c:CommandObject):
        if not is_admin(m): return await m.answer("Not authorized.")
        try: report_id=int(c.args)
        except (TypeError,ValueError): return await m.answer("Usage: /resolve REPORT_ID")
        db=SessionLocal()
        try:
            item=db.query(Report).filter_by(id=report_id,status="open").first()
            if not item: return await m.answer("Open report not found.")
            item.status="resolved"; db.commit()
            await m.answer(f"Report #{report_id} resolved.")
        finally: db.close()

    @dp.message(Command("payments"))
    async def payments(m:TgMessage):
        if not is_admin(m): return await m.answer("Not authorized.")
        db=SessionLocal()
        try:
            rows=db.query(Payment).filter_by(status="pending").order_by(Payment.id.asc()).limit(30).all()
            if not rows:
                return await m.answer("No pending payments.")
            for payment in rows:
                keyboard = InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(text="Approve", callback_data=f"approve_payment:{payment.id}"),
                    InlineKeyboardButton(text="Reject", callback_data=f"reject_payment:{payment.id}"),
                ]])
                await m.answer(
                    f"Payment #{payment.id}\nUser: {payment.tg_id}\nMethod: {payment.method}\n"
                    f"Amount: {payment.amount} ETB\nReference: {payment.reference}",
                    reply_markup=keyboard,
                )
        finally: db.close()

    @dp.callback_query(F.data.startswith("approve_payment:"))
    async def approve_payment_callback(callback):
        await review_payment_callback(callback, approved=True)

    @dp.callback_query(F.data.startswith("reject_payment:"))
    async def reject_payment_callback(callback):
        await review_payment_callback(callback, approved=False)

    async def review_payment_callback(callback, approved):
        if not is_admin(callback.message):
            return await callback.answer("Not authorized.", show_alert=True)
        try:
            payment_id = int(callback.data.rsplit(":", 1)[1])
        except (TypeError, ValueError):
            return await callback.answer("Invalid payment.", show_alert=True)
        db = SessionLocal()
        try:
            payment = db.query(Payment).filter_by(id=payment_id).first()
            if not payment:
                return await callback.answer("Payment not found.", show_alert=True)
            if payment.status != "pending":
                return await callback.answer(f"Payment is already {payment.status}.", show_alert=True)
            user = db.query(User).filter_by(tg_id=payment.tg_id).first()
            if not user:
                return await callback.answer("User account not found.", show_alert=True)
            payment.status = "approved" if approved else "rejected"
            if approved:
                activate_premium(user)
            db.commit()
            await callback.message.edit_reply_markup(reply_markup=None)
            await callback.answer(f"Payment {payment.status}.")
            await callback.message.answer(f"Payment #{payment_id} was {payment.status}.")
        finally:
            db.close()

    async def review(m, command, approved):
        if not is_admin(m): return await m.answer("FAILURE: Not authorized.")
        action="approve" if approved else "reject"
        try: pid=int(command.args)
        except (TypeError,ValueError): return await m.answer(f"FAILURE: Usage: /{action} PAYMENT_ID")
        db=SessionLocal()
        try:
            p=db.query(Payment).filter_by(id=pid).first()
            if not p: return await m.answer(f"FAILURE: Payment #{pid} was not found.")
            if p.status!="pending": return await m.answer(f"FAILURE: Payment #{pid} was already {p.status}.")
            user=db.query(User).filter_by(tg_id=p.tg_id).first()
            if not user:
                return await m.answer(f"FAILURE: Payment #{pid} belongs to a missing/unregistered user.")
            p.status="approved" if approved else "rejected"
            if approved:
                activate_premium(user)
            db.commit()
            await m.answer(f"SUCCESS: Payment #{pid} was {p.status}.")
            try: await m.bot.send_message(p.tg_id,f"Your payment #{pid} was {p.status}.")
            except Exception:
                logger.exception("Could not notify user %s about payment %s", p.tg_id, pid)
                await m.answer(f"SUCCESS: Payment #{pid} was {p.status}, but Telegram notification delivery failed.")
        finally: db.close()

    @dp.message(Command("approve"))
    async def approve(m:TgMessage,c:CommandObject): await review(m,c,True)
    @dp.message(Command("reject"))
    async def reject(m:TgMessage,c:CommandObject): await review(m,c,False)

    @dp.message(Command("approve_deposit"))
    async def approve_deposit(m:TgMessage,c:CommandObject): await review(m,c,True)
    @dp.message(Command("reject_deposit"))
    async def reject_deposit(m:TgMessage,c:CommandObject): await review(m,c,False)

    @dp.message(Command("setpayment"))
    async def setpayment(m:TgMessage,c:CommandObject):
        if not is_admin(m):
            return await m.answer("Not authorized.")
        parts=(c.args or "").split(maxsplit=1)
        if len(parts)!=2:
            return await m.answer("Usage: /setpayment Telebirr HOLDER | ACCOUNT")
        method,account=parts
        method_key={"telebirr":"TELEBIRR_ACCOUNT","cbe":"CBE_ACCOUNT","cbebirr":"CBE_ACCOUNT"}.get(method.lower())
        if not method_key:
            return await m.answer("Method must be Telebirr or CBE.")
        holder_key={"telebirr":"TELEBIRR_ACCOUNT_HOLDER","cbe":"CBE_ACCOUNT_HOLDER","cbebirr":"CBE_ACCOUNT_HOLDER"}[method.lower()]
        holder,separator,account_number=account.partition("|")
        if separator:
            save_payment_account(holder_key,holder.strip())
            account=account_number
        save_payment_account(method_key,account.strip())
        await m.answer(f"{method.capitalize()} payment account updated. It will appear in the Mini App Premium page.")

    async def set_ban(m,c,banned):
        if not is_admin(m): return await m.answer("Not authorized.")
        try: tid=int(c.args)
        except (TypeError,ValueError): return await m.answer("Provide a Telegram user ID.")
        db=SessionLocal()
        try:
            u=db.query(User).filter_by(tg_id=tid).first()
            if not u: return await m.answer("User not found.")
            u.is_banned=banned; db.commit()
            await m.answer("User banned." if banned else "User unbanned.")
        finally: db.close()

    @dp.message(Command("ban"))
    async def ban(m:TgMessage,c:CommandObject): await set_ban(m,c,True)
    @dp.message(Command("unban"))
    async def unban(m:TgMessage,c:CommandObject): await set_ban(m,c,False)

    @dp.message(F.contact)
    async def save_telegram_contact(m: TgMessage):
        if not m.from_user or not m.contact or m.contact.user_id != m.from_user.id:
            return await m.answer("Please share your own phone number from Telegram.")
        db = SessionLocal()
        try:
            user = db.query(User).filter_by(tg_id=m.from_user.id).first()
            if not user:
                user = User(
                    tg_id=m.from_user.id,
                    name=(m.from_user.full_name or "Telegram User")[:80],
                    age=0,
                    gender="",
                    interested_in="",
                    telegram_username=m.from_user.username or "",
                    phone_number=m.contact.phone_number,
                    is_adult_verified=False,
                )
                db.add(user)
            else:
                user.phone_number = m.contact.phone_number
                if m.from_user.username:
                    user.telegram_username = m.from_user.username
            db.commit()
            await m.answer(
                "Your phone number is linked. Return to KONJJOO to finish signup.",
                reply_markup=user_menu(),
            )
        finally:
            db.close()

    @dp.message(F.text)
    async def menu_button(m:TgMessage):
        text=(m.text or "").strip()
        if text=="Open App":
            return
        if text=="Register": return await register(m)
        if text=="Profile": return await profile(m)
        if text=="Matches": return await matches(m)
        if text=="Likes": return await likes(m)
        if text=="Activity": return await activity(m)
        if text=="Premium": return await premium(m)
        if text=="Deposit": return await m.answer("Usage: /deposit Telebirr REFERENCE or /deposit CBE REFERENCE")
        if text=="Help": return await help_cmd(m)
        if not is_admin(m): return
        if text=="Admin":
            if not is_admin(m):
                return
            return await m.answer(
                "Open the secure browser sign-in page:",
                reply_markup=admin_login_keyboard(),
            )
        if text=="Users": return await users(m)
        if text=="Payments": return await payments(m)
        if text=="Approve Deposit": return await m.answer("Send /approve_deposit PAYMENT_ID")
        if text=="Reject Deposit": return await m.answer("Send /reject_deposit PAYMENT_ID")
        if text=="Set Payment": return await m.answer("Usage: /setpayment Telebirr ACCOUNT or /setpayment CBE ACCOUNT")
        if text=="Ban": return await m.answer("Usage: /ban TELEGRAM_ID")
        if text=="Reports": return await reports(m)

    return dp


async def start_bot():
    token = os.getenv("BOT_TOKEN", "")
    if not token:
        raise RuntimeError("Set BOT_TOKEN before starting bot polling.")
    while True:
        bot = Bot(token)
        try:
            await configure_bot_commands(bot)
            await build_dispatcher().start_polling(bot)
            logger.warning("Telegram polling stopped unexpectedly; restarting.")
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception(
                "Telegram polling failed; retrying in %s seconds.",
                POLLING_RETRY_DELAY_SECONDS,
            )
        finally:
            try:
                await bot.session.close()
            except Exception:
                logger.exception("Failed to close the Telegram bot session.")
        await asyncio.sleep(POLLING_RETRY_DELAY_SECONDS)


async def dispatch_webhook_update(update_data: dict):
    token = os.getenv("BOT_TOKEN", "")
    if not token:
        raise RuntimeError("Set BOT_TOKEN before processing Telegram webhooks.")
    bot = Bot(token)
    try:
        update = Update.model_validate(update_data, context={"bot": bot})
        await build_dispatcher().feed_update(bot, update)
    finally:
        await bot.session.close()
