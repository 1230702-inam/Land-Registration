
# Anaam - 1230702
#  انشاء بروفايل المتقدم و جلب و تحقق 

from fastapi import APIRouter, HTTPException
from datetime import datetime

from s2_models import ApplicantCreate, ApplicantVerifyUpdate
from s2_database import (
    applicants, applications,
    s2_notifications as notif_col,
    parse_oid, get_applicant_or_404
)
from s2_notifications import NotificationService

router = APIRouter()


# إنشاء بروفايل متقدم جديد
@router.post("/applicants/")
def create_applicant(data: ApplicantCreate):
    # نتحقق ما في أحد مسجل بنفس الهوية أو الإيميل
    existing = applicants.find_one({
        "$or": [
            {"national_id": data.national_id},
            {"email": data.email}
        ]
    })
    if existing:
        raise HTTPException(status_code=400, detail="Applicant already exists with this national ID or email")

    doc = data.model_dump()
    doc["verification_state"]  = "unverified"
    doc["linked_applications"] = []
    doc["created_at"]          = datetime.utcnow().isoformat()

    result = applicants.insert_one(doc)
    doc["_id"] = str(result.inserted_id)

    NotificationService.welcome(doc["_id"], data.full_name, data.email)

    return {
        "message":      "Applicant profile created successfully",
        "applicant_id": doc["_id"],
        "applicant":    doc
    }


# جلب بيانات متقدم بالـ ID
@router.get("/applicants/{applicant_id}")
def get_applicant(applicant_id: str):
    oid = parse_oid(applicant_id)
    applicant = get_applicant_or_404(oid)
    applicant["_id"] = str(applicant["_id"])
    applicant.pop("password", None)  # ما نرجع كلمة السر
    return applicant


# تحديث حالة التحقق - للموظف فقط
@router.patch("/applicants/{applicant_id}/verify")
def update_verification(applicant_id: str, body: ApplicantVerifyUpdate):
    oid = parse_oid(applicant_id)
    applicant = get_applicant_or_404(oid)

    new_state = body.verification_state
    allowed_states = ["unverified", "verified", "suspended"]

    if new_state not in allowed_states:
        raise HTTPException(status_code=400, detail=f"verification_state must be one of {allowed_states}")

    applicants.update_one(
        {"_id": oid},
        {"$set": {
            "verification_state": new_state,
            "verified_at": datetime.utcnow().isoformat()
        }}
    )

    NotificationService.verification_update(applicant_id, applicant.get("full_name", ""), new_state)

    return {"message": f"Verification state updated to '{new_state}'", "applicant_id": applicant_id}


# جلب كل الطلبات المقدمة من متقدم معين
@router.get("/applicants/{applicant_id}/applications")
def get_applicant_applications(applicant_id: str):
    cursor = applications.find({"applicant.user_id": applicant_id})

    result = []
    for app in cursor:
        result.append({
            "id":         str(app["_id"]),
            "type":       app.get("application_type"),
            "status":     app.get("status"),
            "parcel_no":  app.get("parcel", {}).get("parcel_number"),
            "created_at": app.get("created_at"),
            "certificate": app.get("certificate")
        })

    return {"applications": result, "total": len(result)}


# جلب الإشعارات الخاصة بمتقدم
@router.get("/s2/notifications/{applicant_id}")
def get_notifications(applicant_id: str):
    cursor = notif_col.find({"applicant_id": applicant_id})
    result = []
    for n in cursor:
        n["_id"] = str(n["_id"])
        result.append(n)
    return {"notifications": result, "total": len(result)}
