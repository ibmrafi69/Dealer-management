from django.db import migrations, models


def add_or_update_unit_snapshot(apps, schema_editor):
    cursor = schema_editor.connection.cursor()
    cursor.execute("PRAGMA table_info(inventory_damage)")
    columns = [row[1] for row in cursor.fetchall()]
    if "unit_snapshot" not in columns:
        cursor.execute("ALTER TABLE inventory_damage ADD COLUMN unit_snapshot varchar(10) NOT NULL DEFAULT 'PCS'")
    Damage = apps.get_model("inventory", "Damage")
    for damage in Damage.objects.select_related("product").iterator():
        unit = getattr(damage.product, "unit", "PCS") if damage.product_id else "PCS"
        Damage.objects.filter(pk=damage.pk).update(
            unit_snapshot="CTN" if str(unit).upper() == "CTN" else "PCS"
        )


class Migration(migrations.Migration):

    dependencies = [
        ("inventory", "0003_damage_group_stocktransaction_group"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AddField(
                    model_name="damage",
                    name="unit_snapshot",
                    field=models.CharField(default="PCS", max_length=10, blank=True),
                ),
            ],
            database_operations=[
                migrations.RunPython(add_or_update_unit_snapshot, migrations.RunPython.noop),
            ],
        ),
    ]

