from django.db import models


class ResourceAlertState(models.Model):
    """Whether a host resource is currently above its alert threshold."""

    resource = models.CharField(max_length=20, unique=True)
    above_since = models.DateTimeField()
    last_notified_at = models.DateTimeField()

    def __str__(self):
        return f"{self.resource} above since {self.above_since}"
