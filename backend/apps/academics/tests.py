"""Phase 3 tests: pure grading/aggregation unit tests, mark locks, workflow, and PDF security."""

from datetime import date
from decimal import Decimal

import pyotp
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.academics.models import Assessment, StudentMark, TermReport
from apps.academics.services import (
    compute_student_term_summary,
    compute_weighted_subject_average,
    resolve_grade_band,
)
from apps.audit.models import AuditLog
from apps.school.models import GradeLevel, SchoolClass, Subject, Term
from apps.students.models import Student


class Phase3AcademicsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_phase0")
        call_command("seed_phase2")
        call_command("seed_phase3")

    def setUp(self):
        self.client = Client()
        self.teacher = User.objects.get(email="teacher@hillsidejunior.ac.zw")
        self.admin_user = User.objects.get(email="admin@hillsidejunior.ac.zw")
        self.headmistress = User.objects.get(email="headmistress@hillsidejunior.ac.zw")
        self.parent = User.objects.get(email="parent@hillsidejunior.ac.zw")

        self.g5_msasa = SchoolClass.objects.get(name="Grade 5 Msasa")
        self.tendai = Student.objects.get(first_name="Tendai", last_name="Moyo")
        self.tatenda = Student.objects.get(first_name="Tatenda", last_name="Moyo")
        self.anesu = Student.objects.get(first_name="Anesu", last_name="Chikwanda")
        self.term1 = Term.objects.get(number=1, is_current=True)

    def _login_2fa_verified(self, user: User):
        secret = user.totp_secret or pyotp.random_base32()
        user.totp_secret = secret
        user.totp_enabled = True
        user.save()
        self.client.force_login(user)
        session = self.client.session
        session["totp_verified"] = True
        session.save()

    def test_pure_weighted_average_and_grading_band_resolution(self):
        # 40% weight on 60.0% and 60% weight on 90.0% => (24 + 54) / 100 = 78.0% => B (Merit)
        avg = compute_weighted_subject_average(
            [(Decimal("60.00"), 40), (Decimal("90.00"), 60)]
        )
        self.assertEqual(avg, Decimal("78.0"))
        symbol, remark = resolve_grade_band(avg, stage=GradeLevel.Stage.PRIMARY)
        self.assertEqual(symbol, "B")
        self.assertEqual(remark, "Merit")

        sym_a, _ = resolve_grade_band(Decimal("84.5"))
        self.assertEqual(sym_a, "A")
        sym_u, _ = resolve_grade_band(Decimal("41.0"))
        self.assertEqual(sym_u, "U")

        self.assertIsNone(compute_weighted_subject_average([]))

        # Verify summary calculation against seeded Tendai data
        summary = compute_student_term_summary(self.tendai, self.term1, school_class=self.g5_msasa)
        self.assertGreaterEqual(summary["graded_subject_count"], 4)
        self.assertIsNotNone(summary["overall_average"])
        self.assertEqual(summary["overall_grade"], "A")

    def test_teacher_mark_entry_validation_and_term_lock_enforcement(self):
        self.client.force_login(self.teacher)
        assessment = Assessment.objects.filter(school_class=self.g5_msasa, term=self.term1).first()
        url = reverse("academics:teacher_mark_entry", kwargs={"assessment_id": assessment.public_id})

        # Reject score above max_score
        bad_resp = self.client.post(
            url,
            {f"score_{self.tendai.public_id}": str(assessment.max_score + Decimal("15.0"))},
        )
        self.assertEqual(bad_resp.status_code, 200)
        self.assertContains(bad_resp, "Score must be between 0 and")

        # Valid score updates mark and records MARK_MODIFIED audit entry
        ok_resp = self.client.post(
            url,
            {
                f"score_{self.tendai.public_id}": "46.0",
                f"remark_{self.tendai.public_id}": "Consistent work",
            },
        )
        self.assertEqual(ok_resp.status_code, 302)
        mark = StudentMark.objects.get(assessment=assessment, student=self.tendai)
        self.assertEqual(mark.score, Decimal("46.00"))
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.Action.MARK_MODIFIED).exists())

        # Admin locks Term 1 marks -> Teacher POST must return 403
        self.term1.marks_locked = True
        self.term1.save(update_fields=["marks_locked"])
        locked_resp = self.client.post(
            url,
            {f"score_{self.tendai.public_id}": "49.0"},
        )
        self.assertEqual(locked_resp.status_code, 403)

    def test_parent_only_downloads_released_report_cards_and_valid_pdf(self):
        self.client.force_login(self.parent)

        # Tendai's seeded Term 1 report is RELEASED -> downloads valid PDF
        tendai_report = TermReport.objects.get(student=self.tendai, term=self.term1)
        pdf_resp = self.client.get(
            reverse(
                "academics:parent_report_pdf",
                kwargs={"public_id": self.tendai.public_id, "report_id": tendai_report.public_id},
            )
        )
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp["Content-Type"], "application/pdf")
        self.assertTrue(pdf_resp.content.startswith(b"%PDF-"))
        self.assertGreater(len(pdf_resp.content), 1500)

        # Tatenda is linked to self.parent, but his seeded report is DRAFT -> 403!
        tatenda_report = TermReport.objects.get(student=self.tatenda, term=self.term1)
        self.assertEqual(tatenda_report.status, TermReport.Status.DRAFT)
        draft_resp = self.client.get(
            reverse(
                "academics:parent_report_pdf",
                kwargs={"public_id": self.tatenda.public_id, "report_id": tatenda_report.public_id},
            )
        )
        self.assertEqual(draft_resp.status_code, 403)

        # Unlinked child Anesu -> 403
        unlinked_resp = self.client.get(
            reverse("academics:parent_child_academics", kwargs={"public_id": self.anesu.public_id})
        )
        self.assertEqual(unlinked_resp.status_code, 403)

    def test_headmistress_approval_and_release_workflow(self):
        self._login_2fa_verified(self.headmistress)
        chiedza = Student.objects.get(first_name="Chiedza", last_name="Mutasa")
        report = TermReport.objects.get(student=chiedza, term=self.term1)
        self.assertEqual(report.status, TermReport.Status.SUBMITTED)

        resp = self.client.post(
            reverse("academics:admin_overview"),
            {
                "action": "update_single_report",
                "report_id": str(report.public_id),
                "term": str(self.term1.public_id),
                "class_id": str(self.g5_msasa.public_id),
                "headmistress_comment": "Very encouraging Term 1 progress, Chiedza.",
                "workflow": "release",
            },
        )
        self.assertEqual(resp.status_code, 302)
        report.refresh_from_db()
        self.assertEqual(report.status, TermReport.Status.RELEASED)
        self.assertEqual(report.approved_by, self.headmistress)
        self.assertIsNotNone(report.released_at)
