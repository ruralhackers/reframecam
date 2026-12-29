"""Server-signed timestamp for the /host form's time trap.

The page asks `GET /api/form-token` for `<issued_at_ms>.<hex HMAC-SHA256>` and
posts it back with the form. The server checks its own signature and measures
the age itself, so a bot can't post without asking first, nor back-date the
answer.

The key is derived from a secret the server already has, so nothing new has to
be configured: `FORM_TOKEN_SECRET` when set, otherwise `SMTP_PASSWORD`. With
neither, a random per-process key is used, which is only right for a single
worker (as shipped); tokens then stop working at each restart.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from functools import lru_cache

from app import config


MIN_AGE_MS = 3_000
MAX_AGE_MS = 2 * 60 * 60 * 1000

_KEY_LABEL = b"form-token-v1"
# Anybody can fetch a token, so deriving the key is deliberately slow: it makes
# guessing the mail password from one impractical.
_KDF_ROUNDS = 600_000
_TOKEN_RE = re.compile(r"\A([0-9]{1,15})\.([0-9a-f]{64})\Z")

_process_secret = secrets.token_hex(32)


@lru_cache(maxsize=4)
def _derive_key(secret: str) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", secret.encode(), _KEY_LABEL, _KDF_ROUNDS)


def _sign(issued_at: str) -> str:
    settings = config.settings
    secret = settings.form_token_secret or settings.smtp.password or _process_secret
    return hmac.new(_derive_key(secret), issued_at.encode(), hashlib.sha256).hexdigest()


def issue(now_ms: int) -> str:
    """A token stamped with `now_ms`."""
    return f"{now_ms}.{_sign(str(now_ms))}"


def is_valid(token: str, now_ms: int) -> bool:
    """Whether `token` is ours, at least 3 seconds old and at most 2 hours old."""
    match = _TOKEN_RE.match(token)
    if match is None:
        return False
    issued_at, signature = match.groups()
    if not hmac.compare_digest(signature, _sign(issued_at)):
        return False

    return MIN_AGE_MS <= now_ms - int(issued_at) <= MAX_AGE_MS
