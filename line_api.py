import base64
import hashlib
import hmac
import logging
import requests
import config

API = "https://api.line.me/v2/bot"
log = logging.getLogger("line")


def valid_signature(body: bytes, signature: str) -> bool:
    if not config.CHANNEL_SECRET:
        return False
    digest = hmac.new(config.CHANNEL_SECRET.encode(), body, hashlib.sha256).digest()
    return hmac.compare_digest(base64.b64encode(digest), (signature or "").encode())


def _headers():
    return {"Authorization": f"Bearer {config.CHANNEL_TOKEN}"}


def message(text, quick=False):
    msg = {"type": "text", "text": text[:5000]}
    if quick:
        msg["quickReply"] = {"items": [
            {"type": "action", "action": {"type": "message", "label": t, "text": t}}
            for t in ("結束對話", "轉真人")]}
    return msg


def _post(path, payload):
    try:
        r = requests.post(API + path, headers=_headers(), json=payload, timeout=10)
        if r.ok:
            return True
        log.warning("LINE %s %s %s", path, r.status_code, r.text[:200])
    except requests.RequestException as e:
        log.warning("LINE %s %s", path, e)
    return False


def reply(token, text, quick=False):
    return _post("/message/reply", {"replyToken": token, "messages": [message(text, quick)]})


def has_quota():
    """查不到額度時視為不足，寧可不推播。"""
    try:
        q = requests.get(API + "/message/quota", headers=_headers(), timeout=10).json()
        if q.get("type") == "none":
            return True
        u = requests.get(API + "/message/quota/consumption", headers=_headers(), timeout=10).json()
        return u["totalUsage"] < q["value"]
    except (requests.RequestException, KeyError, ValueError):
        return False


def push(to, text):
    return has_quota() and _post("/message/push", {"to": to, "messages": [message(text)]})


def display_name(user_id):
    try:
        r = requests.get(f"{API}/profile/{user_id}", headers=_headers(), timeout=10)
        return r.json().get("displayName", "") if r.ok else ""
    except (requests.RequestException, ValueError):
        return ""
