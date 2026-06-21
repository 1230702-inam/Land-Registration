from fastapi import HTTPException
from database import land_applications


def check_idempotency(idempotency_key: str | None):
    if not idempotency_key:
        return None
    existing = land_applications.find_one({"idempotency_key": idempotency_key})
    if existing:
        existing["_id"] = str(existing["_id"])
        return existing
    return None