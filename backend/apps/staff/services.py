"""Staff payroll operations and payslip PDF generation."""

from html import escape
from io import BytesIO

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.school.models import SchoolProfile


def generate_payslip_pdf(payslip) -> bytes:
    """Render a downloadable payslip without storing a public file."""
    school = SchoolProfile.objects.first() or SchoolProfile()
    run = payslip.payroll_run
    staff = payslip.staff_profile
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"Payslip {run.year}-{run.month:02d} {staff.employee_number}",
        author=school.school_name,
    )
    styles = getSampleStyleSheet()
    rows = [
        ["Employee", escape(staff.user.full_name)],
        ["Employee number", escape(staff.employee_number)],
        ["Position", escape(staff.job_title)],
        ["Pay period", f"{run.year}-{run.month:02d}"],
        ["Payment status", escape(run.get_status_display())],
        ["Base salary", f"{run.currency} {payslip.base_salary:,.2f}"],
        ["Allowances", f"{run.currency} {payslip.allowances:,.2f}"],
        ["Gross pay", f"{run.currency} {payslip.gross_pay:,.2f}"],
        ["Deductions", f"{run.currency} {payslip.deductions:,.2f}"],
        ["Net pay", f"{run.currency} {payslip.net_pay:,.2f}"],
    ]
    story = [
        Paragraph(escape(school.school_name), styles["Title"]),
        Paragraph("CONFIDENTIAL STAFF PAYSLIP", styles["Heading2"]),
        Paragraph(f"Generated {timezone.localdate():%d %b %Y}", styles["Normal"]),
        Spacer(1, 10),
        Table(
            rows,
            colWidths=[48 * mm, 120 * mm],
            style=TableStyle(
                [
                    ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
                    ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E3E6E8")),
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F7F8F9")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 7),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                    ("TOPPADDING", (0, 0), (-1, -1), 7),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ]
            ),
        ),
        Spacer(1, 16),
        Paragraph("This document contains confidential employment information.", styles["Normal"]),
    ]
    document.build(story)
    return buffer.getvalue()
