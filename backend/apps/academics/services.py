"""
Pure grading scale lookup and weighted term aggregation helpers (Phase 3).

Kept decoupled from HTTP views so calculation logic is easy to unit-test.
"""

from decimal import Decimal, ROUND_HALF_UP

from apps.attendance.views import summarize_student_attendance
from apps.school.models import GradeLevel, GradingBand, GradingScale, Subject

from .models import Assessment, StudentMark


DEFAULT_FALLBACK_BANDS = (
    (Decimal("80.00"), Decimal("100.00"), "A", "Distinction"),
    (Decimal("70.00"), Decimal("79.99"), "B", "Merit"),
    (Decimal("60.00"), Decimal("69.99"), "C", "Credit"),
    (Decimal("50.00"), Decimal("59.99"), "D", "Satisfactory"),
    (Decimal("0.00"), Decimal("49.99"), "U", "Needs Support"),
)


def _round_pct(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def get_scale_bands(stage: str = GradeLevel.Stage.PRIMARY) -> list[dict]:
    """Return ordered grading bands for the active stage scale (high-to-low)."""
    scale = (
        GradingScale.objects.filter(stage=stage, is_default=True).first()
        or GradingScale.objects.filter(stage=stage).first()
        or GradingScale.objects.filter(is_default=True).first()
    )
    if scale is not None:
        bands = list(scale.bands.order_by("-min_percentage"))
        if bands:
            return [
                {
                    "id": b.id,
                    "min_percentage": b.min_percentage,
                    "max_percentage": b.max_percentage,
                    "grade_symbol": b.grade_symbol,
                    "remark": b.remark,
                    "band": b,
                }
                for b in bands
            ]
    return [
        {
            "id": None,
            "min_percentage": low,
            "max_percentage": high,
            "grade_symbol": sym,
            "remark": rem,
            "band": None,
        }
        for low, high, sym, rem in DEFAULT_FALLBACK_BANDS
    ]


def resolve_grade_band(percentage: Decimal | float | int, stage: str = GradeLevel.Stage.PRIMARY) -> tuple[str, str]:
    """Map a percentage score cleanly to (grade_symbol, remark) using the configured GradingScale."""
    pct = Decimal(str(percentage)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if pct < Decimal("0.00"):
        pct = Decimal("0.00")
    if pct > Decimal("100.00"):
        pct = Decimal("100.00")

    bands = get_scale_bands(stage=stage)
    for b in bands:
        if b["min_percentage"] <= pct <= b["max_percentage"]:
            return b["grade_symbol"], b["remark"]

    # Boundary-safe fallback if a teacher configures e.g. 79.9 instead of 79.99
    for b in bands:
        if pct >= b["min_percentage"]:
            return b["grade_symbol"], b["remark"]
    return bands[-1]["grade_symbol"], bands[-1]["remark"]


def compute_weighted_subject_average(mark_items: list[tuple[Decimal, int]]) -> Decimal | None:
    """
    Pure helper computing weighted percentage average from (percentage, weight_percentage) tuples.
    Returns rounded Decimal('0.0') or None if no marks exist.
    """
    if not mark_items:
        return None
    total_weight = sum(max(1, int(weight)) for _, weight in mark_items)
    if total_weight <= 0:
        return None
    weighted_sum = sum(pct * Decimal(max(1, int(weight))) for pct, weight in mark_items)
    return _round_pct(weighted_sum / Decimal(total_weight))


def compute_student_term_summary(student, term, school_class=None) -> dict:
    """
    Aggregate all assessments & marks for a student in a term across subjects,
    plus grading band outcomes and attendance summary.
    """
    target_class = school_class or student.current_class
    stage = (
        target_class.grade_level.stage
        if target_class and target_class.grade_level_id
        else GradeLevel.Stage.PRIMARY
    )

    assessments_qs = Assessment.objects.filter(term=term).select_related("subject")
    if target_class is not None:
        assessments_qs = assessments_qs.filter(school_class=target_class)

    assessments = list(assessments_qs.order_by("subject__sort_order", "assessed_date", "title"))
    marks_by_assessment = {
        m.assessment_id: m
        for m in StudentMark.objects.filter(student=student, assessment__in=assessments).select_related("assessment__subject")
    }

    # Include subjects assigned to the class plus any subjects with assessments
    subject_map: dict[int, Subject] = {}
    if target_class is not None:
        for sa in target_class.subject_assignments.select_related("subject").order_by("subject__sort_order"):
            subject_map[sa.subject_id] = sa.subject
    for a in assessments:
        subject_map.setdefault(a.subject_id, a.subject)

    assessments_by_subject: dict[int, list[Assessment]] = {}
    for a in assessments:
        assessments_by_subject.setdefault(a.subject_id, []).append(a)

    subject_rows = []
    subject_averages: list[Decimal] = []

    for subj in sorted(subject_map.values(), key=lambda s: (s.sort_order, s.name)):
        subj_assessments = assessments_by_subject.get(subj.id, [])
        mark_entries = []
        weighted_inputs: list[tuple[Decimal, int]] = []
        for a in subj_assessments:
            m = marks_by_assessment.get(a.id)
            if m is not None:
                pct = m.percentage
                weighted_inputs.append((pct, a.weight_percentage))
                mark_entries.append(
                    {
                        "assessment": a,
                        "mark": m,
                        "score": m.score,
                        "max_score": a.max_score,
                        "percentage": _round_pct(pct),
                        "weight_percentage": a.weight_percentage,
                    }
                )
            else:
                mark_entries.append(
                    {
                        "assessment": a,
                        "mark": None,
                        "score": None,
                        "max_score": a.max_score,
                        "percentage": None,
                        "weight_percentage": a.weight_percentage,
                    }
                )

        avg_pct = compute_weighted_subject_average(weighted_inputs)
        if avg_pct is not None:
            grade_symbol, grade_remark = resolve_grade_band(avg_pct, stage=stage)
            subject_averages.append(avg_pct)
        else:
            grade_symbol, grade_remark = "—", "Pending Marks"

        subject_rows.append(
            {
                "subject": subj,
                "assessments": mark_entries,
                "average_pct": avg_pct,
                "grade_symbol": grade_symbol,
                "grade_remark": grade_remark,
            }
        )

    if subject_averages:
        overall_average = _round_pct(sum(subject_averages) / Decimal(len(subject_averages)))
        overall_grade, overall_remark = resolve_grade_band(overall_average, stage=stage)
    else:
        overall_average = None
        overall_grade, overall_remark = "—", "Pending Marks"

    attendance = summarize_student_attendance(student, term)
    scale_bands = get_scale_bands(stage=stage)

    return {
        "subject_rows": subject_rows,
        "graded_subject_count": len(subject_averages),
        "overall_average": overall_average,
        "overall_grade": overall_grade,
        "overall_remark": overall_remark,
        "attendance": attendance,
        "scale_bands": scale_bands,
        "stage": stage,
    }
