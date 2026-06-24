from fastapi import FastAPI, HTTPException, UploadFile, File, Query
from s2_router import router as applicant_router  # Student 2 - الـ router المجمّع
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from pymongo import MongoClient, ASCENDING, DESCENDING
from bson import ObjectId
from bson.errors import InvalidId
from datetime import datetime
from typing import Optional
import os
import shutil
import uuid

# ---------------- APP SETUP ----------------
os.makedirs("uploads", exist_ok=True)

app = FastAPI()

app.include_router(applicant_router)

app.mount(
    "/uploads",
    StaticFiles(directory="uploads"),
    name="uploads"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------- DATABASE ----------------
client = MongoClient("mongodb://localhost:27017")
db = client["land_registration"]
citizens = db["citizens"]
applications = db["applications"]
employee = db["employee"]
applicants = db["applicants"]
application_documents = db["application_documents"]
objections = db["objections"]


# ---------------- MODELS ----------------
class RegisterRequest(BaseModel):
    first_name: str
    last_name: str
    national_id: str
    email: str
    phone: str
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


class ApplicationRequest(BaseModel):
    applicant: dict
    application_type: str
    priority: str
    description: str
    parcel: dict
    documents: list = []
    notes: dict = {}
    status: str = "submitted"
    idempotency_key: Optional[str] = None   # NEW - مفتاح الـ idempotency


class NoteCreate(BaseModel):
    text: str
    registrar_id: str
    registrar_label: str


class StatusUpdate(BaseModel):
    new_status: str
    changed_by: str  # employee id
    note: str | None = None
    survey_report_ref: str | None = None    # NEW - مطلوب للانتقال لـ "surveyed"


class VerifyDocRequest(BaseModel):
    verified_by: str | None = None


class RejectDocRequest(BaseModel):
    reason: str
    rejected_by: str | None = None


class RejectApplicationRequest(BaseModel):
    reason: str
    rejected_by: str | None = None


class HoldApplicationRequest(BaseModel):
    reason: str
    held_by: str | None = None


class CertificateRequest(BaseModel):
    issued_by: str | None = None


MAIN_FLOW = [
    "submitted", "pre_checked", "survey_required", "surveyed",
    "legal_review", "approved", "certificate_issued", "closed"
]
ALT_STATUSES = ["rejected", "on_hold", "missing_documents", "under_objection"]
ALL_VALID = MAIN_FLOW + ALT_STATUSES


def get_application_or_404(oid):
    app_doc = applications.find_one({"_id": oid})
    if not app_doc:
        raise HTTPException(status_code=404, detail="Application not found")
    return app_doc


def parse_object_id(application_id: str):
    try:
        return ObjectId(application_id)
    except InvalidId:
        raise HTTPException(status_code=400, detail="Invalid application id")


# ---------------- NEW: PERFORMANCE LOG HELPER ----------------
# هاي الدالة بتسجل أي حدث مهم بمجموعة منفصلة اسمها performance_logs
# (موجودة بنفس الداتابيس "land_registration"، رح تنخلق تلقائياً أول ما تستخدم)
performance_logs = db["performance_logs"]


def log_event(application_id, event_type: str, actor, details: dict = None):
    performance_logs.insert_one({
        "application_id": str(application_id),
        "event_type": event_type,
        "actor": actor,
        "details": details or {},
        "timestamp": datetime.utcnow().isoformat()
    })


# ---------------- NEW: STRICT STATE MACHINE HELPERS ----------------
def is_valid_forward_transition(current: str, target: str) -> bool:
    """
    بتسمح فقط بالانتقال للخطوة التالية مباشرة بالتسلسل الأساسي،
    أو الانتقال لأي حالة استثنائية (rejected, on_hold, إلخ) من أي مكان،
    أو الرجوع من حالة استثنائية لبداية المسار الأساسي (submitted) لاستئناف الطلب.
    """
    if target in ALT_STATUSES:
        return True
    if current in ALT_STATUSES:
        return target in MAIN_FLOW
    if current not in MAIN_FLOW or target not in MAIN_FLOW:
        return False
    return MAIN_FLOW.index(target) == MAIN_FLOW.index(current) + 1


def check_transition_requirements(app_doc: dict, target_status: str, payload: StatusUpdate) -> list:
    """
    بترجع لستة بالأشياء الناقصة. إذا رجعت لستة فاضية يعني الانتقال مسموح.
    """
    missing = []

    if target_status == "pre_checked":
        applicant = app_doc.get("applicant", {})
        parcel = app_doc.get("parcel", {})
        if not applicant.get("national_id"):
            missing.append("Applicant national ID is missing")
        if not applicant.get("first_name") or not applicant.get("last_name"):
            missing.append("Applicant full name is incomplete")
        if not parcel.get("parcel_number"):
            missing.append("Parcel number is missing")
        if not parcel.get("block_number"):
            missing.append("Block number is missing")
        if not parcel.get("basin_number"):
            missing.append("Basin number is missing")
        if not parcel.get("zone"):
            missing.append("Zone is missing")

    elif target_status == "survey_required":
        parcel = app_doc.get("parcel", {})
        geojson = parcel.get("geojson")
        if not geojson or not geojson.get("features"):
            missing.append("Parcel location (valid GeoJSON) is missing")

    elif target_status == "surveyed":
        if not app_doc.get("survey_report") and not payload.survey_report_ref:
            missing.append("Survey report has not been recorded")

    elif target_status == "legal_review":
        documents = app_doc.get("documents", [])
        has_ownership_doc = any(
            (d.get("doc_type") or "").lower() == "ownership deed"
            for d in documents
        )
        if not documents:
            missing.append("No documents have been uploaded")
        elif not has_ownership_doc:
            missing.append("Ownership documents have not been uploaded")

    elif target_status == "approved":
        if not app_doc.get("legal_review_completed"):
            missing.append("Legal review has not been marked as completed")

    return missing


# ---------------- HOME ----------------
@app.get("/")
def home():
    return {"message": "API is running"}


# ---------------- UPLOAD FILE ----------------
@app.post("/upload")
async def upload_file(file: UploadFile = File(...)):

    print("RECEIVED:", file.filename)

    file_path = os.path.join("uploads", file.filename)

    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    return {
        "name": file.filename,
        "file_url": f"http://127.0.0.1:8000/uploads/{file.filename}"
    }


# ---------------- REGISTER ----------------
@app.post("/auth/register")
def register(user: RegisterRequest):

    existing = citizens.find_one({
        "$or": [
            {"email": user.email},
            {"national_id": user.national_id}
        ]
    })

    if existing:
        raise HTTPException(status_code=400, detail="User already exists")

    citizens.insert_one(user.model_dump())

    return {
        "message": "Account created successfully"
    }


# ---------------- LOGIN ----------------
@app.post("/auth/login")
def login(user: LoginRequest):

    db_user = citizens.find_one({"email": user.email})

    if not db_user:
        raise HTTPException(status_code=404, detail="User not found")

    if db_user["password"] != user.password:
        raise HTTPException(status_code=400, detail="Wrong password")

    return {
        "message": "Login successful",
        "token": "demo-token",
        "user_id": str(db_user["_id"])
    }


# ---------------- EMPLOYEE LOGIN ----------------
@app.post("/auth/employee-login")
def employee_login(user: LoginRequest):

    db_employee = employee.find_one({"email": user.email})

    if not db_employee:
        raise HTTPException(status_code=404, detail="Employee not found")

    if db_employee["password"] != user.password:
        raise HTTPException(status_code=400, detail="Wrong password")

    return {
        "message": "Login successful",
        "token": "demo-token",
        "employee_id": str(db_employee["_id"])
    }


# ---------------- GET EMPLOYEE ----------------
@app.get("/employee/{employee_id}")
def get_employee(employee_id: str):

    try:
        oid = ObjectId(employee_id)
    except InvalidId:
        raise HTTPException(status_code=400, detail="Invalid employee id")

    emp = employee.find_one({"_id": oid})

    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    emp["_id"] = str(emp["_id"])

    return emp


# ---------------- GET USER ----------------
@app.get("/user/{user_id}")
def get_user(user_id: str):

    try:
        oid = ObjectId(user_id)
    except InvalidId:
        raise HTTPException(status_code=400, detail="Invalid user id")

    user = citizens.find_one({"_id": oid})

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user["_id"] = str(user["_id"])

    return user


# ---------------- CREATE APPLICATION ----------------
# CHANGED: ضفنا idempotency check حقيقي هون
@app.post("/applications/")
def create_application(application: ApplicationRequest):

    # إذا انبعت idempotency_key، منتحقق هل في طلب موجود مسبقاً بنفس المفتاح
    if application.idempotency_key:
        existing = applications.find_one({"idempotency_key": application.idempotency_key})
        if existing:
            existing["_id"] = str(existing["_id"])
            return {
                "message": "Application already exists for this idempotency key",
                "application": existing,
                "duplicate": True
            }

    doc = application.model_dump()
    doc["created_at"] = datetime.utcnow().isoformat()
    doc["legal_review_completed"] = False
    doc["survey_report"] = None
    doc["status_history"] = [{
        "status": "submitted",
        "changed_by": application.applicant.get("user_id"),
        "note": "Application submitted",
        "changed_at": datetime.utcnow().isoformat()
    }]

    result = applications.insert_one(doc)

    doc["_id"] = str(result.inserted_id)

    log_event(result.inserted_id, "application_created", application.applicant.get("user_id"),
              {"application_type": application.application_type})

    return {
        "message": "Application created successfully",
        "application": doc,
        "duplicate": False
    }


# ---------------- LIST APPLICATIONS ----------------
# CHANGED: ضفنا pagination + filtering + sorting
@app.get("/applications/")
def get_applications(
    status: Optional[str] = Query(None, description="فلترة بالحالة، مثلاً: submitted"),
    application_type: Optional[str] = Query(None, description="فلترة بنوع الطلب"),
    search: Optional[str] = Query(None, description="بحث باسم المتقدم أو رقم القطعة"),
    sort_by: str = Query("created_at", description="created_at أو status أو parcel_number"),
    sort_dir: str = Query("desc", description="asc أو desc"),
    page: int = Query(1, ge=1),
page_size: int = Query(10, ge=1, le=500),
):
    query = {}

    if status:
        if status not in ALL_VALID:
            raise HTTPException(status_code=400, detail="Invalid status filter")
        query["status"] = status

    if application_type:
        query["application_type"] = application_type

    if search:
        query["$or"] = [
            {"applicant.first_name": {"$regex": search, "$options": "i"}},
            {"applicant.last_name": {"$regex": search, "$options": "i"}},
            {"parcel.parcel_number": {"$regex": search, "$options": "i"}},
        ]

    sort_field_map = {
        "created_at": "created_at",
        "status": "status",
        "parcel_number": "parcel.parcel_number",
    }
    sort_field = sort_field_map.get(sort_by, "created_at")
    mongo_sort_dir = ASCENDING if sort_dir == "asc" else DESCENDING

    total = applications.count_documents(query)

    cursor = (
        applications.find(query)
        .sort(sort_field, mongo_sort_dir)
        .skip((page - 1) * page_size)
        .limit(page_size)
    )

    result = []
    for app_doc in cursor:
        result.append({
            "id": str(app_doc["_id"]),
            "owner": f"{app_doc['applicant']['first_name']} {app_doc['applicant']['last_name']}",
            "parcel_no": app_doc["parcel"]["parcel_number"],
            "type": app_doc["application_type"],
            "state": app_doc["status"],
            "user_id": app_doc["applicant"].get("user_id"),
            "status_history": app_doc.get("status_history", []),
            "created_at": app_doc.get("created_at", "-")
        })

    # ملاحظة مهمة: الشكل القديم كان لستة عادية []
    # الشكل الجديد فيه pagination metadata، فلازم تتأكدي
    # إنه الفرونت إند يقرأ data.results مش data مباشرة
    return {
        "results": result,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size
    }


# ---------------- GET SINGLE APPLICATION ----------------
@app.get("/applications/{application_id}")
def get_application(application_id: str):

    oid = parse_object_id(application_id)
    app_doc = get_application_or_404(oid)

    app_doc["_id"] = str(app_doc["_id"])

    return app_doc


# ---------------- ADD INTERNAL NOTE ----------------
@app.post("/applications/{application_id}/notes")
def add_note(application_id: str, note: NoteCreate):

    oid = parse_object_id(application_id)

    note_doc = {
        "text": note.text,
        "registrar_id": note.registrar_id,
        "registrar_label": note.registrar_label,
        "created_at": datetime.utcnow().isoformat()
    }

    result = applications.update_one(
        {"_id": oid},
        {"$push": {"internal_notes": note_doc}}
    )

    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Application not found")

    log_event(oid, "note_added", note.registrar_id, {"text": note.text})

    return note_doc


# ---------------- UPDATE APPLICATION STATUS (legacy path) ----------------
# خليناها موجودة بدون تعديل، حتى ما نكسر شي قديم بيستخدمها
@app.patch("/applications/{application_id}/status")
def update_status(application_id: str, payload: StatusUpdate):

    oid = parse_object_id(application_id)

    if payload.new_status not in ALL_VALID:
        raise HTTPException(status_code=400, detail="Invalid status value")

    history_entry = {
        "status": payload.new_status,
        "changed_by": payload.changed_by,
        "note": payload.note,
        "changed_at": datetime.utcnow().isoformat()
    }

    result = applications.update_one(
        {"_id": oid},
        {
            "$set": {"status": payload.new_status},
            "$push": {"status_history": history_entry}
        }
    )

    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Application not found")

    return {"status": payload.new_status}


# ---------------- TRANSITION APPLICATION STATUS ----------------
# CHANGED: هنا أهم تعديل - أصبح صارم (strict state machine) + بيتحقق من الحقول المطلوبة قبل ما يسمح بالانتقال
@app.patch("/applications/{application_id}/transition")
def transition_status(application_id: str, payload: StatusUpdate):

    oid = parse_object_id(application_id)
    app_doc = get_application_or_404(oid)

    current_status = app_doc["status"]

    if payload.new_status not in ALL_VALID:
        raise HTTPException(status_code=400, detail="Invalid target status")

    # ما بنسمح بالانتقال من حالة نهائية
    if current_status in ("certificate_issued", "closed", "rejected"):
        raise HTTPException(
            status_code=400,
            detail=f"Application in '{current_status}' state cannot transition further"
        )

    # NEW: بنتحقق إنه الانتقال صحيح بالتسلسل (ما بيسمح بتخطي خطوات)
    if not is_valid_forward_transition(current_status, payload.new_status):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot transition from '{current_status}' to '{payload.new_status}' - invalid workflow step"
        )

    # NEW: بنتحقق من الحقول الإلزامية المطلوبة لهاد الانتقال بالتحديد
    missing = check_transition_requirements(app_doc, payload.new_status, payload)
    if missing:
        raise HTTPException(
            status_code=422,
            detail={"message": "Missing required items", "missing": missing}
        )

    update_fields = {"status": payload.new_status}

    if payload.new_status == "surveyed" and payload.survey_report_ref:
        update_fields["survey_report"] = payload.survey_report_ref

    if payload.new_status == "approved":
        update_fields["legal_review_completed"] = True

    history_entry = {
        "status": payload.new_status,
        "changed_by": payload.changed_by,
        "note": payload.note,
        "changed_at": datetime.utcnow().isoformat()
    }

    applications.update_one(
        {"_id": oid},
        {
            "$set": update_fields,
            "$push": {"status_history": history_entry}
        }
    )

    # NEW: تسجيل الحدث بـ performance_logs
    log_event(oid, "status_transition", payload.changed_by,
              {"from": current_status, "to": payload.new_status, "note": payload.note})

    return {"status": payload.new_status}


