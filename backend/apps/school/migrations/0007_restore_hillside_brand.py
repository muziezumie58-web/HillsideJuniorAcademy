from django.db import migrations, models


CONTENT_REPLACEMENTS = (
    ("Morningstar Groups of Schools", "Hillside Junior Academy"),
    ("Morningstar Secondary School", "Hillside High School"),
    ("Demo Campus, Main Road, Harare", "14 Hillside Road, Hillside, Harare"),
    ("Demo Campus, Main Road", "14 Hillside Road, Hillside"),
    ("Main Road", "Hillside Road"),
    ("School Reading Library", "Hillside Reading Library"),
    ("School Sports Field", "Hillside Sports Field"),
    ("the school library", "the Hillside Library"),
    ("example.org", "hillsidejunior.ac.zw"),
    ("Morningstar", "Hillside"),
    ("morningstar", "hillside"),
)


def _restore_text(value):
    if isinstance(value, str):
        for old, new in CONTENT_REPLACEMENTS:
            value = value.replace(old, new)
        return value
    if isinstance(value, list):
        return [_restore_text(item) for item in value]
    if isinstance(value, dict):
        return {key: _restore_text(item) for key, item in value.items()}
    return value


def restore_hillside_content(apps, schema_editor):
    SchoolProfile = apps.get_model("school", "SchoolProfile")
    models_to_update = [
        ("school", "SchoolProfile"),
        ("cms", "CmsPage"),
        ("cms", "PageBlock"),
        ("cms", "PageRevision"),
        ("cms", "StaffProfilePublic"),
        ("cms", "Facility"),
        ("cms", "NewsPost"),
        ("cms", "SchoolEvent"),
        ("cms", "GalleryAlbum"),
        ("cms", "GalleryPhoto"),
        ("cms", "DownloadDocument"),
        ("cms", "Testimonial"),
        ("cms", "FAQItem"),
        ("cms", "JobVacancy"),
        ("newsletter", "NewsletterIssue"),
    ]
    for app_label, model_name in models_to_update:
        Model = apps.get_model(app_label, model_name)
        for obj in Model.objects.all().iterator():
            updates = {}
            for field in Model._meta.concrete_fields:
                if field.primary_key or field.name == "slug":
                    continue
                if field.get_internal_type() not in {"CharField", "TextField", "EmailField", "JSONField"}:
                    continue
                old_value = getattr(obj, field.attname)
                new_value = _restore_text(old_value)
                if new_value != old_value:
                    updates[field.name] = new_value
            if updates:
                Model.objects.filter(pk=obj.pk).update(**updates)

    SchoolProfile.objects.filter(
        pk=1,
        tagline="A connected school community supporting every learner from early years through secondary education.",
    ).update(
        tagline="A caring private primary school in Zimbabwe preparing confident learners for high school and life."
    )
    SchoolProfile.objects.filter(
        pk=1,
        high_school_teaser_summary=(
            "Building on our primary foundation from Grade 1 to Grade 7, Hillside High School "
            "will open for Form 1 intake soon with small classes, Cambridge & ZIMSEC pathways, "
            "and continuity for our families."
        ),
    ).update(
        high_school_teaser_summary=(
            "Building on our primary foundation from ECD to Grade 7, Hillside High School "
            "will open for Form 1 intake soon with small classes, Cambridge & ZIMSEC pathways, "
            "and continuity for our families."
        )
    )
    SchoolProfile.objects.filter(
        pk=1,
        address="14 Hillside Road, Hillside",
    ).update(address="14 Hillside Road, Hillside, Harare")


class Migration(migrations.Migration):

    dependencies = [
        ("cms", "0002_morningstar_demo_content"),
        ("school", "0006_morningstar_school_profile"),
    ]

    operations = [
        migrations.AlterField(
            model_name="schoolprofile",
            name="school_name",
            field=models.CharField(default="Hillside Junior Academy", max_length=160),
        ),
        migrations.AlterField(
            model_name="schoolprofile",
            name="tagline",
            field=models.CharField(
                default="A caring private primary school in Zimbabwe preparing confident learners for high school and life.",
                max_length=255,
            ),
        ),
        migrations.AlterField(
            model_name="schoolprofile",
            name="address",
            field=models.CharField(default="14 Hillside Road, Hillside, Harare", max_length=255),
        ),
        migrations.AlterField(
            model_name="schoolprofile",
            name="email",
            field=models.EmailField(default="admissions@hillsidejunior.ac.zw", max_length=254),
        ),
        migrations.AlterField(
            model_name="schoolprofile",
            name="high_school_teaser_title",
            field=models.CharField(
                default="Coming Soon: Hillside High School (Forms 1–6)",
                max_length=160,
            ),
        ),
        migrations.AlterField(
            model_name="schoolprofile",
            name="high_school_teaser_summary",
            field=models.TextField(
                default=(
                    "Building on our primary foundation from ECD to Grade 7, Hillside High School "
                    "will open for Form 1 intake soon with small classes, Cambridge & ZIMSEC pathways, "
                    "and continuity for our families."
                )
            ),
        ),
        migrations.RunPython(restore_hillside_content, migrations.RunPython.noop),
    ]
