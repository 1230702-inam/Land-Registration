from pymongo import MongoClient, ASCENDING
from datetime import datetime

client = MongoClient("mongodb://localhost:27017")
db = client["land_registration"]

# ==============================
# CLEAR OLD DATA
# ==============================
db.citizens.drop()
db.employee.drop()
db.applicants.drop()
db.applications.drop()
db.application_documents.drop()
db.objections.drop()
db.performance_logs.drop()
db.s2_notifications.drop()

print("Collections cleared.")

# ==============================
# CITIZENS (portal users)
# ==============================
citizens_data = [
    {
        "first_name": "Nour",
        "last_name": "Ahmad",
        "national_id": "400000001",
        "email": "nour@example.com",
        "phone": "+970599000001",
        "password": "pass123"
    },
    {
        "first_name": "Laith",
        "last_name": "Khalil",
        "national_id": "400000002",
        "email": "laith@example.com",
        "phone": "+970599000002",
        "password": "pass123"
    },
    {
        "first_name": "Sana",
        "last_name": "Yousef",
        "national_id": "400000003",
        "email": "sana@example.com",
        "phone": "+970599000003",
        "password": "pass123"
    },
]
citizen_result = db.citizens.insert_many(citizens_data)
citizen_ids = citizen_result.inserted_ids
print(f"Inserted {len(citizen_ids)} citizens.")

# ==============================
# EMPLOYEES
# ==============================
employees_data = [
    {
        "name": "Ahmad Hasan",
        "email": "ahmad.registrar@lrmis.ps",
        "password": "emp123",
        "role": "registrar",
        "department": "Land Registration"
    },
    {
        "name": "Mona Saleh",
        "email": "mona.staff@lrmis.ps",
        "password": "emp123",
        "role": "staff",
        "department": "Pre-Check Unit"
    },
    {
        "name": "Khaled Nasser",
        "email": "khaled.surveyor@lrmis.ps",
        "password": "emp123",
        "role": "surveyor",
        "department": "Cadastral Survey"
    },
]
emp_result = db.employee.insert_many(employees_data)
emp_ids = emp_result.inserted_ids
print(f"Inserted {len(emp_ids)} employees.")

# ==============================
# APPLICANTS (Student 2 collection)
# ==============================
applicants_data = [
    {
        "full_name": "Nour Ahmad",
        "national_id": "400000001",
        "applicant_type": "citizen",
        "email": "nour@example.com",
        "phone": "+970599000001",
        "address": "Al Tireh, Ramallah",
        "city": "Ramallah",
        "preferred_language": "ar",
        "notification_on_status": True,
        "notification_on_documents": True,
        "privacy_public": False,
        "verification_state": "verified",
        "linked_applications": [],
        "created_at": datetime.utcnow().isoformat()
    },
    {
        "full_name": "Laith Khalil",
        "national_id": "400000002",
        "applicant_type": "lawyer",
        "email": "laith@example.com",
        "phone": "+970599000002",
        "address": "Al Masyoun, Ramallah",
        "city": "Ramallah",
        "preferred_language": "ar",
        "notification_on_status": True,
        "notification_on_documents": False,
        "privacy_public": False,
        "verification_state": "verified",
        "linked_applications": [],
        "created_at": datetime.utcnow().isoformat()
    },
    {
        "full_name": "Sana Yousef",
        "national_id": "400000003",
        "applicant_type": "citizen",
        "email": "sana@example.com",
        "phone": "+970599000003",
        "address": "Beitunia, Ramallah",
        "city": "Ramallah",
        "preferred_language": "en",
        "notification_on_status": True,
        "notification_on_documents": True,
        "privacy_public": True,
        "verification_state": "unverified",
        "linked_applications": [],
        "created_at": datetime.utcnow().isoformat()
    },
]
applicant_result = db.applicants.insert_many(applicants_data)
applicant_ids = applicant_result.inserted_ids
print(f"Inserted {len(applicant_ids)} applicants.")

# ==============================
# APPLICATIONS
# ==============================
nour_id = str(citizen_ids[0])
laith_id = str(citizen_ids[1])