# ---------------- VERIFY DOCUMENT ----------------
@app.patch("/applications/{application_id}/documents/{doc_index}/verify")
def verify_document(application_id: str, doc_index: int, body: VerifyDocRequest):

    oid = parse_object_id(application_id)
    app_doc = get_application_or_404(oid)

    documents = app_doc.get("documents", [])
    if doc_index < 0 or doc_index >= len(documents):
        raise HTTPException(status_code=404, detail="Document index out of range")

    applications.update_one(
        {"_id": oid},
        {"$set": {
            f"documents.{doc_index}.verification_status": "verified",
            f"documents.{doc_index}.verified_by": body.verified_by,
            f"documents.{doc_index}.verified_at": datetime.utcnow().isoformat()
        }}
    )

    log_event(oid, "document_verified", body.verified_by, {"doc_index": doc_index})

    return {"message": "Document verified", "doc_index": doc_index}


# ---------------- REJECT DOCUMENT ----------------
@app.patch("/applications/{application_id}/documents/{doc_index}/reject")
def reject_document(application_id: str, doc_index: int, body: RejectDocRequest):

    oid = parse_object_id(application_id)
    app_doc = get_application_or_404(oid)

    documents = app_doc.get("documents", [])
    if doc_index < 0 or doc_index >= len(documents):
        raise HTTPException(status_code=404, detail="Document index out of range")

    applications.update_one(
        {"_id": oid},
        {"$set": {
            f"documents.{doc_index}.verification_status": "rejected",
            f"documents.{doc_index}.rejection_reason": body.reason,
            f"documents.{doc_index}.rejected_by": body.rejected_by,
            f"documents.{doc_index}.rejected_at": datetime.utcnow().isoformat()
        }}
    )

    log_event(oid, "document_rejected", body.rejected_by, {"doc_index": doc_index, "reason": body.reason})

    return {"message": "Document rejected", "doc_index": doc_index}


