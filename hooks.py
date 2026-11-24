"""Signing and checking the sample page.approved event (this build's own format, not any vendor's).

The signature is HMAC-SHA256 over "<timestamp>.<body>" with a shared secret. An event is refused when the signature
does not match (compared in constant time) or the timestamp is more than five minutes from the listener's clock,
either way.
"""
import hashlib
import hmac
import secrets
import time

WINDOW_SECONDS = 300
TS_HEADER = "X-Weekone-Timestamp"
SIG_HEADER = "X-Weekone-Signature"


def new_secret():
    return secrets.token_hex(32)


def sign(secret, timestamp, body):
    mac = hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()
    return f"sha256={mac}"


def headers(secret, body, timestamp=None):
    timestamp = int(time.time()) if timestamp is None else int(timestamp)
    return {TS_HEADER: str(timestamp), SIG_HEADER: sign(secret, timestamp, body)}


def verify(secret, hdrs, body, now=None):
    """Returns (True, "") or (False, reason)."""
    now = int(time.time()) if now is None else int(now)
    raw_ts, sig = hdrs.get(TS_HEADER, ""), hdrs.get(SIG_HEADER, "")
    if not (raw_ts.isascii() and raw_ts.isdigit() and len(raw_ts) <= 12) or not sig:
        return False, "missing timestamp or signature"
    if not hmac.compare_digest(sign(secret, int(raw_ts), body), sig):
        return False, "signature does not match"
    if abs(now - int(raw_ts)) > WINDOW_SECONDS:
        return False, "timestamp outside the five-minute window"
    return True, ""
