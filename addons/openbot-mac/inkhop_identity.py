"""Shared, local-only identity for a question. No I/O or clock reads."""
import hashlib
import json
import math


def _field(value):
    if isinstance(value, str):
        return value.strip()
    if type(value) is int or (type(value) is float and math.isfinite(value)):
        return str(value)
    return ""


def question_identity(place, number=None, text="", at=None, local=False):
    """Return a stable opaque key. Scope place to the server, thread and issuer.

    Use a request number (including zero) across corrections. Otherwise at
    must be the original event stamp, never a polling or feed refresh time.
    Without either field identical text in the same scope is indistinguishable.
    """
    request = _field(number) if type(number) in (str, int) else ""
    if request:
        event = ["request", request]
    else:
        event = ["event", _field(at), text.strip() if isinstance(text, str) else ""]
    parts = ["local" if local else "feed", _field(place), event]
    encoded = json.dumps(parts, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("ascii")).hexdigest()
