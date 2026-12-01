from django.db import migrations, models


REPLACEMENTS = (
    ("Hillside Junior Academy", "Morningstar Groups of Schools"),
    ("Hillside High School", "Morningstar Secondary School"),
    ("14 Hillside Road, Hillside, Harare", "Demo Campus, Main Road, Harare"),
    ("14 Hillside Road, Hillside", "Demo Campus, Main Road"),
    ("Hillside Road", "Main Road"),
    ("Hillside Reading Library", "School Reading Library"),
    ("Hillside Sports Field", "School Sports Field"),
    ("the Hillside Library", "the school library"),
    ("hillsidejunior.ac.zw", "example.org"),
    ("Hillside", "Morningstar"),
    ("hillside", "morningstar"),
)


def replace_legacy_brand(value):
    if isinstance(value, str):
        for old, new in REPLACEMENTS:
            value = value.replace(old, new)
        return value
    if isinstance(value, list):
        return [replace_legacy_brand(item) for item in value]
    if isinstance(value, dict):
        return {key: replace_legacy_brand(item) for key, item in value.items()}
    return value


def rebrand_demo_content(apps, schema_editor):
    models_to_update = [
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
                new_value = replace_legacy_brand(old_value)
                if new_value != old_value:
                    updates[field.name] = new_value
            if updates:
                Model.objects.filter(pk=obj.pk).update(**updates)


class Migration(migrations.Migration):

    dependencies = [
        ("cms", "0001_initial"),
        ("newsletter", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="jobvacancy",
            name="application_email",
            field=models.EmailField(default="careers@example.org", max_length=254),
        ),
        migrations.AlterField(
            model_name="schoolevent",
            name="location",
            field=models.CharField(default="Main Campus", max_length=160),
        ),
        migrations.RunPython(rebrand_demo_content, migrations.RunPython.noop),
    ]
