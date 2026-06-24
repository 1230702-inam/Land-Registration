# Anaam - 1230702
# بيجمع الـ routers وبيربطهم بـ main.py

from fastapi import APIRouter
from s2_routes_applicants   import router as applicants_router   # routes بروفايل المتقدم
from s2_routes_applications import router as applications_router  # routes الوثائق والاعتراضات

router = APIRouter()
router.include_router(applicants_router)
router.include_router(applications_router)
