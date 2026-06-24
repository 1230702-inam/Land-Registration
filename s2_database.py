# Anaam - 1230702

from pymongo import MongoClient
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException

client = MongoClient("mongodb://localhost:27017")
db = client["land_registration"]

applicants            = db["applicants"]           # بيانات المتقدمين
applications          = db["applications"]         # الطلبات (مشتركة مع بقية الموديولات)
application_documents = db["application_documents"] # الوثائق المرفوعة
objections            = db["objections"]           # الاعتراضات
performance_logs      = db["performance_logs"]     # سجل الأحداث
s2_notifications      = db["s2_notifications"]     # الإشعارات (stub)


def parse_oid(id_str: str) -> ObjectId:
    try:
        return ObjectId(id_str)
    except InvalidId:
        raise HTTPException(status_code=400, detail="Invalid ID format")


# جلب بيانات المتقدم من الداتا بيس، لو ما لقته بترجع 404
def get_applicant_or_404(oid: ObjectId) -> dict:
    applicant = applicants.find_one({"_id": oid})
    if not applicant:
        raise HTTPException(status_code=404, detail="Applicant not found")
    return applicant


# جلب الطلب من الداتا بيس، لو ما لقته بترجع 404
def get_application_or_404(oid: ObjectId) -> dict:
    app = applications.find_one({"_id": oid})
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")
    return app


# بنسجل كل حدث مهم بـ performance_logs لمتابعة النظام
def log_event(application_id, event_type: str, actor, details: dict = None):
    from datetime import datetime
    performance_logs.insert_one({
        "application_id": str(application_id),
        "event_type":     event_type,  # نوع الحدث (document_added, objection_submitted, إلخ)
        "actor":          actor,       # من قام بالعملية
        "details":        details or {},
        "timestamp":      datetime.utcnow().isoformat()
    })
