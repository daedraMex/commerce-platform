from django.db import migrations, models
from django.db.models import F
from django.db.models.functions import Lower
import django.db.models.deletion


def create_default_sections(apps, schema_editor):
    Section = apps.get_model("catalog", "Section")
    Category = apps.get_model("catalog", "Category")
    store_ids = (
        Category.objects.filter(section__isnull=True)
        .values_list("store_id", flat=True)
        .distinct()
    )
    for store_id in store_ids:
        section = Section.objects.create(
            store_id=store_id,
            name="Default",
            slug="default",
            description="",
            brand_colors={},
            is_active=True,
        )
        Category.objects.filter(store_id=store_id, section__isnull=True).update(section=section)


def remove_default_sections(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0010_product_is_published"),
    ]

    operations = [
        migrations.CreateModel(
            name="Section",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("name", models.CharField(max_length=200)),
                ("slug", models.SlugField(blank=True, max_length=100)),
                ("description", models.TextField(blank=True, default="")),
                ("logo_url", models.URLField(blank=True, max_length=500, null=True)),
                ("brand_colors", models.JSONField(blank=True, default=dict)),
                ("tiktok_url", models.URLField(blank=True, max_length=500, null=True)),
                ("instagram_url", models.URLField(blank=True, max_length=500, null=True)),
                ("is_active", models.BooleanField(default=True)),
                (
                    "store",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="sections",
                        to="stores.store",
                    ),
                ),
            ],
            options={
                "ordering": ("store", "name"),
            },
        ),
        migrations.AddConstraint(
            model_name="section",
            constraint=models.UniqueConstraint(
                fields=("store", "slug"), name="catalog_section_store_slug_unique"
            ),
        ),
        migrations.AddConstraint(
            model_name="section",
            constraint=models.CheckConstraint(
                condition=models.Q(("slug", "p"), _negated=True),
                name="catalog_section_slug_not_reserved_p",
            ),
        ),
        migrations.AddField(
            model_name="category",
            name="section",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="categories",
                to="catalog.section",
            ),
        ),
        migrations.RunPython(create_default_sections, remove_default_sections),
        migrations.AlterField(
            model_name="category",
            name="section",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="categories",
                to="catalog.section",
            ),
        ),
        migrations.AddConstraint(
            model_name="category",
            constraint=models.UniqueConstraint(
                F("store"),
                Lower("sku_code"),
                name="catalog_category_store_sku_code_unique",
            ),
        ),
    ]
