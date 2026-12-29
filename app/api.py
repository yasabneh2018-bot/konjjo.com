import asyncio
import hmac
import logging
import os
import uuid
import hashlib
import secrets
from math import asin, cos, radians, sin, sqrt
from pathlib import Path
from fastapi import APIRouter, Cookie, Depends, File, Header, HTTPException, Request, Response, UploadFile
from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_
from app.database import SessionLocal
from app.models import User, Like, Match, Payment, Message, Block, Report, Pass, AppSetting
from app.security import (
    create_telegram_session,
    verify_telegram_init_data,
    verify_telegram_login,
    verify_telegram_session,
)
from app.subscriptions import activate_premium, premium_is_active
from app.bot import dispatch_webhook_update

router = APIRouter(prefix="/api")
logger = logging.getLogger(__name__)
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(Path(__file__).parent / "static" / "uploads")))
MAX_PHOTO_SIZE = 5 * 1024 * 1024
NEARBY_RADIUS_KM = 25
EARTH_RADIUS_KM = 6371.0088
PROFILE_INTEREST_OPTIONS = {
    "Music", "Fashion", "Travel", "Sport", "Technology", "Love", "Fitness",
    "Food", "Art", "Nature", "Reading", "Movies", "Gaming", "Business", "Pets",
}

def db_session():
    db = SessionLocal()
    try: yield db
    finally: db.close()

def current_user(
    x_telegram_init_data: str = Header(default=""),
    tg_session: str = Cookie(default=""),
    db: Session = Depends(db_session),
):
    try:
        if x_telegram_init_data:
            tg = int(verify_telegram_init_data(x_telegram_init_data)["id"])
        else:
            tg = verify_telegram_session(tg_session)
    except (KeyError, TypeError, ValueError) as e:
        raise HTTPException(401, str(e))
    user = db.query(User).filter_by(tg_id=tg).first()
    if not user: raise HTTPException(404, "Complete your profile first.")
    is_admin = user.tg_id == int(os.getenv("ADMIN_ID", "7902432584"))
    if user.is_banned and not is_admin: raise HTTPException(403, "Your account is restricted.")
    if not is_admin and (not user.gender or not user.interested_in):
        raise HTTPException(404, "Complete your profile first.")
    if not is_admin and (not user.is_adult_verified or user.age < 18):
        raise HTTPException(403, "18+ verification required.")
    return user

def admin_user(user: User = Depends(current_user)):
    if user.tg_id != int(os.getenv("ADMIN_ID", "7902432584")):
        raise HTTPException(403, "Administrator access required.")
    return user

class ProfileIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    age: int = Field(ge=18, le=99)
    gender: str
    interested_in: str
    city: str = Field(default="", max_length=80)
    occupation: str = Field(default="", max_length=80)
    bio: str = Field(default="", max_length=300)
    interests: list[str] = Field(default_factory=list, max_length=12)

    @field_validator("interests")
    @classmethod
    def validate_interests(cls, values: list[str]) -> list[str]:
        if any(value not in PROFILE_INTEREST_OPTIONS for value in values):
            raise ValueError("Choose valid interests.")
        return list(dict.fromkeys(values))

class NearbySearchIn(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)

class LikeIn(BaseModel):
    target_id: int

class PassIn(BaseModel):
    target_id: int

class PaymentIn(BaseModel):
    method: str
    reference: str = Field(min_length=3, max_length=120)

class MessageIn(BaseModel):
    target_id: int
    body: str = Field(min_length=1, max_length=1000)

class ReportIn(BaseModel):
    target_id: int
    reason: str = Field(min_length=3, max_length=300)

class ReviewIn(BaseModel):
    status: str

class BanIn(BaseModel):
    banned: bool


class EmailAuthIn(BaseModel):
    name: str = Field(default="", max_length=80)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)


class TelegramLoginIn(BaseModel):
    id: int
    first_name: str = ""
    last_name: str = ""
    username: str = ""
    photo_url: str = ""
    auth_date: int
    hash: str

def matched(db, a, b):
    x, y = sorted([a, b])
    return db.query(Match).filter_by(user_a=x, user_b=y).first() is not None

def blocked_either(db, a, b):
    return db.query(Block).filter(or_(and_(Block.blocker_tg==a, Block.blocked_tg==b),
                                      and_(Block.blocker_tg==b, Block.blocked_tg==a))).first() is not None

