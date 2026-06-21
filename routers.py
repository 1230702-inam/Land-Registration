from fastapi import APIRouter, HTTPException, Header, Query
from bson import ObjectId
from bson.errors import InvalidId
from datetime import datetime, timezone
from typing import Optional

from databse import land_applications, parcels, certificates
from models.application import ApplicationCreate, TransitionRequest, HoldRequest, RejectRequest, ALLOWED_TRANSITIONS
from services.workflow import validate_transition, build_timestamp_update, log_event
from services.idempotency import check_idempotency

router = APIRouter(prefix="/applications", tags=["Land Applications"])


def serialize(doc):
    doc["_id"] = str(doc["_id"])
    if doc.get("applicant_ref", {}).get("applicant_id"):
        doc["applicant_ref"]["applicant_id"] = str(doc["applicant_ref"]["applicant_id"])
    if doc.get("parcel_ref", {}).get("parcel_id"):
        doc["parcel_ref"]["parcel_id"] = str(doc["parcel_ref"]["parcel_id"])
    return doc


def generate_application_id():
    year = datetime.now().year
    count = land_applications.count_documents({}) + 1
    return f"LRMIS-{year}-{count:04d}"


# ---------- CREATE ----------
@router.post("/")
def create_application(payload: ApplicationCreate, idempotency_key: Optional[str] = Header(None)):
    existing = check_idempotency(idempotency_key)
    if existing:
        return {"message": "Application already exists (idempotent replay).", "application": existing}

    doc = payload.model_dump()
    now = datetime.now(timezone.utc)

    doc["application_id"] = generate_application_id()
    doc["status"] = "submitted"
    doc["idempotency_key"] = idempotency_key
    doc["workflow"] = {
        "current_state": "submitted",
        "allowed_next": ALLOWED_TRANSITIONS["submitted"],
        "transition_rules_version": "v1.0"
    }
    doc["timestamps"] = {
        "submitted_at": now,
        "pre_checked_at": None,
        "survey_required_at": None,
        "surveyed_at": None,
        "legal_review_at": None,
        "approved_at": None,
        "certificate_issued_at": None,
        "closed_at": None,
        "updated_at": now,
    }
    doc["assignment"] = {
        "assigned_surveyor_id": None,
        "assigned_registrar_id": None,
        "assignment_policy": "zone+workload+availability"
    }
    doc["objection"] = {"has_objection": False, "objection_ids": []}
    doc["internal"] = {"notes": [], "visibility": "staff_only"}
    doc["survey_report_exists"] = False

    result = land_applications.insert_one(doc)
    doc["_id"] = str(result.inserted_id)

    log_event(result.inserted_id, "submitted", {"actor_type": "applicant", "actor_id": doc["applicant_ref"]["applicant_id"]})

    return {"message": "Application created", "application": serialize(doc)}


# ---------- LIST (filters, pagination, sorting) ----------
@router.get("/")
def list_applications(
    status: Optional[str] = None,
    application_type: Optional[str] = None,
    zone_id: Optional[str] = None,
    priority: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    sort_by: str = "timestamps.submitted_at",
    sort_order: str = Query("desc", pattern="^(asc|desc)$")
):
    query = {}
    if status:
        query["status"] = status
    if application_type:
        query["application_type"] = application_type
    if zone_id:
        query["parcel_ref.zone_id"] = zone_id
    if priority:
        query["priority"] = priority

    sort_dir = 1 if sort_order == "asc" else -1
    skip = (page - 1) * page_size

    cursor = land_applications.find(query).sort(sort_by, sort_dir).skip(skip).limit(page_size)
    total = land_applications.count_documents(query)

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "results": [serialize(doc) for doc in cursor]
    }


# ---------- GET ONE ----------
@router.get("/{application_id}")
def get_application(application_id: str):
    try:
        doc = land_applications.find_one({"_id": ObjectId(application_id)})
    except InvalidId:
        doc = land_applications.find_one({"application_id": application_id})

    if not doc:
        raise HTTPException(404, "Application not found")
    return serialize(doc)


# ---------- TRANSITION ----------
@router.patch("/{application_id}/transition")
def transition_application(application_id: str, payload: TransitionRequest):
    doc = land_applications.find_one({"_id": ObjectId(application_id)})
    if not doc:
        raise HTTPException(404, "Application not found")

    current_state = doc["status"]

    if payload.target_state == "rejected" and not payload.rejection_reason:
        raise HTTPException(400, "Rejection reason is required.")

    validate_transition(current_state, payload.target_state, doc)

    update = {
        "status": payload.target_state,
        "workflow.current_state": payload.target_state,
        "workflow.allowed_next": ALLOWED_TRANSITIONS.get(payload.target_state, []),
    }
    update.update(build_timestamp_update(payload.target_state))

    if payload.rejection_reason:
        update["rejection_reason"] = payload.rejection_reason

    land_applications.update_one({"_id": ObjectId(application_id)}, {"$set": update})

    if payload.note:
        land_applications.update_one(
            {"_id": ObjectId(application_id)},
            {"$push": {"internal.notes": payload.note}}
        )

    log_event(ObjectId(application_id), payload.target_state,
              {"actor_type": payload.actor_type, "actor_id": payload.actor_id},
              {"note": payload.note})

    updated = land_applications.find_one({"_id": ObjectId(application_id)})
    return {"message": f"Transitioned to {payload.target_state}", "application": serialize(updated)}


