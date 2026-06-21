from fastapi import HTTPException
from datetime import datetime, timezone
from models.application import ALLOWED_TRANSITIONS, WorkflowState


def validate_transition(current: WorkflowState, target: WorkflowState, application: dict):
    allowed = ALLOWED_TRANSITIONS.get(current, [])
    if target not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot transition from '{current}' to '{target}'. Allowed: {allowed}"
        )

    # --- Mandatory field checks per transition ---
    if target == "pre_checked":
        applicant = application.get("applicant_ref")
        parcel = application.get("parcel_ref")
        if not applicant or not parcel:
            raise HTTPException(400, "Applicant and parcel information must be complete before pre-check.")
        required = ["parcel_number", "block_number", "basin_number", "zone_id"]
        for f in required:
            if not parcel.get(f):
                raise HTTPException(400, f"Parcel field '{f}' is missing.")

    if target == "survey_required":
        parcel = application.get("parcel_ref", {})
        if not parcel.get("geometry"):
            raise HTTPException(400, "Parcel location (geometry) must be valid before requiring survey.")

    if target == "surveyed":
        # caller must check survey_tasks collection for a completed report;
        # here we check a flag stored on the application as a fallback
        if not application.get("survey_report_exists", False):
            raise HTTPException(400, "A survey report must exist before marking as surveyed.")

    if target == "legal_review":
        docs = application.get("required_documents", [])
        ownership_docs = [d for d in docs if d["document_type"] == "ownership_deed"]
        if not ownership_docs or ownership_docs[0]["status"] != "verified":
            raise HTTPException(400, "Ownership documents must be uploaded and verified before legal review.")

    if target == "approved":
        if current != "legal_review" and current != "under_objection":
            raise HTTPException(400, "Legal review must be completed before approval.")

    if target == "certificate_issued":
        if application.get("status") != "approved":
            raise HTTPException(400, "Application must be approved before certificate issuance.")

    if target == "under_objection":
        if not application.get("objection", {}).get("has_objection", False):
            raise HTTPException(400, "Application has no recorded objection.")

    return True


TIMESTAMP_FIELD_MAP = {
    "submitted": "submitted_at",
    "pre_checked": "pre_checked_at",
    "survey_required": "survey_required_at",
    "surveyed": "surveyed_at",
    "legal_review": "legal_review_at",
    "approved": "approved_at",
    "certificate_issued": "certificate_issued_at",
    "closed": "closed_at",
}


def build_timestamp_update(target_state: str):
    update = {"timestamps.updated_at": datetime.now(timezone.utc)}
    if target_state in TIMESTAMP_FIELD_MAP:
        update[f"timestamps.{TIMESTAMP_FIELD_MAP[target_state]}"] = datetime.now(timezone.utc)
    return update


def log_event(application_id, event_type, by, meta=None):
    from database import performance_logs
    performance_logs.update_one(
        {"application_id": application_id},
        {"$push": {"event_stream": {
            "type": event_type,
            "by": by,
            "at": datetime.now(timezone.utc),
            "meta": meta or {}
        }}},
        upsert=True
    )