def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200000).hex()
    return f"pbkdf2_sha256${salt}${derived}"


def verify_password(password: str, password_hash: str) -> bool:
    try:
        algorithm, salt, expected = password_hash.split("$", 2)
        if algorithm != "pbkdf2_sha256":
            return False
        derived = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200000).hex()
        return secrets.compare_digest(derived, expected)
    except (TypeError, ValueError):
        return False


def email_account_id(email: str) -> int:
    digest = hashlib.sha256(email.lower().encode()).digest()[:8]
    return int.from_bytes(digest, "big") & 0x3fffffffffff


@router.post("/auth/email/signup")
def email_signup(data: EmailAuthIn, response: Response, db: Session = Depends(db_session)):
    email = data.email.strip().lower()
    if db.query(User).filter_by(email=email).first():
        raise HTTPException(409, "An account with this email already exists.")
    telegram_id = email_account_id(email)
    if db.query(User).filter_by(tg_id=telegram_id).first():
        raise HTTPException(409, "This account is already registered.")
    name = data.name.strip() or email.split("@", 1)[0][:80]
    user = User(tg_id=telegram_id, email=email, password_hash=hash_password(data.password),
                name=name, age=18, gender="", interested_in="Everyone", is_adult_verified=True)
    db.add(user)
    db.commit()
    session = create_telegram_session(telegram_id)
    response.set_cookie("tg_session", session, max_age=30 * 86400, httponly=True,
                        samesite="lax", secure=os.getenv("COOKIE_SECURE", "0") == "1")
    return {"ok": True, "authenticated": True, "has_profile": False}


@router.post("/auth/email/login")
def email_login(data: EmailAuthIn, response: Response, db: Session = Depends(db_session)):
    email = data.email.strip().lower()
    user = db.query(User).filter_by(email=email).first()
    if not user or not user.password_hash or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password.")
    session = create_telegram_session(user.tg_id)
    response.set_cookie("tg_session", session, max_age=30 * 86400, httponly=True,
                        samesite="lax", secure=os.getenv("COOKIE_SECURE", "0") == "1")
    has_profile = bool(user.gender and user.interested_in)
    return {"ok": True, "authenticated": True, "has_profile": has_profile}


