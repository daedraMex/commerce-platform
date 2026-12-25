"""Persistence for VPS resource alert state used by check_system_resources."""

from django.db import transaction

from apps.health.models import ResourceAlertState
from apps.shared.domain.resource_alerts import AlertState


def load_states(resources):
    return {
        row.resource: AlertState(
            above_since=row.above_since,
            last_notified_at=row.last_notified_at,
        )
        for row in ResourceAlertState.objects.filter(resource__in=resources)
    }


def save_transitions(transitions):
    with transaction.atomic():
        for resource, transition in transitions:
            if transition.state is None:
                ResourceAlertState.objects.filter(resource=resource).delete()
            else:
                ResourceAlertState.objects.update_or_create(
                    resource=resource,
                    defaults={
                        "above_since": transition.state.above_since,
                        "last_notified_at": transition.state.last_notified_at,
                    },
                )
