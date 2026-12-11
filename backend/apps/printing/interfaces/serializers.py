"""DRF serializers for the staff and print agent APIs."""

import base64

from rest_framework import serializers

from apps.printing.domain.job import PrinterRole, PrintJob


class CreateLabelJobSerializer(serializers.Serializer):
    """The body of one label job request; the server chooses the format and content."""

    variant = serializers.IntegerField(min_value=1)
    copies = serializers.IntegerField(
        min_value=1,
        max_value=32767,
        required=False,
        default=1,
    )


class PrintJobSerializer(serializers.Serializer):
    """The short status view of a print job."""

    id = serializers.IntegerField()
    variant = serializers.IntegerField(source="variant_id", allow_null=True)
    role = serializers.CharField()
    language = serializers.CharField()
    media = serializers.CharField()
    dpi = serializers.IntegerField()
    copies = serializers.IntegerField()
    status = serializers.CharField()
    attempts = serializers.IntegerField()
    error_code = serializers.CharField()
    created_at = serializers.DateTimeField(allow_null=True)
    updated_at = serializers.DateTimeField(allow_null=True)

    def to_representation(self, instance: PrintJob):
        return {
            "id": instance.id,
            "variant": instance.variant_id,
            "role": instance.role.value,
            "language": instance.language.value,
            "media": instance.media.value,
            "dpi": instance.dpi,
            "copies": instance.copies,
            "status": instance.status.value,
            "attempts": instance.attempts,
            "error_code": instance.error_code,
            "created_at": instance.created_at,
            "updated_at": instance.updated_at,
        }


class AgentJobSerializer(serializers.Serializer):
    """A claimed job including the base64 TSPL stream the agent writes to the printer."""

    def to_representation(self, instance: PrintJob):
        payload = base64.b64encode(instance.payload).decode("ascii")
        return {
            "id": instance.id,
            "role": instance.role.value,
            "language": instance.language.value,
            "media": instance.media.value,
            "dpi": instance.dpi,
            "copies": instance.copies,
            "attempts": instance.attempts,
            "lease_until": instance.lease_until,
            "payload": payload,
        }


class AgentResultSerializer(serializers.Serializer):
    """The result an agent reports for a job it claimed."""

    status = serializers.ChoiceField(choices=["printed", "failed"])
    error_code = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs):
        if attrs["status"] == "failed" and not attrs.get("error_code", "").strip():
            raise serializers.ValidationError({"error_code": "A failed job needs an error code."})
        return attrs


class AgentHeartbeatSerializer(serializers.Serializer):
    """The printer roles whose devices are present right now."""

    roles = serializers.ListField(
        child=serializers.ChoiceField(choices=[role.value for role in PrinterRole]),
        allow_empty=True,
    )