@router.post("/auth/telegram")
def telegram_login(data: TelegramLoginIn, response: Response, db: Session = Depends(db_session)):
    try:
        login = verify_telegram_login(data.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(401, str(exc))
    telegram_id = login["id"]
    user = db.query(User).filter_by(tg_id=telegram_id).first()
    if user and data.username:
        user.telegram_username = data.username[:32]
        db.commit()
    session = create_telegram_session(telegram_id)
    response.set_cookie(
        "tg_session", session, max_age=30 * 86400, httponly=True,
        samesite="lax", secure=os.getenv("COOKIE_SECURE", "0") == "1",
    )
    return {
        "ok": True,
        "authenticated": True,
        "has_profile": bool(user and user.gender and user.interested_in),
        "name": data.first_name,
    }


@router.post("/auth/admin/telegram")
def admin_telegram_login(
    data: TelegramLoginIn,
    response: Response,
    db: Session = Depends(db_session),
):
    try:
        login = verify_telegram_login(data.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(401, str(exc))

    admin_id = int(os.getenv("ADMIN_ID", "7902432584"))
    if login["id"] != admin_id:
        raise HTTPException(403, "This Telegram account is not authorized for admin access.")

    name = " ".join(
        part for part in (data.first_name, data.last_name) if part
    ).strip() or "Administrator"
    return _complete_admin_login(admin_id, name, response, db)


@router.post("/auth/admin/miniapp")
def admin_miniapp_login(
    response: Response,
    x_telegram_init_data: str = Header(default=""),
    db: Session = Depends(db_session),
):
    try:
        telegram_user = verify_telegram_init_data(x_telegram_init_data)
        telegram_id = int(telegram_user["id"])
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(401, str(exc))

    admin_id = int(os.getenv("ADMIN_ID", "7902432584"))
    if telegram_id != admin_id:
        raise HTTPException(403, "This Telegram account is not authorized for admin access.")

    name = " ".join(
        part
        for part in (telegram_user.get("first_name", ""), telegram_user.get("last_name", ""))
        if part
    ).strip() or "Administrator"
    return _complete_admin_login(admin_id, name, response, db)


def _complete_admin_login(
    admin_id: int,
    name: str,
    response: Response,
    db: Session,
):
    user = db.query(User).filter_by(tg_id=admin_id).first()
    if not user:
        user = User(
            tg_id=admin_id,
            name=name[:80],
            age=18,
            gender="",
            interested_in="",
            is_adult_verified=True,
        )
        db.add(user)
        db.commit()

    session = create_telegram_session(admin_id)
    response.set_cookie(
        "tg_session", session, max_age=30 * 86400, httponly=True,
        samesite="lax", secure=os.getenv("COOKIE_SECURE", "0") == "1",
    )
    return {"ok": True, "authenticated": True, "is_admin": True}


@router.post("/auth/logout")
def telegram_logout(response: Response):
    response.delete_cookie("tg_session", samesite="lax")
    return {"ok": True}


@router.post("/telegram/webhook")
async def telegram_webhook(request: Request):
    secret = os.getenv("TELEGRAM_WEBHOOK_SECRET", "")
    if not secret:
        raise HTTPException(503, "Telegram webhook is not configured.")
    received_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not hmac.compare_digest(secret, received_secret):
        raise HTTPException(403, "Invalid Telegram webhook secret.")
    try:
        update_data = await request.json()
    except ValueError as exc:
        raise HTTPException(400, "Invalid Telegram update payload.") from exc
    if (
        not isinstance(update_data, dict)
        or not isinstance(update_data.get("update_id"), int)
        or isinstance(update_data.get("update_id"), bool)
    ):
        raise HTTPException(400, "Invalid Telegram update payload.")
    await dispatch_webhook_update(update_data)
    return {"ok": True}


@router.get("/auth/status")
def auth_status(
    x_telegram_init_data: str = Header(default=""),
    tg_session: str = Cookie(default=""),
    db: Session = Depends(db_session),
):
    try:
        if x_telegram_init_data:
            telegram_id = int(verify_telegram_init_data(x_telegram_init_data)["id"])
        else:
            telegram_id = verify_telegram_session(tg_session)
    except (KeyError, TypeError, ValueError):
        return {"authenticated": False, "has_profile": False}
    user = db.query(User).filter_by(tg_id=telegram_id).first()
    is_admin = telegram_id == int(os.getenv("ADMIN_ID", "7902432584"))
    return {
        "authenticated": True,
        "has_profile": is_admin or bool(user and user.gender and user.interested_in),
        "has_phone": bool(user and user.phone_number),
        "is_admin": is_admin,
    }


@router.get("/me")
def me(user: User = Depends(current_user)):
    return {"id": user.tg_id, "name": user.name, "age": user.age, "gender": user.gender,
            "interested_in": user.interested_in, "city": user.city, "occupation": user.occupation, "bio": user.bio,
            "interests": [value.strip() for value in (user.interests or "").split(",") if value.strip()],
            "telegram_username": user.telegram_username, "phone_number": user.phone_number,
            "photo_url": user.photo_url, "premium": premium_is_active(user),
            "premium_until": user.premium_until.isoformat() if user.premium_until else None,
            "is_admin": user.tg_id == int(os.getenv("ADMIN_ID", "7902432584")),
            "is_sharing_nearby": user.nearby_latitude is not None and user.nearby_longitude is not None}

@router.post("/profile")
def create_profile(
    data: ProfileIn,
    x_telegram_init_data: str = Header(default=""),
    tg_session: str = Cookie(default=""),
    db: Session = Depends(db_session),
):
    telegram_user = {}
    try:
        if x_telegram_init_data:
            telegram_user = verify_telegram_init_data(x_telegram_init_data)
            tg = int(telegram_user["id"])
        else:
            tg = verify_telegram_session(tg_session)
    except (KeyError, TypeError, ValueError) as e:
        raise HTTPException(401, str(e))
    if data.gender not in ("Woman", "Man", "Non-binary") or data.interested_in not in ("Women", "Men", "Everyone"):
        raise HTTPException(400, "Choose valid gender options.")
    user = db.query(User).filter_by(tg_id=tg).first()
    if user and user.is_banned: raise HTTPException(403, "Account restricted.")
    profile_data = data.model_dump(exclude={"interests"})
    profile_data["interests"] = ", ".join(data.interests)
    if telegram_user.get("username"):
        profile_data["telegram_username"] = telegram_user["username"][:32]
    if not user:
        user = User(tg_id=tg, **profile_data, is_adult_verified=True)
        db.add(user)
    else:
        for k,v in profile_data.items(): setattr(user,k,v)
        user.is_adult_verified = data.age >= 18
    db.commit()
    return {"ok": True}

@router.post("/profile/photo")
async def upload_profile_photo(
    photo: UploadFile = File(...),
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
):
    allowed = {
        "image/jpeg": (b"\xff\xd8\xff", ".jpg"),
        "image/png": (b"\x89PNG\r\n\x1a\n", ".png"),
        "image/webp": (b"RIFF", ".webp"),
    }
    spec = allowed.get(photo.content_type or "")
    if not spec:
        raise HTTPException(400, "Upload a JPEG, PNG, or WebP image.")
    content = await photo.read(MAX_PHOTO_SIZE + 1)
    if len(content) > MAX_PHOTO_SIZE:
        raise HTTPException(413, "Photo must be 5 MB or smaller.")
    if not content.startswith(spec[0]) or (
        photo.content_type == "image/webp" and content[8:12] != b"WEBP"
    ):
        raise HTTPException(400, "The uploaded file is not a valid image of the selected type.")
    filename = f"{uuid.uuid4().hex}{spec[1]}"
    if os.getenv("VERCEL"):
        from vercel import blob

        uploaded = await blob.put_blob(
            f"profile-photos/{filename}",
            content,
            access="public",
            content_type=photo.content_type,
        )
        user.photo_url = uploaded.url
    else:
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        (UPLOAD_DIR / filename).write_bytes(content)
        user.photo_url = f"/uploads/{filename}"
    db.commit()
    return {"photo_url": user.photo_url}

def _filter_discovery_gender(query, user: User):
    if user.gender == "Man":
        wanted_gender, accepted_preferences = "Woman", ("Men", "Everyone")
    elif user.gender == "Woman":
        wanted_gender, accepted_preferences = "Man", ("Women", "Everyone")
    else:
        wanted_gender = {"Women": "Woman", "Men": "Man"}.get(user.interested_in)
        accepted_preferences = ("Everyone",)
    if wanted_gender:
        query = query.filter(User.gender == wanted_gender)
    return query.filter(User.interested_in.in_(accepted_preferences))

@router.get("/discover")
def discover(user: User = Depends(current_user), db: Session = Depends(db_session)):
    liked = db.query(Like.to_tg).filter_by(from_tg=user.tg_id)
    passed = db.query(Pass.to_tg).filter_by(from_tg=user.tg_id)
    blocked = db.query(Block.blocked_tg).filter_by(blocker_tg=user.tg_id)
    rows = db.query(User).filter(User.tg_id != user.tg_id, User.is_banned == False,
        User.is_adult_verified == True, User.age >= 18, ~User.tg_id.in_(liked),
        ~User.tg_id.in_(passed), ~User.tg_id.in_(blocked))
    rows = _filter_discovery_gender(rows, user).order_by(User.created_at.desc()).limit(30).all()
    out=[]
    for p in rows:
        if blocked_either(db,user.tg_id,p.tg_id): continue
        out.append({
            "id": p.tg_id, "name": p.name, "age": p.age, "gender": p.gender,
            "city": p.city, "occupation": p.occupation, "bio": p.bio,
            "interests": [value.strip() for value in (p.interests or "").split(",") if value.strip()],
            "photo_url": p.photo_url,
        })
    return out

def _distance_km(latitude: float, longitude: float, other_latitude: float, other_longitude: float) -> float:
    lat1, lat2 = radians(latitude), radians(other_latitude)
    lat_delta = lat2 - lat1
    lon_delta = radians(other_longitude - longitude)
    haversine = sin(lat_delta / 2) ** 2 + cos(lat1) * cos(lat2) * sin(lon_delta / 2) ** 2
    return 2 * EARTH_RADIUS_KM * asin(min(1.0, sqrt(haversine)))

def _nearby_profiles(user: User, db: Session, latitude: float, longitude: float) -> list[dict]:
    liked = db.query(Like.to_tg).filter_by(from_tg=user.tg_id)
    passed = db.query(Pass.to_tg).filter_by(from_tg=user.tg_id)
    blocked = db.query(Block.blocked_tg).filter_by(blocker_tg=user.tg_id)
    latitude_delta = NEARBY_RADIUS_KM / 111.32
    query = db.query(User).filter(
        User.tg_id != user.tg_id,
        User.is_banned == False,
        User.is_adult_verified == True,
        User.age >= 18,
        ~User.tg_id.in_(liked),
        ~User.tg_id.in_(passed),
        ~User.tg_id.in_(blocked),
        User.nearby_latitude.isnot(None),
        User.nearby_longitude.isnot(None),
        User.nearby_latitude.between(max(-90, latitude - latitude_delta), min(90, latitude + latitude_delta)),
    )
    query = _filter_discovery_gender(query, user)
    longitude_cosine = abs(cos(radians(latitude)))
    longitude_delta = 180 if longitude_cosine < 0.000001 else min(180, NEARBY_RADIUS_KM / (111.32 * longitude_cosine))
    if longitude_delta < 180:
        west, east = longitude - longitude_delta, longitude + longitude_delta
        if west < -180:
            query = query.filter(or_(User.nearby_longitude >= west + 360, User.nearby_longitude <= east))
        elif east > 180:
            query = query.filter(or_(User.nearby_longitude >= west, User.nearby_longitude <= east - 360))
        else:
            query = query.filter(User.nearby_longitude.between(west, east))

    ranked = []
    for candidate in query.all():
        if blocked_either(db, user.tg_id, candidate.tg_id):
            continue
        if candidate.nearby_latitude is None or candidate.nearby_longitude is None:
            continue
        distance = _distance_km(latitude, longitude, candidate.nearby_latitude, candidate.nearby_longitude)
        if distance <= NEARBY_RADIUS_KM:
            ranked.append((distance, candidate))

    ranked.sort(key=lambda item: item[0])
    return [
        {"id": candidate.tg_id, "name": candidate.name, "age": candidate.age,
         "gender": candidate.gender, "city": candidate.city, "occupation": candidate.occupation,
         "bio": candidate.bio,
         "interests": [value.strip() for value in (candidate.interests or "").split(",") if value.strip()],
         "photo_url": candidate.photo_url}
        for _, candidate in ranked[:30]
    ]

@router.get("/discover/nearby")
def discover_nearby_saved(user: User = Depends(current_user), db: Session = Depends(db_session)):
    if user.nearby_latitude is None or user.nearby_longitude is None:
        raise HTTPException(409, "Choose Search nearby to share your approximate location.")
    return _nearby_profiles(user, db, user.nearby_latitude, user.nearby_longitude)

@router.post("/discover/nearby")
def discover_nearby(data: NearbySearchIn, user: User = Depends(current_user), db: Session = Depends(db_session)):
    user.nearby_latitude = round(data.latitude, 2)
    user.nearby_longitude = round(data.longitude, 2)
    db.commit()
    return _nearby_profiles(user, db, data.latitude, data.longitude)

@router.delete("/discover/nearby")
def stop_nearby_search(user: User = Depends(current_user), db: Session = Depends(db_session)):
    user.nearby_latitude = None
    user.nearby_longitude = None
    db.commit()
    return {"ok": True}

@router.post("/like")
def like(data: LikeIn, user: User = Depends(current_user), db: Session = Depends(db_session)):
    target = db.query(User).filter_by(
        tg_id=data.target_id, is_banned=False, is_adult_verified=True
    ).filter(User.age >= 18).first()
    if not target or target.tg_id == user.tg_id: raise HTTPException(404,"Profile not found.")
    if blocked_either(db,user.tg_id,target.tg_id): raise HTTPException(403,"Unavailable.")
    if not db.query(Like).filter_by(from_tg=user.tg_id,to_tg=target.tg_id).first():
        db.add(Like(from_tg=user.tg_id,to_tg=target.tg_id))
    db.query(Pass).filter_by(from_tg=user.tg_id, to_tg=target.tg_id).delete()
    mutual = db.query(Like).filter_by(from_tg=target.tg_id,to_tg=user.tg_id).first()
    is_match = bool(mutual)
    if is_match:
        a,b=sorted([user.tg_id,target.tg_id])
        if not db.query(Match).filter_by(user_a=a,user_b=b).first(): db.add(Match(user_a=a,user_b=b))
    db.commit()
    return {"matched":is_match,"name":target.name}

@router.post("/pass")
def pass_profile(data: PassIn, user: User = Depends(current_user), db: Session = Depends(db_session)):
    target = db.query(User).filter_by(
        tg_id=data.target_id, is_banned=False, is_adult_verified=True
    ).filter(User.age >= 18).first()
    if not target or target.tg_id == user.tg_id:
        raise HTTPException(404, "Profile not found.")
    if blocked_either(db, user.tg_id, target.tg_id):
        raise HTTPException(403, "Unavailable.")
    if not db.query(Pass).filter_by(from_tg=user.tg_id, to_tg=target.tg_id).first():
        db.add(Pass(from_tg=user.tg_id, to_tg=target.tg_id))
        db.commit()
    return {"ok": True}

@router.get("/matches")
def matches(user: User = Depends(current_user), db: Session = Depends(db_session)):
    ms=db.query(Match).filter(or_(Match.user_a==user.tg_id,Match.user_b==user.tg_id)).all()
    ids=[m.user_b if m.user_a==user.tg_id else m.user_a for m in ms]
    people = db.query(User).filter(
        User.tg_id.in_(ids), User.is_banned == False,
        User.is_adult_verified == True, User.age >= 18
    ).all() if ids else []
    return [
        {
            "id": p.tg_id,
            "name": p.name,
            "age": p.age,
            "city": p.city,
            "occupation": p.occupation,
            "bio": p.bio,
            "interests": [value.strip() for value in (p.interests or "").split(",") if value.strip()],
            "photo_url": p.photo_url,
        }
        for p in people
        if not blocked_either(db, user.tg_id, p.tg_id)
    ]

@router.get("/premium/likes")
def premium_likes(user: User = Depends(current_user), db: Session = Depends(db_session)):
    if not premium_is_active(user):
        raise HTTPException(403, "Premium membership is required to see who liked you.")
    incoming = db.query(Like).filter_by(to_tg=user.tg_id).order_by(Like.created_at.desc()).all()
    matched_ids = {
        row.user_b if row.user_a == user.tg_id else row.user_a
        for row in db.query(Match).filter(
            or_(Match.user_a == user.tg_id, Match.user_b == user.tg_id)
        ).all()
    }
    people = []
    for like_item in incoming:
        target = db.query(User).filter_by(
            tg_id=like_item.from_tg, is_banned=False, is_adult_verified=True
        ).filter(User.age >= 18).first()
        if (
            target
            and target.tg_id not in matched_ids
            and not blocked_either(db, user.tg_id, target.tg_id)
        ):
            people.append({
                "id": target.tg_id, "name": target.name, "age": target.age,
                "city": target.city, "photo_url": target.photo_url,
            })
    return people

@router.get("/messages/{target_id}")
def get_messages(target_id:int,user:User=Depends(current_user),db:Session=Depends(db_session)):
    target = db.query(User).filter_by(
        tg_id=target_id, is_banned=False, is_adult_verified=True
    ).filter(User.age >= 18).first()
    if not target or not matched(db,user.tg_id,target_id) or blocked_either(db,user.tg_id,target_id): raise HTTPException(403,"Chat is available only to matched users.")
    rows=db.query(Message).filter(or_(and_(Message.sender_tg==user.tg_id,Message.receiver_tg==target_id),and_(Message.sender_tg==target_id,Message.receiver_tg==user.tg_id))).order_by(Message.created_at.desc()).limit(100).all()
    return [{"from":m.sender_tg,"body":m.body,"time":m.created_at.isoformat()} for m in reversed(rows)]

@router.post("/messages")
def send_message(data:MessageIn,user:User=Depends(current_user),db:Session=Depends(db_session)):
    target = db.query(User).filter_by(
        tg_id=data.target_id, is_banned=False, is_adult_verified=True
    ).filter(User.age >= 18).first()
    body = data.body.strip()
    if not target or not body or not matched(db,user.tg_id,data.target_id) or blocked_either(db,user.tg_id,data.target_id): raise HTTPException(403,"Chat is available only to matched users.")
    db.add(Message(sender_tg=user.tg_id,receiver_tg=data.target_id,body=body))
    db.commit()
    return {"ok":True}

@router.post("/payments")
def payment(data:PaymentIn,user:User=Depends(current_user),db:Session=Depends(db_session)):
    if data.method not in ("Telebirr","CBE Birr"): raise HTTPException(400,"Unsupported payment method.")
    amount=int(os.getenv("PREMIUM_PRICE_ETB","100"))
    p=Payment(tg_id=user.tg_id,method=data.method,reference=data.reference.strip(),amount=amount)
    db.add(p); db.commit()
    return {"ok":True,"payment_id":p.id,"status":"pending"}

@router.get("/payments/latest")
def latest_payment(user: User = Depends(current_user), db: Session = Depends(db_session)):
    payment = (
        db.query(Payment)
        .filter_by(tg_id=user.tg_id)
        .order_by(Payment.id.desc())
        .first()
    )
    if not payment:
        return {"payment": None}
    return {
        "payment": {
            "id": payment.id,
            "method": payment.method,
            "reference": payment.reference,
            "amount": payment.amount,
            "status": payment.status,
        }
    }

@router.post("/block/{target_id}")
def block(target_id:int,user:User=Depends(current_user),db:Session=Depends(db_session)):
    if target_id == user.tg_id or not db.query(User).filter_by(tg_id=target_id).first():
        raise HTTPException(404, "Profile not found.")
    if not db.query(Block).filter_by(blocker_tg=user.tg_id,blocked_tg=target_id).first():
        db.add(Block(blocker_tg=user.tg_id,blocked_tg=target_id))
    a, b = sorted([user.tg_id, target_id])
    db.query(Match).filter_by(user_a=a, user_b=b).delete()
    db.query(Like).filter(or_(
        and_(Like.from_tg == user.tg_id, Like.to_tg == target_id),
        and_(Like.from_tg == target_id, Like.to_tg == user.tg_id),
    )).delete(synchronize_session=False)
    db.commit()
    return {"ok":True}

@router.post("/report")
def report(data:ReportIn,user:User=Depends(current_user),db:Session=Depends(db_session)):
    if data.target_id == user.tg_id or not db.query(User).filter_by(tg_id=data.target_id).first():
        raise HTTPException(404, "Profile not found.")
    db.add(Report(reporter_tg=user.tg_id,reported_tg=data.target_id,reason=data.reason)); db.commit()
    return {"ok":True}

@router.get("/admin/overview")
def admin_overview(user: User = Depends(admin_user), db: Session = Depends(db_session)):
    payments = db.query(Payment).filter_by(status="pending").order_by(Payment.id.asc()).limit(50).all()
    reports = db.query(Report).filter_by(status="open").order_by(Report.id.asc()).limit(50).all()
    return {
        "admin_id": user.tg_id,
        "users": db.query(User).count(),
        "matches": db.query(Match).count(),
        "premium_users": sum(
            1 for member in db.query(User).filter_by(is_premium=True).all()
            if premium_is_active(member)
        ),
        "open_reports_count": db.query(Report).filter_by(status="open").count(),
        "pending_payments": [
            {"id": p.id, "telegram_id": p.tg_id, "method": p.method,
             "reference": p.reference, "amount": p.amount}
            for p in payments
        ],
        "open_reports": [
            {"id": r.id, "reporter_id": r.reporter_tg, "reported_id": r.reported_tg,
             "reason": r.reason}
            for r in reports
        ],
    }


@router.get("/admin/users")
def admin_users(
    unverified_only: bool = False,
    user: User = Depends(admin_user),
    db: Session = Depends(db_session),
):
    query = db.query(User).order_by(User.created_at.desc())
    if unverified_only:
        query = query.filter(
            User.is_adult_verified == False,
            User.age >= 18,
            User.gender != "",
            User.interested_in != "",
        )
    users = query.limit(100).all()
    return {
        "users": [
            {
                "telegram_id": member.tg_id,
                "name": member.name,
                "telegram_username": member.telegram_username,
                "created_at": member.created_at.isoformat() if member.created_at else None,
                "is_banned": member.is_banned,
                "is_premium": premium_is_active(member),
                "is_adult_verified": member.is_adult_verified,
            }
            for member in users
        ]
    }


@router.post("/admin/users/{telegram_id}/verify")
def verify_profile(
    telegram_id: int,
    user: User = Depends(admin_user),
    db: Session = Depends(db_session),
):
    target = db.query(User).filter_by(tg_id=telegram_id).first()
    if not target:
        raise HTTPException(404, "User not found.")
    if target.age < 18 or not target.gender or not target.interested_in:
        raise HTTPException(400, "The profile must be complete and 18 or older.")
    target.is_adult_verified = True
    db.commit()
    return {"ok": True, "is_adult_verified": target.is_adult_verified}


class AnnouncementIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


@router.post("/admin/announcements")
async def send_announcement(
    data: AnnouncementIn,
    user: User = Depends(admin_user),
    db: Session = Depends(db_session),
):
    token = os.getenv("BOT_TOKEN", "")
    if not token:
        raise HTTPException(503, "Telegram bot announcements are not configured.")

    recipients = [
        telegram_id
        for (telegram_id,) in db.query(User.tg_id).filter(
            User.email.is_(None),
            User.is_banned == False,
            User.tg_id != user.tg_id,
        ).all()
    ]
    semaphore = asyncio.Semaphore(20)

    async def deliver(telegram_id: int) -> bool:
        async with semaphore:
            try:
                await bot.send_message(telegram_id, data.message)
                return True
            except TelegramAPIError as exc:
                logger.warning(
                    "Announcement delivery failed for Telegram user %s: %s",
                    telegram_id,
                    exc,
                )
                return False

    async with Bot(token) as bot:
        results = await asyncio.gather(*(deliver(telegram_id) for telegram_id in recipients))
    sent = sum(results)
    return {"ok": True, "sent": sent, "failed": len(results) - sent}


@router.post("/admin/payments/{payment_id}/review")
def review_payment(
    payment_id: int,
    data: ReviewIn,
    user: User = Depends(admin_user),
    db: Session = Depends(db_session),
):
    if data.status not in ("approved", "rejected"):
        raise HTTPException(400, "Status must be approved or rejected.")
    payment = db.query(Payment).filter_by(id=payment_id).first()
    if not payment:
        raise HTTPException(404, "Payment not found.")
    if payment.status != "pending":
        raise HTTPException(409, f"Payment is already {payment.status}.")
    payment.status = data.status
    if data.status == "approved":
        profile = db.query(User).filter_by(tg_id=payment.tg_id).first()
        if profile:
            activate_premium(profile)
    db.commit()
    return {"ok": True, "status": payment.status}

@router.post("/admin/reports/{report_id}/resolve")
def resolve_report(
    report_id: int,
    user: User = Depends(admin_user),
    db: Session = Depends(db_session),
):
    report_item = db.query(Report).filter_by(id=report_id, status="open").first()
    if not report_item:
        raise HTTPException(404, "Open report not found.")
    report_item.status = "resolved"
    db.commit()
    return {"ok": True}

@router.post("/admin/users/{telegram_id}/ban")
def set_user_ban(
    telegram_id: int,
    data: BanIn,
    user: User = Depends(admin_user),
    db: Session = Depends(db_session),
):
    if telegram_id == user.tg_id:
        raise HTTPException(400, "You cannot ban the administrator account.")
    target = db.query(User).filter_by(tg_id=telegram_id).first()
    if not target:
        raise HTTPException(404, "User not found.")
    target.is_banned = data.banned
    db.commit()
    return {"ok": True, "is_banned": target.is_banned}

@router.get("/config")
def public_config(response: Response, db: Session = Depends(db_session)):
    response.headers["Cache-Control"] = "no-store"
    settings = {
        setting.key: setting.value
        for setting in db.query(AppSetting).filter(
            AppSetting.key.in_((
                "TELEBIRR_ACCOUNT", "CBE_ACCOUNT",
                "TELEBIRR_ACCOUNT_HOLDER", "CBE_ACCOUNT_HOLDER",
            ))
        ).all()
    }
    return {"price": int(os.getenv("PREMIUM_PRICE_ETB","100")),
            "telebirr": settings.get("TELEBIRR_ACCOUNT") or os.getenv("TELEBIRR_ACCOUNT","Set Telebirr account in .env"),
            "cbe": settings.get("CBE_ACCOUNT") or os.getenv("CBE_ACCOUNT","Set CBE Birr account in .env"),
            "telebirr_holder": settings.get("TELEBIRR_ACCOUNT_HOLDER") or os.getenv("TELEBIRR_ACCOUNT_HOLDER",""),
            "cbe_holder": settings.get("CBE_ACCOUNT_HOLDER") or os.getenv("CBE_ACCOUNT_HOLDER",""),
            "bot_username": os.getenv("BOT_USERNAME", "")}
