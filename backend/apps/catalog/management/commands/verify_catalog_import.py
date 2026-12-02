"""Prove that an imported catalog matches the operator's sheets."""

import json

from django.core.management.base import BaseCommand, CommandError

from apps.catalog.management.definition import DefinitionError
from apps.catalog.management.verification import (
    ManifestError,
    load_manifest,
    verify_catalog_import,
)


class Command(BaseCommand):
    help = "Read-only check that imported stores, catalogs and SKUs match the sheets."

    def add_arguments(self, parser):
        parser.add_argument(
            "--manifest",
            required=True,
            help="Path to the JSON manifest that lists each store, definition and rows CSV.",
        )
        parser.add_argument(
            "--json",
            action="store_true",
            dest="as_json",
            help="Write the machine-readable report as JSON to stdout.",
        )
        parser.add_argument(
            "--ignore-extra",
            action="store_true",
            help="Ignore stored categories, suppliers, designs, products and variants absent "
            "from the sheets, as after Phase 4c adds products.",
        )

    def handle(self, *args, **options):
        try:
            manifest = load_manifest(options["manifest"])
            report = verify_catalog_import(manifest, ignore_extra=options["ignore_extra"])
        except (ManifestError, DefinitionError) as error:
            raise CommandError(str(error)) from error

        if options["as_json"]:
            self.stdout.write(
                json.dumps(report.as_dict(), ensure_ascii=False, indent=2, sort_keys=True)
            )
        else:
            self.stdout.write(report.render())

        if not report.ok:
            raise CommandError(f"{len(report.mismatches)} mismatch(es) found.")
