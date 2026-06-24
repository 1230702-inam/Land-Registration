# Anaam - 1230702

from pydantic import BaseModel
from typing import Optional

# بيانات المتقدم اللي بتنبعت لما ينشئ حساب جديد في النظام
class ApplicantCreate(BaseModel):
    full_name: str
    national_id: str
    applicant_type: str   # citizen / lawyer / company / surveyor / representative
    email: str
    phone: str
    address: str
    city: str
    preferred_language: str = "ar"          # اللغة المفضلة، افتراضي عربي
    notification_on_status: bool = True     # إشعار عند تغيير حالة الطلب
    notification_on_documents: bool = True  # إشعار عند طلب وثائق
    privacy_public: bool = False            # هل يظهر البروفايل للعموم؟


# لما الموظف بدو يغير حالة التحقق للمتقدم
class ApplicantVerifyUpdate(BaseModel):
    verification_state: str  # unverified / verified / suspended


# تعليق من المتقدم أو الموظف على الطلب
class CommentCreate(BaseModel):
    text: str        # نص التعليق
    author_id: str   # ID الكاتب
    author_name: str # اسم الكاتب للعرض


# اعتراض على طلب - السبب إلزامي
class ObjectionCreate(BaseModel):
    reason: str                   # سبب الاعتراض - مطلوب
    submitted_by: str             # ID مقدم الاعتراض
    contact: Optional[str] = None # معلومات تواصل إضافية


# لما المتقدم بدو يضيف وثيقة لطلبه
class DocumentAdd(BaseModel):
    doc_type: str                  # نوع الوثيقة (ownership deed, id_copy, إلخ)
    name: str                      # اسم الملف
    file_url: Optional[str] = None # رابط الملف بعد الرفع