# ---------- HOLD ----------
@router.post("/{application_id}/hold")
def hold_application(application_id: str, payload: HoldRequest):
    doc = land_applications.find_one({"_id": ObjectId(application_id)})
    if not doc:
        raise HTTPException(404, "Application not found")

    land_applications.update_one(
        {"_id": ObjectId(application_id)},
        {
            "$set": {
                "status": "on_hold",
                "workflow.current_state": "on_hold",
                "workflow.allowed_next": ALLOWED_TRANSITIONS["on_hold"],
                "hold_reason": payload.reason,
                "previous_state_before_hold": doc["status"],
                "timestamps.updated_at": datetime.now(timezone.utc)
            },
            "$push": {"internal.notes": f"Placed on hold: {payload.reason}"}
        }
    )

    log_event(ObjectId(application_id), "on_hold", {"actor_type": "registrar", "actor_id": payload.actor_id}, {"reason": payload.reason})

    updated = land_applications.find_one({"_id": ObjectId(application_id)})
    return {"message": "Application placed on hold", "application": serialize(updated)}


# ---------- REJECT ----------
@router.post("/{application_id}/reject")
def reject_application(application_id: str, payload: RejectRequest):
    doc = land_applications.find_one({"_id": ObjectId(application_id)})
    if not doc:
        raise HTTPException(404, "Application not found")

    if not payload.reason or len(payload.reason.strip()) == 0:
        raise HTTPException(400, "Rejection reason is mandatory.")

    land_applications.update_one(
        {"_id": ObjectId(application_id)},
        {
            "$set": {
                "status": "rejected",
                "workflow.current_state": "rejected",
                "workflow.allowed_next": [],
                "rejection_reason": payload.reason,
                "timestamps.updated_at": datetime.now(timezone.utc)
            },
            "$push": {"internal.notes": f"Rejected: {payload.reason}"}
        }
    )

    log_event(ObjectId(application_id), "rejected", {"actor_type": "registrar", "actor_id": payload.actor_id}, {"reason": payload.reason})

    updated = land_applications.find_one({"_id": ObjectId(application_id)})
    return {"message": "Application rejected", "application": serialize(updated)}


# ---------- CERTIFICATE ----------
@router.post("/{application_id}/certificate")
def issue_certificate(application_id: str):
    doc = land_applications.find_one({"_id": ObjectId(application_id)})
    if not doc:
        raise HTTPException(404, "Application not found")

    if doc["status"] != "approved":
        raise HTTPException(400, "Application must be approved before issuing a certificate.")

    cert_count = certificates.count_documents({}) + 1
    certificate_id = f"CERT-{datetime.now().year}-{cert_count:04d}"

    cert_doc = {
        "certificate_id": certificate_id,
        "application_id": ObjectId(application_id),
        "parcel_id": doc["parcel_ref"].get("parcel_id"),
        "certificate_type": "ownership_certificate",
        "status": "issued",
        "issued_to": {
            "applicant_id": doc["applicant_ref"]["applicant_id"],
        },
        "issued_at": datetime.now(timezone.utc),
        "issued_by": "registrar_system",
        "verification": {
            "qr_code_url": f"/certificates/{certificate_id}/verify",
            "digital_signature_stub": "signed_hash_example"
        }
    }
    certificates.insert_one(cert_doc)

    land_applications.update_one(
        {"_id": ObjectId(application_id)},
        {
            "$set": {
                "status": "certificate_issued",
                "workflow.current_state": "certificate_issued",
                "workflow.allowed_next": ALLOWED_TRANSITIONS["certificate_issued"],
                "timestamps.certificate_issued_at": datetime.now(timezone.utc),
                "timestamps.updated_at": datetime.now(timezone.utc)
            }
        }
    )

    log_event(ObjectId(application_id), "certificate_issued", {"actor_type": "system", "actor_id": "cert_engine"}, {"certificate_id": certificate_id})

    cert_doc["_id"] = str(cert_doc["_id"]) if "_id" in cert_doc else None
    cert_doc["application_id"] = str(cert_doc["application_id"])
    return {"message": "Certificate issued", "certificate": cert_doc}