applications_data = [
    {
        "applicant": {
            "user_id": nour_id,
            "first_name": "Nour",
            "last_name": "Ahmad",
            "national_id": "400000001",
            "email": "nour@example.com",
            "phone": "+970599000001"
        },
        "application_type": "ownership_transfer",
        "priority": "normal",
        "description": "Ownership transfer application for parcel 145, block 12.",
        "parcel": {
            "parcel_number": "145",
            "block_number": "12",
            "basin_number": "3",
            "zone": "ZONE-RM-01",
            "geojson": {
                "type": "FeatureCollection",
                "features": [{
                    "type": "Feature",
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[35.2001, 31.9021], [35.2015, 31.9021],
                                         [35.2015, 31.903], [35.2001, 31.903],
                                         [35.2001, 31.9021]]]
                    },
                    "properties": {}
                }]
            }
        },
        "documents": [
            {
                "doc_type": "ownership deed",
                "name": "ownership_deed.pdf",
                "file_url": None,
                "verification_status": "verified",
                "uploaded_at": datetime.utcnow().isoformat()
            },
            {
                "doc_type": "id_copy",
                "name": "id_copy.pdf",
                "file_url": None,
                "verification_status": "pending",
                "uploaded_at": datetime.utcnow().isoformat()
            }
        ],
        "notes": {},
        "status": "pre_checked",
        "legal_review_completed": False,
        "survey_report": None,
        "idempotency_key": None,
        "created_at": "2026-01-15T09:00:00",
        "status_history": [
            {"status": "submitted", "changed_by": nour_id, "note": "Application submitted", "changed_at": "2026-01-15T09:00:00"},
            {"status": "pre_checked", "changed_by": str(emp_ids[0]), "note": "Pre-check completed", "changed_at": "2026-01-15T11:00:00"}
        ]
    },
    {
        "applicant": {
            "user_id": laith_id,
            "first_name": "Laith",
            "last_name": "Khalil",
            "national_id": "400000002",
            "email": "laith@example.com",
            "phone": "+970599000002"
        },
        "application_type": "first_registration",
        "priority": "urgent",
        "description": "First registration for parcel 88 in block 5.",
        "parcel": {
            "parcel_number": "88",
            "block_number": "5",
            "basin_number": "1",
            "zone": "ZONE-RM-02",
            "geojson": {
                "type": "FeatureCollection",
                "features": [{
                    "type": "Feature",
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[35.21, 31.91], [35.213, 31.91],
                                         [35.213, 31.913], [35.21, 31.913],
                                         [35.21, 31.91]]]
                    },
                    "properties": {}
                }]
            }
        },
        "documents": [],
        "notes": {},
        "status": "submitted",
        "legal_review_completed": False,
        "survey_report": None,
        "idempotency_key": None,
        "created_at": "2026-02-01T10:00:00",
        "status_history": [
            {"status": "submitted", "changed_by": laith_id, "note": "Application submitted", "changed_at": "2026-02-01T10:00:00"}
        ]
    },
    {
        "applicant": {
            "user_id": nour_id,
            "first_name": "Nour",
            "last_name": "Ahmad",
            "national_id": "400000001",
            "email": "nour@example.com",
            "phone": "+970599000001"
        },
        "application_type": "parcel_subdivision",
        "priority": "normal",
        "description": "Parcel subdivision request for parcel 200, block 8.",
        "parcel": {
            "parcel_number": "200",
            "block_number": "8",
            "basin_number": "2",
            "zone": "ZONE-RM-01",
            "geojson": {
                "type": "FeatureCollection",
                "features": [{
                    "type": "Feature",
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[35.205, 31.905], [35.208, 31.905],
                                         [35.208, 31.908], [35.205, 31.908],
                                         [35.205, 31.905]]]
                    },
                    "properties": {}
                }]
            }
        },
        "documents": [
            {
                "doc_type": "ownership deed",
                "name": "deed_200.pdf",
                "file_url": None,
                "verification_status": "verified",
                "uploaded_at": datetime.utcnow().isoformat()
            }
        ],
        "notes": {},
        "status": "approved",
        "legal_review_completed": True,
        "survey_report": "SURV-RPT-2026-001",
        "idempotency_key": None,
        "created_at": "2025-12-10T08:00:00",
        "status_history": [
            {"status": "submitted",      "changed_by": nour_id,          "note": "Submitted",             "changed_at": "2025-12-10T08:00:00"},
            {"status": "pre_checked",    "changed_by": str(emp_ids[0]),   "note": "Pre-check done",        "changed_at": "2025-12-10T09:00:00"},
            {"status": "survey_required","changed_by": str(emp_ids[0]),   "note": "Survey needed",         "changed_at": "2025-12-11T09:00:00"},
            {"status": "surveyed",       "changed_by": str(emp_ids[2]),   "note": "Survey completed",      "changed_at": "2025-12-15T14:00:00"},
            {"status": "legal_review",   "changed_by": str(emp_ids[0]),   "note": "Sent for legal review", "changed_at": "2025-12-16T09:00:00"},
            {"status": "approved",       "changed_by": str(emp_ids[0]),   "note": "Approved by registrar", "changed_at": "2025-12-20T11:00:00"},
        ]
    },
]

app_result = db.applications.insert_many(applications_data)
app_ids = app_result.inserted_ids
print(f"Inserted {len(app_ids)} applications.")

# ==============================
# OBJECTIONS
# ==============================
objections_data = [
    {
        "application_id": str(app_ids[0]),
        "reason": "The parcel boundaries are disputed. There is an overlap with parcel 146.",
        "submitted_by": laith_id,
        "contact": "laith@example.com",
        "status": "open",
        "created_at": datetime.utcnow().isoformat()
    }
]
db.objections.insert_many(objections_data)
print("Inserted 1 objection.")

# ==============================
# INDEXES
# ==============================
db.citizens.create_index("email", unique=True)
db.citizens.create_index("national_id", unique=True)
db.applicants.create_index("national_id", unique=True)
db.applicants.create_index("email", unique=True)
db.applications.create_index("status")
db.applications.create_index("application_type")
db.applications.create_index([("applicant.user_id", ASCENDING)])
db.applications.create_index([("parcel.parcel_number", ASCENDING)])
db.employee.create_index("email", unique=True)
print("Indexes created.")

# ==============================
# SUMMARY
# ==============================
print("\n--- Database: land_registration ---")
for col in db.list_collection_names():
    print(f"  {col}: {db[col].count_documents({})} documents")

print("\nSample login credentials:")
print("  Citizen:  nour@example.com  / pass123")
print("  Citizen:  laith@example.com / pass123")
print("  Employee: ahmad.registrar@lrmis.ps / emp123")
print("  Employee: khaled.surveyor@lrmis.ps / emp123")
print("\nDone!")
