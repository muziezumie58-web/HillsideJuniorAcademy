"""Comprehensive security, encryption, RBAC, IDOR, CSV injection, and rollover tests for Phase 2."""

from io import BytesIO
from datetime import date, timedelta

from django.core.management import call_command
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import Workbook, load_workbook

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.school.models import AcademicYear, GradeLevel, SchoolClass
from apps.students.models import Guardian, ParentChildLink, Student, StudentImportPreview, StudentLinkCode
from apps.students.utils import csv_safe_cell, generate_link_code


class StudentPhase2Tests(TestCase):
    IMPORT_HEADERS = (
        "admission_number",
        "first_name",
        "middle_name",
        "last_name",
        "preferred_name",
        "date_of_birth",
        "gender",
        "grade",
        "year_of_admission",
        "status",
        "previous_school",
        "guardian1_name",
        "guardian1_relationship",
        "guardian1_phone",
        "guardian1_email",
        "guardian1_address",
        "guardian2_name",
        "guardian2_relationship",
        "guardian2_phone",
        "guardian2_email",
        "emergency_contact_name",
        "emergency_contact_phone",
        "medical_notes",
    )

    @classmethod
    def setUpTestData(cls):
        call_command("seed_phase0")
        call_command("seed_phase2")
        cls.admin = User.objects.get(email="admin@hillsidejunior.ac.zw")
        cls.headmistress = User.objects.get(email="headmistress@hillsidejunior.ac.zw")
        cls.teacher1 = User.objects.get(email="teacher@hillsidejunior.ac.zw")
        cls.teacher2 = User.objects.get(email="teacher2@hillsidejunior.ac.zw")
        cls.parent1 = User.objects.get(email="parent@hillsidejunior.ac.zw")

        cls.other_parent = User.objects.create_user(
            email="otherparent@example.co.zw",
            password="ParentPass#2026",
            full_name="Mr. Tatenda Mupfumi",
            role=User.Role.PARENT,
            email_verified=True,
        )

        cls.class_g5 = SchoolClass.objects.get(name="Grade 5 Msasa")
        cls.class_g3 = SchoolClass.objects.get(name="Grade 3 Acacia")
        cls.class_g2 = SchoolClass.objects.get(name="Grade 2 Savanna")
        cls.student_tendai = Student.objects.get(first_name="Tendai", last_name="Moyo")
        cls.student_ruvimbo = Student.objects.get(first_name="Ruvimbo", last_name="Dube")

    def _login_verified(self, user: User):
        if user.requires_2fa and not user.totp_enabled:
            user.totp_enabled = True
            user.save(update_fields=["totp_enabled"])
        self.client.force_login(user)
        if user.requires_2fa or user.totp_enabled:
            session = self.client.session
            session["totp_verified"] = True
            session.save()

    def _student_workbook(self, rows):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(self.IMPORT_HEADERS)
        for row in rows:
            sheet.append([row.get(header, "") for header in self.IMPORT_HEADERS])
        content = BytesIO()
        workbook.save(content)
        return SimpleUploadedFile(
            "students.xlsx",
            content.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    def test_sensitive_fields_encrypted_at_rest(self):
        """Birth cert and medical notes are encrypted in raw DB columns but decrypt cleanly."""
        raw = Student.objects.filter(pk=self.student_tendai.pk).values(
            "birth_certificate_encrypted",
            "medical_conditions_encrypted",
            "doctor_contact_encrypted",
        ).first()
        self.assertNotIn("63-2015-44102", raw["birth_certificate_encrypted"])
        self.assertNotIn("peanut", raw["medical_conditions_encrypted"].lower())
        self.assertIn("peanut", self.student_tendai.medical_conditions.lower())
        self.assertEqual(self.student_tendai.birth_certificate_number, "63-2015-44102")
        self.assertTrue(self.student_tendai.has_medical_alert)

    def test_one_time_link_code_redemption_and_reuse_blocked(self):
        """Link code is hashed in DB, works once for parent, and rejects reuse/expiry."""
        raw_code, code_hash, hint = generate_link_code()
        code_obj = StudentLinkCode.objects.create(
            student=self.student_ruvimbo,
            code_hash=code_hash,
            code_hint=hint,
            relationship="Uncle",
            created_by=self.admin,
        )
        self.assertNotEqual(code_obj.code_hash, raw_code)

        self._login_verified(self.other_parent)
        resp = self.client.post(reverse("students:parent_link_child"), {"link_code": raw_code})
        self.assertRedirects(
            resp,
            reverse("students:parent_child_detail", kwargs={"public_id": self.student_ruvimbo.public_id}),
        )
        self.assertTrue(
            ParentChildLink.objects.filter(parent=self.other_parent, student=self.student_ruvimbo).exists()
        )

        # Reusing the same code must fail
        resp_reuse = self.client.post(reverse("students:parent_link_child"), {"link_code": raw_code})
        self.assertEqual(resp_reuse.status_code, 200)
        self.assertContains(resp_reuse, "invalid, expired, or has already been redeemed")

        # Expired code must fail
        raw_exp, hash_exp, hint_exp = generate_link_code()
        StudentLinkCode.objects.create(
            student=self.student_ruvimbo,
            code_hash=hash_exp,
            code_hint=hint_exp,
            expires_at=timezone.now() - timedelta(days=1),
            created_by=self.admin,
        )
        resp_exp = self.client.post(reverse("students:parent_link_child"), {"link_code": raw_exp})
        self.assertEqual(resp_exp.status_code, 200)
        self.assertContains(resp_exp, "invalid, expired, or has already been redeemed")

    def test_parent_idor_and_rbac_strictly_blocked(self):
        """Parent cannot view unlinked child or staff/admin endpoints."""
        self._login_verified(self.parent1)

        # Linked child allowed
        ok_resp = self.client.get(
            reverse("students:parent_child_detail", kwargs={"public_id": self.student_tendai.public_id})
        )
        self.assertEqual(ok_resp.status_code, 200)

        # Unlinked child blocked (403) + AuditLog
        blocked_resp = self.client.get(
            reverse("students:parent_child_detail", kwargs={"public_id": self.student_ruvimbo.public_id})
        )
        self.assertEqual(blocked_resp.status_code, 403)

        # Admin & Teacher endpoints blocked (403)
        self.assertEqual(self.client.get(reverse("students:admin_student_list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("students:teacher_classes")).status_code, 403)

    def test_teacher_scoped_to_assigned_classes_only(self):
        """Teacher 1 can view Grade 5 Msasa but is blocked from Grade 3 Acacia (IDOR)."""
        self._login_verified(self.teacher1)

        ok_roster = self.client.get(
            reverse("students:teacher_class_roster", kwargs={"public_id": self.class_g5.public_id})
        )
        self.assertEqual(ok_roster.status_code, 200)
        self.assertContains(ok_roster, "Tendai Moyo")

        ok_student = self.client.get(
            reverse("students:teacher_student_detail", kwargs={"public_id": self.student_tendai.public_id})
        )
        self.assertEqual(ok_student.status_code, 200)
        self.assertContains(ok_student, "Mild peanut allergy")

        # Unassigned class & unassigned student blocked (403)
        blocked_roster = self.client.get(
            reverse("students:teacher_class_roster", kwargs={"public_id": self.class_g3.public_id})
        )
        self.assertEqual(blocked_roster.status_code, 403)

        blocked_student = self.client.get(
            reverse("students:teacher_student_detail", kwargs={"public_id": self.student_ruvimbo.public_id})
        )
        self.assertEqual(blocked_student.status_code, 403)

    def test_headmistress_read_only_oversight_cannot_mutate(self):
        """Headmistress can inspect student directory/detail but cannot enroll or mutate."""
        self._login_verified(self.headmistress)

        list_resp = self.client.get(reverse("students:admin_student_list"))
        self.assertEqual(list_resp.status_code, 200)

        detail_resp = self.client.get(
            reverse("students:admin_student_detail", kwargs={"public_id": self.student_tendai.public_id})
        )
        self.assertEqual(detail_resp.status_code, 200)

        self.assertEqual(self.client.get(reverse("students:admin_student_create")).status_code, 403)
        mutate_resp = self.client.post(
            reverse("students:admin_student_detail", kwargs={"public_id": self.student_tendai.public_id}),
            {"action": "generate_link_code"},
        )
        self.assertEqual(mutate_resp.status_code, 403)

    def test_csv_formula_injection_neutralized_and_audited(self):
        """CSV export prefixes dangerous formula starters and logs EXPORT_DATA."""
        self.assertEqual(csv_safe_cell("=cmd|'/C calc'!A0"), "'=cmd|'/C calc'!A0")
        self.assertEqual(csv_safe_cell("+SUM(A1:A2)"), "'+SUM(A1:A2)")
        self.assertEqual(csv_safe_cell("Normal Name"), "Normal Name")

        evil = Student.objects.create(
            first_name="=EVIL",
            last_name="Formula",
            date_of_birth=date(2016, 1, 10),
            gender=Student.Gender.OTHER,
            current_class=self.class_g5,
        )
        self._login_verified(self.admin)
        resp = self.client.get(reverse("students:admin_student_export_csv"))
        self.assertEqual(resp.status_code, 200)
        body = resp.content.decode("utf-8")
        self.assertIn("'=EVIL", body)
        self.assertTrue(
            AuditLog.objects.filter(action=AuditLog.Action.EXPORT_DATA, actor=self.admin).exists()
        )
        evil.delete()

    def test_end_of_year_class_rollover(self):
        """Admin rollover promotes all active students to destination class cleanly."""
        year_2026 = AcademicYear.objects.get(year=2026)
        g6_level = GradeLevel.objects.get(code="G6")
        g6_class = SchoolClass.objects.create(
            academic_year=year_2026,
            grade_level=g6_level,
            name="Grade 6 Kudu",
            capacity=24,
        )
        before_count = Student.objects.filter(
            current_class=self.class_g5, enrollment_status=Student.Status.ACTIVE
        ).count()
        self.assertGreater(before_count, 0)

        self._login_verified(self.admin)
        resp = self.client.post(
            reverse("students:admin_rollover"),
            {
                "source_class": self.class_g5.pk,
                "destination_class": g6_class.pk,
                "mark_graduated": False,
            },
        )
        self.assertRedirects(resp, reverse("students:admin_rollover"))
        self.assertEqual(
            Student.objects.filter(current_class=g6_class, enrollment_status=Student.Status.ACTIVE).count(),
            before_count,
        )
        self.assertEqual(
            Student.objects.filter(current_class=self.class_g5, enrollment_status=Student.Status.ACTIVE).count(),
            0,
        )

    def test_admin_enroll_student_and_issue_link_code(self):
        """Admin can enroll a new student with encrypted fields and issue a single-use link code."""
        self._login_verified(self.admin)
        resp = self.client.post(
            reverse("students:admin_student_create"),
            {
                "first_name": "Tariro",
                "last_name": "Zimuto",
                "date_of_birth": "2018-03-14",
                "gender": Student.Gender.FEMALE,
                "current_class": self.class_g3.pk,
                "enrollment_status": Student.Status.ACTIVE,
                "admission_date": "2026-01-13",
                "birth_certificate_number": "63-2018-77123",
                "medical_conditions": "Bee sting allergy",
                "photo_consent": "on",
                "guardian-full_name": "Mrs. Chipo Zimuto",
                "guardian-relationship": "Mother",
                "guardian-phone": "+263 77 100 2200",
                "guardian-email": "chipo.zimuto@example.co.zw",
                "guardian-is_primary": "on",
                "guardian-is_emergency_contact": "on",
                "guardian-pickup_authorized": "on",
            },
        )
        created = Student.objects.get(first_name="Tariro", last_name="Zimuto")
        self.assertRedirects(
            resp,
            reverse("students:admin_student_detail", kwargs={"public_id": created.public_id}),
        )
        self.assertEqual(created.medical_conditions, "Bee sting allergy")
        self.assertEqual(created.guardians.count(), 1)

        # Generate one-time link code from detail view
        code_resp = self.client.post(
            reverse("students:admin_student_detail", kwargs={"public_id": created.public_id}),
            {
                "action": "generate_link_code",
                "linkcode-relationship": "Mother",
                "linkcode-intended_email": "",
                "linkcode-valid_days": "14",
            },
        )
        self.assertEqual(code_resp.status_code, 200)
        self.assertContains(code_resp, "New Single-Use Parent Link Code")
        self.assertContains(code_resp, "HJA-")
        self.assertEqual(created.link_codes.count(), 1)

    def test_admin_can_bulk_import_students_and_encrypt_sensitive_fields(self):
        self._login_verified(self.admin)
        response = self.client.post(
            reverse("students:admin_student_import_excel"),
            {
                "workbook": self._student_workbook(
                    [{
                        "admission_number": "BULK-001",
                        "first_name": "Bulk",
                        "middle_name": "Sample",
                        "last_name": "Learner",
                        "date_of_birth": "2018-03-14",
                        "gender": "Female",
                        "grade": "Grade 2",
                        "year_of_admission": 2026,
                        "status": "Active",
                        "previous_school": "Former School",
                        "guardian1_name": "Parent Sample",
                        "guardian1_relationship": "Mother",
                        "guardian1_phone": "+263771112222",
                        "guardian1_email": "sample.parent@example.co.zw",
                        "guardian1_address": "Bulawayo",
                        "guardian2_name": "Second Guardian",
                        "guardian2_relationship": "Father",
                        "guardian2_phone": "+263771112223",
                        "guardian2_email": "second.parent@example.co.zw",
                        "emergency_contact_name": "Emergency Sample",
                        "emergency_contact_phone": "+263771112224",
                        "medical_notes": "Peanut allergy",
                    }]
                ),
            },
        )

        self.assertEqual(response.status_code, 302)
        preview_url = response["Location"]
        self.assertTrue(preview_url.startswith("/portal/admin/students/import-excel/preview/"))
        self.assertFalse(Student.objects.filter(admission_number="BULK-001").exists())
        self.assertEqual(StudentImportPreview.objects.count(), 1)
        self.assertContains(self.client.get(preview_url), "Review Student Import")
        confirm_response = self.client.post(f"{preview_url}confirm/")
        self.assertRedirects(confirm_response, reverse("students:admin_student_list"))

        student = Student.objects.get(admission_number="BULK-001")
        self.assertEqual(student.current_class_id, self.class_g2.pk)
        self.assertEqual(student.year_of_admission, 2026)
        self.assertEqual(student.previous_school, "Former School")
        self.assertEqual(student.emergency_contact_name, "Emergency Sample")
        self.assertEqual(student.emergency_contact_phone, "+263771112224")
        self.assertEqual(student.medical_conditions, "Peanut allergy")
        raw = Student.objects.filter(pk=student.pk).values("medical_conditions_encrypted").get()
        self.assertNotIn("Peanut allergy", raw["medical_conditions_encrypted"])
        guardian = student.guardians.get(is_primary=True)
        self.assertEqual(guardian.full_name, "Parent Sample")
        self.assertEqual(guardian.phone, "+263771112222")
        self.assertEqual(guardian.address, "Bulawayo")
        self.assertEqual(student.guardians.count(), 2)
        self.assertTrue(AuditLog.objects.filter(summary__contains="Imported 1 students").exists())
        self.assertEqual(StudentImportPreview.objects.count(), 0)

    def test_import_preview_is_owner_only_and_cannot_be_confirmed_after_expiry(self):
        self._login_verified(self.admin)
        response = self.client.post(
            reverse("students:admin_student_import_excel"),
            {
                "workbook": self._student_workbook(
                    [{
                        "admission_number": "BULK-EXPIRY",
                        "first_name": "Preview",
                        "last_name": "Learner",
                        "date_of_birth": "2018-03-14",
                        "gender": "F",
                        "grade": "Grade 2",
                        "year_of_admission": 2026,
                        "status": "Active",
                        "guardian1_name": "Parent",
                        "guardian1_relationship": "Mother",
                        "guardian1_phone": "+263771112222",
                        "emergency_contact_name": "Emergency",
                        "emergency_contact_phone": "+263771112223",
                    }]
                ),
            },
        )
        self.assertEqual(response.status_code, 302)
        preview_url = response["Location"]
        second_admin = User.objects.create_user(
            email="second-admin@example.co.zw",
            password="AdminPass#2026",
            full_name="Second Admin",
            role=User.Role.ADMIN,
            email_verified=True,
        )
        self._login_verified(second_admin)
        self.assertEqual(self.client.get(preview_url).status_code, 404)

        self._login_verified(self.admin)
        preview = StudentImportPreview.objects.get()
        preview.expires_at = timezone.now() - timedelta(seconds=1)
        preview.save(update_fields=["expires_at"])
        self.assertEqual(self.client.post(f"{preview_url}confirm/").status_code, 404)
        self.assertFalse(Student.objects.filter(admission_number="BULK-EXPIRY").exists())

    def test_invalid_student_row_prevents_entire_workbook_import(self):
        self._login_verified(self.admin)
        starting_count = Student.objects.count()
        starting_guardian_count = Guardian.objects.count()
        response = self.client.post(
            reverse("students:admin_student_import_excel"),
            {
                "workbook": self._student_workbook(
                    [
                        {
                            "admission_number": "BULK-VALID",
                            "first_name": "Valid",
                            "last_name": "Learner",
                            "date_of_birth": "2018-03-14",
                            "gender": "F",
                            "grade": "Grade 3",
                            "year_of_admission": 2026,
                            "status": "Active",
                            "guardian1_name": "Parent One",
                            "guardian1_relationship": "Mother",
                            "guardian1_phone": "+263771112222",
                            "emergency_contact_name": "Emergency One",
                            "emergency_contact_phone": "+263771112223",
                        },
                        {
                            "admission_number": "BULK-INVALID",
                            "first_name": "Invalid",
                            "last_name": "Learner",
                            "date_of_birth": "14/04/2018",
                            "gender": "unknown",
                            "grade": "Grade 3",
                            "year_of_admission": 2026,
                            "status": "Active",
                            "guardian1_name": "Parent Two",
                            "guardian1_relationship": "Father",
                            "guardian1_phone": "+263771112224",
                            "emergency_contact_name": "Emergency Two",
                            "emergency_contact_phone": "+263771112225",
                        },
                    ]
                ),
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No students were imported")
        self.assertContains(response, "Excel row 3")
        self.assertEqual(Student.objects.count(), starting_count)
        self.assertEqual(Guardian.objects.count(), starting_guardian_count)
        self.assertEqual(StudentImportPreview.objects.count(), 0)

    def test_admin_can_download_student_import_template(self):
        self._login_verified(self.admin)
        response = self.client.get(reverse("students:admin_student_import_template"))
        self.assertEqual(response.status_code, 200)
        workbook = load_workbook(BytesIO(response.content), read_only=True)
        actual_headers = tuple(cell.value for cell in workbook["Students"][1])
        self.assertEqual(actual_headers, self.IMPORT_HEADERS)
        self.assertIn("Instructions", workbook.sheetnames)
        workbook.close()

    def test_all_role_dashboards_render_200(self):
        """Verify Parent, Teacher, Admin, and Headmistress dashboards render cleanly."""
        self._login_verified(self.parent1)
        self.assertContains(self.client.get(reverse("school:parent_dashboard")), "Tendai Moyo")

        self._login_verified(self.teacher1)
        self.assertContains(self.client.get(reverse("school:teacher_dashboard")), "Grade 5 Msasa")

        self._login_verified(self.admin)
        self.assertEqual(self.client.get(reverse("school:admin_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("students:admin_classes")).status_code, 200)

        self._login_verified(self.headmistress)
        self.assertEqual(self.client.get(reverse("school:headmistress_dashboard")).status_code, 200)

