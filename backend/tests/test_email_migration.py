import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor


@pytest.mark.django_db(transaction=True)
def test_empty_emails_backfilled_during_migration() -> None:
    executor = MigrationExecutor(connection)

    old_state = [("users", "0001_initial")]
    new_state = [("users", "0002_core_database_schema")]

    try:
        executor.migrate(old_state)

        old_apps = executor.loader.project_state(old_state).apps
        OldUser = old_apps.get_model("users", "User")

        first = OldUser.objects.create(
            username="ana",
            email="",
            password="unused",
        )
        second = OldUser.objects.create(
            username="bob",
            email="",
            password="unused",
        )

        executor = MigrationExecutor(connection)
        executor.migrate(new_state)

        new_apps = executor.loader.project_state(new_state).apps
        NewUser = new_apps.get_model("users", "User")

        assert NewUser.objects.get(pk=first.pk).email == f"user_{first.pk}@example.invalid"
        assert NewUser.objects.get(pk=second.pk).email == f"user_{second.pk}@example.invalid"
    finally:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
