import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from apps.stores.models import STORE_TIMEZONE_DEFAULT

BEFORE = ("stores", "0004_store_whatsapp_number")
AFTER = ("stores", "0005_store_timezone_store_stores_store_timezone_not_blank")


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_existing_stores_receive_the_default_timezone_when_the_migration_runs():
    executor = MigrationExecutor(connection)
    executor.migrate([BEFORE])
    old_apps = executor.loader.project_state([BEFORE]).apps
    old_store = old_apps.get_model("stores", "Store")
    old_store.objects.create(slug="home", name="Home")

    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate([AFTER])

    migrated_store = executor.loader.project_state([AFTER]).apps.get_model("stores", "Store")
    assert migrated_store.objects.get(slug="home").timezone == STORE_TIMEZONE_DEFAULT
