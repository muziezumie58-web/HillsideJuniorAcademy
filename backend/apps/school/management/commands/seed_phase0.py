"""
Idempotent Phase 0 seed command for Hillside Junior Academy.

Creates the singleton SchoolProfile, 2026 AcademicYear & 3 Terms,
GradeLevels (Grade 1–Grade 7 active + Forms 1–6 inactive ready for High School),
Primary Subjects, default GradingScale, and demo user accounts across all 4 roles.
"""

from datetime import date
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.audit.services import log_audit_event
from apps.school.models import (
    AcademicYear,
    GradeLevel,
    GradingBand,
    GradingScale,
    SchoolProfile,
    Subject,
    Term,
)


class Command(BaseCommand):
    help = "Seed Phase 0 baseline data and demo role accounts for Hillside Junior Academy."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset-passwords",
            action="store_true",
            help="Force-sync passwords, active/verified flags, and clear lockouts for the 4 seeded portal accounts.",
        )

    def handle(self, *args, **options):
        reset_passwords = options.get("reset_passwords", False)
        profile, _ = SchoolProfile.objects.get_or_create(pk=1)
        profile.save()
        self.stdout.write(self.style.SUCCESS(f"SchoolProfile ready: {profile.school_name}"))

        year_2026, _ = AcademicYear.objects.get_or_create(
            year=2026,
            defaults={
                "start_date": date(2026, 1, 13),
                "end_date": date(2026, 12, 4),
                "is_current": True,
            },
        )

        terms_data = [
            (1, "Term 1", date(2026, 1, 13), date(2026, 4, 2), True),
            (2, "Term 2", date(2026, 5, 5), date(2026, 8, 6), False),
            (3, "Term 3", date(2026, 9, 8), date(2026, 12, 4), False),
        ]
        for num, name, start, end, is_cur in terms_data:
            Term.objects.get_or_create(
                academic_year=year_2026,
                number=num,
                defaults={
                    "name": name,
                    "start_date": start,
                    "end_date": end,
                    "is_current": is_cur,
                },
            )

        grades_data = [
            ("Grade 1", "G1", GradeLevel.Stage.PRIMARY, 1, 24, True),
            ("Grade 2", "G2", GradeLevel.Stage.PRIMARY, 2, 24, True),
            ("Grade 3", "G3", GradeLevel.Stage.PRIMARY, 3, 24, True),
            ("Grade 4", "G4", GradeLevel.Stage.PRIMARY, 4, 24, True),
            ("Grade 5", "G5", GradeLevel.Stage.PRIMARY, 5, 24, True),
            ("Grade 6", "G6", GradeLevel.Stage.PRIMARY, 6, 24, True),
            ("Grade 7", "G7", GradeLevel.Stage.PRIMARY, 7, 24, True),
            # High School forms pre-seeded inactive so scaling to Forms 1-6 requires zero schema changes
            ("Form 1", "F1", GradeLevel.Stage.HIGH_SCHOOL, 10, 28, False),
            ("Form 2", "F2", GradeLevel.Stage.HIGH_SCHOOL, 11, 28, False),
            ("Form 3", "F3", GradeLevel.Stage.HIGH_SCHOOL, 12, 28, False),
            ("Form 4", "F4", GradeLevel.Stage.HIGH_SCHOOL, 13, 28, False),
            ("Form 5", "F5", GradeLevel.Stage.HIGH_SCHOOL, 14, 24, False),
            ("Form 6", "F6", GradeLevel.Stage.HIGH_SCHOOL, 15, 24, False),
        ]
        for name, code, stage, order, cap, active in grades_data:
            GradeLevel.objects.get_or_create(
                code=code,
                defaults={
                    "name": name,
                    "stage": stage,
                    "sort_order": order,
                    "capacity": cap,
                    "is_active": active,
                },
            )

        subjects_data = [
            ("English Language", "ENG", Subject.StageScope.PRIMARY, 1),
            ("Mathematics", "MATH", Subject.StageScope.PRIMARY, 2),
            ("Shona", "SHN", Subject.StageScope.PRIMARY, 3),
            ("Science & Technology", "SCI", Subject.StageScope.PRIMARY, 4),
            ("Heritage & Social Studies", "HER", Subject.StageScope.PRIMARY, 5),
            ("Agriculture", "AGR", Subject.StageScope.PRIMARY, 6),
            ("Information & Communication Tech", "ICT", Subject.StageScope.PRIMARY, 7),
            ("Physical Education & Arts", "PEA", Subject.StageScope.PRIMARY, 8),
        ]
        for name, code, stage, order in subjects_data:
            Subject.objects.get_or_create(
                code=code,
                defaults={
                    "name": name,
                    "stage": stage,
                    "sort_order": order,
                    "is_active": True,
                },
            )

        scale, created = GradingScale.objects.get_or_create(
            name="Primary Junior Scale",
            stage=GradeLevel.Stage.PRIMARY,
            defaults={"is_default": True},
        )
        if created:
            bands = [
                (Decimal("80.00"), Decimal("100.00"), "A", "Distinction"),
                (Decimal("70.00"), Decimal("79.99"), "B", "Merit"),
                (Decimal("60.00"), Decimal("69.99"), "C", "Credit"),
                (Decimal("50.00"), Decimal("59.99"), "D", "Satisfactory"),
                (Decimal("0.00"), Decimal("49.99"), "U", "Needs Support"),
            ]
            for min_p, max_p, symbol, remark in bands:
                GradingBand.objects.create(
                    scale=scale,
                    min_percentage=min_p,
                    max_percentage=max_p,
                    grade_symbol=symbol,
                    remark=remark,
                )

        demo_users = [
            (
                "admin@hillsidejunior.ac.zw",
                "Rumbidzai Mupfumi",
                "+263 77 210 0101",
                User.Role.ADMIN,
                "HillsideAdmin#2026",
            ),
            (
                "headmistress@hillsidejunior.ac.zw",
                "Mrs. Rutendo Chidzonga",
                "+263 77 210 0102",
                User.Role.HEADMISTRESS,
                "HillsideHead#2026",
            ),
            (
                "teacher@hillsidejunior.ac.zw",
                "Mr. Tendai Gumbo",
                "+263 77 210 0103",
                User.Role.TEACHER,
                "HillsideTeach#2026",
            ),
            (
                "parent@hillsidejunior.ac.zw",
                "Mrs. Nyasha Moyo",
                "+263 77 210 0104",
                User.Role.PARENT,
                "HillsideParent#2026",
            ),
        ]

        for email, full_name, phone, role, password in demo_users:
            user, was_created = User.objects.get_or_create(
                email=email,
                defaults={
                    "full_name": full_name,
                    "phone": phone,
                    "role": role,
                    "is_active": True,
                    "email_verified": True,
                    "email_verified_at": timezone.now(),
                    "data_consent_accepted": True,
                    "data_consent_at": timezone.now(),
                },
            )
            if was_created or reset_passwords:
                user.role = role
                user.is_active = True
                user.email_verified = True
                if not user.email_verified_at:
                    user.email_verified_at = timezone.now()
                user.set_password(password)
                user.save()

        if reset_passwords:
            from axes.models import AccessAttempt

            AccessAttempt.objects.filter(
                username__in=[u[0] for u in demo_users]
            ).delete()

        if not AuditLog.objects.filter(action=AuditLog.Action.SYSTEM_SEED).exists():
            log_audit_event(
                action=AuditLog.Action.SYSTEM_SEED,
                summary="Phase 0 baseline data and role accounts seeded",
                target_model="school.SchoolProfile",
                target_id="1",
            )

        self.stdout.write(self.style.SUCCESS("Phase 0 seed completed successfully."))
