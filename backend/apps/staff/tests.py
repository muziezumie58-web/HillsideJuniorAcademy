"""Staff record and payroll workflow tests."""

from decimal import Decimal

import pyotp
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse

from apps.accounts.models import User

from .models import PayrollRun, Payslip, StaffProfile


class StaffPayrollTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_phase0")
        cls.admin_user = User.objects.get(email="admin@hillsidejunior.ac.zw")
        cls.teacher = User.objects.get(email="teacher@hillsidejunior.ac.zw")
        cls.parent = User.objects.get(email="parent@hillsidejunior.ac.zw")
        cls.staff_profile = StaffProfile.objects.create(
            user=cls.teacher,
            employee_number="EMP-001",
            job_title="Class Teacher",
            department="Teaching",
            start_date="2024-01-01",
            monthly_salary=Decimal("1000.00"),
            salary_currency=StaffProfile.Currency.USD,
        )
        cls.staff_profile.bank_account_number = "1234567890"
        cls.staff_profile.save(update_fields=["bank_account_encrypted"])

    def setUp(self):
        self.admin_user.totp_secret = pyotp.random_base32()
        self.admin_user.totp_enabled = True
        self.admin_user.save(update_fields=["totp_secret_encrypted", "totp_enabled"])
        self.admin_client = Client()
        self.admin_client.force_login(self.admin_user)
        session = self.admin_client.session
        session["totp_verified"] = True
        session.save()

    def test_staff_bank_account_is_encrypted_at_rest(self):
        self.staff_profile.refresh_from_db()
        self.assertNotEqual(
            self.staff_profile.bank_account_encrypted,
            "1234567890",
        )
        self.assertEqual(self.staff_profile.bank_account_number, "1234567890")

    def test_admin_can_create_approve_and_payroll_staff_can_download_own_slip(self):
        staff_response = self.admin_client.get(reverse("staff:staff_list"))
        self.assertEqual(staff_response.status_code, 200)
        create_response = self.admin_client.post(
            reverse("staff:payroll_create"),
            {"year": 2026, "month": 11, "currency": StaffProfile.Currency.USD},
        )
        self.assertEqual(
            create_response.status_code,
            302,
            getattr(create_response, "context", None),
        )
        payroll_run = PayrollRun.objects.get(year=2026, month=11)
        detail_url = reverse("staff:payroll_run_detail", args=[payroll_run.pk])
        self.assertEqual(self.admin_client.get(detail_url).status_code, 200)
        self.admin_client.post(reverse("staff:payroll_approve", args=[payroll_run.pk]))
        payroll_run.refresh_from_db()
        self.assertEqual(payroll_run.status, PayrollRun.Status.DRAFT)

        add_response = self.admin_client.post(
            detail_url,
            {
                "staff_profile": self.staff_profile.pk,
                "allowances": "100.00",
                "deductions": "50.00",
            },
        )
        self.assertEqual(add_response.status_code, 302)
        payslip = Payslip.objects.get(payroll_run=payroll_run)
        self.assertEqual(payslip.gross_pay, Decimal("1100.00"))
        self.assertEqual(payslip.net_pay, Decimal("1050.00"))

        teacher_client = Client()
        teacher_client.force_login(self.teacher)
        draft_pdf = teacher_client.get(
            reverse("staff:payslip_pdf", args=[payslip.pk])
        )
        self.assertEqual(draft_pdf.status_code, 403)

        approve_response = self.admin_client.post(
            reverse("staff:payroll_approve", args=[payroll_run.pk])
        )
        self.assertEqual(approve_response.status_code, 302)
        payroll_run.refresh_from_db()
        self.assertEqual(payroll_run.status, PayrollRun.Status.APPROVED)

        slip_response = teacher_client.get(reverse("staff:payslip_list"))
        self.assertEqual(slip_response.status_code, 200)
        pdf_response = teacher_client.get(
            reverse("staff:payslip_pdf", args=[payslip.pk])
        )
        self.assertEqual(pdf_response.status_code, 200)
        self.assertEqual(pdf_response["Content-Type"], "application/pdf")
        self.assertTrue(pdf_response.content.startswith(b"%PDF"))

        mark_paid_response = self.admin_client.post(
            reverse("staff:payroll_mark_paid", args=[payroll_run.pk])
        )
        self.assertEqual(mark_paid_response.status_code, 302)
        payroll_run.refresh_from_db()
        self.assertEqual(payroll_run.status, PayrollRun.Status.PAID)
        self.assertIsNotNone(payroll_run.paid_at)

    def test_staff_cannot_download_another_employees_payslip(self):
        payroll_run = PayrollRun.objects.create(
            year=2026,
            month=10,
            currency=StaffProfile.Currency.USD,
            created_by=self.admin_user,
            status=PayrollRun.Status.DRAFT,
        )
        payslip = Payslip.objects.create(
            payroll_run=payroll_run,
            staff_profile=self.staff_profile,
            base_salary=Decimal("1000.00"),
            allowances=Decimal("0.00"),
            deductions=Decimal("0.00"),
            gross_pay=Decimal("1000.00"),
            net_pay=Decimal("1000.00"),
        )
        other_teacher = User.objects.create_user(
            email="another.teacher@example.co.zw",
            full_name="Another Teacher",
            role=User.Role.TEACHER,
            email_verified=True,
        )
        other_client = Client()
        other_client.force_login(other_teacher)
        response = other_client.get(
            reverse("staff:payslip_pdf", args=[payslip.pk])
        )
        self.assertEqual(response.status_code, 403)

    def test_parent_cannot_access_staff_records_or_payroll(self):
        parent_client = Client()
        parent_client.force_login(self.parent)
        response = parent_client.get(reverse("staff:staff_list"))
        self.assertEqual(response.status_code, 403)
