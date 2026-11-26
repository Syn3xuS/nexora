from django.db import migrations


def fill_search_name(apps, schema_editor):
    Product = apps.get_model("shop", "Product")
    for product in Product.objects.all().only("id", "name", "search_name"):
        product.search_name = product.name.lower()
        product.save(update_fields=["search_name"])


class Migration(migrations.Migration):
    dependencies = [
        ("shop", "0002_product_search_name"),
    ]

    operations = [
        migrations.RunPython(fill_search_name, migrations.RunPython.noop),
    ]
