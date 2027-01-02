# Adds the orders.view_sales permission for the section sales report of ticket #408.
# Never edit the seeding migration: a new assignment is a new data migration (ADR-0021).
# Values are literals, not imported constants, so this migration never changes when code does.

from django.db import migrations

PERMISSION_CODE = "orders.view_sales"
PERMISSION_DESCRIPTION = "View sales reports."
ROLE_NAMES = ("owner", "store_admin")


def grant(apps, schema_editor):
    Permission = apps.get_model("accounts", "Permission")
    Role = apps.get_model("accounts", "Role")
    permission, _ = Permission.objects.get_or_create(
        code=PERMISSION_CODE,
        defaults={"description": PERMISSION_DESCRIPTION},
    )
    for role in Role.objects.filter(name__in=ROLE_NAMES):
        role.permissions.add(permission)


def revoke(apps, schema_editor):
    Permission = apps.get_model("accounts", "Permission")
    Role = apps.get_model("accounts", "Role")
    permission = Permission.objects.filter(code=PERMISSION_CODE).first()
    if permission is None:
        return
    for role in Role.objects.filter(name__in=ROLE_NAMES):
        role.permissions.remove(permission)
    permission.delete()


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0004_catalog_manage_categories"),
    ]

    operations = [
        migrations.RunPython(grant, revoke),
    ]
