from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from enum import Enum
from datetime import datetime


# =====================================================
# WORKFLOW STATES
# =====================================================
class ApplicationStatus(str, Enum):
    SUBMITTED = "submitted"
    PRE_CHECKED = "pre_checked"
    SURVEY_REQUIRED = "survey_required"
    SURVEYED = "surveyed"
    LEGAL_REVIEW = "legal_review"
    APPROVED = "approved"
    CERTIFICATE_ISSUED = "certificate_issued"
    CLOSED = "closed"

    # Alternative states
    REJECTED = "rejected"
    ON_HOLD = "on_hold"
    MISSING_DOCUMENTS = "missing_documents"
    UNDER_OBJECTION = "under_objection"


class DocumentVerificationStatus(str, Enum):
    PENDING = "pending"
    VERIFIED = "verified"
    REJECTED = "rejected"


class ApplicationType(str, Enum):
    FIRST_REGISTRATION = "first_registration"
    TRANSFER_OWNERSHIP = "transfer_ownership"
    SUBDIVISION = "subdivision"
    CONSOLIDATION = "consolidation"
    MORTGAGE = "mortgage"
    EASEMENT = "easement"
    INHERITANCE = "inheritance"
    CORRECTION = "correction"


class PriorityLevel(str, Enum):
    NORMAL = "normal"
    URGENT = "urgent"
    CRITICAL = "critical"


# =====================================================
# NESTED MODELS
# =====================================================
class Applicant(BaseModel):
    first_name: str
    last_name: str
    national_id: str
    phone: str
    email: str
    user_id: Optional[str] = None  # link to citizens collection


class GeoJSONGeometry(BaseModel):
    type: str
    coordinates: Any


class GeoJSONFeature(BaseModel):
    type: str = "Feature"
    properties: Optional[Dict[str, Any]] = {}
    geometry: Optional[GeoJSONGeometry] = None


class ParcelData(BaseModel):
    parcel_number: str
    block_number: str
    basin_number: str
    zone: str
    area_m2: float
    land_use: Optional[str] = None
    owner_references: List[str] = []
    geojson: Optional[Dict[str, Any]] = None  # raw GeoJSON FeatureCollection/Feature from Leaflet


class DocumentItem(BaseModel):
    name: str
    doc_type: str
    verification_status: DocumentVerificationStatus = DocumentVerificationStatus.PENDING
    uploaded_at: Optional[datetime] = None
    verified_by: Optional[str] = None
    verified_at: Optional[datetime] = None


class NotesData(BaseModel):
    applicant_notes: Optional[str] = ""
    related_ref: Optional[str] = ""


class InternalNote(BaseModel):
    author: Optional[str] = None
    text: str
    created_at: Optional[datetime] = None


class SurveyReport(BaseModel):
    surveyor_name: Optional[str] = None
    survey_date: Optional[datetime] = None
    notes: Optional[str] = None
    file_ref: Optional[str] = None


class ObjectionInfo(BaseModel):
    raised_by: Optional[str] = None
    reason: str
    raised_at: Optional[datetime] = None
    resolved: bool = False


class CertificateInfo(BaseModel):
    certificate_id: Optional[str] = None
    issued_at: Optional[datetime] = None
    issued_by: Optional[str] = None
    certificate_number: Optional[str] = None


# =====================================================
# APPLICATION CREATE / UPDATE REQUESTS
# =====================================================
class ApplicationCreateRequest(BaseModel):
    idempotency_key: str
    applicant: Applicant
    application_type: ApplicationType
    priority: PriorityLevel = PriorityLevel.NORMAL
    description: str
    parcel: ParcelData
    documents: List[DocumentItem] = []
    notes: Optional[NotesData] = NotesData()
    status: Optional[ApplicationStatus] = ApplicationStatus.SUBMITTED


class TransitionRequest(BaseModel):
    target_status: ApplicationStatus
    actor: Optional[str] = "registrar"  # who performed the transition
    remarks: Optional[str] = None

    # Optional payloads depending on the target state
    survey_report: Optional[SurveyReport] = None
    objection: Optional[ObjectionInfo] = None


class HoldRequest(BaseModel):
    reason: str
    actor: Optional[str] = "registrar"


class RejectRequest(BaseModel):
    reason: str
    actor: Optional[str] = "registrar"


class CertificateRequest(BaseModel):
    issued_by: Optional[str] = "registrar"
    certificate_number: Optional[str] = None


class InternalNoteRequest(BaseModel):
    text: str
    author: Optional[str] = "registrar"


# =====================================================
# RESPONSE MODELS
# =====================================================
class ApplicationListItem(BaseModel):
    application_id: str
    application_type: str
    status: str
    priority: str
    applicant_name: str
    parcel_number: str
    zone: str
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class PaginatedApplications(BaseModel):
    total: int
    page: int
    page_size: int
    items: List[ApplicationListItem]