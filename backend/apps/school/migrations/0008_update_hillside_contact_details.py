from django.db import migrations, models


def update_hillside_contact_details(apps, schema_editor):
    SchoolProfile = apps.get_model("school", "SchoolProfile")
    SchoolProfile.objects.filter(
        pk=1,
        address="14 Hillside Road, Hillside, Harare",
    ).update(address="Hillside area")
    SchoolProfile.objects.filter(pk=1, city="Harare").update(city="Bulawayo")
    SchoolProfile.objects.filter(
        pk=1,
        phone_primary="+263 24 274 1120",
    ).update(phone_primary="+263 78 230 9696")


class Migration(migrations.Migration):

    dependencies = [
        ("school", "0007_restore_hillside_brand"),
    ]

    operations = [
        migrations.AlterField(
            model_name="schoolprofile",
            name="address",
            field=models.CharField(default="Hillside area", max_length=255),
        ),
        migrations.AlterField(
            model_name="schoolprofile",
            name="city",
            field=models.CharField(default="Bulawayo", max_length=80),
        ),
        migrations.AlterField(
            model_name="schoolprofile",
            name="phone_primary",
            field=models.CharField(default="+263 78 230 9696", max_length=40),
        ),
        migrations.RunPython(update_hillside_contact_details, migrations.RunPython.noop),
    ]
