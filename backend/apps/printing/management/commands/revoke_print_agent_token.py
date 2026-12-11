"""Revoke one or every print agent token of a store."""

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.printing.domain.tokens import hash_agent_token
from apps.stores.services import get_store_by_slug
from config.dependencies import get_agent_token_repository


class Command(BaseCommand):
    help = "Revoke a print agent token by id, by value, or all tokens of a store."

    def add_arguments(self, parser):
        parser.add_argument("--id", type=int, dest="token_id", help="Token row id.")
        parser.add_argument("--token", help="Plaintext token to revoke.")
        parser.add_argument("--store", help="Slug of the store whose tokens to revoke.")

    def handle(self, *args, token_id=None, token=None, store=None, **options):
        if token_id is None and token is None and store is None:
            raise CommandError("Give --id, --token or --store.")

        repository = get_agent_token_repository()
        now = timezone.now()
        if token_id is not None:
            revoked = repository.revoke_by_id(token_id, now)
            if not revoked:
                raise CommandError(f"No active print agent token has id {token_id}.")
            self.stdout.write("Revoked 1 print agent token.")
            return
        if token is not None:
            revoked = repository.revoke_by_hash(hash_agent_token(token), now)
            if not revoked:
                raise CommandError("No active print agent token matches that value.")
            self.stdout.write("Revoked 1 print agent token.")
            return

        store_row = get_store_by_slug(store)
        if store_row is None:
            raise CommandError(f"No store matches the slug '{store}'.")
        revoked = repository.revoke_all_for_store(store_row.pk, now)
        self.stdout.write(f"Revoked {revoked} print agent token(s).")
