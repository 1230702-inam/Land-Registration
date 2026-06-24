
# Anaam - 1230702

from datetime import datetime
from s2_database import s2_notifications


class NotificationService:

    @staticmethod
    def send(applicant_id: str, channel: str, subject: str, body: str) -> dict:
        # ما بنبعت إشعارات حقيقية - بس بنسجلها بالداتا بيس (stub)
        record = {
            "applicant_id": applicant_id,
            "channel":  channel,      # email أو sms
            "subject":  subject,
            "body":     body,
            "status":   "sent_stub",
            "sent_at":  datetime.utcnow().isoformat()
        }
        s2_notifications.insert_one(record)
        return record

    @staticmethod
    def welcome(applicant_id: str, full_name: str, email: str):
        # إشعار ترحيبي لما المتقدم ينشئ حساب جديد
        NotificationService.send(
            applicant_id, "email",
            "Welcome to LRMIS",
            f"Hello {full_name}, your applicant profile has been created. You can now submit applications."
        )

    @staticmethod
    def verification_update(applicant_id: str, full_name: str, new_state: str):
        # إشعار لما الموظف يغير حالة التحقق (verified أو suspended)
        if new_state == "verified":
            NotificationService.send(
                applicant_id, "email",
                "Account Verified",
                f"Hello {full_name}, your account is now verified and you can submit applications."
            )
        elif new_state == "suspended":
            NotificationService.send(
                applicant_id, "email",
                "Account Suspended",
                f"Hello {full_name}, your account has been suspended. Contact support for details."
            )

    @staticmethod
    def document_received(applicant_id: str, doc_name: str):
        # إشعار لما المتقدم يرفع وثيقة جديدة
        NotificationService.send(
            applicant_id, "email",
            "Document Received",
            f"Your document '{doc_name}' has been received and is under review."
        )

    @staticmethod
    def objection_filed(applicant_id: str, application_id: str, reason: str):
        # إشعار SMS لما يتقدم اعتراض على الطلب
        NotificationService.send(
            applicant_id, "sms",
            "Objection Filed",
            f"An objection was submitted for application {application_id}. Reason: {reason}"
        )
