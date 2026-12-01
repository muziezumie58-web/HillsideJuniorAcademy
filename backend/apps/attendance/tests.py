"""Phase 3 tests for daily attendance registers, oversight, and Parent IDOR protection."""

from datetime import date

from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.attendance.models import AttendanceRecord
from apps.school.models import SchoolClass, Term
from apps.students.models import ParentChildLink, Student


class Phase3AttendanceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_phase0")
        call_command("seed_phase2")

    def setUp(self):
        self.client = Client()
        self.teacher = User.objects.get(email="teacher@hillsidejunior.ac.zw")
        self.admin_user = User.objects.get(email="admin@hillsidejunior.ac.zw")
        self.parent = User.objects.get(email="parent@hillsidejunior.ac.zw")

        self.g5_msasa = SchoolClass.objects.get(name="Grade 5 Msasa")
        self.g1_red = SchoolClass.objects.get(name="Grade 1 Red")
        self.tendai = Student.objects.get(first_name="Tendai", last_name="Moyo")
        self.anesu = Student.objects.get(first_name="Anesu", last_name="Chikwanda")
        self.term1 = Term.objects.get(number=1, is_current=True)

        self.other_teacher = User.objects.create_user(
            email="other.teacher@hillsidejunior.ac.zw",
            full_name="Other Teacher",
            role=User.Role.TEACHER,
            password="StrongPass#2026",
            email_verified=True,
        )

    def test_teacher_can_record_attendance_and_mark_all_present(self):
        self.client.force_login(self.teacher)
        target_day = date(2026, 3, 10)
        resp = self.client.post(
            reverse("attendance:teacher_register", kwargs={"class_id": self.g5_msasa.public_id}),
            {
                "date": target_day.isoformat(),
                f"status_{self.tendai.public_id}": AttendanceRecord.Status.LATE,
                f"reason_{self.tendai.public_id}": "Traffic delay",
            },
        )
        self.assertEqual(resp.status_code, 302)
        rec = AttendanceRecord.objects.get(student=self.tendai, date=target_day)
        self.assertEqual(rec.status, AttendanceRecord.Status.LATE)
        self.assertEqual(rec.reason, "Traffic delay")

        # Mark all present overrides to PRESENT
        resp_all = self.client.post(
            reverse("attendance:teacher_register", kwargs={"class_id": self.g5_msasa.public_id}),
            {"date": target_day.isoformat(), "mark_all_present": "1"},
        )
        self.assertEqual(resp_all.status_code, 302)
        rec.refresh_from_db()
        self.assertEqual(rec.status, AttendanceRecord.Status.PRESENT)

    def test_teacher_cannot_record_attendance_for_unassigned_class(self):
        self.client.force_login(self.other_teacher)
        resp = self.client.get(
            reverse("attendance:teacher_register", kwargs={"class_id": self.g5_msasa.public_id})
        )
        self.assertEqual(resp.status_code, 403)
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.Action.PERMISSION_DENIED).exists())

    def test_parent_can_view_linked_child_attendance_and_blocked_from_unlinked(self):
        self.client.force_login(self.parent)
        AttendanceRecord.objects.create(
            student=self.tendai,
            school_class=self.g5_msasa,
            term=self.term1,
            date=date(2026, 3, 11),
            status=AttendanceRecord.Status.PRESENT,
            recorded_by=self.teacher,
        )
        ok_resp = self.client.get(
            reverse("attendance:parent_child_attendance", kwargs={"public_id": self.tendai.public_id})
        )
        self.assertEqual(ok_resp.status_code, 200)
        self.assertContains(ok_resp, "Tendai Moyo")

        # Unlinked child Anesu returns 403
        self.assertFalse(ParentChildLink.objects.filter(parent=self.parent, student=self.anesu).exists())
        denied_resp = self.client.get(
            reverse("attendance:parent_child_attendance", kwargs={"public_id": self.anesu.public_id})
        )
        self.assertEqual(denied_resp.status_code, 403)
