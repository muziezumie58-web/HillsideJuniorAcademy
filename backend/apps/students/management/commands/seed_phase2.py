"""
Idempotent Phase 2 seed command for Hillside Junior Academy.

Seeds 2026 Primary classes/streams (Grades 1–7), second teacher account,
subject assignments, 9 Zimbabwean student records with encrypted health/identity
fields, guardians, and verified parent-child portal links for the demo parent.
Also migrates/removes any legacy ECD classes or grade levels if present.
"""

from datetime import date

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.audit.services import log_audit_event
from apps.school.models import AcademicYear, GradeLevel, SchoolClass, Subject, SubjectAssignment
from apps.students.models import Guardian, ParentChildLink, Student


class Command(BaseCommand):
    help = "Seed Phase 2 Grade 1–7 classes, subject assignments, students, guardians, and parent links."

    def handle(self, *args, **options):
        year_2026 = AcademicYear.objects.filter(year=2026).first()
        if year_2026 is None:
            self.stderr.write(self.style.ERROR("Run seed_phase0 first so AcademicYear 2026 exists."))
            return

        teacher1 = User.objects.filter(email="teacher@hillsidejunior.ac.zw").first()
        teacher2, t2_created = User.objects.get_or_create(
            email="teacher2@hillsidejunior.ac.zw",
            defaults={
                "full_name": "Ms. Ropafadzo Ncube",
                "phone": "+263 77 210 0105",
                "role": User.Role.TEACHER,
                "email_verified": True,
                "email_verified_at": timezone.now(),
                "data_consent_accepted": True,
                "data_consent_at": timezone.now(),
            },
        )
        if t2_created:
            teacher2.set_password("HillsideTeach#2026")
            teacher2.save()

        parent_demo = User.objects.filter(email="parent@hillsidejunior.ac.zw").first()

        class_defs = [
            ("Grade 1 Red", "G1", "Red", teacher2, "Block A Room 1", 24),
            ("Grade 2 Savanna", "G2", "Savanna", teacher2, "Block A Room 2", 24),
            ("Grade 3 Acacia", "G3", "Acacia", teacher2, "Block B Room 3", 24),
            ("Grade 4 Flame", "G4", "Flame", teacher2, "Block B Room 4", 24),
            ("Grade 5 Msasa", "G5", "Msasa", teacher1, "Block C Room 5", 24),
            ("Grade 7 Excellence", "G7", "Excellence", teacher2, "Senior Wing 7", 24),
        ]

        classes_by_name: dict[str, SchoolClass] = {}
        for cname, gcode, scode, cteacher, room, cap in class_defs:
            grade = GradeLevel.objects.get(code=gcode)
            sc, _ = SchoolClass.objects.get_or_create(
                academic_year=year_2026,
                name=cname,
                defaults={
                    "grade_level": grade,
                    "stream_code": scode,
                    "class_teacher": cteacher,
                    "room_name": room,
                    "capacity": cap,
                    "is_active": True,
                },
            )
            classes_by_name[cname] = sc

        # Re-home any legacy ECD-placed learners in dev DB cleanly and delete ECD classes/grades
        Student.objects.filter(first_name="Tatenda", last_name="Moyo").update(
            current_class=classes_by_name["Grade 2 Savanna"]
        )
        Student.objects.filter(first_name="Anesu", last_name="Chikwanda").update(
            current_class=classes_by_name["Grade 1 Red"]
        )
        SchoolClass.objects.filter(grade_level__code__in=["ECDA", "ECDB"]).delete()
        GradeLevel.objects.filter(code__in=["ECDA", "ECDB"]).delete()

        # Subject assignments for Grade 5 Msasa (Teacher 1) & Grade 7 Excellence (Teacher 2)
        for subj_code, cname, tchr in [
            ("ENG", "Grade 5 Msasa", teacher1),
            ("MATH", "Grade 5 Msasa", teacher1),
            ("SCI", "Grade 5 Msasa", teacher1),
            ("ENG", "Grade 7 Excellence", teacher2),
            ("MATH", "Grade 7 Excellence", teacher2),
        ]:
            subj = Subject.objects.filter(code=subj_code).first()
            if subj and cname in classes_by_name and tchr:
                SubjectAssignment.objects.get_or_create(
                    school_class=classes_by_name[cname],
                    subject=subj,
                    defaults={"teacher": tchr},
                )

        students_data = [
            {
                "first_name": "Tendai",
                "last_name": "Moyo",
                "dob": date(2015, 4, 18),
                "gender": Student.Gender.MALE,
                "class_name": "Grade 5 Msasa",
                "birth_cert": "63-2015-44102",
                "medical": "Mild peanut allergy (antihistamine held in sick bay)",
                "doctor": "Dr. T. Mukarati, Parirenyatwa Annex (+263 24 270 1100)",
                "emergency": "Notify Mrs. Nyasha Moyo immediately if hives occur.",
                "photo_consent": True,
                "guardian": ("Mrs. Nyasha Moyo", "Mother", "+263 77 210 0104", "parent@hillsidejunior.ac.zw"),
                "link_demo_parent": True,
            },
            {
                "first_name": "Tatenda",
                "last_name": "Moyo",
                "dob": date(2018, 9, 3),
                "gender": Student.Gender.FEMALE,
                "class_name": "Grade 2 Savanna",
                "birth_cert": "63-2018-88319",
                "medical": "None reported",
                "doctor": "Dr. T. Mukarati (+263 24 270 1100)",
                "emergency": "Afternoon pickup at 13:30 gate.",
                "photo_consent": True,
                "guardian": ("Mrs. Nyasha Moyo", "Mother", "+263 77 210 0104", "parent@hillsidejunior.ac.zw"),
                "link_demo_parent": True,
            },
            {
                "first_name": "Chiedza",
                "last_name": "Mutasa",
                "dob": date(2015, 7, 12),
                "gender": Student.Gender.FEMALE,
                "class_name": "Grade 5 Msasa",
                "birth_cert": "63-2015-52910",
                "medical": "Asthma — carries salbutamol inhaler in school bag",
                "doctor": "Dr. B. Sibanda, Avenues Clinic (+263 24 225 1180)",
                "emergency": "Monitor during athletics and dusty wind.",
                "photo_consent": True,
                "guardian": ("Mr. Farai Mutasa", "Father", "+263 77 321 4401", "f.mutasa@example.co.zw"),
                "link_demo_parent": False,
            },
            {
                "first_name": "Kudakwashe",
                "last_name": "Ndlovu",
                "dob": date(2015, 2, 24),
                "gender": Student.Gender.MALE,
                "class_name": "Grade 5 Msasa",
                "birth_cert": "63-2015-19044",
                "medical": "None reported",
                "doctor": "Sample Medical Centre (+263 24 274 3300)",
                "emergency": "",
                "photo_consent": False,
                "guardian": ("Mrs. Sithabile Ndlovu", "Mother", "+263 71 445 9912", "s.ndlovu@example.co.zw"),
                "link_demo_parent": False,
            },
            {
                "first_name": "Anesu",
                "last_name": "Chikwanda",
                "dob": date(2020, 5, 11),
                "gender": Student.Gender.FEMALE,
                "class_name": "Grade 1 Red",
                "birth_cert": "63-2020-31102",
                "medical": "Lactose intolerance (dairy-free snack)",
                "doctor": "Dr. R. Mawere (+263 77 501 2201)",
                "emergency": "Provide dairy-free option during morning break.",
                "photo_consent": True,
                "guardian": ("Mrs. Patience Chikwanda", "Mother", "+263 77 882 1190", "p.chikwanda@example.co.zw"),
                "link_demo_parent": False,
            },
            {
                "first_name": "Munashe",
                "last_name": "Mapfumo",
                "dob": date(2019, 11, 20),
                "gender": Student.Gender.MALE,
                "class_name": "Grade 1 Red",
                "birth_cert": "63-2019-74520",
                "medical": "None reported",
                "doctor": "Harare East Medical (+263 24 249 6200)",
                "emergency": "",
                "photo_consent": True,
                "guardian": ("Mr. Tawanda Mapfumo", "Father", "+263 77 610 3314", "t.mapfumo@example.co.zw"),
                "link_demo_parent": False,
            },
            {
                "first_name": "Ruvimbo",
                "last_name": "Dube",
                "dob": date(2017, 6, 8),
                "gender": Student.Gender.FEMALE,
                "class_name": "Grade 3 Acacia",
                "birth_cert": "63-2017-66208",
                "medical": "None reported",
                "doctor": "Dr. M. Khumalo (+263 77 903 1144)",
                "emergency": "",
                "photo_consent": True,
                "guardian": ("Mrs. Nomusa Dube", "Mother", "+263 77 409 8811", "n.dube@example.co.zw"),
                "link_demo_parent": False,
            },
            {
                "first_name": "Tadiwanashe",
                "last_name": "Makoni",
                "dob": date(2013, 3, 15),
                "gender": Student.Gender.MALE,
                "class_name": "Grade 7 Excellence",
                "birth_cert": "63-2013-22019",
                "medical": "Wears prescription reading glasses",
                "doctor": "Dr. G. Zvobgo (+263 24 279 0190)",
                "emergency": "Seat near front row if glasses left at home.",
                "photo_consent": True,
                "guardian": ("Mr. Simbarashe Makoni", "Father", "+263 77 288 7701", "s.makoni@example.co.zw"),
                "link_demo_parent": False,
            },
            {
                "first_name": "Kuzivakwashe",
                "last_name": "Gumbo",
                "dob": date(2013, 8, 29),
                "gender": Student.Gender.FEMALE,
                "class_name": "Grade 7 Excellence",
                "birth_cert": "63-2013-91804",
                "medical": "None reported",
                "doctor": "Sample Medical Centre (+263 24 274 3300)",
                "emergency": "",
                "photo_consent": True,
                "guardian": ("Mrs. Tsitsi Gumbo", "Mother", "+263 77 334 5510", "t.gumbo@example.co.zw"),
                "link_demo_parent": False,
            },
        ]

        for entry in students_data:
            student = Student.objects.filter(
                first_name=entry["first_name"],
                last_name=entry["last_name"],
            ).first()

            if student is None:
                student = Student(
                    first_name=entry["first_name"],
                    last_name=entry["last_name"],
                    date_of_birth=entry["dob"],
                    gender=entry["gender"],
                    current_class=classes_by_name[entry["class_name"]],
                    enrollment_status=Student.Status.ACTIVE,
                    home_address="Hillside, Harare",
                    photo_consent=entry["photo_consent"],
                )
                student.birth_certificate_number = entry["birth_cert"]
                student.medical_conditions = entry["medical"]
                student.doctor_contact = entry["doctor"]
                student.emergency_notes = entry["emergency"]
                student.save()

            g_name, g_rel, g_phone, g_email = entry["guardian"]
            Guardian.objects.get_or_create(
                student=student,
                full_name=g_name,
                defaults={
                    "relationship": g_rel,
                    "phone": g_phone,
                    "email": g_email,
                    "is_primary": True,
                    "is_emergency_contact": True,
                    "pickup_authorized": True,
                },
            )

            if entry["link_demo_parent"] and parent_demo:
                ParentChildLink.objects.get_or_create(
                    parent=parent_demo,
                    student=student,
                    defaults={"relationship": "Mother"},
                )

        if not AuditLog.objects.filter(summary="Phase 2 classes, students, and parent links seeded").exists():
            log_audit_event(
                action=AuditLog.Action.SYSTEM_SEED,
                summary="Phase 2 classes, students, and parent links seeded",
                target_model="students.Student",
            )

        self.stdout.write(self.style.SUCCESS("Phase 2 seed completed successfully (Grades 1–7)."))