# ---------------- REJECT APPLICATION ----------------
@app.post("/applications/{application_id}/reject")
def reject_application(application_id: str, body: RejectApplicationRequest):

    oid = parse_object_id(application_id)
    get_application_or_404(oid)

    if not body.reason or not body.reason.strip():
        raise HTTPException(status_code=422, detail="Rejection reason is required")

    history_entry = {
        "status": "rejected",
        "changed_by": body.rejected_by,
        "note": body.reason,
        "changed_at": datetime.utcnow().isoformat()
    }

    applications.update_one(
        {"_id": oid},
        {
            "$set": {"status": "rejected"},
            "$push": {"status_history": history_entry}
        }
    )

    log_event(oid, "application_rejected", body.rejected_by, {"reason": body.reason})

    return {"status": "rejected"}


# ---------------- HOLD APPLICATION ----------------
@app.post("/applications/{application_id}/hold")
def hold_application(application_id: str, body: HoldApplicationRequest):

    oid = parse_object_id(application_id)
    get_application_or_404(oid)

    if not body.reason or not body.reason.strip():
        raise HTTPException(status_code=422, detail="Hold reason is required")

    history_entry = {
        "status": "on_hold",
        "changed_by": body.held_by,
        "note": body.reason,
        "changed_at": datetime.utcnow().isoformat()
    }

    applications.update_one(
        {"_id": oid},
        {
            "$set": {"status": "on_hold"},
            "$push": {"status_history": history_entry}
        }
    )

    log_event(oid, "application_held", body.held_by, {"reason": body.reason})

    return {"status": "on_hold"}


# ---------------- GENERATE CERTIFICATE ----------------
@app.post("/applications/{application_id}/certificate")
async def generate_certificate(application_id: str, request: CertificateRequest):

    oid = parse_object_id(application_id)
    app_doc = get_application_or_404(oid)

    if app_doc.get("status") != "approved":
        raise HTTPException(
            status_code=400,
            detail="Application must be in 'approved' status to issue a certificate"
        )

    issued_at = datetime.utcnow()
    reference = f"CERT-{issued_at.year}-{str(uuid.uuid4())[:8].upper()}"

    cert_data = {
        "reference": reference,
        "issued_by": request.issued_by,
        "issued_at": issued_at.isoformat()
    }

    applications.update_one(
        {"_id": oid},
        {"$set": {"status": "certificate_issued", "certificate": cert_data}}
    )

    log_event(oid, "certificate_issued", request.issued_by, {"reference": reference})

    return cert_data

