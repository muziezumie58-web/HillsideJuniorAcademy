"""
Idempotent Phase 3 seed command for Hillside Junior Academy.

Seeds sample daily attendance records, Term 1 2026 assessments (Mid-Term & Exam),
student marks, and TermReport records (including a Released report for Tendai Moyo
for immediate Parent Portal PDF download, a Submitted report for Headmistress review,
and a Draft report for Grade 2 Savanna).
"""

from datetime import date, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.accounts.models import User
from apps.academics.models import Assessment, StudentMark, TermReport
from apps.attendance.models import AttendanceRecord
from apps.school.models import SchoolClass, Subject, Term
from apps.students.models import Student


class Command(BaseCommand):
    help = "Seed Phase 3 attendance registers, assessments, marks, and term reports."

    def handle(self, *args, **options):
        term1 = Term.objects.filter(number=1, is_current=True).first() or Term.objects.filter(is_current=True).first()
        term2 = Term.objects.filter(academic_year=term1.academic_year, number=2).first() if term1 else None
        if term1 is None:
            self.stdout.write(self.style.WARNING("No active Term found; run seed_phase0 first."))
            return

        teacher = User.objects.filter(role=User.Role.TEACHER).first()
        headmistress = User.objects.filter(role=User.Role.HEADMISTRESS).first()

        g5_msasa = SchoolClass.objects.filter(name="Grade 5 Msasa").first()
        g2_savanna = SchoolClass.objects.filter(name="Grade 2 Savanna").first()
        if not g5_msasa:
            self.stdout.write(self.style.WARNING("Grade 5 Msasa class not found; run seed_phase2 first."))
            return

        # 1. Attendance sample days for Grade 5 Msasa & Grade 2 Savanna
        sample_days = [
            date(2026, 2, 2),
            date(2026, 2, 3),
            date(2026, 2, 4),
            date(2026, 2, 5),
            date(2026, 2, 6),
        ]
        for sc in [c for c in (g5_msasa, g2_savanna) if c is not None]:
            learners = list(
                Student.objects.filter(current_class=sc, enrollment_status=Student.Status.ACTIVE).order_by("student_number")
            )
            for day_idx, day in enumerate(sample_days):
                for st_idx, student in enumerate(learners):
                    status = AttendanceRecord.Status.PRESENT
                    reason = ""
                    if day_idx == 2 and st_idx == 1:
                        status = AttendanceRecord.Status.LATE
                        reason = "Heavy morning rain in Harare"
                    elif day_idx == 4 and st_idx == 1:
                        status = AttendanceRecord.Status.EXCUSED
                        reason = "Dental clinic appointment"
                    AttendanceRecord.objects.get_or_create(
                        student=student,
                        date=day,
                        defaults={
                            "school_class": sc,
                            "term": term1,
                            "status": status,
                            "reason": reason,
                            "recorded_by": teacher,
                        },
                    )

        # 2. Assessments & Marks for Grade 5 Msasa
        subjects = {s.code: s for s in Subject.objects.filter(code__in=["ENG", "MATH", "SCI", "SHN"])}
        assessment_specs = [
            ("ENG", "Mid-Term Comprehension & Grammar", Assessment.AssessmentType.MIDTERM, Decimal("50.00"), 40, date(2026, 2, 20)),
            ("ENG", "End of Term English Paper", Assessment.AssessmentType.EXAM, Decimal("100.00"), 60, date(2026, 3, 24)),
            ("MATH", "Mid-Term Arithmetic Test", Assessment.AssessmentType.MIDTERM, Decimal("50.00"), 40, date(2026, 2, 21)),
            ("MATH", "End of Term Mathematics Exam", Assessment.AssessmentType.EXAM, Decimal("100.00"), 60, date(2026, 3, 25)),
            ("SCI", "Practical Soil & Plants Investigation", Assessment.AssessmentType.COURSEWORK, Decimal("40.00"), 40, date(2026, 2, 27)),
            ("SCI", "End of Term Science Assessment", Assessment.AssessmentType.EXAM, Decimal("100.00"), 60, date(2026, 3, 26)),
            ("SHN", "Mid-Term Rondedzero neNzwisiso", Assessment.AssessmentType.MIDTERM, Decimal("50.00"), 40, date(2026, 2, 23)),
            ("SHN", "End of Term Shona Exam", Assessment.AssessmentType.EXAM, Decimal("100.00"), 60, date(2026, 3, 27)),
        ]

        g5_assessments = []
        for code, title, atype, max_score, weight, assessed_date in assessment_specs:
            subj = subjects.get(code)
            if not subj:
                continue
            assgn, _ = Assessment.objects.get_or_create(
                term=term1,
                school_class=g5_msasa,
                subject=subj,
                title=title,
                defaults={
                    "assessment_type": atype,
                    "max_score": max_score,
                    "weight_percentage": weight,
                    "assessed_date": assessed_date,
                    "created_by": teacher,
                },
            )
            g5_assessments.append(assgn)

        # Seed marks for Tendai Moyo & Chiedza Mutasa
        tendai = Student.objects.filter(first_name="Tendai", last_name="Moyo").first()
        chiedza = Student.objects.filter(first_name="Chiedza", last_name="Mutasa").first()

        tendai_ratios = {
            "ENG": Decimal("0.88"),
            "MATH": Decimal("0.84"),
            "SCI": Decimal("0.90"),
            "SHN": Decimal("0.82"),
        }
        chiedza_ratios = {
            "ENG": Decimal("0.78"),
            "MATH": Decimal("0.74"),
            "SCI": Decimal("0.80"),
            "SHN": Decimal("0.76"),
        }
        for assgn in g5_assessments:
            if tendai:
                ratio = tendai_ratios.get(assgn.subject.code, Decimal("0.80"))
                score = (assgn.max_score * ratio).quantize(Decimal("0.5"))
                StudentMark.objects.get_or_create(
                    assessment=assgn,
                    student=tendai,
                    defaults={"score": score, "entered_by": teacher},
                )
            if chiedza:
                ratio = chiedza_ratios.get(assgn.subject.code, Decimal("0.75"))
                score = (assgn.max_score * ratio).quantize(Decimal("0.5"))
                StudentMark.objects.get_or_create(
                    assessment=assgn,
                    student=chiedza,
                    defaults={"score": score, "entered_by": teacher},
                )

        next_begins = term2.start_date if term2 else (term1.end_date + timedelta(days=30))
        now = timezone.now()

        if tendai:
            TermReport.objects.get_or_create(
                student=tendai,
                term=term1,
                defaults={
                    "school_class": g5_msasa,
                    "class_teacher_comment": (
                        "Tendai has shown impressive curiosity in Mathematics and Science this term. "
                        "Her written comprehension is thoughtful and she works kindly with classmates."
                    ),
                    "headmistress_comment": (
                        "An exemplary Term 1 performance, Tendai. Keep nurturing your curiosity and leadership."
                    ),
                    "conduct_grade": TermReport.ConductRating.EXCELLENT,
                    "effort_grade": TermReport.EffortRating.OUTSTANDING,
                    "next_term_begins": next_begins,
                    "status": TermReport.Status.RELEASED,
                    "approved_by": headmistress,
                    "approved_at": now,
                    "released_at": now,
                    "updated_by": headmistress,
                },
            )

        if chiedza:
            TermReport.objects.get_or_create(
                student=chiedza,
                term=term1,
                defaults={
                    "school_class": g5_msasa,
                    "class_teacher_comment": (
                        "Chiedza participates warmly in class discussions and has improved steadily "
                        "in problem-solving speed this term."
                    ),
                    "conduct_grade": TermReport.ConductRating.VERY_GOOD,
                    "effort_grade": TermReport.EffortRating.COMMENDABLE,
                    "next_term_begins": next_begins,
                    "status": TermReport.Status.SUBMITTED,
                    "updated_by": teacher,
                },
            )

        # Also create one assessment + draft report for Grade 2 Savanna (Tatenda Moyo)
        tatenda = Student.objects.filter(first_name="Tatenda", last_name="Moyo").first()
        if g2_savanna and tatenda and "MATH" in subjects:
            g2_math, _ = Assessment.objects.get_or_create(
                term=term1,
                school_class=g2_savanna,
                subject=subjects["MATH"],
                title="Mid-Term Number Bonds & Addition",
                defaults={
                    "assessment_type": Assessment.AssessmentType.MIDTERM,
                    "max_score": Decimal("40.00"),
                    "weight_percentage": 100,
                    "assessed_date": date(2026, 2, 24),
                    "created_by": teacher,
                },
            )
            StudentMark.objects.get_or_create(
                assessment=g2_math,
                student=tatenda,
                defaults={"score": Decimal("34.00"), "entered_by": teacher},
            )
            TermReport.objects.get_or_create(
                student=tatenda,
                term=term1,
                defaults={
                    "school_class": g2_savanna,
                    "class_teacher_comment": "Tatenda reads fluently and approaches numeracy tasks with enthusiasm.",
                    "conduct_grade": TermReport.ConductRating.VERY_GOOD,
                    "effort_grade": TermReport.EffortRating.OUTSTANDING,
                    "next_term_begins": next_begins,
                    "status": TermReport.Status.DRAFT,
                    "updated_by": teacher,
                },
            )

        self.stdout.write(self.style.SUCCESS("Phase 3 attendance & academics seed completed."))
