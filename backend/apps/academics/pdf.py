"""
Branded ReportLab PDF generator for Hillside Junior Academy term report cards.

Uses school logo (/frontend/static/images/logo bg.png) and digital official stamp
(/frontend/static/images/stamp.png) in the school's white, grey, and black design system.
"""

from io import BytesIO
from pathlib import Path

from django.conf import settings
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Image,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from apps.school.models import SchoolProfile

from .models import TermReport
from .services import compute_student_term_summary


BLACK = colors.HexColor("#111111")
GREY_700 = colors.HexColor("#374151")
GREY_500 = colors.HexColor("#6B7280")
GREY_200 = colors.HexColor("#E3E6E8")
GREY_50 = colors.HexColor("#F7F8F9")
WHITE = colors.white


def _static_image_path(filename: str) -> Path | None:
    candidate = Path(settings.FRONTEND_DIR) / "static" / "images" / filename
    if candidate.exists():
        return candidate
    return None


def generate_report_card_pdf(term_report: TermReport) -> bytes:
    """Render an A4 branded PDF report card for a TermReport record."""
    profile, _ = SchoolProfile.objects.get_or_create(pk=1)
    student = term_report.student
    term = term_report.term
    school_class = term_report.school_class
    summary = compute_student_term_summary(student, term, school_class=school_class)

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=f"Report Card — {student.full_name} ({term.name})",
        author=profile.school_name,
    )

    styles = getSampleStyleSheet()
    style_title = ParagraphStyle(
        "SchoolTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=15,
        leading=18,
        textColor=BLACK,
        spaceAfter=2,
    )
    style_subtitle = ParagraphStyle(
        "SchoolSub",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11,
        textColor=GREY_500,
    )
    style_section = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=10.5,
        leading=13,
        textColor=BLACK,
        spaceBefore=6,
        spaceAfter=4,
    )
    style_body = ParagraphStyle(
        "BodyCell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11.5,
        textColor=GREY_700,
    )
    style_body_bold = ParagraphStyle(
        "BodyCellBold",
        parent=style_body,
        fontName="Helvetica-Bold",
        textColor=BLACK,
    )
    style_small = ParagraphStyle(
        "SmallNote",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=7.5,
        leading=10,
        textColor=GREY_500,
    )

    story = []

    # 1. Header with Logo + School Name + Report Banner
    logo_path = _static_image_path("logo bg.png")
    logo_cell = (
        Image(str(logo_path), width=18 * mm, height=18 * mm)
        if logo_path
        else Paragraph("MGS", style_title)
    )
    school_info = [
        Paragraph(profile.school_name.upper(), style_title),
        Paragraph(
            f"{profile.motto} &middot; Location: {profile.address}, {profile.city}, {profile.country}",
            style_subtitle,
        ),
        Paragraph(
            f"Phone: {profile.phone_primary} &middot; Email: {profile.email}",
            style_subtitle,
        ),
    ]
    report_badge = Paragraph(
        f"<b>TERM ACADEMIC REPORT</b><br/>{term.name}, {term.academic_year.year}",
        ParagraphStyle(
            "ReportBadge",
            parent=style_body,
            alignment=2,  # right
            fontSize=9,
            textColor=BLACK,
        ),
    )

    header_table = Table(
        [[logo_cell, school_info, report_badge]],
        colWidths=[22 * mm, 108 * mm, 48 * mm],
    )
    header_table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(header_table)
    story.append(HRFlowable(width="100%", thickness=1.2, color=BLACK, spaceBefore=3, spaceAfter=8))

    # 2. Learner Details Grid
    class_teacher_name = (
        school_class.class_teacher.full_name if school_class.class_teacher else "Assigned Staff"
    )
    next_term_str = (
        term_report.next_term_begins.strftime("%d %B %Y")
        if term_report.next_term_begins
        else "To be confirmed"
    )
    meta_rows = [
        [
            Paragraph("<b>Learner Name:</b>", style_body),
            Paragraph(student.full_name, style_body_bold),
            Paragraph("<b>Student Number:</b>", style_body),
            Paragraph(student.student_number, style_body_bold),
        ],
        [
            Paragraph("<b>Class / Grade:</b>", style_body),
            Paragraph(f"{school_class.name} ({school_class.grade_level.name})", style_body),
            Paragraph("<b>Class Teacher:</b>", style_body),
            Paragraph(class_teacher_name, style_body),
        ],
        [
            Paragraph("<b>Conduct Grade:</b>", style_body),
            Paragraph(term_report.conduct_grade, style_body),
            Paragraph("<b>Effort Grade:</b>", style_body),
            Paragraph(term_report.effort_grade, style_body),
        ],
        [
            Paragraph("<b>Report Status:</b>", style_body),
            Paragraph(term_report.get_status_display(), style_body),
            Paragraph("<b>Next Term Begins:</b>", style_body),
            Paragraph(next_term_str, style_body),
        ],
    ]
    meta_table = Table(meta_rows, colWidths=[30 * mm, 62 * mm, 32 * mm, 54 * mm])
    meta_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), GREY_50),
                ("BOX", (0, 0), (-1, -1), 0.75, GREY_200),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, GREY_200),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(meta_table)
    story.append(Spacer(1, 6))

    # 3. Attendance Strip
    att = summary["attendance"]
    att_table = Table(
        [
            [
                Paragraph("<b>Attendance Summary</b>", style_body_bold),
                Paragraph(f"Days Marked: <b>{att['total_days']}</b>", style_body),
                Paragraph(f"Present: <b>{att['present']}</b>", style_body),
                Paragraph(f"Late: <b>{att['late']}</b>", style_body),
                Paragraph(f"Absent: <b>{att['absent']}</b>", style_body),
                Paragraph(f"Rate: <b>{att['attendance_rate']}%</b>", style_body_bold),
            ]
        ],
        colWidths=[38 * mm, 28 * mm, 26 * mm, 24 * mm, 26 * mm, 36 * mm],
    )
    att_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), WHITE),
                ("BOX", (0, 0), (-1, -1), 0.75, GREY_200),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(att_table)
    story.append(Spacer(1, 6))

    # 4. Subject Performance Table
    story.append(Paragraph("Academic Performance by Subject", style_section))
    perf_rows = [
        [
            Paragraph("<b>Subject</b>", style_body_bold),
            Paragraph("<b>Recorded Assessments</b>", style_body_bold),
            Paragraph("<b>Term %</b>", style_body_bold),
            Paragraph("<b>Grade</b>", style_body_bold),
            Paragraph("<b>Descriptor</b>", style_body_bold),
        ]
    ]
    for row in summary["subject_rows"]:
        parts = []
        for entry in row["assessments"]:
            if entry["score"] is not None:
                parts.append(
                    f"{entry['assessment'].title}: {entry['score']}/{entry['max_score']} ({entry['percentage']}%)"
                )
        breakdown_text = "; ".join(parts) if parts else "No assessments entered"
        avg_text = f"{row['average_pct']}%" if row["average_pct"] is not None else "—"
        perf_rows.append(
            [
                Paragraph(row["subject"].name, style_body_bold),
                Paragraph(breakdown_text, style_small),
                Paragraph(avg_text, style_body_bold),
                Paragraph(row["grade_symbol"], style_body_bold),
                Paragraph(row["grade_remark"], style_body),
            ]
        )

    overall_pct_text = (
        f"{summary['overall_average']}%" if summary["overall_average"] is not None else "—"
    )
    perf_rows.append(
        [
            Paragraph("<b>OVERALL TERM AVERAGE</b>", style_body_bold),
            Paragraph(
                f"Across {summary['graded_subject_count']} assessed subject(s)",
                style_small,
            ),
            Paragraph(f"<b>{overall_pct_text}</b>", style_body_bold),
            Paragraph(f"<b>{summary['overall_grade']}</b>", style_body_bold),
            Paragraph(f"<b>{summary['overall_remark']}</b>", style_body_bold),
        ]
    )

    perf_table = Table(
        perf_rows,
        colWidths=[42 * mm, 68 * mm, 20 * mm, 16 * mm, 32 * mm],
        repeatRows=1,
    )
    perf_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), GREY_50),
                ("BACKGROUND", (0, -1), (-1, -1), GREY_50),
                ("BOX", (0, 0), (-1, -1), 0.75, BLACK),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, GREY_200),
                ("LINEABOVE", (0, -1), (-1, -1), 0.9, BLACK),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(perf_table)
    story.append(Spacer(1, 6))

    # 5. Grading Key
    key_bits = [
        f"{b['grade_symbol']} ({int(b['min_percentage'])}–{int(b['max_percentage'])}% {b['remark']})"
        for b in summary["scale_bands"]
    ]
    story.append(Paragraph("<b>Grading Key:</b> " + " &middot; ".join(key_bits), style_small))
    story.append(Spacer(1, 8))

    # 6. Teacher & Headmistress Comments
    comments_table = Table(
        [
            [
                Paragraph("<b>Class Teacher's Comment</b>", style_body_bold),
                Paragraph(
                    term_report.class_teacher_comment
                    or "Satisfactory progress recorded this term.",
                    style_body,
                ),
            ],
            [
                Paragraph("<b>Headmistress's Comment</b>", style_body_bold),
                Paragraph(
                    term_report.headmistress_comment
                    or "Well done this term. Keep building consistent study habits.",
                    style_body,
                ),
            ],
        ],
        colWidths=[44 * mm, 134 * mm],
    )
    comments_table.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.75, GREY_200),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, GREY_200),
                ("BACKGROUND", (0, 0), (0, -1), GREY_50),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(comments_table)
    story.append(Spacer(1, 10))

    # 7. Sign-off & Official School Stamp
    stamp_path = _static_image_path("stamp.png")
    stamp_cell = (
        Image(str(stamp_path), width=24 * mm, height=24 * mm)
        if stamp_path
        else Paragraph("[Official Stamp]", style_small)
    )
    signoff_table = Table(
        [
            [
                Paragraph(
                    f"<b>Class Teacher:</b><br/>{class_teacher_name}<br/><br/>"
                    f"____________________________",
                    style_body,
                ),
                Paragraph(
                    f"<b>Headmistress:</b><br/>{profile.headmistress_name}<br/><br/>"
                    f"____________________________",
                    style_body,
                ),
                stamp_cell,
            ]
        ],
        colWidths=[70 * mm, 76 * mm, 32 * mm],
    )
    signoff_table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (2, 0), (2, 0), "RIGHT"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    story.append(signoff_table)
    story.append(Spacer(1, 6))
    story.append(HRFlowable(width="100%", thickness=0.5, color=GREY_200, spaceBefore=2, spaceAfter=4))
    story.append(
        Paragraph(
            f"Official School Document &middot; Document ID: {term_report.public_id} &middot; {profile.school_name}",
            style_small,
        )
    )

    doc.build(story)
    return buffer.getvalue()
