from django.core.management.base import BaseCommand, CommandError

from apps.shared import notifications


class Command(BaseCommand):
    help = "Post an operational failure, such as a failed backup, to Telegram."

    def add_arguments(self, parser):
        parser.add_argument(
            "--event",
            required=True,
            help="Short event name, for example backup or restore test.",
        )
        parser.add_argument(
            "--detail",
            required=True,
            help="What failed, for the person reading the alert.",
        )

    def handle(self, *args, event, detail, **options):
        message = f"Operational failure: {event}\n{detail}"
        try:
            notifications.notify_operators(message)
        except notifications.NotificationError as error:
            raise CommandError(str(error)) from error
        self.stdout.write(message)
