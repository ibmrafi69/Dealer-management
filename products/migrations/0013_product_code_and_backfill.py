from django.db import migrations, models


def backfill_product_codes(apps, schema_editor):
    Group = apps.get_model("dealers", "Group")
    Product = apps.get_model("products", "Product")

    for group in Group.objects.all():
        products = Product.objects.filter(group=group).select_related("category").order_by("category__name", "name", "id")
        code_num = 101
        for product in products:
            if not product.code:
                product.code = f"{code_num:03d}"
                product.save(update_fields=["code"])
                code_num += 1
            elif product.code.isdigit():
                code_num = max(code_num, int(product.code) + 1)


class Migration(migrations.Migration):
    dependencies = [
        ("products", "0012_seed_gold_mark_products"),
    ]

    operations = [
        migrations.AddField(
            model_name="product",
            name="code",
            field=models.CharField(blank=True, default="", max_length=20),
        ),
        migrations.RunPython(backfill_product_codes, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="product",
            constraint=models.UniqueConstraint(
                condition=models.Q(code__gt=""),
                fields=("group", "code"),
                name="unique_group_product_code",
            ),
        ),
    ]

