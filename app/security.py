import hashlib, hmac, os, time
from urllib.parse import parse_qsl

def verify_telegram_init_data(init_data: str) -> dict:
    """Validate Telegram Mini App initData. Never trust user IDs sent by the browser."""
    token = os.getenv("BOT_TOKEN", "")
    if not token or not init_data:
        raise ValueError("Missing bot token or Telegram initData")
    parsed = parse_qsl(init_data, keep_blank_values=True)
    pairs = dict(parsed)
    if len(pairs) != len(parsed):
        raise ValueError("Invalid Telegram initData")
    received_hash = pairs.pop("hash", None)
    if not received_hash:
        raise ValueError("Missing Telegram signature")
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    calculated = hmac.new(secret, data_check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calculated, received_hash):
        raise ValueError("Invalid Telegram signature")
    import json, time
    try:
        auth_date = int(pairs.get("auth_date", "0"))
        user_data = json.loads(pairs["user"])
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        raise ValueError("Invalid Telegram initData") from exc
    now = time.time()
    if not auth_date or auth_date > now + 60 or now - auth_date > 86400:
        raise ValueError("Expired Telegram session")
    if not isinstance(user_data, dict) or not user_data.get("id"):
        raise ValueError("Invalid Telegram user data")
    return user_data


def verify_telegram_login(data: dict) -> dict:
    """Verify payload returned by Telegram's Login Widget."""
    token = os.getenv("BOT_TOKEN", "")
    if not token:
        raise ValueError("Missing bot token")
    received_hash = data.get("hash")
    if not received_hash:
        raise ValueError("Missing Telegram signature")
    pairs = {str(k): str(v) for k, v in data.items() if k != "hash" and v is not None}
    data_check = "\n".join(f"{key}={pairs[key]}" for key in sorted(pairs))
    secret = hashlib.sha256(token.encode()).digest()
    calculated = hmac.new(secret, data_check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calculated, str(received_hash)):
        raise ValueError("Invalid Telegram signature")
    try:
        telegram_id = int(data["id"])
        auth_date = int(data["auth_date"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("Invalid Telegram login payload") from exc
    now = int(time.time())
    if auth_date > now + 60 or now - auth_date > 86400:
        raise ValueError("Expired Telegram login")
    return {"id": telegram_id, "auth_date": auth_date}


def create_telegram_session(telegram_id: int) -> str:
    issued_at = int(time.time())
    payload = f"{telegram_id}.{issued_at}"
    signature = hmac.new(os.getenv("BOT_TOKEN", "").encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{signature}"


def verify_telegram_session(session: str) -> int:
    if not session:
        raise ValueError("Missing login session")
    try:
        payload, signature = session.rsplit(".", 1)
        telegram_id, issued_at = payload.split(".", 1)
        expected = hmac.new(os.getenv("BOT_TOKEN", "").encode(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, signature):
            raise ValueError("Invalid login session")
        if int(time.time()) - int(issued_at) > 30 * 86400:
            raise ValueError("Expired login session")
        return int(telegram_id)
    except (TypeError, ValueError):
        raise ValueError("Invalid login session")
