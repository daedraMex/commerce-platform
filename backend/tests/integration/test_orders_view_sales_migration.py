import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from apps.accounts.models import Permission, Role

BEFORE = ("accounts", "0004_catalog_manage_categories")
AFTER = ("accounts", "0005_orders_view_sales_permission")


def roles_holding(code):
    return set(Role.objects.filter(permissions__code=code).values_list("name", flat=True))


# serialized_rollback restores the seeded rows after migrating down and back up.
@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_the_permission_migration_grants_owner_and_store_admin_only_and_reverses():
    executor = MigrationExecutor(connection)
    executor.migrate([BEFORE])

    assert not Permission.objects.filter(code="orders.view_sales").exists()

    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate([AFTER])

    permission = Permission.objects.get(code="orders.view_sales")
    assert permission.description
    assert roles_holding("orders.view_sales") == {"owner", "store_admin"}

    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate([BEFORE])

    assert not Permission.objects.filter(code="orders.view_sales").exists()
    assert roles_holding("orders.view_sales") == set()

    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate([AFTER])

    assert roles_holding("orders.view_sales") == {"owner", "store_admin"}
