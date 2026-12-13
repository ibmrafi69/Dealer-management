from django.db import migrations, models


def add_or_update_unit_snapshot(apps, schema_editor):
    cursor = schema_editor.connection.cursor()
    cursor.execute("PRAGMA table_info(sales_salesitem)")
    columns = [row[1] for row in cursor.fetchall()]
    if "unit_snapshot" not in columns:
        cursor.execute("ALTER TABLE sales_salesitem ADD COLUMN unit_snapshot varchar(10) NOT NULL DEFAULT 'PCS'")
    else:
        cursor.execute("UPDATE sales_salesitem SET unit_snapshot = 'PCS' WHERE unit_snapshot IS NULL OR unit_snapshot = ''")


class Migration(migrations.Migration):

    dependencies = [
        ("sales", "0014_salesitem_group_salestransaction_group"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AddField(
                    model_name="salesitem",
                    name="unit_snapshot",
                    field=models.CharField(blank=True, default="PCS", max_length=10),
                ),
            ],
            database_operations=[
                migrations.RunPython(add_or_update_unit_snapshot, migrations.RunPython.noop),
            ],
        ),
    ]

