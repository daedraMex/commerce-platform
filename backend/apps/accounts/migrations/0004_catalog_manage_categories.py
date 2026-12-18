# Adds the owner-only catalog.manage_categories permission of ticket #353.
# Never edit the seeding migration: a new assignment is a new data migration (ADR-0021).
# Values are literals, not imported constants, so this migration never changes when code does.

from django.db import migrations

PERMISSION_CODE = "catalog.manage_categories"
PERMISSION_DESCRIPTION = "Create and edit product categories."
OWNER_ROLE = "owner"


def grant(apps, schema_editor):
    Permission = apps.get_model("accounts", "Permission")
    Role = apps.get_model("accounts", "Role")
    permission, _ = Permission.objects.get_or_create(
        code=PERMISSION_CODE,
        defaults={"description": PERMISSION_DESCRIPTION},
    )
    owner = Role.objects.get(name=OWNER_ROLE)
    owner.permissions.add(permission)


def revoke(apps, schema_editor):
    Permission = apps.get_model("accounts", "Permission")
    Role = apps.get_model("accounts", "Role")
    permission = Permission.objects.filter(code=PERMISSION_CODE).first()
    if permission is None:
        return
    Role.objects.filter(name=OWNER_ROLE).first().permissions.remove(permission)
    permission.delete()


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0003_seed_roles_and_permissions"),
    ]

    operations = [
        migrations.RunPython(grant, revoke),
    ]
