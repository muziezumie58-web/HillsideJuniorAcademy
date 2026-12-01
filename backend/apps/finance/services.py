"""PDF receipt generation and finance calculation helpers."""

from io import BytesIO

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib import colors

from apps.school.models import SchoolProfile


def generate_receipt_pdf(receipt) -> bytes:
    """Generate a compact official fee receipt PDF."""
    profile, _ = SchoolProfile.objects.get_or_create(pk=1)
    invoice = receipt.invoice
    payment = receipt.payment
    student = invoice.student

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"Receipt {receipt.receipt_number}",
        author=profile.school_name,
    )
    styles = getSampleStyleSheet()
    story = [
        Paragraph(profile.school_name, styles["Title"]),
        Paragraph(profile.address, styles["Normal"]),
        Spacer(1, 8),
        Paragraph("OFFICIAL PAYMENT RECEIPT", styles["Heading2"]),
        Spacer(1, 8),
        Table(
            [
                ["Receipt number", receipt.receipt_number],
                ["Invoice number", invoice.reference_number],
                ["Learner", f"{student.full_name} ({student.student_number})"],
                ["Payment date", payment.date_paid.strftime("%d %b %Y, %H:%M")],
                ["Payment method", payment.get_method_display()],
                ["Reference", payment.reference or "-"],
                ["Amount", f"{invoice.currency} {payment.amount}"],
            ],
            colWidths=[45 * mm, 125 * mm],
            style=TableStyle([
                ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E3E6E8")),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F7F8F9")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]),
        ),
        Spacer(1, 14),
        Paragraph(
            f"Invoice balance remaining: {invoice.currency} {invoice.amount_due}",
            styles["Normal"],
        ),
        Spacer(1, 20),
        Paragraph("Issued electronically by Hillside Junior Academy.", styles["Normal"]),
    ]
    document.build(story)
    return buffer.getvalue()
