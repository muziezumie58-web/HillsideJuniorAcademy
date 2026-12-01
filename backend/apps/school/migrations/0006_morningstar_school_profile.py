from django.db import migrations, models


def rebrand_school_profile(apps, schema_editor):
    SchoolProfile = apps.get_model("school", "SchoolProfile")
    profile = SchoolProfile.objects.filter(pk=1).first()
    if profile is None:
        return

    updates = {}
    if profile.school_name == "Hillside Junior Academy":
        updates["school_name"] = "Morningstar Groups of Schools"
    if profile.address in {"14 Hillside Road, Hillside", "14 Hillside Road, Hillside, Harare"}:
        updates["address"] = "Demo Campus, Main Road"
    if profile.email == "admissions@hillsidejunior.ac.zw":
        updates["email"] = "admissions@example.org"
    if profile.city == "Bulawayo":
        updates["city"] = "Harare"
    if profile.high_school_teaser_title == "Coming Soon: Hillside High School (Forms 1–6)":
        updates["high_school_teaser_title"] = "Coming Soon: Morningstar Secondary School (Forms 1–6)"
    if "Hillside High School" in profile.high_school_teaser_summary:
        updates["high_school_teaser_summary"] = profile.high_school_teaser_summary.replace(
            "Hillside High School", "Morningstar Secondary School"
        )
    if updates:
        SchoolProfile.objects.filter(pk=profile.pk).update(**updates)


class Migration(migrations.Migration):

    dependencies = [
        ("school", "0005_alter_schoolprofile_city"),
    ]

    operations = [
        migrations.AlterField(
            model_name="schoolprofile",
            name="school_name",
            field=models.CharField(default="Morningstar Groups of Schools", max_length=160),
        ),
        migrations.AlterField(
            model_name="schoolprofile",
            name="tagline",
            field=models.CharField(
                default="A connected school community supporting every learner from early years through secondary education.",
                max_length=255,
            ),
        ),
        migrations.AlterField(
            model_name="schoolprofile",
            name="address",
            field=models.CharField(default="Demo Campus, Main Road", max_length=255),
        ),
        migrations.AlterField(
            model_name="schoolprofile",
            name="city",
            field=models.CharField(default="Harare", max_length=80),
        ),
        migrations.AlterField(
            model_name="schoolprofile",
            name="email",
            field=models.EmailField(default="admissions@example.org", max_length=254),
        ),
        migrations.AlterField(
            model_name="schoolprofile",
            name="high_school_teaser_title",
            field=models.CharField(
                default="Coming Soon: Morningstar Secondary School (Forms 1–6)",
                max_length=160,
            ),
        ),
        migrations.AlterField(
            model_name="schoolprofile",
            name="high_school_teaser_summary",
            field=models.TextField(
                default=(
                    "Building on our primary foundation from Grade 1 to Grade 7, Morningstar Secondary School "
                    "will open for Form 1 intake soon with small classes, Cambridge & ZIMSEC pathways, "
                    "and continuity for our families."
                )
            ),
        ),
        migrations.RunPython(rebrand_school_profile, migrations.RunPython.noop),
    ]
