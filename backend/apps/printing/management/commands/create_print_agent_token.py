"""Create a print agent token and print its plaintext value exactly once."""

from django.core.management.base import BaseCommand, CommandError

from apps.printing.domain.tokens import generate_agent_token, hash_agent_token
from apps.stores.services import get_store_by_slug
from config.dependencies import get_agent_token_repository


class Command(BaseCommand):
    help = "Create a print agent token for one store; the token is shown only once."

    def add_arguments(self, parser):
        parser.add_argument("--store", required=True, help="Slug of the store.")
        parser.add_argument("--name", default="", help="Optional label for this agent.")

    def handle(self, *args, store, name="", **options):
        store_row = get_store_by_slug(store)
        if store_row is None:
            raise CommandError(f"No store matches the slug '{store}'.")

        token = generate_agent_token()
        record = get_agent_token_repository().add(
            store_row.pk,
            name,
            hash_agent_token(token),
        )
        self.stderr.write(
            self.style.WARNING(
                f"Print agent token {record.id} for {store_row.slug}; it cannot be shown again."
            )
        )
        self.stdout.write(token)
