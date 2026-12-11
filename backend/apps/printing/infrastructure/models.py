from django.conf import settings
from django.db import models

from apps.catalog.models import ProductVariant
from apps.printing.domain.job import (
    PrinterRole,
    PrintJobStatus,
    PrintLanguage,
    PrintMedia,
)
from apps.stores.models import Store


class PrintAgentToken(models.Model):
    """A store's print agent bearer token; only its hash is stored (ADR-0040)."""

    store = models.ForeignKey(Store, on_delete=models.PROTECT, related_name="print_agent_tokens")
    name = models.CharField(max_length=100, blank=True, default="")
    token_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("store", "-created_at", "-pk")

    def __str__(self):
        return f"{self.store} / {self.name or self.pk}"


class PrintJob(models.Model):
    """One rendered print request with the bytes stored at creation (ADR-0040)."""

    class Status(models.TextChoices):
        PENDING = PrintJobStatus.PENDING.value, "Pending"
        CLAIMED = PrintJobStatus.CLAIMED.value, "Claimed"
        PRINTED = PrintJobStatus.PRINTED.value, "Printed"
        FAILED = PrintJobStatus.FAILED.value, "Failed"

    class Role(models.TextChoices):
        PRODUCT_LABEL = PrinterRole.PRODUCT_LABEL.value, "Product label"
        RECEIPT = PrinterRole.RECEIPT.value, "Receipt"
        SHIPPING_LABEL = PrinterRole.SHIPPING_LABEL.value, "Shipping label"

    class Language(models.TextChoices):
        TSPL = PrintLanguage.TSPL.value, "TSPL"
        ESCPOS = PrintLanguage.ESCPOS.value, "ESC/POS"

    class Media(models.TextChoices):
        KEYCHAIN_TAG_63X22 = PrintMedia.KEYCHAIN_TAG_63X22.value, "Keychain tag 63x22 mm"
        LABEL_2X1 = PrintMedia.LABEL_2X1.value, "Label 2x1in"

    store = models.ForeignKey(Store, on_delete=models.PROTECT, related_name="print_jobs")
    variant = models.ForeignKey(
        ProductVariant,
        on_delete=models.PROTECT,
        related_name="print_jobs",
        null=True,
        blank=True,
    )
    role = models.CharField(max_length=30, choices=Role.choices)
    language = models.CharField(max_length=20, choices=Language.choices)
    media = models.CharField(max_length=30, choices=Media.choices)
    dpi = models.PositiveSmallIntegerField(default=203)
    copies = models.PositiveSmallIntegerField(default=1)
    payload = models.BinaryField(default=b"", editable=False)
    payload_pruned_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    lease_until = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    error_code = models.CharField(max_length=100, blank=True, default="")
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="print_jobs_requested",
        null=True,
        blank=True,
    )
    claimed_by = models.ForeignKey(
        PrintAgentToken,
        on_delete=models.PROTECT,
        related_name="print_jobs",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("store", "created_at", "pk")
        indexes = [
            models.Index(fields=("store", "role", "status", "created_at")),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=["pending", "claimed", "printed", "failed"]),
                name="printing_printjob_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(copies__gte=1),
                name="printing_printjob_copies_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(dpi__gt=0),
                name="printing_printjob_dpi_positive",
            ),
        ]

    def __str__(self):
        return f"{self.store} / {self.role} / {self.pk or 'new'}"


class PrinterRoleStatus(models.Model):
    """The last heartbeat that reported one printer role present in a store."""

    store = models.ForeignKey(Store, on_delete=models.PROTECT, related_name="printer_role_statuses")
    role = models.CharField(max_length=30, choices=PrintJob.Role.choices)
    last_seen_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("store", "role")
        constraints = [
            models.UniqueConstraint(
                fields=("store", "role"),
                name="printing_printerrolestatus_store_role_unique",
            ),
        ]

    def __str__(self):
        return f"{self.store} / {self.role}"
