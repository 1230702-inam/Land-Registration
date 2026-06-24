# Anaam - 1230702

from fastapi import APIRouter, HTTPException
from datetime import datetime

from s2_models import DocumentAdd, CommentCreate, ObjectionCreate
from s2_database import (
    applications, application_documents, objections,
    parse_oid, get_application_or_404, log_event
)
from s2_notifications import NotificationService

router = APIRouter()


# إضافة وثيقة لطلب موجود
@router.post("/applications/{application_id}/documents")
def add_document(application_id: str, data: DocumentAdd):
    oid = parse_oid(application_id)
    app = get_application_or_404(oid)

    doc_entry = {
        "doc_type":            data.doc_type,
        "name":                data.name,
        "file_url":            data.file_url,
        "verification_status": "pending",  # يبقى pending حتى يراجعه الموظف
        "uploaded_at":         datetime.utcnow().isoformat()
    }

    # نضيف الوثيقة جوا الطلب وكمان في collection منفصل
    applications.update_one({"_id": oid}, {"$push": {"documents": doc_entry}})
    application_documents.insert_one({"application_id": application_id, **doc_entry})

    log_event(oid, "document_added", "applicant", {"doc_type": data.doc_type})

    applicant_id = app.get("applicant", {}).get("user_id", "")
    NotificationService.document_received(applicant_id, data.name)

    return {"message": "Document added successfully", "document": doc_entry}


# إضافة تعليق على طلب
@router.post("/applications/{application_id}/comments")
def add_comment(application_id: str, data: CommentCreate):
    oid = parse_oid(application_id)
    get_application_or_404(oid)

    comment = {
        "text":       data.text,
        "author_id":  data.author_id,
        "author_name": data.author_name,
        "created_at": datetime.utcnow().isoformat()
    }

    applications.update_one({"_id": oid}, {"$push": {"comments": comment}})
    log_event(oid, "comment_added", data.author_id, {"text": data.text})

    return {"message": "Comment added successfully", "comment": comment}


# تقديم اعتراض - يغير حالة الطلب لـ under_objection
@router.post("/applications/{application_id}/objections")
def submit_objection(application_id: str, data: ObjectionCreate):
    oid = parse_oid(application_id)
    get_application_or_404(oid)

    if not data.reason.strip():
        raise HTTPException(status_code=422, detail="Objection reason cannot be empty")

    objection_doc = {
        "application_id": application_id,
        "reason":         data.reason,
        "submitted_by":   data.submitted_by,
        "contact":        data.contact,
        "status":         "open",
        "created_at":     datetime.utcnow().isoformat()
    }

    result = objections.insert_one(objection_doc)
    objection_doc["_id"] = str(result.inserted_id)

    history_entry = {
        "status":     "under_objection",
        "changed_by": data.submitted_by,
        "note":       f"Objection submitted: {data.reason}",
        "changed_at": datetime.utcnow().isoformat()
    }

    # تغيير حالة الطلب وإضافة ID الاعتراض
    applications.update_one(
        {"_id": oid},
        {
            "$set":  {"status": "under_objection", "has_objection": True},
            "$push": {
                "status_history": history_entry,
                "objection_ids":  str(result.inserted_id)
            }
        }
    )

    log_event(oid, "objection_submitted", data.submitted_by, {"reason": data.reason})
    NotificationService.objection_filed(data.submitted_by, application_id, data.reason)

    return {"message": "Objection submitted successfully", "objection": objection_doc}


# عرض سجل التاريخ الكامل للطلب مرتب زمنياً
@router.get("/applications/{application_id}/timeline")
def get_timeline(application_id: str):
    oid = parse_oid(application_id)
    app = get_application_or_404(oid)

    events = []

    for entry in app.get("status_history", []):
        events.append({
            "type":   "status_change",
            "status": entry.get("status"),
            "note":   entry.get("note"),
            "by":     entry.get("changed_by"),
            "at":     entry.get("changed_at")
        })

    for comment in app.get("comments", []):
        events.append({
            "type": "comment",
            "text": comment.get("text"),
            "by":   comment.get("author_name"),
            "at":   comment.get("created_at")
        })

    events.sort(key=lambda x: x.get("at") or "")

    return {
        "application_id": application_id,
        "current_status": app.get("status"),
        "has_objection":  app.get("has_objection", False),
        "timeline":       events,
        "total_events":   len(events)
    }
