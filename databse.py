from pymongo import MongoClient
import os
from dotenv import load_dotenv

load_dotenv()

client = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"))
db = client[os.getenv("DB_NAME", "lrmis")]

land_applications = db.land_applications
parcels = db.parcels
performance_logs = db.performance_logs
certificates = db.certificates

def create_indexes():
    land_applications.create_index("application_id", unique=True)
    land_applications.create_index("status")
    land_applications.create_index("application_type")
    land_applications.create_index("parcel_ref.parcel_number")
    land_applications.create_index("parcel_ref.zone_id")
    land_applications.create_index("timestamps.submitted_at")
    land_applications.create_index("idempotency_key", unique=True, sparse=True)
    parcels.create_index("parcel_code", unique=True)
    parcels.create_index([("geometry", "2dsphere")])
    parcels.create_index("zone_id")
    certificates.create_index("certificate_id", unique=True)